import json
import os
import shutil
from datetime import datetime
from functools import wraps
from pathlib import Path
from flask import Flask, jsonify, render_template, request, redirect, url_for, session, flash, g
from werkzeug.utils import secure_filename
from config import Config
from models.database_models import db, User, Repository, RepositoryFile, CodeChunk, BugReport, Strategy, PromptConfiguration, DebuggingEpisode, DebugExperience, RetrievedContext, TestExecution, Reward, FaultLocalization, AgentAction, PatchProposal
from models.migration import auto_migrate
from models.user_db import open_user_session, ensure_user_db, get_user_db_path
from config.loader import get_strategies_config
from services.repository_service import safe_extract, iter_source_files, language_for, chunk_file
from services.test_runner import run_test, detect_test_command
from services.groq_service import GroqService
from services.reward_service import calculate_reward
from services.patch_service import build_unified_diff, apply_patch_to_repo, revert_patch
from ml.stm.hybrid_retriever import retrieve
from ml.ltm.strategy_policy import LTMStrategyPolicy
from ml.sece.prompt_controller import PromptController
from agents.debugging_agent import DebuggingAgent
from memory.memory_manager import MemoryManager
from evaluation.fault_localization import FaultLocalizationEvaluator
from evaluation.edit_churn import EditChurnEvaluator
from evaluation.metrics import compute_overall_metrics

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

STRATEGIES = [('Trace the failing stack trace first', 'Start from the first application frame and inspect callers.'), ('Reproduce the failing test', 'Confirm the failure and isolate a minimal reproduction.'), ('Check boundary conditions', 'Inspect empty, null, and off-by-one inputs.'), ('Compare expected vs actual behavior', 'Follow the data from input to assertion.'), ('Inspect exception handling', 'Check swallowed exceptions and incorrect recovery paths.'), ('Inspect data flow', 'Trace values across function and module boundaries.'), ('Check dependency interaction', 'Validate contracts at integration boundaries.'), ('Inspect recent changes', 'Look for changes close to the regression.'), ('Trace caller-callee relationships', 'Map the call path around the failure.'), ('Use a hypothesis-driven investigation', 'Rank competing explanations and test the strongest first.')]
PROMPTS = [('Minimal context', 'Tight debugging prompt using only the top matching code.', 'You are a precise software debugging assistant. Focus on the supplied code.'), ('Stack trace guided', 'Prioritizes stack traces and exception frames.', 'Analyze the stack trace first, then connect it to the supplied repository context.'), ('Test driven', 'Uses failing tests as executable specifications.', 'Treat the failing test as the primary behavioral contract.'), ('Architecture aware', 'Adds repository structure and module relationships.', 'Reason about module boundaries and caller-callee relationships.'), ('Hypothesis driven', 'Requests ranked, falsifiable hypotheses.', 'Produce ranked hypotheses and the smallest safe check for each.'), ('Historical strategy guided', 'Combines LTM strategy guidance with retrieved code.', 'Use the selected historical strategy while grounding every claim in evidence.')]

def seed_data():
    # Seed adaptive prompt strategies from config/strategies.yaml
    cfg_strats = get_strategies_config()
    for item in cfg_strats:
        sid = item.get('strategy_id')
        name = item.get('name')
        existing = Strategy.query.filter((Strategy.strategy_id == sid) | (Strategy.name == name)).first()
        if not existing:
            db.session.add(Strategy(
                strategy_id=sid,
                name=name,
                description=item.get('description', ''),
                prompt_template=item.get('prompt_template', '')
            ))
        else:
            if not existing.strategy_id: existing.strategy_id = sid
            if not existing.prompt_template: existing.prompt_template = item.get('prompt_template', '')

    for name, description in STRATEGIES:
        if not Strategy.query.filter_by(name=name).first():
            db.session.add(Strategy(name=name, description=description))
    for name, description, template in PROMPTS:
        if not PromptConfiguration.query.filter_by(name=name).first():
            db.session.add(PromptConfiguration(name=name, description=description, template=template))
    if not User.query.filter_by(username=app.config['ADMIN_USERNAME']).first():
        user = User(username=app.config['ADMIN_USERNAME'], email='admin@localhost', is_admin=True)
        user.set_password(app.config['ADMIN_PASSWORD'])
        db.session.add(user)
    db.session.commit()

def repository_summary(repo):
    return {'id': repo.id, 'name': repo.name, 'language': repo.language, 'file_count': repo.file_count, 'status': repo.status, 'created_at': repo.created_at.isoformat() if repo.created_at else None}

