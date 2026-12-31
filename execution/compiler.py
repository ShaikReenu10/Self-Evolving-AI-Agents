import ast
import json
import logging
from pathlib import Path
from typing import Tuple, Optional

logger = logging.getLogger(__name__)

class CodeCompilerValidator:
    """
    Validates code syntax and compilation before test execution.
    Prevents runtime crashes due to malformed or unparsable patches.
    """
    @staticmethod
    def validate_code(content: str, file_path: str) -> Tuple[bool, str]:
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix == '.py':
            try:
                ast.parse(content, filename=str(path))
                return True, "Valid Python syntax."
            except SyntaxError as e:
                err = f"SyntaxError in {path.name} at line {e.lineno}: {e.msg}"
                return False, err

        elif suffix == '.json':
            try:
                json.loads(content)
                return True, "Valid JSON."
            except Exception as e:
                return False, f"JSONDecodeError: {e}"

        elif suffix in ('.java', '.js', '.ts'):
            # Basic bracket balance validation
            brackets = {'(': ')', '{': '}', '[': ']'}
            stack = []
            for i, ch in enumerate(content, 1):
                if ch in brackets:
                    stack.append((ch, i))
                elif ch in brackets.values():
                    if not stack:
                        return False, f"Unmatched closing bracket '{ch}' around character {i}"
                    top, _ = stack.pop()
                    if brackets[top] != ch:
                        return False, f"Mismatched bracket '{ch}' closing '{top}'"
            if stack:
                top, pos = stack[-1]
                return False, f"Unclosed bracket '{top}' starting near character {pos}"
            return True, "Basic syntax check passed."

        return True, "Language validator skipped; assumed valid."
