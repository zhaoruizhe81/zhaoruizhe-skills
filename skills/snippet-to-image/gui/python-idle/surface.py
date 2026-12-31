from scripts.apps.surface import surface


SURFACES = {
    'python-idle': surface({
        'menu': '.menubar', 'run-menu': '.run-menu', 'shell-menu': '.shell-menu',
        'editor': '.editor', 'source': '.source', 'current-line': '.current',
        'shell': '.shell', 'console': '.console', 'prompt': '.prompt',
        'restart': '.restart', 'output': '.stdout', 'error': '.stderr',
        'status': '.status-bar', 'editor-status': '.editor .status-bar',
        'shell-status': '.shell .status-bar',
    }, locales=('en-US',)),
}
