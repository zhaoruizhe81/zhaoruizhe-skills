"""Static GUI metadata keyed by template folder. Locales describe interface labels only.

Targets cover all views of a template. The current view, frame and content determine
which of them are visible. A missing target must never fall back to a user selector.
"""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Surface:
    version: str
    locales: tuple[str, ...]
    _targets: tuple[tuple[str, str], ...]
    alternatives: tuple[str, ...] = ()

    @property
    def versions(self):
        return (self.version, *self.alternatives)

    @property
    def targets(self) -> dict[str, str]:
        """Give callers a plain dictionary without exposing mutable registry state."""
        return dict(self._targets)


def _surface(regions: dict[str, str], *, version='default', locales=('zh-CN',), alternatives=()) -> Surface:
    targets = {'workspace': '#workspace'}
    targets.update((name, f'#workspace {css}') for name, css in regions.items())
    return Surface(version, locales, tuple(targets.items()), alternatives)


_JAVA = {
    'editor': '.editor', 'source': '.source', 'current-line': '.source-line.current',
    'active-tab': '.editor-tab.active', 'console': '.console', 'tool-window': '.tool-window',
}
_CHAT = {
    'sidebar': '.sidebar', 'main': '.main', 'topbar': '.topbar', 'thread': '.thread',
    'composer': '.composer', 'draft': '.composer .draft', 'tools': '.composer .tools',
}
_STUDIO = {
    'sidebar': '.sidebar', 'composer': '.composer', 'controls': '.controls',
    'generate-button': '.submit', 'first-record': '.record:first-of-type',
    'first-gallery': '.record:first-of-type .gallery',
}


