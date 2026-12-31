from scripts.apps.surface import surface


SURFACES = {
    'packet-tracer': surface({
        'toolbar': '.toolbar', 'canvas': '.topology', 'logical': '.logical-bar', 'modes': '.mode-bar',
        'selected-device': '.device.selected', 'port': '.port-label', 'palette': '.palette',
        'models': '.models', 'pdus': '.pdu-list', 'tabs': '.pt-tabs', 'active-tab': '.pt-tab.active',
        'desktop': '.desktop-grid', 'config': '.ip-config', 'ipv4': '.ipv4', 'ipv6': '.ipv6',
        'console': '.pt-tty', 'browser': '.web-browser', 'page': '.web-page', 'address': '.address-bar',
        'setup': '.wrt-setup', 'wan': '.wrt-wan', 'lan': '.wrt-lan', 'dhcp': '.wrt-pool',
    }, version='8.2.0', locales=('en-US', 'zh-CN')),
}
