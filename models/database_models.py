from datetime import datetime
import json
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

def utcnow():
    return datetime.utcnow()

class User(db.Model):
    __tablename__ = 'user'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    def set_password(self, value):
        self.password_hash = generate_password_hash(value)

    def check_password(self, value):
        return check_password_hash(self.password_hash, value)

class Repository(db.Model):
    __tablename__ = 'repository'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, default='')
    language = db.Column(db.String(40), default='Unknown')
    path = db.Column(db.String(500), nullable=False)
    file_count = db.Column(db.Integer, default=0)
    status = db.Column(db.String(40), default='indexed')
    created_at = db.Column(db.DateTime, default=utcnow)
    files = db.relationship('RepositoryFile', backref='repository', cascade='all, delete-orphan')

class RepositoryFile(db.Model):
    __tablename__ = 'repository_file'
    id = db.Column(db.Integer, primary_key=True)
    repository_id = db.Column(db.Integer, db.ForeignKey('repository.id'), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    language = db.Column(db.String(40), nullable=False)
    content = db.Column(db.Text, nullable=False)
    line_count = db.Column(db.Integer, default=0)
    indexed = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    chunks = db.relationship('CodeChunk', backref='repository_file', cascade='all, delete-orphan')

class CodeChunk(db.Model):
    __tablename__ = 'code_chunk'
    id = db.Column(db.Integer, primary_key=True)
    repository_file_id = db.Column(db.Integer, db.ForeignKey('repository_file.id'), nullable=False)
    function_name = db.Column(db.String(160), default='module')
    class_name = db.Column(db.String(160), default='')
    symbol_type = db.Column(db.String(80), default='function')
    language = db.Column(db.String(40), default='')
    start_line = db.Column(db.Integer, default=1)
    end_line = db.Column(db.Integer, default=1)
    content = db.Column(db.Text, nullable=False)
    symbols_json = db.Column(db.Text, default='[]')
    embedding_path = db.Column(db.String(500), default='')
    embedding_json = db.Column(db.Text, default='[]')
    created_at = db.Column(db.DateTime, default=utcnow)

    def __init__(self, **kwargs):
        symbols = kwargs.pop('symbols', None)
        kwargs.pop('file_path', None)
        if symbols is not None and 'symbols_json' not in kwargs:
            kwargs['symbols_json'] = json.dumps(symbols)
        super().__init__(**kwargs)

    def get_symbols(self):
        try:
            return json.loads(self.symbols_json or '[]')
        except Exception:
            return []

    def set_symbols(self, symbols_list):
        self.symbols_json = json.dumps(symbols_list or [])

class BugReport(db.Model):
    __tablename__ = 'bug_report'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(240), nullable=False)
    description = db.Column(db.Text, nullable=False)
    bug_type = db.Column(db.String(120), default='')
    error_message = db.Column(db.Text, default='')
    stack_trace = db.Column(db.Text, default='')
    failing_test = db.Column(db.Text, default='')
    repository_id = db.Column(db.Integer, db.ForeignKey('repository.id'), nullable=False)
    status = db.Column(db.String(40), default='open')
    created_at = db.Column(db.DateTime, default=utcnow)

class Strategy(db.Model):
    __tablename__ = 'strategy'
    id = db.Column(db.Integer, primary_key=True)
    strategy_id = db.Column(db.String(80), nullable=True)
    name = db.Column(db.String(160), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=False)
    prompt_template = db.Column(db.Text, default='')
    selection_count = db.Column(db.Integer, default=0)
    success_count = db.Column(db.Integer, default=0)
    failure_count = db.Column(db.Integer, default=0)
    average_reward = db.Column(db.Float, default=0.0)
    average_cost = db.Column(db.Float, default=0.0)
    average_churn = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

class PromptConfiguration(db.Model):
    __tablename__ = 'prompt_configuration'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=False)
    template = db.Column(db.Text, nullable=False)
    selection_count = db.Column(db.Integer, default=0)
    success_count = db.Column(db.Integer, default=0)
    average_reward = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

class DebuggingEpisode(db.Model):
    __tablename__ = 'debugging_episode'
    id = db.Column(db.Integer, primary_key=True)
    repository_id = db.Column(db.Integer, db.ForeignKey('repository.id'), nullable=True)
    bug_report_id = db.Column(db.Integer, db.ForeignKey('bug_report.id'), nullable=False)
    bug_type = db.Column(db.String(120), default='')
    error_message = db.Column(db.Text, default='')
    stack_trace = db.Column(db.Text, default='')
    fault_location = db.Column(db.String(500), default='')
    strategy_id = db.Column(db.Integer, db.ForeignKey('strategy.id'), nullable=True)
    prompt_id = db.Column(db.Integer, db.ForeignKey('prompt_configuration.id'), nullable=True)
    llm_backend = db.Column(db.String(80), default='groq')
    llm_model = db.Column(db.String(120), default='')
    status = db.Column(db.String(40), default='running')
    analysis = db.Column(db.Text, default='')
    actions = db.Column(db.Text, default='[]')
    reward = db.Column(db.Float)
    fault_file = db.Column(db.String(500), default='')
    fault_function = db.Column(db.String(160), default='')
    fault_line = db.Column(db.Integer)
    fault_confidence = db.Column(db.Float, default=0.0)
    patch_proposal = db.Column(db.Text, default='')
    patch_applied = db.Column(db.Boolean, default=False)
    patch_success = db.Column(db.Boolean, default=False)
    is_clean_scan = db.Column(db.Boolean, default=False)
    tests_passed = db.Column(db.Integer, default=0)
    tests_failed = db.Column(db.Integer, default=0)
    iterations = db.Column(db.Integer, default=1)
    files_changed = db.Column(db.Integer, default=0)
    lines_added = db.Column(db.Integer, default=0)
    lines_removed = db.Column(db.Integer, default=0)
    editing_churn = db.Column(db.Float, default=0.0)
    execution_cost = db.Column(db.Float, default=0.0)
    success = db.Column(db.Boolean, default=False)
    timestamp = db.Column(db.DateTime, default=utcnow)
    created_at = db.Column(db.DateTime, default=utcnow)
    completed_at = db.Column(db.DateTime)

    bug_report = db.relationship('BugReport')
    strategy = db.relationship('Strategy')
    prompt = db.relationship('PromptConfiguration')
    repository = db.relationship('Repository')
    patches = db.relationship('PatchProposal', backref='episode', cascade='all, delete-orphan')

