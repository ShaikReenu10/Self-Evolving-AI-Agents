from services.action_validator import validate_test_command
from services.test_runner import detect_test_command, resolve_test_workspace
from services.repository_service import chunk_file
from ml.stm.hybrid_retriever import retrieve

def test_command_allowlist(tmp_path):
    assert validate_test_command('pytest', tmp_path)[0]
    assert not validate_test_command('pytest; whoami', tmp_path)[0]

def test_python_chunking():
    chunks = chunk_file('def hello():\n    return 1\n', 'x.py')
    assert chunks[0]['function_name'] == 'hello'

def test_hybrid_retrieval():
    chunks = [{'file_path':'a.py','function_name':'divide','start_line':1,'end_line':2,'content':'def divide(a,b): return a / b'}, {'file_path':'b.py','function_name':'add','start_line':1,'end_line':2,'content':'def add(a,b): return a + b'}]
    assert retrieve(chunks, 'divide', limit=1)[0]['file_path'] == 'a.py'

def test_repository_test_detection(tmp_path):
    (tmp_path / 'nested').mkdir()
    (tmp_path / 'nested' / 'pom.xml').write_text('<project/>')
    assert detect_test_command(tmp_path, 'Java') == 'mvn test'
    assert resolve_test_workspace(tmp_path, 'mvn test') == tmp_path / 'nested'

def test_groq_service_requires_api_key(monkeypatch):
    import pytest
    from services.groq_service import GroqService

    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    with pytest.raises(RuntimeError, match='GROQ_API_KEY'):
        GroqService(api_key='')
