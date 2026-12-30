"""Format single-line prompts without consulting the host or running commands."""

_SHELL_OS = {'cmd': 'windows', 'powershell': 'windows', 'bash': 'linux', 'zsh': 'macos'}
_PRESET_OS = {'cmd': 'windows', 'powershell': 'windows', 'ubuntu': 'linux', 'xshell': 'linux',
              'vmware': 'linux', 'vm': 'linux'}


def _check_text(field, value):
    if not isinstance(value, str) or any(
        ch < ' ' or '\x7f' <= ch <= '\x9f' or ch in '\u2028\u2029' for ch in value
    ):
        raise ValueError(f'{field} must be a single line of text without control characters')


def _path_os(path):
    if not path:
        return None
    if path.startswith(('\\\\', '//')) or (path[1:2] == ':' and path[0].isascii() and path[0].isalpha()):
        return 'windows'
    if path == '/Users' or path.startswith('/Users/'):
        return 'macos'
    if path == '/home' or path.startswith('/home/'):
        return 'linux'
    return None


def resolve_os(os_name, shell, cwd, preset):
    """Prefer explicit OS, then path, shell and finally a platform-specific preset."""
    for field, value in (('os', os_name), ('shell', shell), ('cwd', cwd), ('preset', preset)):
        if value is not None:
            _check_text(field, value)
    if os_name is not None and os_name not in ('windows', 'linux', 'macos'):
        raise ValueError(f'unsupported OS: {os_name}')
    if shell is not None and shell not in _SHELL_OS:
        raise ValueError(f'unsupported shell: {shell}')
    return os_name or _path_os(cwd) or _SHELL_OS.get(shell) or _PRESET_OS.get(preset)


def make_prompt(os_name, shell, username, hostname, cwd, command, preset):
    """Return a prompt with the command appended verbatim."""
    system = resolve_os(os_name, shell, cwd, preset)
    if system is None:
        raise ValueError('cannot infer OS for prompt, specify --os')
    _check_text('command', command)
    for field, value in (('username', username), ('hostname', hostname)):
        if value is not None:
            _check_text(field, value)

    windows = system == 'windows'
    path_os = _path_os(cwd)
    if (path_os and path_os != system) or (windows and cwd and cwd.startswith('/') and not path_os):
        raise ValueError(f'cwd conflicts with {system}')
    if shell and (_SHELL_OS[shell] == 'windows') != windows:
        raise ValueError(f'shell {shell} conflicts with {system}')

    user = username or 'admin'
    if windows:
        shell = shell or ('cmd' if preset == 'cmd' else 'powershell')
        path = (cwd or f'C:\\Users\\{user}').replace('/', '\\')
        if shell == 'cmd':
            return f'{path}>{command}'
        return f'PS {path}> {command}'

    mac = system == 'macos'
    shell = shell or ('zsh' if mac else 'bash')
    host = hostname or ('Mac' if mac else 'ubuntu')
    home = f'/Users/{user}' if mac else f'/home/{user}'
    if user == 'root':
        home = '/var/root' if mac else '/root'
    path = cwd or '~'
    if path in (home, home + '/'):
        path = '~'
    elif path.startswith(home + '/'):
        path = '~' + path[len(home):]
    if shell == 'zsh':
        mark = '#' if user == 'root' else '%'
        return f'{user}@{host} {path} {mark} {command}'
    mark = '#' if user == 'root' else '$'
    if preset == 'xshell' and system == 'linux':
        return f'[{user}@{host} {path}]{mark} {command}'
    return f'{user}@{host}:{path}{mark} {command}'