def episode_summary(ep):
    return {'id': ep.id, 'status': ep.status, 'reward': ep.reward, 'fault_file': ep.fault_file, 'fault_function': ep.fault_function, 'fault_line': ep.fault_line, 'fault_confidence': ep.fault_confidence, 'is_clean_scan': getattr(ep, 'is_clean_scan', False), 'patch_applied': getattr(ep, 'patch_applied', False), 'patch_success': getattr(ep, 'patch_success', False), 'strategy': ep.strategy.name if ep.strategy else None, 'prompt': ep.prompt.name if ep.prompt else None, 'created_at': ep.created_at.isoformat() if ep.created_at else None}

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('user_id'):
            return redirect(url_for('index', auth_required=1, next=request.path))
        return view(*args, **kwargs)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('user_id'):
            return redirect(url_for('admin_login', next=request.path))
        user = db.session.get(User, session['user_id'])
        if not user or not user.is_admin:
            return render_template('error.html', code=403, message='Administrator permission is required.'), 403
        return view(*args, **kwargs)
    return wrapped

def get_active_session():
    """Returns the current logged-in user's isolated SQLite DB session.

    Falls back to the default app DB session only for unauthenticated API calls
    (e.g. legacy automated workflow tests).
    """
    uid = session.get('user_id')
    if not uid:
        return db.session
    user_db_dir = app.config.get('USER_DB_DIR')
    expected_path = str(get_user_db_path(uid, base_dir=Config.BASE_DIR, user_db_dir=user_db_dir).resolve())
    cached_session = getattr(g, 'user_db_session', None)
    cached_path = getattr(g, 'user_db_path', None)
    if cached_session is not None and cached_path == expected_path:
        return cached_session
    if cached_session is not None:
        cached_session.close()
    s = open_user_session(uid, STRATEGIES, PROMPTS, base_dir=Config.BASE_DIR, user_db_dir=user_db_dir)
    g.user_db_session = s
    g.user_db_path = expected_path
    return s

def get_upload_root():
    uid = session.get('user_id')
    if uid:
        return Path(app.config['UPLOAD_ROOT']) / f'user_{int(uid)}'
    return Path(app.config['UPLOAD_ROOT'])

@app.teardown_appcontext
def close_user_db_session(exception=None):
    s = g.pop('user_db_session', None)
    g.pop('user_db_path', None)
    if s is not None:
        if exception is not None:
            s.rollback()
        s.close()

@app.context_processor
def globals():
    uid = session.get('user_id')
    return {
        'demo_mode': app.config['DEMO_MODE'],
        'current_user': session.get('username'),
        'current_user_id': uid,
        'user_db_name': f'user_{int(uid)}.db' if uid else None,
        'current_is_admin': session.get('is_admin', False),
        'patch_apply_enabled': app.config.get('ALLOW_PATCH_APPLY', True),
    }

@app.get('/')
def index(): return render_template('index.html')

@app.get('/dashboard')
@login_required
def dashboard(): return render_template('dashboard.html')

