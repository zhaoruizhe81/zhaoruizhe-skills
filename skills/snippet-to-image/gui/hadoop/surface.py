from scripts.apps.surface import surface


SURFACES = {
    'hadoop': surface({
        'navbar': '.navbar', 'content': '.content', 'overview': '.overview', 'summary': '.summary',
        'histogram': '.histogram', 'nodes': '.nodes-table', 'block-pools': '.block-pools',
        'volumes': '.volumes', 'metrics': '.metrics', 'applications': '.applications',
    }, version='3.4.2', locales=('en-US',)),
}
