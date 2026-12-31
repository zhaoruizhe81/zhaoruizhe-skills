from scripts.apps.surface import surface


SURFACES = {
    'vscode': surface({
        'activity': '.activity', 'project': '.project', 'tabs': '.editor-tabs',
        'active-tab': '.editor-tab.active', 'breadcrumbs': '.breadcrumbs',
        'editor': '.editor', 'source': '.source', 'current-line': '.source-line.current',
        'debug': '.debug', 'variables': '.variables', 'breakpoints': '.breakpoints',
        'toolbar': '.debug-toolbar', 'panel': '.panel', 'console': '.console',
        'problems': '.problems', 'status': '.status',
    }),
}
