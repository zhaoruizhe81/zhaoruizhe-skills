from scripts.apps.surface import surface
from scripts.apps.windows_terminal import TARGETS


SURFACES = {
    'powershell': surface({
        **TARGETS, 'menu': '.ise-menu', 'toolbar': '.ise-toolbar', 'editor': '.ise-editor',
        'script': '.ise-editor', 'source': '.ise-source', 'current-line': '.ise-line.current',
        'output': '.shell-console', 'status': '.ise-status',
    }, locales=('zh-CN', 'en-US')),
}