SURFACES: dict[str, Surface] = {
    'access': _surface({
        'ribbon': '.access-ribbon', 'tools': '.ribbon-tools', 'navigation': '.access-nav',
        'object': '.nav-object.selected', 'tabs': '.access-tabs', 'active-tab': '.access-tab.active',
        'main': '.access-main', 'status': '.access-status', 'sheet': '.access-sheet',
        'grid': '.sheet-data', 'cell': '.sheet-cell.selected', 'totals': '.sheet-total',
        'records': '.record-bar', 'designer': '.table-design', 'field': '.field-row.selected',
        'properties': '.field-properties', 'help': '.field-help', 'diagram': '.relationship-map',
        'table': '.relation-table.selected', 'relation': '.edit-relationship', 'integrity': '.integrity',
        'query': '.query-design', 'qbe': '.qbe-grid', 'criteria': '.qbe-criteria',
        'sql': '.access-sql', 'selection': '.sql-selection', 'parameter': '.query-parameter',
        'form': '.access-form', 'control': '.form-control.selected', 'subform': '.subform',
        'report': '.access-report', 'page': '.report-page', 'group': '.report-group',
        'detail': '.report-detail', 'design': '.design-surface', 'property-sheet': '.property-sheet',
        'design-control': '.design-control.selected',
    }, version='2019', locales=('zh-CN', 'en-US')),
    'ssms': _surface({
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
    'windows-client': _surface({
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
    'windows-server': _surface({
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
    'packet-tracer': _surface({
        'toolbar': '.toolbar', 'canvas': '.topology', 'logical': '.logical-bar', 'modes': '.mode-bar',
        'selected-device': '.device.selected', 'port': '.port-label', 'palette': '.palette',
        'models': '.models', 'pdus': '.pdu-list', 'tabs': '.pt-tabs', 'active-tab': '.pt-tab.active',
        'desktop': '.desktop-grid', 'config': '.ip-config', 'ipv4': '.ipv4', 'ipv6': '.ipv6',
        'console': '.pt-tty', 'browser': '.web-browser', 'page': '.web-page', 'address': '.address-bar',
        'setup': '.wrt-setup', 'wan': '.wrt-wan', 'lan': '.wrt-lan', 'dhcp': '.wrt-pool',
    }, version='8.2.0', locales=('en-US', 'zh-CN')),
    'ensp': _surface({
        'toolbar': '.toolbar', 'palette': '.palette', 'models': '.models', 'canvas': '.topology',
        'selected-device': '.device.selected', 'port': '.port-label', 'status': '.status',
        'tabs': '.tabs', 'active-tab': '.tab.active', 'console': '.ensp-tty', 'config': '.basic-config',
        'ipv4': '.ipv4', 'ipv6': '.ipv6', 'dns': '.dns', 'client': '.http-client',
        'response': '.http-response', 'download': '.download-dialog',
    }, version='1.3.00.200T', locales=('zh-CN', 'en-US')),
    'hadoop': _surface({
        'navbar': '.navbar', 'content': '.content', 'overview': '.overview', 'summary': '.summary',
        'histogram': '.histogram', 'nodes': '.nodes-table', 'block-pools': '.block-pools',
        'volumes': '.volumes', 'metrics': '.metrics', 'applications': '.applications',
    }, version='3.4.2', locales=('en-US',)),
    'spark': _surface({
        'navbar': '.navbar', 'content': '.content', 'summary': '.summary', 'jobs': '.jobs-table',
        'stages': '.stages-table', 'timeline': '.timeline', 'dag': '.dag', 'metrics': '.metrics',
        'tasks': '.tasks-table', 'executors': '.executors-table', 'sql': '.sql-table', 'plan': '.sql-plan',
    }, version='3.5.7', locales=('en-US',)),
    'vmware': _surface({
        'toolbar': '.toolbar', 'library': '.library', 'tabs': '.tabs', 'status': '.status-bar',
        'summary': '.summary', 'devices': '.devices', 'preview': '.preview', 'details': '.details',
        # The summary's first action is the power control, even without the optional arrow.
        'start-button': '.vm-actions > .vm-action:first-child',
        'settings-button': '.vm-actions > .vm-action:nth-child(2)',
        'console': '.console-host', 'terminal': '.vm-tty', 'desktop': '.vm-ubuntu',
        'settings': '.vm-settings', 'device-list': '.vm-device-list',
        'selected-device': '.device-row.selected', 'device-panel': '.device-panel',
    }, version='17'),
    'xshell': _surface({
        'left': '.xs-pane:first-child', 'right': '.xs-pane:nth-child(2)',
        'left-terminal': '.xs-pane:first-child .xs-terminal',
        'right-terminal': '.xs-pane:nth-child(2) .xs-terminal',
        'left-tabs': '.xs-pane:first-child .xs-tabs', 'right-tabs': '.xs-pane:nth-child(2) .xs-tabs',
    }, version='5'),
    'wireshark': _surface({
        'toolbar': '.toolbar', 'filter': '.filter-bar', 'status': '.status-bar',
        'list': '#packet-list', 'details': '#packet-details', 'bytes': '#packet-bytes',
        'selected-packet': '.packet-row.selected', 'selected-field': '.detail-row.selected',
    }, locales=('zh-CN', 'en-US')),
    'navicat': _surface({'toolbar': '#toolbar', 'console': '#transcript'}),
    'navicat/query': _surface({
        'toolbar': '#toolbar', 'tree': '#tree', 'query': '#document', 'tabs': '#tabs',
        'query-toolbar': '#query-toolbar', 'connection': '#connection-bar',
        'run-button': '#connection-bar > .dropdown', 'editor': '#editor',
        'results': '#results', 'result-tabs': '#result-tabs', 'grid': '#grid',
        'selected-cell': '#grid .selected',
    }),
    'idea': _surface({
        **_JAVA, 'project': '.project', 'tabs': '.editor-tabs', 'toolbar': '.toolbar',
    }, locales=('en-US',)),
    'eclipse': _surface({
        **_JAVA, 'project': '.package-explorer', 'tabs': '.editor .tab-list',
        'toolbar': '.main-toolbar', 'outline': '.outline', 'debug': '.debug-view',
        'variables': '.variables', 'status': '.status-bar',
    }, locales=('en-US',)),
    'jupyter': _surface({
        'title': '.titlebar', 'menu': '.menubar', 'toolbar': '.toolbar', 'kernel': '.kernel',
        'notebook': '.notebook', 'active-cell': '.cell.active', 'input': '.cell.active > .input',
        'first-output': '.cell.active > .output:nth-child(2)',
    }, version='7', locales=('en-US',)),
    'doubao': _surface({**_CHAT, 'model': '.model', 'send-button': '.submit'}),
    'deepseek': _surface({
        **_CHAT, 'think-button': '.think-tool', 'search-button': '.globe-tool', 'send-button': '.submit',
    }),
    'kimi': _surface({**_CHAT, 'model': '.model', 'send-button': '.submit'}),
    'qwen': _surface({
        **_CHAT, 'model': '.model', 'think-button': '.think-tool', 'send-button': '.submit',
    }),
    'yuanbao': _surface({
        **_CHAT, 'model': '.model', 'search-button': '.search-tool', 'send-button': '.submit',
    }),
    'wenxin': _surface({
        **_CHAT, 'send-button': '.send', 'agent': '.intro', 'studio': '.thread.studio',
        'first-record': '.studio > .record:first-child', 'first-gallery': '.studio > .record:first-child .gallery',
    }),
    'xinghuo': _surface({
        **_CHAT, 'send-button': '.send', 'agent': '.agent-info', 'library': '.library',
        'library-tools': '.library-tools', 'upload-button': '.library-tools .upload',
    }),
    'coze': _surface({
        'sidebar': '.cz-sidebar', 'main': '.cz-main', 'thread': '.cz-thread',
        'composer': '.cz-composer', 'send-button': '.cz-submit',
        'persona': '.cz-persona', 'settings': '.cz-settings', 'preview': '.cz-preview',
        'canvas': '.wf-canvas', 'selected-node': '.wf-node.wf-selected', 'trial': '.wf-trial',
        'toolbar': '.wf-tools', 'run-button': '.wf-tools .wf-run',
    }),
    'bailian': _surface({
        'header': '.header', 'sidebar': '.sidebar', 'canvas': '.canvas', 'toolbar': '.tools',
        'selected-node': '.node.selected', 'config': '.panel.config', 'trial': '.panel.trial',
        'trace': '.trial .trace', 'output': '.trial .final', 'publish-button': '.menu .publish',
    }),
    'jimeng': _surface({**_STUDIO, 'topbar': '.topbar', 'content': '.content', 'input': '.input-area'}),
    'wanxiang': _surface({**_STUDIO, 'topbar': '.topbar', 'content': '.content', 'input': '.input'}),
    'kling': _surface({
        **_STUDIO, 'editor': '.editor', 'keyframes': '.keyframes', 'history': '.history',
        'records': '.records', 'toolbar': '.toolbar',
    }),
    'haimian': _surface({
        'sidebar': '.sidebar', 'form': '.custom-form', 'lyrics': '.lyrics', 'style': '.style',
        'generate-button': '.generate', 'songs': '.song-list', 'active-song': '.song.active',
        'thread': '.thread', 'composer': '.composer', 'send-button': '.send-button',
    }),
}
