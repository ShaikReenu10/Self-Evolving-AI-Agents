import ast
import os
import re
from pathlib import Path
from typing import List, Dict, Any, Set

IDENTIFIER_REGEX = re.compile(r'\b[A-Za-z_][A-Za-z0-9_]*\b')
PASCAL_CASE_REGEX = re.compile(r'\b[A-Z][a-zA-Z0-9_]*\b')
FILE_NAME_REGEX = re.compile(r'\b[A-Za-z0-9_\-]+\.[a-zA-Z0-9]+\b')

def extract_symbols_from_query(query: str) -> Dict[str, Any]:
    """
    Extracts explicit code symbols, potential class names, function names,
    file references, and error types from an error message or user query.
    """
    file_matches = FILE_NAME_REGEX.findall(query)
    class_matches = [w for w in PASCAL_CASE_REGEX.findall(query) if len(w) > 2]
    all_identifiers = [w for w in IDENTIFIER_REGEX.findall(query) if len(w) > 1]

    # Specific error patterns
    error_types = [w for w in class_matches if any(w.endswith(sfx) for sfx in ('Error', 'Exception', 'Fault', 'Warning', 'Failure'))]

    # Differentiate function-like words (e.g. foo() or camelCase)
    func_pattern = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*\(')
    explicit_calls = func_pattern.findall(query)

    return {
        'files': list(set(file_matches)),
        'classes': list(set(class_matches)),
        'functions': list(set(explicit_calls)),
        'error_types': list(set(error_types)),
        'all_symbols': list(set(all_identifiers))
    }

class PythonSymbolExtractor(ast.NodeVisitor):
    def __init__(self, content: str, file_path: str):
        self.content = content
        self.file_path = file_path
        self.lines = content.splitlines()
        self.chunks = []
        self.classes = []
        self.functions = []
        self.imports = []
        self.variables = []
        self.current_class = None

    def visit_Import(self, node):
        for alias in node.names:
            self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        mod = node.module or ''
        for alias in node.names:
            self.imports.append(f"{mod}.{alias.name}" if mod else alias.name)
        self.generic_visit(node)

    def visit_ClassDef(self, node):
        start = node.lineno
        end = getattr(node, 'end_lineno', min(start + 50, len(self.lines)))
        prev_class = self.current_class
        self.current_class = node.name
        self.classes.append(node.name)

        # Collect symbols within class header
        symbols = [node.name] + [base.id for base in node.bases if isinstance(base, ast.Name)]

        chunk = {
            'file_path': self.file_path,
            'class_name': node.name,
            'function_name': '',
            'symbol_type': 'class',
            'start_line': start,
            'end_line': end,
            'language': 'Python',
            'content': '\n'.join(self.lines[start - 1:end]),
            'symbols': list(set(symbols))
        }
        self.chunks.append(chunk)

        self.generic_visit(node)
        self.current_class = prev_class

    def visit_FunctionDef(self, node):
        self._record_func(node)

    def visit_AsyncFunctionDef(self, node):
        self._record_func(node)

    def _record_func(self, node):
        start = node.lineno
        end = getattr(node, 'end_lineno', min(start + 40, len(self.lines)))
        func_name = node.name
        self.functions.append(func_name)

        symbols = [func_name]
        if self.current_class:
            symbols.append(self.current_class)

        # Arguments
        for arg in node.args.args:
            symbols.append(arg.arg)

        # Calls inside function
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                if isinstance(child.func, ast.Name):
                    symbols.append(child.func.id)
                elif isinstance(child.func, ast.Attribute):
                    symbols.append(child.func.attr)

        symbol_type = 'method' if self.current_class else 'function'
        chunk = {
            'file_path': self.file_path,
            'class_name': self.current_class or '',
            'function_name': func_name,
            'symbol_type': symbol_type,
            'start_line': start,
            'end_line': end,
            'language': 'Python',
            'content': '\n'.join(self.lines[start - 1:end]),
            'symbols': list(set(symbols))
        }
        self.chunks.append(chunk)
        self.generic_visit(node)

    def visit_Assign(self, node):
        if self.current_class is None:  # module level
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.variables.append(target.id)
        self.generic_visit(node)


def extract_java_chunks(content: str, file_path: str) -> List[Dict[str, Any]]:
    lines = content.splitlines()
    chunks = []
    current_class = Path(file_path).stem

    # Pattern for methods in Java
    method_regex = re.compile(r'(?:public|protected|private|static|final|\s)+([\w\<\>\[\]]+)\s+([A-Za-z0-9_]+)\s*\(([^)]*)\)\s*(?:throws\s+[\w\s,]+)?\{?')
    class_regex = re.compile(r'(?:public|protected|private|\s)*(?:class|interface|enum)\s+([A-Za-z0-9_]+)')

    for i, line in enumerate(lines, start=1):
        c_match = class_regex.search(line)
        if c_match:
            current_class = c_match.group(1)

        m_match = method_regex.search(line)
        if m_match and not any(kw in line for kw in ('if', 'while', 'for', 'switch', 'catch')):
            return_type = m_match.group(1)
            method_name = m_match.group(2)
            args_str = m_match.group(3)
            symbols = [current_class, method_name]
            for arg in IDENTIFIER_REGEX.findall(args_str):
                symbols.append(arg)

            end = min(i + 40, len(lines))
            chunks.append({
                'file_path': file_path,
                'class_name': current_class,
                'function_name': method_name,
                'symbol_type': 'method',
                'start_line': i,
                'end_line': end,
                'language': 'Java',
                'content': '\n'.join(lines[i - 1:end]),
                'symbols': list(set(symbols))
            })

    if not chunks:
        # Fallback to rolling windows
        size = 80
        for i in range(0, len(lines), size):
            end = min(i + size, len(lines))
            symbols = [current_class] + IDENTIFIER_REGEX.findall('\n'.join(lines[i:end]))
            chunks.append({
                'file_path': file_path,
                'class_name': current_class,
                'function_name': 'module',
                'symbol_type': 'block',
                'start_line': i + 1,
                'end_line': end,
                'language': 'Java',
                'content': '\n'.join(lines[i:end]),
                'symbols': list(set(symbols[:30]))
            })
    return chunks


def extract_symbols_and_chunks(content: str, file_path: str, language: str = '') -> List[Dict[str, Any]]:
    path_obj = Path(file_path)
    lang = (language or path_obj.suffix.replace('.', '')).lower()
    lines = content.splitlines()

    if lang in ('py', 'python'):
        try:
            tree = ast.parse(content)
            visitor = PythonSymbolExtractor(content, file_path)
            visitor.visit(tree)
            if visitor.chunks:
                return visitor.chunks
        except SyntaxError:
            pass

    if lang in ('java',):
        chunks = extract_java_chunks(content, file_path)
        if chunks:
            return chunks

    # Fallback rolling chunker with symbol extraction
    size = 80
    fallback_chunks = []
    file_stem = path_obj.stem
    for i in range(0, max(1, len(lines)), size):
        end = min(i + size, len(lines))
        chunk_lines = lines[i:end]
        raw_text = '\n'.join(chunk_lines)
        symbols = [file_stem] + IDENTIFIER_REGEX.findall(raw_text)
        fallback_chunks.append({
            'file_path': file_path,
            'class_name': '',
            'function_name': 'module',
            'symbol_type': 'block',
            'start_line': i + 1,
            'end_line': max(1, end),
            'language': lang,
            'content': raw_text,
            'symbols': list(set(symbols[:40]))
        })
    return fallback_chunks


def calculate_symbol_match_score(chunk: Dict[str, Any], query_symbols: Dict[str, Any]) -> float:
    """
    Computes a score in [0.0, 1.0] indicating how well this chunk matches the exact symbols
    in the query/bug report.
    """
    score = 0.0
    file_path = chunk.get('file_path', '').lower()
    class_name = (chunk.get('class_name') or '').lower()
    function_name = (chunk.get('function_name') or '').lower()
    symbols = set(s.lower() for s in chunk.get('symbols', []))

    # 1. Exact file match
    for f in query_symbols.get('files', []):
        f_low = f.lower()
        if f_low in file_path or Path(file_path).name == f_low:
            score += 0.45

    # 2. Exact class match
    for c in query_symbols.get('classes', []):
        c_low = c.lower()
        if class_name and c_low == class_name:
            score += 0.35
        elif c_low in file_path:
            score += 0.25
        elif c_low in symbols:
            score += 0.15

    # 3. Exact function / method match
    for fn in query_symbols.get('functions', []):
        fn_low = fn.lower()
        if function_name and fn_low == function_name:
            score += 0.35
        elif fn_low in symbols:
            score += 0.15

    # 4. General symbol overlap
    all_syms = set(s.lower() for s in query_symbols.get('all_symbols', []))
    if all_syms and symbols:
        overlap = len(all_syms.intersection(symbols))
        score += min(0.20, 0.04 * overlap)

    return min(1.0, round(score, 4))
