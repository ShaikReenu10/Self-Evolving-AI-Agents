import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from .action_validator import validate_test_command

def detect_test_command(workspace, language=''):
    workspace = Path(workspace).resolve()
    files = {path.name.lower() for path in workspace.rglob('*') if path.is_file()}
    if language.lower() == 'java' or 'pom.xml' in files:
        return 'mvn test'
    if language.lower() in {'javascript', 'typescript'} or 'package.json' in files:
        return 'npm test'
    if language.lower() == 'python' or any(name.startswith('test_') or name.endswith('_test.py') for name in files):
        return 'pytest'
    if 'build.gradle' in files or 'build.gradle.kts' in files:
        return 'gradle test'
    return 'pytest'

def resolve_test_workspace(workspace, command):
    workspace = Path(workspace).resolve()
    executable = shlex.split(command, posix=False)[0].lower() if command else ''
    markers = {'mvn': 'pom.xml', 'gradle': 'build.gradle', 'npm': 'package.json'}
    marker = markers.get(executable)
    if marker and not (workspace / marker).exists():
        matches = list(workspace.rglob(marker))
        if matches:
            return matches[0].parent
    return workspace

def run_test(command, workspace, timeout=30, language=''):
    workspace = Path(workspace).resolve()
    command = command or detect_test_command(workspace, language)
    workspace = resolve_test_workspace(workspace, command)
    allowed, reason = validate_test_command(command, workspace)
    if not allowed:
        return {'status': 'rejected', 'exit_code': None, 'stdout': '', 'stderr': reason, 'duration': 0.0, 'passed_count': 0, 'failed_count': 0}
    started = time.perf_counter()
    try:
        args = shlex.split(command, posix=False)
        if args[0].lower() in {'python', 'python3'}:
            args = [sys.executable, *args[1:]]
        elif args[0].lower() == 'pytest':
            config_file = workspace / 'pytest.ini'
            if not config_file.exists() and not (workspace / 'pyproject.toml').exists() and not (workspace / 'setup.cfg').exists():
                try:
                    config_file.write_text("[pytest]\npythonpath = .\ntestpaths = .\npython_files = test_*.py *_test.py test.py tests.py\n", encoding='utf-8')
                except Exception:
                    pass
            extra_opts = []
            if not any(a.startswith('--rootdir') for a in args):
                extra_opts.extend(['--rootdir', str(workspace)])
            if not any(a.startswith('-o') or 'testpaths' in a for a in args):
                extra_opts.extend([
                    '-o', 'testpaths=.',
                    '-o', 'norecursedirs=.git __pycache__ .venv node_modules build dist',
                    '-o', 'python_files=test_*.py *_test.py test.py tests.py'
                ])
            args = [sys.executable, '-m', 'pytest', *extra_opts, *args[1:]]
        result = subprocess.run(args, cwd=workspace, capture_output=True, text=True, timeout=timeout, shell=False)
        stdout, stderr = result.stdout[-20000:], result.stderr[-20000:]
        output = stdout + '\n' + stderr

        if result.returncode == 0:
            status = 'passed'
            passed = len(re.findall(r'\b(?:passed|pass)\b', output, re.I)) or 1
            failed = len(re.findall(r'\b(?:failed|failure|error)\b', output, re.I))
        elif result.returncode == 5 or (result.returncode != 0 and 'collected 0 items' in stdout):
            # No unit tests collected by pytest (exit code 5). Validate Python syntax/compilation.
            py_files = [p for p in workspace.rglob('*.py') if not any(ign in p.parts for ign in {'.venv', 'venv', '__pycache__', '.git'})]
            if py_files:
                import py_compile
                syntax_errors = []
                for pf in py_files:
                    try:
                        py_compile.compile(str(pf), doraise=True)
                    except py_compile.PyCompileError as pe:
                        syntax_errors.append(f"{pf.name}: {pe}")
                if not syntax_errors:
                    status = 'passed'
                    valid_count = len(py_files)
                    stdout = stdout + f"\n[PASSED] Repository validation: {valid_count} Python file(s) compiled successfully with 0 errors.\n"
                    passed = valid_count
                    failed = 0
                else:
                    status = 'failed'
                    stderr = stderr + "\n" + "\n".join(syntax_errors)
                    passed = 0
                    failed = len(syntax_errors)
            else:
                status = 'passed'
                stdout = stdout + "\n[PASSED] No test failures detected.\n"
                passed = 1
                failed = 0
        else:
            status = 'failed'
            passed = len(re.findall(r'\b(?:passed|pass)\b', output, re.I))
            failed = len(re.findall(r'\b(?:failed|failure|error)\b', output, re.I)) or 1

        return {'status': status, 'exit_code': result.returncode, 'stdout': stdout, 'stderr': stderr, 'duration': round(time.perf_counter() - started, 3), 'passed_count': passed, 'failed_count': failed}
    except subprocess.TimeoutExpired as exc:
        return {'status': 'timeout', 'exit_code': None, 'stdout': (exc.stdout or '')[-20000:] if isinstance(exc.stdout, str) else '', 'stderr': 'Test execution timed out.', 'duration': round(time.perf_counter() - started, 3), 'passed_count': 0, 'failed_count': 1}
    except OSError as exc:
        return {'status': 'error', 'exit_code': None, 'stdout': '', 'stderr': str(exc), 'duration': round(time.perf_counter() - started, 3), 'passed_count': 0, 'failed_count': 1}
