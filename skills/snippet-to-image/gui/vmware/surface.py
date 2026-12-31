from scripts.apps.surface import surface


SURFACES = {
    'vmware': surface({
        'toolbar': '.toolbar', 'library': '.library', 'tabs': '.tabs', 'status': '.status-bar',
        'summary': '.summary', 'devices': '.devices', 'preview': '.preview', 'details': '.details',
        # The summary's first action is the power control, even without the optional arrow.
        'start-button': '.vm-actions > .vm-action:first-child',
        'settings-button': '.vm-actions > .vm-action:nth-child(2)',
        'console': '.console-host', 'terminal': '.vm-tty', 'desktop': '.vm-ubuntu',
        'settings': '.vm-settings', 'device-list': '.vm-device-list',
        'selected-device': '.device-row.selected', 'device-panel': '.device-panel',
    }, version='17'),
}
