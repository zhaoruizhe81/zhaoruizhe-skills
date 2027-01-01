from scripts.apps.surface import surface


SURFACES = {
    'jianying': surface({
        'topbar': '#topbar', 'library': '#library', 'player': '#player', 'preview': '#preview',
        'inspector': '#inspector', 'captions': '#captions', 'timeline': '#timeline', 'toolbar': '#toolbar',
        'tracks': '#tracks', 'ruler': '#ruler', 'clip': '.selected-clip', 'home': '#home',
        'drafts': '#drafts', 'create': '#create', 'export': '#export', 'export-settings': '#export-settings',
        'cover': '#cover',
    }),
}
