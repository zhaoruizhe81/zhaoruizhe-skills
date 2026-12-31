from scripts.apps.surface import surface


SURFACES = {
    'mysql': surface({
        'connection': '.connection', 'dialog': '.dialog', 'parameters': '.parameters',
        'hostname': '.hostname', 'port': '.port', 'username': '.username', 'password': '.password',
        'test-connection': '.test-connection', 'database': '.database', 'menu': '.menu',
        'toolbar': '.main-tools', 'tree': '.schema-tree', 'navigator': '.navigator',
        'tabs': '.tabs', 'query': '.query', 'editor': '.editor', 'execute': '.execute',
        'results': '.results', 'grid': '.result-grid', 'selected-cell': '.selected-cell',
        'output': '.output', 'status': '.status', 'console': '.console', 'prompt': '.prompt',
        'error': '.error', 'table': '.ascii-table',
    }, version='8.0', locales=('en-US', 'zh-CN')),
}