@app.get('/dashboard/<section>')
@login_required
def dashboard_detail(section):
    s = get_active_session()
    valid = {'episodes', 'clean-scans', 'tests', 'faults', 'rewards'}
    if section not in valid:
        return render_template('error.html', code=404, message='The requested dashboard section does not exist.'), 404

    if section == 'episodes':
        rows = s.query(DebuggingEpisode).order_by(DebuggingEpisode.created_at.desc()).all()
        clean_n = sum(1 for e in rows if getattr(e, 'is_clean_scan', False) or e.status == 'clean')
        success_n = sum(1 for e in rows if e.status == 'success')
        review_n = sum(1 for e in rows if e.status == 'needs_review')
        summary = [
            ('Total episodes', len(rows)),
            ('Successful', success_n),
            ('Needs review', review_n),
            ('Clean scans', clean_n),
        ]
        return render_template(
            'metric_detail.html',
            section=section,
            title='Debugging episodes',
            subtitle='Every agent execution recorded in your isolated database.',
            summary=summary,
            episodes=rows,
        )

    if section == 'clean-scans':
        all_eps = s.query(DebuggingEpisode).order_by(DebuggingEpisode.created_at.desc()).all()
        rows = [e for e in all_eps if getattr(e, 'is_clean_scan', False) or e.status == 'clean']
        summary = [
            ('Clean scans', len(rows)),
            ('Total episodes', len(all_eps)),
            ('Fault confidence', '0%'),
            ('Reward baseline', '0.0'),
        ]
        return render_template(
            'metric_detail.html',
            section=section,
            title='Clean scans',
            subtitle='Repositories where all tests passed with no bugs detected (0% reward baseline).',
            summary=summary,
            episodes=rows,
        )

    if section == 'tests':
        status_filter = request.args.get('status', 'passed').lower()
        all_tests = s.query(TestExecution).order_by(TestExecution.created_at.desc()).all()
        passed_n = sum(1 for t in all_tests if t.status == 'passed')
        failed_n = sum(1 for t in all_tests if t.status == 'failed')
        timeout_n = sum(1 for t in all_tests if t.status == 'timeout')
        if status_filter in {'passed', 'failed', 'timeout'}:
            rows = [t for t in all_tests if t.status == status_filter]
        else:
            status_filter = 'all'
            rows = all_tests
        avg_dur = round(sum((t.duration or 0.0) for t in all_tests) / len(all_tests), 2) if all_tests else 0.0
        summary = [
            ('Passed', passed_n),
            ('Failed', failed_n),
            ('Timeout', timeout_n),
            ('Avg duration', f'{avg_dur}s'),
        ]
        return render_template(
            'metric_detail.html',
            section=section,
            title='Test executions',
            subtitle='Subprocess test runs executed inside your personal workspace.',
            summary=summary,
            tests=rows,
            status_filter=status_filter,
        )

    if section == 'faults':
        rows = s.query(FaultLocalization).order_by(FaultLocalization.llm_confidence.desc(), FaultLocalization.final_score.desc()).all()
        avg_conf = round((sum((f.llm_confidence or 0.0) for f in rows) / len(rows)) * 100, 1) if rows else 0.0
        top_score = round(max(((f.final_score or 0.0) for f in rows), default=0.0), 3)
        unique_files = len({f.file_path for f in rows if f.file_path})
        summary = [
            ('Fault candidates', len(rows)),
            ('Avg confidence', f'{avg_conf}%'),
            ('Top final score', top_score),
            ('Affected files', unique_files),
        ]
        return render_template(
            'metric_detail.html',
            section=section,
            title='Fault localization & confidence',
            subtitle='Ranked suspicious files and confidence scores predicted for your episodes.',
            summary=summary,
            faults=rows,
        )

    # section == 'rewards'
    rows = s.query(Reward).order_by(Reward.created_at.desc()).all()
    episodes_by_id = {e.id: e for e in s.query(DebuggingEpisode).all()}
    totals = [r.total_reward or 0.0 for r in rows]
    avg_r = round(sum(totals) / len(totals), 3) if totals else 0.0
    best_r = round(max(totals), 3) if totals else 0.0
    worst_r = round(min(totals), 3) if totals else 0.0
    summary = [
        ('Reward records', len(rows)),
        ('Average reward', f'{avg_r} ({round(avg_r * 10, 1)}%)'),
        ('Best reward', best_r),
        ('Lowest reward', worst_r),
    ]
    chart_rows = list(reversed(rows))
    return render_template(
        'metric_detail.html',
        section=section,
        title='Reward breakdown',
        subtitle='Execution-grounded reward signals shaping your personal LTM & SECE policies.',
        summary=summary,
        rewards=rows,
        episodes_by_id=episodes_by_id,
        chart_labels=[f'#{r.episode_id}' for r in chart_rows],
        chart_values=[round(r.total_reward or 0.0, 3) for r in chart_rows],
    )

@app.get('/architecture')
@login_required
def architecture():
    s = get_active_session()
    return render_template('architecture.html', repositories=s.query(Repository).order_by(Repository.name).all())

@app.get('/debug')
@login_required
def debug_page():
    s = get_active_session()
    return render_template('debug.html', repositories=s.query(Repository).order_by(Repository.name).all())

@app.get('/login')
def login(): return render_template('login.html')

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username', '')).first()
        if user and user.is_admin and user.check_password(request.form.get('password', '')):
            session['user_id'], session['username'], session['is_admin'] = user.id, user.username, True
            ensure_user_db(user.id, STRATEGIES, PROMPTS, base_dir=Config.BASE_DIR, user_db_dir=app.config.get('USER_DB_DIR'))
            return redirect(request.args.get('next') or url_for('admin_dashboard'))
        flash('Administrator credentials were not accepted.', 'danger')
    return render_template('admin_login.html')

@app.post('/login')
def login_post():
    user = User.query.filter_by(username=request.form.get('username', '')).first()
    if user and user.check_password(request.form.get('password', '')):
        session['user_id'], session['username'], session['is_admin'] = user.id, user.username, bool(user.is_admin)
        ensure_user_db(user.id, STRATEGIES, PROMPTS, base_dir=Config.BASE_DIR, user_db_dir=app.config.get('USER_DB_DIR'))
        next_url = request.form.get('next', '')
        if next_url.startswith('/') and not next_url.startswith('//'):
            return redirect(next_url)
        return redirect(url_for('dashboard'))
    next_url = request.form.get('next', '')
    flash('Invalid credentials.', 'danger')
    if next_url.startswith('/') and not next_url.startswith('//'):
        return redirect(url_for('login', next=next_url))
    return redirect(url_for('login'))

