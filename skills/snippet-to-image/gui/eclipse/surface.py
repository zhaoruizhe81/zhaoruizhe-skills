from scripts.apps.surface import JAVA_TARGETS, surface


SURFACES = {
    'eclipse': surface({
        **JAVA_TARGETS, 'project': '.package-explorer', 'tabs': '.editor .tab-list',
        'toolbar': '.main-toolbar', 'outline': '.outline', 'debug': '.debug-view',
        'variables': '.variables', 'status': '.status-bar',
    }, locales=('en-US',)),
}
