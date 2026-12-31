from scripts.apps.surface import surface


SURFACES = {
    'ubuntu': surface({
        'desktop': '.desktop', 'wallpaper': '.wallpaper', 'topbar': '.topbar',
        'clock': '.clock', 'dock': '.dock', 'applications': '.applications',
        'window': '.window', 'toolbar': '.toolbar', 'sidebar': '.sidebar',
        'terminal': '.terminal', 'tabs': '.tabs', 'active-tab': '.tab.active',
        'files': '.files', 'path': '.path', 'file-list': '.file-list',
        'selected-file': '.file.selected', 'settings': '.settings',
        'settings-panel': '.settings-panel', 'selected-setting': '.setting.selected',
        'selected-node': '.selected',
    }, version='22.04', locales=('zh-CN', 'en-US')),
}
