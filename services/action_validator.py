import shlex

ALLOWED_EXECUTABLES = {'pytest', 'python', 'python3', 'unittest', 'mvn', 'gradle', 'npm'}

def validate_test_command(command, workspace):
    if not command or len(command) > 300 or any(token in command for token in ('&&', '||', ';', '|', '>', '<', '`')):
        return False, 'Command contains unsupported shell syntax.'
    try:
        parts = shlex.split(command, posix=False)
    except ValueError:
        return False, 'Command could not be parsed.'
    if not parts or parts[0].lower().split('\\')[-1] not in ALLOWED_EXECUTABLES:
        return False, 'Executable is not allowlisted.'
    if any(part.startswith('-c') or part.startswith('/c') for part in parts):
        return False, 'Shell evaluation flags are not allowed.'
    return True, ''