@app.get('/logout')
def logout(): session.clear(); return redirect(url_for('index'))

@app.post('/register')
def register():
    username, email, password = request.form.get('username', '').strip(), request.form.get('email', '').strip(), request.form.get('password', '')
    if not username or not email or len(password) < 8: flash('Use a username, email, and password of at least 8 characters.', 'danger')
    elif User.query.filter((User.username == username) | (User.email == email)).first(): flash('That account already exists.', 'danger')
    else:
        user = User(username=username, email=email); user.set_password(password); db.session.add(user); db.session.commit()
        ensure_user_db(user.id, STRATEGIES, PROMPTS, base_dir=Config.BASE_DIR, user_db_dir=app.config.get('USER_DB_DIR'))
        flash('Account created with your own isolated database. You can sign in.', 'success')
    return redirect(url_for('login'))

@app.get('/repositories')
@login_required
def repositories():
    s = get_active_session()
    return render_template('repositories.html', repositories=s.query(Repository).order_by(Repository.created_at.desc()).all())

@app.get('/admin')
@admin_required
def admin_root(): return redirect(url_for('admin_dashboard'))

@app.get('/admin/dashboard')
@admin_required
def admin_dashboard():
    s = get_active_session()
    stats = dashboard_stats().json
    return render_template('admin_dashboard.html', stats=stats, repositories=s.query(Repository).order_by(Repository.created_at.desc()).all(), episodes=s.query(DebuggingEpisode).order_by(DebuggingEpisode.created_at.desc()).limit(12).all(), tests=s.query(TestExecution).order_by(TestExecution.created_at.desc()).limit(12).all())

@app.route('/admin/test-execution', methods=['GET', 'POST'])
@admin_required
def admin_test_execution():
    s = get_active_session()
    if request.method == 'POST':
        command = request.form.get('test_command', 'auto').strip()
        repository_id = int(request.form.get('repository_id', 0) or 0)
        episode_id = int(request.form.get('episode_id', 0) or 0)
        if repository_id:
            repository = s.get(Repository, repository_id)
            if not repository:
                flash('Choose a valid repository.', 'danger')
            else:
                command = detect_test_command(repository.path, repository.language) if command in {'', 'auto'} else command
                bug = BugReport(title=f'Admin repository test: {repository.name}', description='Administrator requested a repository-wide test execution and bug scan.', failing_test=command, repository_id=repository.id, status='admin_scan')
                s.add(bug)
                s.commit()
                agent_response = _execute_agent(s, bug.id, command)
                if agent_response.status_code == 200:
                    result = agent_response.get_json()
                    flash(f"{repository.name}: episode #{result['episode']['id']} recorded as {result['test']['status']}.", 'success' if result['test']['status'] == 'passed' else 'warning')
                else:
                    flash(f'Agent scan failed for {repository.name}.', 'danger')
        else:
            episode = s.get(DebuggingEpisode, episode_id)
            if not episode or not episode.bug_report:
                flash('Choose a valid repository or debugging episode.', 'danger')
                return render_template('admin_test_execution.html', repositories=s.query(Repository).order_by(Repository.name).all(), episodes=s.query(DebuggingEpisode).order_by(DebuggingEpisode.created_at.desc()).all(), tests=s.query(TestExecution).order_by(TestExecution.created_at.desc()).limit(20).all())
            repository = s.get(Repository, episode.bug_report.repository_id)
            command = detect_test_command(repository.path, repository.language) if command in {'', 'auto'} else command
            result = run_test(command, repository.path, app.config['TEST_TIMEOUT'], repository.language)
            s.add(TestExecution(episode_id=episode.id, command=command, **result))
            if result['status'] == 'passed': episode.status = 'success'
            s.commit()
            flash(f"Test execution recorded as {result['status']}.", 'success' if result['status'] == 'passed' else 'warning')
    return render_template('admin_test_execution.html', repositories=s.query(Repository).order_by(Repository.name).all(), episodes=s.query(DebuggingEpisode).order_by(DebuggingEpisode.created_at.desc()).all(), tests=s.query(TestExecution).order_by(TestExecution.created_at.desc()).limit(20).all())

