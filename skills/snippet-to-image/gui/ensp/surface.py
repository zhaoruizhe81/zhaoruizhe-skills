from scripts.apps.surface import surface


SURFACES = {
    'ensp': surface({
        'toolbar': '.toolbar', 'palette': '.palette', 'models': '.models', 'canvas': '.topology',
        'selected-device': '.device.selected', 'port': '.port-label', 'status': '.status',
        'tabs': '.tabs', 'active-tab': '.tab.active', 'console': '.ensp-tty', 'config': '.basic-config',
        'ipv4': '.ipv4', 'ipv6': '.ipv6', 'dns': '.dns', 'client': '.http-client',
        'response': '.http-response', 'download': '.download-dialog',
    }, version='1.3.00.200T', locales=('zh-CN', 'en-US')),
}
