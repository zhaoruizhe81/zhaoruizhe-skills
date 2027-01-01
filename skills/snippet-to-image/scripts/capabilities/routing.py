"""Select a registered view from explicit flags and manifest hints, without loading providers."""
from ..arguments import app_frame
from . import database, terminal


class Routing:
    def __init__(self, registry, plugins):
        self.registry = registry
        specs = (*registry.views.values(), *registry.framed.values())
        self.panels = {s.view: s.panel_flag for s in specs if s.panel_flag}
        self.layout = None
        self.infer = {}
        self.systems = {}
        self.shells = {}
        for plugin in plugins:
            data = plugin.data
            self.layout = data.get('layout_view', self.layout)
            self.infer.update(dict.fromkeys(data.get('infer_on', ()), plugin.id))
            if 'default_for_os' in data:
                self.systems[data['default_for_os']] = plugin.id
            if 'default_for_shell' in data:
                self.shells[data['default_for_shell']] = (plugin.id, data.get('session_os'))

    def default_style(self, system, shell):
        if shell in self.shells and self.shells[shell][1] == system:
            return self.shells[shell][0]
        return self.systems.get(system)

    def application_defaults(self, values):
        """Prefer a framed alternative for --app, leaving auto document selection intact."""
        preset = values.get('preset')
        if not preset or values.get('frame') == 'none':
            return
        registry = self.registry
        app = registry.aliases.get(preset, preset)
        view = values.get('view') or registry.defaults.get(preset)
        if not view and not any(values.get(k) for k in database.AUTO_DOCUMENT):
            if terminal.requested(values):
                if (app, 'terminal') in registry.views:
                    view = 'terminal'
            else:
                view = next((name for owner, name in registry.framed if owner == app), None)
            if view:
                values['view'] = view
        if alternative := registry.framed.get((app, view)):
            values.setdefault('frame', app_frame(alternative.frames))

    def select(self, values):
        registry = self.registry
        preset = values.get('preset')
        view = values.get('view') or registry.defaults.get(preset)
        if not view:
            view = database.infer_panel(values, self.panels, self.layout)
        if not preset and not values.get('theme'):
            preset = registry.implicit.get(view) or next((app for k, app in self.infer.items() if values.get(k)), None)
            if not preset and not view and not any(values.get(k) for k in ('lexer', 'plain_text', 'ansi')):
                path = values.get('input')
                if path:
                    preset = registry.suffixes.get(path.suffix.lower())
            view = view or registry.defaults.get(preset)
        return preset, view