@app.post('/api/repository/upload')
def upload_repository():
    s = get_active_session()
    upload = request.files.get('file')
    if not upload or not upload.filename.lower().endswith('.zip'): return jsonify(error='Upload a ZIP archive.'), 400
    name = secure_filename(Path(upload.filename).stem) or 'repository'
    upload_root = get_upload_root()
    repo_root = upload_root / f'{name}-{datetime.utcnow().strftime("%Y%m%d%H%M%S")}'
    zip_path = upload_root / f'{name}.zip'; upload_root.mkdir(parents=True, exist_ok=True); upload.save(zip_path)
    try: safe_extract(zip_path, repo_root)
    except (ValueError, OSError) as exc: zip_path.unlink(missing_ok=True); return jsonify(error=str(exc)), 400
    finally: zip_path.unlink(missing_ok=True)
    files = list(iter_source_files(repo_root))
    if not files: shutil.rmtree(repo_root, ignore_errors=True); return jsonify(error='No supported source files found.'), 400
    languages = [language_for(p) for p in files]; repo = Repository(name=name, path=str(repo_root), language=max(set(languages), key=languages.count), file_count=len(files)); s.add(repo); s.flush()
    for path in files:
        content = path.read_text(encoding='utf-8', errors='replace'); rel = str(path.relative_to(repo_root)); rf = RepositoryFile(repository_id=repo.id, file_path=rel, language=language_for(path), content=content, line_count=len(content.splitlines())); s.add(rf); s.flush()
        for chunk in chunk_file(content, path): s.add(CodeChunk(repository_file_id=rf.id, **chunk))
    s.commit(); return jsonify(repository_summary(repo)), 201

@app.post('/api/bug/create')
def create_bug():
    s = get_active_session()
    data = request.get_json(silent=True) or request.form
    if not data.get('title') or not data.get('description') or not data.get('repository_id'): return jsonify(error='Title, description, and repository are required.'), 400
    repo = s.get(Repository, int(data['repository_id']))
    if not repo: return jsonify(error='Repository not found.'), 404
    bug = BugReport(title=data['title'], description=data['description'], stack_trace=data.get('stack_trace', ''), failing_test=data.get('failing_test', ''), repository_id=repo.id); s.add(bug); s.commit(); return jsonify({'id': bug.id}), 201

