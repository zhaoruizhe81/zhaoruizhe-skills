from scripts.apps.surface import surface


SURFACES = {
    'windows-client': surface({
        'desktop': '.win-desktop', 'start': '.start-menu', 'taskbar': '.taskbar', 'account': '.account',
        'explorer': '.explorer', 'navigation': '.explorer-tree', 'commands': '.explorer-bar',
        'files': '.file-list', 'mapping': '.map-drive', 'selected': '.selected',
        'menu': '.admin-menu', 'toolbar': '.admin-tools', 'tree': '.admin-tree', 'result': '.admin-result',
        'devices': '.device-tree', 'properties': '.device-properties', 'volumes': '.volume-table',
        'disks': '.disk-map', 'service': '.service-info', 'key': '.registry-path',
        'message': '.event-detail', 'policy': '.policy-info', 'processes': '.task-list',
        'performance': '.performance', 'cpu': '.cpu-graph', 'startup': '.startup-list',
        'settings': '.settings-nav', 'specs': '.device-specs', 'edition': '.windows-specs',
        'network': '.settings-network', 'control': '.control-panel', 'computer': '.computer-name',
        'join': '.domain-join', 'welcome': '.domain-welcome', 'membership': '.domain-member',
        'status': '.network-status', 'details': '.network-details', 'adapters': '.net-adapters',
        'ipv4': '.ip-properties', 'ip': '.ip-address', 'dns': '.ip-dns', 'sharing': '.folder-sharing',
        'security': '.folder-security', 'principals': '.principal-list', 'permissions': '.permissions',
        'terminal': '.client-tty', 'address': '.edge-address', 'page': '.edge-page',
    }, version='11', alternatives=('10',), locales=('zh-CN', 'en-US')),
}
