from scripts.apps.surface import surface


SURFACES = {
    'xshell': surface({
        'left': '.xs-pane:first-child', 'right': '.xs-pane:nth-child(2)',
        'left-terminal': '.xs-pane:first-child .xs-terminal',
        'right-terminal': '.xs-pane:nth-child(2) .xs-terminal',
        'left-tabs': '.xs-pane:first-child .xs-tabs', 'right-tabs': '.xs-pane:nth-child(2) .xs-tabs',
    }, version='5'),
}