def _execute_agent(s, bug_id, test_command=None):
    bug = s.get(BugReport, int(bug_id or 0))
    if not bug: return jsonify(error='Bug report not found.'), 404
    repo = s.get(Repository, bug.repository_id); chunks = []
    for rf in repo.files:
        for chunk in rf.chunks:
            chunks.append({'file_path': rf.file_path, 'function_name': chunk.function_name, 'start_line': chunk.start_line, 'end_line': chunk.end_line, 'content': chunk.content})
    query = ' '.join([bug.title, bug.description, bug.stack_trace or '', bug.failing_test or '']); contexts = retrieve(chunks, query, app.config['RETRIEVAL_ALPHA'])
    strategy = LTMStrategyPolicy(s.query(Strategy).all()).select_strategy(); prompt = PromptController().select(s.query(PromptConfiguration).all())
    try:
        analysis = GroqService(app.config['GROQ_API_KEY'], app.config['GROQ_MODEL']).analyze({'title': bug.title, 'description': bug.description, 'stack_trace': bug.stack_trace, 'failing_test': bug.failing_test}, contexts, strategy.description if strategy else '', prompt if prompt else type('Prompt', (), {'template': ''})())
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 502
    episode = DebuggingEpisode(bug_report_id=bug.id, repository_id=repo.id, strategy_id=strategy.id if strategy else None, prompt_id=prompt.id if prompt else None); s.add(episode); s.flush()
    for item in contexts: s.add(RetrievedContext(episode_id=episode.id, file_path=item['file_path'], function_name=item['function_name'], start_line=item['start_line'], end_line=item['end_line'], bm25_score=item['bm25_score'], dense_score=item['dense_score'], hybrid_score=item['hybrid_score'], content=item['content']))
    fault = analysis.get('fault_localization') or {}; first = contexts[0] if contexts else {}; fault_file = fault.get('file') or first.get('file_path', ''); fault_function = fault.get('function') or first.get('function_name', ''); fault_line = int(fault.get('line') or first.get('start_line', 0) or 0); confidence = float(fault.get('confidence') or (first.get('hybrid_score', 0.0) if first else 0.0))
    command = test_command or detect_test_command(repo.path, repo.language); test = run_test(command, repo.path, app.config['TEST_TIMEOUT'], repo.language)
    
    # 7. Clean detection:
    is_clean = (test['status'] == 'passed' and (confidence < 0.15 or analysis.get('no_bug_found', False)))
    
    patch_meta = analysis.get('patch') if not is_clean else None
    unified_diff = None
    if patch_meta and isinstance(patch_meta, dict) and patch_meta.get('original') and patch_meta.get('replacement'):
        p_file = patch_meta.get('file', '') or fault_file
        unified_diff = build_unified_diff(patch_meta['original'], patch_meta['replacement'], p_file)
        s.add(PatchProposal(
            episode_id=episode.id,
            file_path=p_file,
            original_code=patch_meta.get('original', ''),
            patched_code=patch_meta.get('replacement', ''),
            unified_diff=unified_diff,
            explanation=patch_meta.get('explanation', ''),
            confidence=confidence
        ))

    if is_clean:
        episode.is_clean_scan = True
        episode.status = 'clean'
        fault_file = ''
        fault_function = ''
        fault_line = 0
        confidence = 0.0
        reward_data = {
            'total_reward': 0.0,
            'test_reward': 0.0,
            'localization_reward': 0.0,
            'action_cost': 0.0,
            'failure_penalty': 0.0,
            'editing_penalty': 0.0,
            'editing_churn': 0.0,
            'clean_scan_zero': True
        }
    else:
        episode.is_clean_scan = False
        episode.status = 'success' if test['status'] == 'passed' else 'needs_review'
        reward_data = calculate_reward(test, confidence, len(analysis.get('recommended_actions', [])), patch_attempted=bool(patch_meta), patch_success=(test['status'] == 'passed'))

    s.add(TestExecution(episode_id=episode.id, command=command, **test))
    s.add(Reward(episode_id=episode.id, **reward_data))

    if not is_clean:
        s.add(FaultLocalization(episode_id=episode.id, file_path=fault_file, function_name=fault_function, line_number=fault_line, retrieval_score=first.get('hybrid_score', 0.0) if first else 0.0, llm_confidence=confidence, test_evidence=1.0 if test['status'] == 'passed' else 0.0, final_score=round(0.35 * (first.get('hybrid_score', 0.0) if first else 0.0) + 0.45 * confidence, 4), rank=1))

    episode.reward = reward_data['total_reward']
    episode.analysis = analysis.get('analysis', '')
    episode.actions = json.dumps(analysis.get('recommended_actions', []))
    episode.fault_file, episode.fault_function, episode.fault_line, episode.fault_confidence = fault_file, fault_function, fault_line, confidence
    episode.patch_proposal = (analysis.get('patch_proposal', '') or json.dumps(patch_meta or {})) if not is_clean else ''
    episode.completed_at = datetime.utcnow()

    for action in analysis.get('recommended_actions', []):
        s.add(AgentAction(episode_id=episode.id, action='RECOMMENDATION', payload=str(action), allowed=False, rejection_reason='Stored for administrator review; not executed automatically.'))

    # Clean scans do NOT update LTM/SECE weights (avoids poisoning strategy signal)
    if not is_clean:
        if strategy: LTMStrategyPolicy([]).update_policy(strategy, episode.reward)
        if prompt: PromptController().update(prompt, episode.reward)

    s.commit(); return jsonify(episode=episode_summary(episode), analysis=analysis, contexts=contexts, test=test, reward=reward_data, unified_diff=unified_diff)

@app.post('/api/agent/run')
def run_agent():
    s = get_active_session()
    data = request.get_json(silent=True) or request.form
    return _execute_agent(s, data.get('bug_id', 0), data.get('test_command'))

@app.post('/api/patch/apply/<int:episode_id>')
def apply_patch(episode_id):
    if not app.config.get('ALLOW_PATCH_APPLY', True):
        return jsonify(error='Patch application is disabled. Set ALLOW_PATCH_APPLY=true.'), 403
    s = get_active_session()
    episode = s.get(DebuggingEpisode, episode_id)
    if not episode:
        return jsonify(error='Episode not found.'), 404
    patch = s.query(PatchProposal).filter_by(episode_id=episode.id).first()
    if not patch:
        return jsonify(error='No patch proposal for this episode.'), 404
    repo = s.get(Repository, episode.bug_report.repository_id) if episode.bug_report else None
    if not repo:
        return jsonify(error='Repository not found for episode.'), 404
    success, msg = apply_patch_to_repo(repo.path, patch.file_path, patch.original_code, patch.patched_code)
    if success:
        patch.applied = True
        episode.patch_applied = True
        command = detect_test_command(repo.path, repo.language)
        test = run_test(command, repo.path, app.config['TEST_TIMEOUT'], repo.language)
        s.add(TestExecution(episode_id=episode.id, command=command, **test))
        patch.test_passed_after = (test['status'] == 'passed')
        episode.patch_success = (test['status'] == 'passed')
        if test['status'] == 'passed':
            episode.status = 'success'
        s.commit()
        return jsonify(success=True, message=msg, test_status=test['status'])
    return jsonify(success=False, message=msg), 400

