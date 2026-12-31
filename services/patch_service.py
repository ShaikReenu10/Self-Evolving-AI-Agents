import difflib
from pathlib import Path


def build_unified_diff(original: str, replacement: str, file_path: str) -> str:
    """Create a unified diff for the proposed change."""
    orig_lines = original.splitlines(keepends=True)
    new_lines = replacement.splitlines(keepends=True)
    diff = difflib.unified_diff(
        orig_lines, new_lines,
        fromfile=f'a/{file_path}', tofile=f'b/{file_path}', lineterm=''
    )
    return ''.join(diff)


def apply_patch_to_repo(repo_root, file_path: str, original: str, replacement: str):
    """
    Apply a patch by replacing the original block in the target file.
    Returns (success: bool, message: str).
    """
    target = (Path(repo_root) / file_path).resolve()
    repo_root = Path(repo_root).resolve()
    if not str(target).startswith(str(repo_root)):
        return False, 'Refusing to patch outside repository root.'
    if not target.exists():
        return False, f'Target file does not exist: {file_path}'
    text = target.read_text(encoding='utf-8', errors='replace')
    if original not in text:
        return False, 'Original code block not found verbatim in target file.'
    new_text = text.replace(original, replacement, 1)
    # Backup
    backup = target.with_suffix(target.suffix + '.bak')
    backup.write_text(text, encoding='utf-8')
    target.write_text(new_text, encoding='utf-8')
    return True, f'Patched {file_path} (backup at {backup.name}).'


def revert_patch(repo_root, file_path: str):
    """
    Revert a patched file from its .bak backup.
    Returns (success: bool, message: str).
    """
    target = (Path(repo_root) / file_path).resolve()
    backup = target.with_suffix(target.suffix + '.bak')
    if not backup.exists():
        return False, 'No backup file found.'
    target.write_text(backup.read_text(encoding='utf-8'), encoding='utf-8')
    return True, 'Reverted from backup.'
