import io
import zipfile
from pathlib import Path

from app import app
from models.user_db import dispose_all_user_engines


def _zip_project(files: dict[str, str]):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    buf.seek(0)
    return buf


def test_per_user_isolated_databases(tmp_path, monkeypatch):
    class FakeGroqService:
        def __init__(self, api_key='', model=''):
            pass
        def analyze(self, bug, contexts, strategy_text='', prompt=None):
            is_clean = 'clean' in bug.get('title', '').lower()
            first = contexts[0] if contexts else {}
            if is_clean:
                return {
                    'no_bug_found': True,
                    'analysis': 'Clean repository.',
                    'fault_localization': {'file': '', 'function': '', 'line': 0, 'confidence': 0.0},
                    'recommended_actions': [],
                    'patch': None,
                    'patch_proposal': '',
                }
            return {
                'no_bug_found': False,
                'analysis': 'divide multiplies instead of dividing.',
                'fault_localization': {
                    'file': first.get('file_path', 'calc.py'),
                    'function': first.get('function_name', 'divide'),
                    'line': first.get('start_line', 1),
                    'confidence': 0.85,
                },
                'recommended_actions': ['Replace * with /'],
                'patch': None,
                'patch_proposal': '',
            }

    monkeypatch.setattr('app.GroqService', FakeGroqService)
    user_db_dir = tmp_path / 'user_dbs'
    upload_dir = tmp_path / 'uploads'
    old_upload_root = app.config['UPLOAD_ROOT']
    app.config.update(
        TESTING=True,
        GROQ_API_KEY='test-key',
        USER_DB_DIR=user_db_dir,
        UPLOAD_ROOT=upload_dir,
    )

    try:
        alice = app.test_client()
        bob = app.test_client()

        with alice.session_transaction() as sess:
            sess['user_id'] = 101
            sess['username'] = 'alice'
            sess['is_admin'] = False

        with bob.session_transaction() as sess:
            sess['user_id'] = 102
            sess['username'] = 'bob'
            sess['is_admin'] = False

        # Alice uploads a buggy project and runs an episode
        buggy_zip = _zip_project({
            'calc.py': 'def divide(a, b):\n    return a * b\n',
            'test_calc.py': 'from calc import divide\ndef test_divide():\n    assert divide(6, 2) == 3\n',
        })
        up_a = alice.post(
            '/api/repository/upload',
            data={'file': (buggy_zip, 'alice_buggy.zip')},
            content_type='multipart/form-data',
        )
        assert up_a.status_code == 201
        repo_a_id = up_a.get_json()['id']

        bug_a = alice.post('/api/bug/create', json={
            'repository_id': repo_a_id,
            'title': 'Alice divide bug',
            'description': 'divide multiplies instead of dividing',
        })
        assert bug_a.status_code == 201
        run_a = alice.post('/api/agent/run', json={'bug_id': bug_a.get_json()['id'], 'test_command': 'pytest -q'})
        assert run_a.status_code == 200

        # Separate DB files must exist on disk for Alice and Bob
        alice_stats = alice.get('/api/dashboard/stats').get_json()
        bob_stats = bob.get('/api/dashboard/stats').get_json()

        assert (user_db_dir / 'user_101.db').exists()
        assert (user_db_dir / 'user_102.db').exists()

        # Alice sees her records & evolved strategy/prompt stats
        assert alice_stats['repositories'] == 1
        assert alice_stats['episodes'] == 1
        assert len(alice.get('/api/dashboard/rewards').get_json()) == 1
        assert alice.get('/api/architecture/results').get_json()['episode'] is not None
        assert sum(s['usage'] for s in alice.get('/api/dashboard/strategies').get_json()) == 1
        assert sum(p['usage'] for p in alice.get('/api/dashboard/prompts').get_json()) == 1
        assert b'alice_buggy' in alice.get('/repositories').data

        # Bob starts completely empty — zero records, zero graphs, fresh predictions/strategies
        assert bob_stats['repositories'] == 0
        assert bob_stats['episodes'] == 0
        assert bob_stats['bugs'] == 0
        assert bob_stats['tests'] == 0
        assert bob_stats['average_reward'] == 0.0
        assert bob.get('/api/dashboard/rewards').get_json() == []
        assert bob.get('/api/dashboard/localization').get_json() == []
        assert bob.get('/api/architecture/results').get_json()['episode'] is None
        assert sum(s['usage'] for s in bob.get('/api/dashboard/strategies').get_json()) == 0
        assert sum(p['usage'] for p in bob.get('/api/dashboard/prompts').get_json()) == 0
        assert b'alice_buggy' not in bob.get('/repositories').data

        # Bob cannot attach a bug report to Alice's repository ID
        cross_bug = bob.post('/api/bug/create', json={
            'repository_id': repo_a_id,
            'title': 'Cross user attempt',
            'description': 'Should not see Alice repo',
        })
        assert cross_bug.status_code == 404

        # Bob uploads his own clean repo and runs a clean scan -> independent records & graphs
        clean_zip = _zip_project({
            'math_ok.py': 'def add(a, b):\n    return a + b\n',
            'test_math_ok.py': 'from math_ok import add\ndef test_add():\n    assert add(2, 3) == 5\n',
        })
        up_b = bob.post(
            '/api/repository/upload',
            data={'file': (clean_zip, 'bob_clean.zip')},
            content_type='multipart/form-data',
        )
        assert up_b.status_code == 201
        repo_b_id = up_b.get_json()['id']

        bug_b = bob.post('/api/bug/create', json={
            'repository_id': repo_b_id,
            'title': 'Bob clean check',
            'description': 'Verify clean codebase',
        })
        assert bug_b.status_code == 201
        run_b = bob.post('/api/agent/run', json={'bug_id': bug_b.get_json()['id'], 'test_command': 'pytest -q'})
        assert run_b.status_code == 200

        assert alice.get('/api/dashboard/stats').get_json()['repositories'] == 1
        assert bob.get('/api/dashboard/stats').get_json()['repositories'] == 1
        assert b'bob_clean' in bob.get('/repositories').data
        assert b'bob_clean' not in alice.get('/repositories').data
        assert alice.get('/api/architecture/results').get_json()['bug_report']['title'] == 'Alice divide bug'
        assert bob.get('/api/architecture/results').get_json()['bug_report']['title'] == 'Bob clean check'

        # Verify Mission Control drill-down pages are auth-protected and user-isolated
        anon = app.test_client()
        assert anon.get('/dashboard/episodes').status_code == 302
        assert alice.get('/dashboard/unknown-section').status_code == 404

        alice_eps = alice.get('/dashboard/episodes')
        bob_eps = bob.get('/dashboard/episodes')
        assert alice_eps.status_code == 200 and b'Alice divide bug' in alice_eps.data and b'Bob clean check' not in alice_eps.data
        assert bob_eps.status_code == 200 and b'Bob clean check' in bob_eps.data and b'Alice divide bug' not in bob_eps.data

        assert bob.get('/dashboard/clean-scans').status_code == 200 and b'Bob clean check' in bob.get('/dashboard/clean-scans').data
        assert alice.get('/dashboard/clean-scans').status_code == 200 and b'Alice divide bug' not in alice.get('/dashboard/clean-scans').data
        assert alice.get('/dashboard/tests?status=all').status_code == 200
        assert bob.get('/dashboard/tests?status=passed').status_code == 200
        assert alice.get('/dashboard/faults').status_code == 200
        assert alice.get('/dashboard/rewards').status_code == 200
        assert bob.get('/dashboard/rewards').status_code == 200
    finally:
        app.config.pop('USER_DB_DIR', None)
        app.config['UPLOAD_ROOT'] = old_upload_root
        dispose_all_user_engines()