@app.post('/api/patch/revert/<int:episode_id>')
def revert_patch_route(episode_id):
    s = get_active_session()
    episode = s.get(DebuggingEpisode, episode_id)
    if not episode:
        return jsonify(error='Episode not found.'), 404
    patch = s.query(PatchProposal).filter_by(episode_id=episode.id).first()
    if not patch:
        return jsonify(error='No patch proposal for this episode.'), 404
    repo = s.get(Repository, episode.bug_report.repository_id) if episode.bug_report else None
    if not repo:
        return jsonify(error='Repository not found for episode.'), 404
    success, msg = revert_patch(repo.path, patch.file_path)
    if success:
        patch.applied = False
        episode.patch_applied = False
        s.commit()
    return jsonify(success=success, message=msg)

@app.get('/api/episode/<int:episode_id>')
def episode_detail(episode_id):
    s = get_active_session()
    ep = s.get(DebuggingEpisode, episode_id)
    if not ep: return jsonify(error='Episode not found.'), 404
    patches = s.query(PatchProposal).filter_by(episode_id=ep.id).all()
    return jsonify(
        episode=episode_summary(ep),
        contexts=[{'file_path': c.file_path, 'function_name': c.function_name, 'start_line': c.start_line, 'end_line': c.end_line, 'bm25_score': c.bm25_score, 'dense_score': c.dense_score, 'hybrid_score': c.hybrid_score, 'content': c.content} for c in s.query(RetrievedContext).filter_by(episode_id=ep.id).all()],
        tests=[{'status': t.status, 'command': t.command, 'stdout': t.stdout, 'stderr': t.stderr, 'duration': t.duration} for t in s.query(TestExecution).filter_by(episode_id=ep.id).all()],
        patches=[{'id': p.id, 'file_path': p.file_path, 'unified_diff': p.unified_diff, 'explanation': p.explanation, 'applied': p.applied, 'test_passed_after': p.test_passed_after, 'confidence': p.confidence} for p in patches]
    )

@app.get('/api/dashboard/stats')
def dashboard_stats():
    s = get_active_session()
    episodes = s.query(DebuggingEpisode).all()
    tests = s.query(TestExecution).all()
    loc = s.query(FaultLocalization).all()
    clean_count = sum(1 for e in episodes if getattr(e, 'is_clean_scan', False) or e.status == 'clean')
    rewards = [e.reward for e in episodes if e.reward is not None]
    avg_reward = round(sum(rewards) / len(episodes), 3) if episodes else 0.0
    avg_loc_conf = round(sum(x.llm_confidence for x in loc) / len(loc), 3) if loc else 0.0

    return jsonify({
        'repositories': s.query(Repository).count(),
        'files': s.query(RepositoryFile).count(),
        'bugs': s.query(BugReport).count(),
        'episodes': len(episodes),
        'successful': sum(1 for e in episodes if e.status == 'success'),
        'clean_scans': clean_count,
        'tests': len(tests),
        'passed_tests': sum(1 for t in tests if t.status == 'passed'),
        'average_reward': avg_reward,
        'average_localization_confidence': avg_loc_conf,
        'groq_model': app.config['GROQ_MODEL']
    })

@app.get('/api/dashboard/rewards')
def dashboard_rewards():
    s = get_active_session()
    return jsonify([{'id': e.id, 'reward': e.reward if e.reward is not None else 0.0, 'is_clean_scan': getattr(e, 'is_clean_scan', False), 'created_at': e.created_at.isoformat()} for e in s.query(DebuggingEpisode).filter(DebuggingEpisode.reward.isnot(None)).order_by(DebuggingEpisode.created_at).all()])

@app.get('/api/dashboard/strategies')
def dashboard_strategies():
    s = get_active_session()
    return jsonify([{'name': st.name, 'usage': st.selection_count, 'average_reward': st.average_reward} for st in s.query(Strategy).all()])

@app.get('/api/dashboard/prompts')
def dashboard_prompts():
    s = get_active_session()
    return jsonify([{'name': p.name, 'usage': p.selection_count, 'average_reward': p.average_reward} for p in s.query(PromptConfiguration).all()])

@app.get('/api/dashboard/tests')
def dashboard_tests():
    s = get_active_session()
    return jsonify({'passed': s.query(TestExecution).filter_by(status='passed').count(), 'failed': s.query(TestExecution).filter_by(status='failed').count(), 'timeout': s.query(TestExecution).filter_by(status='timeout').count()})

