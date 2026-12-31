from scripts.apps.surface import surface


SURFACES = {
    'navicat': surface({'toolbar': '#toolbar', 'console': '#transcript'}),
    'navicat/query': surface({
        'toolbar': '#toolbar', 'tree': '#tree', 'query': '#document', 'tabs': '#tabs',
        'query-toolbar': '#query-toolbar', 'connection': '#connection-bar',
        'run-button': '#connection-bar > .dropdown', 'editor': '#editor',
        'results': '#results', 'result-tabs': '#result-tabs', 'grid': '#grid',
        'selected-cell': '#grid .selected',
    }),
}
