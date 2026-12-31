from scripts.apps.surface import surface


SURFACES = {
    'ssms': surface({
        'menu': '.ssms-menu', 'toolbar': '.ssms-tools', 'execute': '.execute-button',
        'database': '.database-selector', 'explorer': '.object-explorer', 'tree': '.object-tree',
        'object': '.object-node.selected', 'tabs': '.document-tabs', 'main': '.ssms-main',
        'editor': '.sql-editor', 'selection': '.sql-selection', 'results': '.ssms-output',
        'grid': '.result-grid.active .ssms-grid', 'cell': '.result-cell.selected', 'messages': '.messages',
        'error': '.message-error', 'status': '.query-status', 'designer': '.table-designer',
        'column': '.design-row.selected', 'properties': '.column-properties',
        'diagram': '.database-diagram', 'table': '.diagram-table.selected',
        'plan': '.execution-plan', 'operator': '.plan-node.selected', 'statement': '.plan-statement',
        'server': '.server-name', 'authentication': '.authentication', 'dialog': '.dialog-body',
        'pages': '.dialog-pages', 'files': '.database-files', 'roles': '.server-roles', 'membership': '.database-roles',
        'permissions': '.permissions', 'destination': '.backup-destination', 'sets': '.restore-sets',
    }, version='19', alternatives=('18',), locales=('zh-CN', 'en-US')),
}