@app.get('/api/dashboard/localization')
def dashboard_localization():
    s = get_active_session()
    return jsonify([{'file': f.file_path, 'score': f.final_score, 'rank': f.rank} for f in s.query(FaultLocalization).order_by(FaultLocalization.final_score.desc()).limit(10).all()])

@app.get('/api/architecture/results')
def architecture_results():
    s = get_active_session()
    repository_id = request.args.get('repository_id', type=int)
    episode_query = s.query(DebuggingEpisode).order_by(DebuggingEpisode.created_at.desc())
    if repository_id:
        episode_query = episode_query.join(BugReport, DebuggingEpisode.bug_report_id == BugReport.id).filter(BugReport.repository_id == repository_id)
    episode = episode_query.first()
    if not episode:
        return jsonify({'episode': None})
    bug = episode.bug_report
    repository = s.get(Repository, bug.repository_id) if bug else None
    test = s.query(TestExecution).filter_by(episode_id=episode.id).order_by(TestExecution.created_at.desc()).first()
    reward = s.query(Reward).filter_by(episode_id=episode.id).order_by(Reward.created_at.desc()).first()
    is_clean = getattr(episode, 'is_clean_scan', False) or episode.status == 'clean'
    localization = [] if is_clean else s.query(FaultLocalization).filter_by(episode_id=episode.id).order_by(FaultLocalization.rank).all()
    contexts = s.query(RetrievedContext).filter_by(episode_id=episode.id).order_by(RetrievedContext.hybrid_score.desc()).limit(10).all()
    patches = [] if is_clean else s.query(PatchProposal).filter_by(episode_id=episode.id).all()
    try:
        actions = json.loads(episode.actions or '[]')
    except json.JSONDecodeError:
        actions = []
    return jsonify({
        'episode': episode_summary(episode),
        'is_clean_scan': is_clean,
        'bug_report': {'title': bug.title, 'description': bug.description, 'stack_trace': bug.stack_trace, 'failing_test': bug.failing_test} if bug else None,
        'repository': repository_summary(repository) if repository else None,
        'retrieval': [{'file': item.file_path, 'function': item.function_name, 'lines': f'{item.start_line}-{item.end_line}', 'bm25': item.bm25_score, 'dense': item.dense_score, 'hybrid': item.hybrid_score} for item in contexts],
        'strategy': {'name': episode.strategy.name, 'description': episode.strategy.description, 'selection_count': episode.strategy.selection_count, 'success_count': episode.strategy.success_count, 'average_reward': episode.strategy.average_reward} if episode.strategy else None,
        'prompt': {'name': episode.prompt.name, 'description': episode.prompt.description, 'selection_count': episode.prompt.selection_count, 'success_count': episode.prompt.success_count, 'average_reward': episode.prompt.average_reward} if episode.prompt else None,
        'llm': {'provider': 'Groq', 'model': app.config['GROQ_MODEL'], 'analysis': episode.analysis, 'actions': actions, 'patch_proposal': episode.patch_proposal},
        'test': {'command': test.command, 'status': test.status, 'exit_code': test.exit_code, 'duration': test.duration, 'passed': test.passed_count, 'failed': test.failed_count, 'stdout': test.stdout, 'stderr': test.stderr} if test else None,
        'reward': {'total': 0.0 if is_clean else (reward.total_reward if reward else 0.0), 'test': 0.0 if is_clean else (reward.test_reward if reward else 0.0), 'localization': 0.0 if is_clean else (reward.localization_reward if reward else 0.0), 'action_cost': 0.0 if is_clean else (reward.action_cost if reward else 0.0), 'failure_penalty': 0.0 if is_clean else (reward.failure_penalty if reward else 0.0), 'editing_penalty': 0.0 if is_clean else (reward.editing_penalty if reward else 0.0)} if (reward or is_clean) else None,
        'localization': [{'file': item.file_path, 'function': item.function_name, 'line': item.line_number, 'retrieval': item.retrieval_score, 'confidence': item.llm_confidence, 'evidence': item.test_evidence, 'score': item.final_score, 'rank': item.rank} for item in localization],
        'patches': [{'file_path': p.file_path, 'unified_diff': p.unified_diff, 'explanation': p.explanation, 'applied': p.applied, 'test_passed_after': p.test_passed_after, 'confidence': p.confidence} for p in patches]
    })

@app.errorhandler(404)
def not_found(error): return render_template('error.html', code=404, message='The requested page does not exist.'), 404

with app.app_context():
    Config.UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    Path(Config.BASE_DIR if hasattr(Config, 'BASE_DIR') else Path(__file__).parent).joinpath('database').mkdir(exist_ok=True)
    db.create_all()
    auto_migrate(db)
    seed_data()

if __name__ == '__main__': app.run(debug=True)
