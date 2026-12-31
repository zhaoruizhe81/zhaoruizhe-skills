from scripts.apps.surface import surface


SURFACES = {
    'bailian': surface({
        'header': '.header', 'sidebar': '.sidebar', 'canvas': '.canvas', 'toolbar': '.tools',
        'selected-node': '.node.selected', 'config': '.panel.config', 'trial': '.panel.trial',
        'trace': '.trial .trace', 'output': '.trial .final', 'publish-button': '.menu .publish',
    }),
}