class DebugExperience(db.Model):
    __tablename__ = 'debug_experience'
    id = db.Column(db.Integer, primary_key=True)
    episode_id = db.Column(db.Integer, db.ForeignKey('debugging_episode.id'), nullable=True)
    bug_type = db.Column(db.String(120), default='')
    error_pattern = db.Column(db.Text, default='')
    symbols = db.Column(db.Text, default='[]')
    strategy_id = db.Column(db.Integer, db.ForeignKey('strategy.id'), nullable=True)
    solution_summary = db.Column(db.Text, default='')
    successful = db.Column(db.Boolean, default=False)
    reward = db.Column(db.Float, default=0.0)
    relevance_embedding = db.Column(db.Text, default='[]')
    created_at = db.Column(db.DateTime, default=utcnow)

    strategy = db.relationship('Strategy')
    episode = db.relationship('DebuggingEpisode')

    def get_symbols(self):
        try:
            return json.loads(self.symbols or '[]')
        except Exception:
            return []

    def set_symbols(self, symbols_list):
        self.symbols = json.dumps(symbols_list or [])

class RetrievedContext(db.Model):
    __tablename__ = 'retrieved_context'
    id = db.Column(db.Integer, primary_key=True)
    episode_id = db.Column(db.Integer, db.ForeignKey('debugging_episode.id'), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    function_name = db.Column(db.String(160), default='')
    class_name = db.Column(db.String(160), default='')
    start_line = db.Column(db.Integer)
    end_line = db.Column(db.Integer)
    bm25_score = db.Column(db.Float, default=0.0)
    dense_score = db.Column(db.Float, default=0.0)
    hybrid_score = db.Column(db.Float, default=0.0)
    content = db.Column(db.Text, default='')

class TestExecution(db.Model):
    __tablename__ = 'test_execution'
    id = db.Column(db.Integer, primary_key=True)
    episode_id = db.Column(db.Integer, db.ForeignKey('debugging_episode.id'), nullable=False)
    command = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(40), nullable=False)
    exit_code = db.Column(db.Integer)
    stdout = db.Column(db.Text, default='')
    stderr = db.Column(db.Text, default='')
    duration = db.Column(db.Float, default=0.0)
    passed_count = db.Column(db.Integer, default=0)
    failed_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=utcnow)

class Reward(db.Model):
    __tablename__ = 'reward'
    id = db.Column(db.Integer, primary_key=True)
    episode_id = db.Column(db.Integer, db.ForeignKey('debugging_episode.id'), nullable=False)
    total_reward = db.Column(db.Float, default=0.0)
    test_reward = db.Column(db.Float, default=0.0)
    localization_reward = db.Column(db.Float, default=0.0)
    action_cost = db.Column(db.Float, default=0.0)
    failure_penalty = db.Column(db.Float, default=0.0)
    editing_penalty = db.Column(db.Float, default=0.0)
    editing_churn = db.Column(db.Float, default=0.0)
    clean_scan_zero = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utcnow)

class FaultLocalization(db.Model):
    __tablename__ = 'fault_localization'
    id = db.Column(db.Integer, primary_key=True)
    episode_id = db.Column(db.Integer, db.ForeignKey('debugging_episode.id'), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    function_name = db.Column(db.String(160), default='')
    line_number = db.Column(db.Integer, default=0)
    retrieval_score = db.Column(db.Float, default=0.0)
    llm_confidence = db.Column(db.Float, default=0.0)
    test_evidence = db.Column(db.Float, default=0.0)
    final_score = db.Column(db.Float, default=0.0)
    rank = db.Column(db.Integer, default=0)
    reason = db.Column(db.Text, default='')

class AgentAction(db.Model):
    __tablename__ = 'agent_action'
    id = db.Column(db.Integer, primary_key=True)
    episode_id = db.Column(db.Integer, db.ForeignKey('debugging_episode.id'), nullable=False)
    action = db.Column(db.String(80), nullable=False)
    payload = db.Column(db.Text, default='')
    allowed = db.Column(db.Boolean, default=False)
    rejection_reason = db.Column(db.String(500), default='')
    created_at = db.Column(db.DateTime, default=utcnow)

class PatchProposal(db.Model):
    __tablename__ = 'patch_proposal'
    id = db.Column(db.Integer, primary_key=True)
    episode_id = db.Column(db.Integer, db.ForeignKey('debugging_episode.id'), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    original_code = db.Column(db.Text, default='')
    patched_code = db.Column(db.Text, default='')
    unified_diff = db.Column(db.Text, default='')
    explanation = db.Column(db.Text, default='')
    confidence = db.Column(db.Float, default=0.0)
    applied = db.Column(db.Boolean, default=False)
    test_passed_after = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utcnow)
