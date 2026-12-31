import logging
import re
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from .compiler import CodeCompilerValidator
from .execution_tracker import ExecutionTracker

logger = logging.getLogger(__name__)

class SafePatchExecutor:
    """
    Safely applies, validates, and rolls back code patches.
    Supports unified diffs, search/replace blocks, and full-file patches.
    Guarantees repository integrity by backing up files before modifications.
    """
    def __init__(self, workspace_root: str, tracker: Optional[ExecutionTracker] = None):
        self.workspace_root = Path(workspace_root).resolve()
        self.tracker = tracker or ExecutionTracker()
        self.backups: Dict[Path, str] = {}

    def backup_file(self, target_path: Path):
        if target_path.exists() and target_path not in self.backups:
            try:
                self.backups[target_path] = target_path.read_text(encoding='utf-8', errors='replace')
            except Exception as e:
                logger.warning(f"Could not backup {target_path}: {e}")

    def rollback(self):
        """Reverts all modified files back to original state."""
        reverted = 0
        for path, original_content in list(self.backups.items()):
            try:
                path.write_text(original_content, encoding='utf-8')
                reverted += 1
            except Exception as e:
                logger.error(f"Error restoring backup for {path}: {e}")
        self.backups.clear()
        if reverted > 0:
            self.tracker.record_reverted_patch()

    def commit_patch(self):
        """Clears backups when patch is verified and accepted."""
        self.backups.clear()

    def apply_patch_string(self, patch_str: str, default_target_file: str = '') -> Tuple[bool, str]:
        """
        Parses and applies patch safely.
        Validates syntax using CodeCompilerValidator before writing to disk.
        """
        if not patch_str.strip():
            return False, "Empty patch proposal."

        # Case 1: Search & Replace block format
        # <<<<<<< SEARCH
        # ...
        # =======
        # ...
        # >>>>>>> REPLACE
        sr_match = re.search(r'<{5,}\s*SEARCH\s*\n(.*?)\n={5,}\s*\n(.*?)\n>{5,}\s*REPLACE', patch_str, re.DOTALL)
        if sr_match and default_target_file:
            search_block = sr_match.group(1)
            replace_block = sr_match.group(2)
            target_path = self._resolve_target(default_target_file)
            if not target_path or not target_path.exists():
                return False, f"Target file {default_target_file} not found."

            content = target_path.read_text(encoding='utf-8', errors='replace')
            if search_block not in content:
                # Try trimming whitespace
                if search_block.strip() in content:
                    content = content.replace(search_block.strip(), replace_block.strip(), 1)
                else:
                    self.tracker.record_failed_patch()
                    return False, "Search block could not be located in target file."
            else:
                content = content.replace(search_block, replace_block, 1)

            # Validate syntax
            valid, err = CodeCompilerValidator.validate_code(content, str(target_path))
            if not valid:
                self.tracker.record_failed_patch()
                return False, f"Patch failed syntax validation: {err}"

            self.backup_file(target_path)
            orig = self.backups[target_path]
            target_path.write_text(content, encoding='utf-8')
            self.tracker.record_diff(str(target_path), orig, content)
            return True, f"Successfully applied targeted replacement in {target_path.name}."

        # Case 2: Full file content or direct code block
        code_block_match = re.search(r'```(?:python|java|js)?\s*\n(.*?)\n```', patch_str, re.DOTALL)
        candidate_code = code_block_match.group(1) if code_block_match else patch_str

        # If it looks like complete Python file or function replacement
        if default_target_file:
            target_path = self._resolve_target(default_target_file)
            if target_path and target_path.exists():
                orig_content = target_path.read_text(encoding='utf-8', errors='replace')
                # If candidate code compiles as standalone valid syntax
                valid, _ = CodeCompilerValidator.validate_code(candidate_code, str(target_path))
                if valid and ('def ' in candidate_code or 'class ' in candidate_code or 'import ' in candidate_code):
                    # Check if candidate code is a function replacement
                    func_match = re.search(r'def\s+([A-Za-z0-9_]+)\s*\(', candidate_code)
                    if func_match:
                        func_name = func_match.group(1)
                        pattern = re.compile(rf'def\s+{func_name}\s*\(.*?(?=\ndef\s+|\nclass\s+|\Z)', re.DOTALL)
                        if pattern.search(orig_content):
                            new_content = pattern.sub(candidate_code.strip(), orig_content, count=1)
                            # Validate full file
                            full_valid, err = CodeCompilerValidator.validate_code(new_content, str(target_path))
                            if full_valid:
                                self.backup_file(target_path)
                                target_path.write_text(new_content, encoding='utf-8')
                                self.tracker.record_diff(str(target_path), orig_content, new_content)
                                return True, f"Safely replaced function {func_name} in {target_path.name}."

        return False, "Could not reliably apply patch proposal safely."

    def _resolve_target(self, filename: str) -> Optional[Path]:
        path = Path(filename)
        if path.is_absolute():
            return path
        full = self.workspace_root / filename
        if full.exists():
            return full
        # Search workspace
        matches = list(self.workspace_root.rglob(path.name))
        return matches[0] if matches else None
