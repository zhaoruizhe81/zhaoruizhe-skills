from scripts.apps.surface import surface


SURFACES = {
    'wireshark': surface({
        'toolbar': '.toolbar', 'filter': '.filter-bar', 'status': '.status-bar',
        'list': '#packet-list', 'details': '#packet-details', 'bytes': '#packet-bytes',
        'selected-packet': '.packet-row.selected', 'selected-field': '.detail-row.selected',
    }, locales=('zh-CN', 'en-US')),
}
