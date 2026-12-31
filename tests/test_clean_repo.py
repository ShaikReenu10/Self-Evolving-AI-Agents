import io
import zipfile
from pathlib import Path
from app import app


def create_clean_project_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('clean_calc.py', 'def add(a, b):\n    return a + b\n\ndef multiply(a, b):\n    return a * b\n')
        archive.writestr('test_clean_calc.py', 'from clean_calc import add, multiply\n\ndef test_add():\n    assert add(2, 3) == 5\n\ndef test_multiply():\n    assert multiply(3, 4) == 12\n')
        archive.writestr('pytest.ini', '[pytest]\npython_files = test_*.py\n')
    buffer.seek(0)
    return buffer


def test_clean_repository_workflow(monkeypatch):
    from services import groq_service

    class FakeGroqService:
        def __init__(self, api_key='', model=''):
            pass
        def analyze(self, bug, contexts, strategy_text='', prompt=None):
            return {
                'no_bug_found': True,
                'analysis': 'No faults detected; repository is clean.',
                'fault_localization': {'file': '', 'function': '', 'line': 0, 'confidence': 0.0},
                'recommended_actions': ['Maintain existing test coverage'],
                'patch': None,
                'patch_proposal': '',
            }

    monkeypatch.setattr('app.GroqService', FakeGroqService)
    app.config.update(TESTING=True, GROQ_API_KEY='test-key', DEMO_MODE=True)
    client = app.test_client()

    upload = client.post(
        '/api/repository/upload',
        data={'file': (create_clean_project_zip(), 'clean_project.zip')},
        content_type='multipart/form-data'
    )
    assert upload.status_code == 201, upload.get_json()
    repo_id = upload.get_json()['id']

    bug = client.post('/api/bug/create', json={
        'repository_id': repo_id,
        'title': 'Verify clean repository: no bug present',
        'description': 'Automated scan on clean codebase with passing test suite and no errors.',
        'failing_test': 'test_add',
    })
    assert bug.status_code == 201, bug.get_json()
    bug_id = bug.get_json()['id']

    run_resp = client.post('/api/agent/run', json={'bug_id': bug_id, 'test_command': 'pytest -q'})
    assert run_resp.status_code == 200, run_resp.get_json()
    data = run_resp.get_json()

    # Core Acceptance Criteria Verification
    assert data['test']['status'] == 'passed'
    assert data['episode']['status'] == 'clean'
    assert data['episode']['is_clean_scan'] is True
    assert data['episode']['reward'] == 0.0
    assert data['episode']['fault_confidence'] == 0.0
    assert data['reward']['total_reward'] == 0.0
    assert data['reward']['clean_scan_zero'] is True

    # Dashboard stats check
    stats_resp = client.get('/api/dashboard/stats')
    assert stats_resp.status_code == 200
    stats = stats_resp.get_json()
    assert stats['clean_scans'] >= 1

    # Architecture results check
    arch_resp = client.get(f'/api/architecture/results?repository_id={repo_id}')
    assert arch_resp.status_code == 200
    arch = arch_resp.get_json()
    assert arch['is_clean_scan'] is True
    assert arch['localization'] == []
    assert arch['patches'] == []
    assert arch['reward']['total'] == 0.0
