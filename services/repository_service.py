import json
import zipfile
from pathlib import Path
from werkzeug.utils import secure_filename
from retrieval.symbol_extractor import extract_symbols_and_chunks

EXTENSIONS = {
    '.py': 'Python',
    '.js': 'JavaScript',
    '.ts': 'TypeScript',
    '.java': 'Java',
    '.html': 'HTML',
    '.css': 'CSS',
    '.json': 'JSON',
    '.yml': 'YAML',
    '.yaml': 'YAML'
}
IGNORED = {'.git', 'node_modules', 'venv', '__pycache__', 'target', 'build', 'dist', '.env'}

def safe_extract(zip_path, destination):
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            if destination not in target.parents and target != destination:
                raise ValueError('ZIP path traversal detected')
        archive.extractall(destination)

def iter_source_files(root):
    root = Path(root)
    for path in root.rglob('*'):
        if path.is_file() and path.suffix.lower() in EXTENSIONS and not any(part in IGNORED for part in path.parts):
            try:
                if path.stat().st_size <= 1_000_000:
                    yield path
            except OSError:
                pass

def language_for(path):
    return EXTENSIONS.get(Path(path).suffix.lower(), 'Unknown')

def chunk_file(content, path):
    """
    Chunks source file with rich symbol extraction and line ranges.
    Backward compatible with existing dictionary format while adding
    symbol_type and symbols list.
    """
    lang = language_for(path)
    chunks = extract_symbols_and_chunks(content, str(path), language=lang)
    if chunks:
        return chunks

    lines = content.splitlines()
    size = 80
    return [{
        'function_name': 'module',
        'class_name': '',
        'symbol_type': 'block',
        'start_line': i + 1,
        'end_line': min(i + size, len(lines)),
        'content': '\n'.join(lines[i:i + size]),
        'symbols': []
    } for i in range(0, len(lines), size)] or [{
        'function_name': 'module',
        'class_name': '',
        'symbol_type': 'block',
        'start_line': 1,
        'end_line': 1,
        'content': '',
        'symbols': []
    }]
