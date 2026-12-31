from scripts.apps.surface import surface


SURFACES = {
    'windows-server': surface({
        'bar': '.manager-bar', 'navigation': '.manager-nav', 'quick-start': '.quick-start',
        'events': '.event-list', 'message': '.event-message',
        'cards': '.role-cards', 'wizard': '.role-wizard', 'steps': '.wizard-steps', 'roles': '.role-tree',
        'description': '.role-description', 'menu': '.mmc-menu', 'toolbar': '.mmc-toolbar',
        'tree': '.mmc-tree', 'current': '.mmc-current', 'result': '.mmc-result', 'table': '.mmc-table',
        'selected': '.mmc-row.selected', 'policy-tabs': '.gpo-tabs', 'status': '.mmc-status',
        'connections': '.iis-connections', 'actions': '.iis-actions', 'sites': '.iis-sites',
        'site': '.iis-site.selected', 'bindings': '.iis-bindings', 'documents': '.iis-documents',
        'adapters': '.net-adapters', 'ipv4': '.ip-properties', 'ip': '.ip-address', 'dns': '.ip-dns',
        'tabs': '.property-tabs', 'sharing': '.folder-sharing', 'security': '.folder-security',
        'principals': '.principal-list', 'permissions': '.permissions',
    }, version='2019', locales=('zh-CN', 'en-US')),
}
