from scripts.apps.surface import surface


SURFACES = {
    'devcpp': surface({
        'editor': '.editor', 'project': '.project', 'toolbar': '.toolbar',
        'console': '.console', 'current-line': '.source-line.current',
        'diagnostics': '.diagnostics',
    }, version='5', locales=('zh-CN',)),
}
