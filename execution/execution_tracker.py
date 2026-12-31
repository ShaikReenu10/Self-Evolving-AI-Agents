import difflib
from typing import Dict, Any, List

class ExecutionTracker:
    """
    Tracks execution and edit-efficiency metrics across debugging episodes.
    Measures:
    - Files edited
    - Lines added
    - Lines removed
    - Patch operations
    - Failed patches
    - Reverted patches
    - Iteration count
    - Editing churn
    """
    def __init__(self):
        self.iterations = 0
        self.patch_operations = 0
        self.failed_patches = 0
        self.reverted_patches = 0
        self.files_edited = set()
        self.total_lines_added = 0
        self.total_lines_removed = 0
        self.execution_time = 0.0

    def record_diff(self, file_path: str, original_content: str, modified_content: str):
        self.patch_operations += 1
        self.files_edited.add(file_path)

        orig_lines = original_content.splitlines()
        mod_lines = modified_content.splitlines()

        matcher = difflib.SequenceMatcher(None, orig_lines, mod_lines)
        added = 0
        removed = 0
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == 'replace':
                removed += (i2 - i1)
                added += (j2 - j1)
            elif tag == 'delete':
                removed += (i2 - i1)
            elif tag == 'insert':
                added += (j2 - j1)

        self.total_lines_added += added
        self.total_lines_removed += removed

    def record_failed_patch(self):
        self.failed_patches += 1

    def record_reverted_patch(self):
        self.reverted_patches += 1

    def increment_iteration(self):
        self.iterations += 1

    def add_execution_time(self, duration: float):
        self.execution_time += float(duration or 0.0)

    def calculate_churn(self) -> float:
        """
        Editing Churn formula:
        churn = lines_added + lines_removed + 2 * (files - 1) + 3 * failed_patches + 5 * reverted_patches
        """
        files_penalty = max(0, len(self.files_edited) - 1) * 2.0
        churn = (
            1.0 * self.total_lines_added +
            1.0 * self.total_lines_removed +
            files_penalty +
            3.0 * self.failed_patches +
            5.0 * self.reverted_patches
        )
        return round(churn, 3)

    def get_summary(self) -> Dict[str, Any]:
        return {
            'iterations': max(1, self.iterations),
            'files_changed': len(self.files_edited),
            'lines_added': self.total_lines_added,
            'lines_removed': self.total_lines_removed,
            'patch_operations': self.patch_operations,
            'failed_patches': self.failed_patches,
            'reverted_patches': self.reverted_patches,
            'editing_churn': self.calculate_churn(),
            'execution_time': round(self.execution_time, 3)
        }
