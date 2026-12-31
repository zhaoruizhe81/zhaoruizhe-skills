from scripts.apps.surface import surface


SURFACES = {
    'jupyter': surface({
        'title': '.titlebar', 'menu': '.menubar', 'toolbar': '.toolbar', 'kernel': '.kernel',
        'notebook': '.notebook', 'active-cell': '.cell.active', 'input': '.cell.active > .input',
        'first-output': '.cell.active > .output:nth-child(2)',
    }, version='7', locales=('en-US',)),
}
