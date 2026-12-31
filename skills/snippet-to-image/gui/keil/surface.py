from scripts.apps.surface import surface


SURFACES = {
    'keil': surface({
        'editor': '.editor', 'project': '.project', 'toolbar': '.toolbar',
        'console': '.console', 'current-line': '.source-line.current',
        'registers': '.registers', 'watch': '.watch', 'memory': '.memory',
    }, version='5', locales=('en-US',)),
}
