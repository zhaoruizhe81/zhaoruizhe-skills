from scripts.apps.surface import JAVA_TARGETS, surface


SURFACES = {
    'pycharm': surface({
        **JAVA_TARGETS, 'project': '.project', 'tabs': '.editor-tabs', 'toolbar': '.toolbar',
        'debug': '.debug', 'frames': '.frames', 'variables': '.variables',
        'interpreter': '.interpreter', 'packages': '.packages', 'status': '.status-bar',
    }, locales=('en-US',)),
}
