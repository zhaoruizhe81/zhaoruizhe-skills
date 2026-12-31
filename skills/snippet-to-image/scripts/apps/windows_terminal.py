"""Shared Windows console and Windows Terminal replay for CMD and PowerShell."""
from scripts.apps.editor import settings
from scripts.apps.registry import TABS, WORKBENCH, Template, ViewSpec
from scripts.content.source import prepare_text, read_source_text
from scripts.prompts import make_prompt


TARGETS = {
    'tabs': '.shell-tabs', 'active-tab': '.shell-tab.active', 'tab-bar': '.shell-tab-bar',
    'console': '.shell-console', 'terminal': '.shell-console', 'left': '.shell-pane.left',
    'right': '.shell-pane.right', 'left-terminal': '.left .shell-tty',
    'right-terminal': '.right .shell-tty', 'splitter': '.shell-divider',
}
_CONSOLE = ('width', 'rows', 'box')
_SPLIT = ('split', 'focus', 'right_box')
_WINDOW = (*TABS, 'rows', 'box', 'right_input', 'right_text', *_SPLIT)


def _view(view, frame):
    if view == 'terminal':
        return 'windows-terminal' if frame == 'workspace' else 'console'
    return view


def _rules(view, values):
    if view == 'terminal' and values.get('frame') == 'session':
        yield ('tabs', 'active_tab', *_SPLIT), 'requires --frame workspace or --view windows-terminal'
    if not any(values.get(k) is not None for k in ('right_input', 'right_text')):
        yield ('split', 'right_box'), 'requires --right-input or --right-text'
        if values.get('focus') == 'right':
            yield ('focus',), 'right requires --right-input or --right-text'


def _validate(req, view):
    # A V2 frame override must never silently drop an inherited second log.
    if _view(view, req.frame) == 'console' and (req.right_input is not None or req.right_text is not None):
        raise ValueError('--right-input or --right-text requires Windows Terminal. Clear the second log with null')


def _defaults(req):
    if req.right_input is not None or req.right_text is not None:
        return 1220, 16
    return (850 if _view(req.view, req.frame) == 'console' else 980), 16


def register_shell(registry, app, title):
    template = Template(title, app, 'renderWindowsTerminal', configuration, _defaults)
    for view, frames, options in [('console', WORKBENCH, _CONSOLE), ('windows-terminal', WORKBENCH, _WINDOW),
                                  ('terminal', ('workspace', 'session'), _WINDOW)]:
        registry.add(ViewSpec(app, view, template, frames, options, prompt=True, rules=_rules,
                              validate=_validate, modes=('ansi',)), framed=view == 'terminal')


def configuration(plan, clock=None, *, title=None):
    req, app = plan.request, plan.spec.app
    view = _view(plan.spec.view, plan.frame)
    if req.rows is not None and not 1 <= req.rows <= 512:
        raise ValueError('--rows must be between 1 and 512')
    if req.split is not None and not 20 <= req.split <= 80:
        raise ValueError('--split must be between 20 and 80')
    if title is None:
        cmd = 'Command Prompt' if req.locale == 'en-US' else '命令提示符'
        title = 'Windows PowerShell' if app == 'powershell' else cmd
    config = settings(plan, title)
    text = prepare_text(plan.raw, ansi=True, decode=req.decode_escapes)
    if req.command is not None:
        prompt = make_prompt(plan.system, req.shell, req.username, req.hostname, req.cwd, req.command, app)
        text = prompt + ('\n' + text if text else '')
    panes = [dict(text=text, boxes=req.box)]
    if req.right_input is not None or req.right_text is not None:
        right = read_source_text(req.right_input) if req.right_input else req.right_text
        panes.append(dict(text=prepare_text(right, ansi=True, decode=req.decode_escapes), boxes=req.right_box))
    return dict(config, app=app, view=view, locale=req.locale or 'zh-CN', rows=req.rows, panes=panes,
                split=req.split or 50, focus=int(req.focus == 'right'))
