import io
import json
import zipfile
from pathlib import Path

from app import app


def sample_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for path in (Path(__file__).parents[1] / 'sample_project').iterdir():
            archive.write(path, arcname=path.name)
    buffer.seek(0)
    return buffer


def test_documented_workflow(monkeypatch):
    class FakeGroqService:
        def __init__(self, api_key='', model=''):
            pass
        def analyze(self, bug, contexts, strategy_text='', prompt=None):
            first = contexts[0] if contexts else {}
            return {
                'no_bug_found': False,
                'analysis': 'divide multiplies instead of dividing.',
                'fault_localization': {
                    'file': first.get('file_path', 'calculator.py'),
                    'function': first.get('function_name', 'divide'),
                    'line': first.get('start_line', 1),
                    'confidence': 0.9,
                },
                'recommended_actions': ['Replace * with / in divide'],
                'patch': None,
                'patch_proposal': '',
            }

    monkeypatch.setattr('app.GroqService', FakeGroqService)
    app.config.update(TESTING=True, GROQ_API_KEY='test-key', DEMO_MODE=True)
    client = app.test_client()

    upload = client.post('/api/repository/upload', data={'file': (sample_zip(), 'sample_project.zip')}, content_type='multipart/form-data')
    assert upload.status_code == 201, upload.get_json()
    repository_id = upload.get_json()['id']

    bug = client.post('/api/bug/create', json={
        'repository_id': repository_id,
        'title': 'Division returns the wrong result',
        'description': 'The divide function multiplies operands instead of dividing them.',
        'failing_test': 'test_divide',
    })
    assert bug.status_code == 201, bug.get_json()
    bug_id = bug.get_json()['id']

    episode = client.post('/api/agent/run', json={'bug_id': bug_id, 'test_command': 'pytest -q'})
    assert episode.status_code == 200, episode.get_json()
    payload = episode.get_json()
    assert payload['episode']['status'] == 'needs_review'
    assert payload['test']['status'] == 'failed'
    assert payload['contexts']
    assert payload['reward']['total_reward'] is not None

    stats = client.get('/api/dashboard/stats')
    assert stats.status_code == 200
    assert stats.get_json()['episodes'] >= 1

    detail = client.get(f"/api/episode/{payload['episode']['id']}")
    assert detail.status_code == 200
    assert detail.get_json()['tests']

    architecture = client.get(f'/api/architecture/results?repository_id={repository_id}')
    assert architecture.status_code == 200
    architecture_payload = architecture.get_json()
    assert architecture_payload['episode']['id'] == payload['episode']['id']
    assert architecture_payload['bug_report']['title']
    assert architecture_payload['retrieval']
    assert architecture_payload['reward']['total'] is not None
