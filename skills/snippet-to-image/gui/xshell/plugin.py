"""Translate Xshell options to a one- or two-pane xterm.js workspace."""
from scripts.content.source import prepare_text, read_source_text
from scripts.prompts import make_prompt
from scripts.apps.registry import TABS, Template, ViewSpec


OPTIONS = (*TABS, 'right_input', 'right_text', 'clock', 'right_tabs', 'right_active_tab',
           'focus', 'split', 'rows', 'box', 'right_box')


def _rules(view, values):
    yield ('plain_text', 'lexer', 'sql_file'), 'is unsupported by Xshell. Supply terminal logs only'
    if not (values.get('clock') or 'right_text' in values or 'right_input' in values):
        yield ('right_tabs', 'right_active_tab', 'right_box', 'split'), 'requires right_input, right_text or clock'
        if values.get('focus') == 'right':
            yield ('focus',), 'right requires a second pane'


def register(registry):
    template = Template('Xshell', 'xshell', 'renderXshell', configuration,
                        lambda req: (1440, 20) if dual(req) else (1024, 16))
    registry.add(ViewSpec('xshell', 'terminal', template, ('session', 'none'), OPTIONS,
                          prompt=True, rules=_rules, modes=('ansi',)))
    registry.application('xshell', default='terminal')


def _panel(tabs, active, boxes, default):
    names = [name.strip() for name in tabs.split(',')] if tabs is not None else [default]
    if any(not name or not name.isprintable() for name in names):
        raise ValueError('Xshell tab names must be printable and nonempty')
    index = 0 if active is None else active - 1
    if not 0 <= index < len(names):
        raise ValueError('active tab index outside the tab list (first tab is 1)')
    if any(not box.strip() for box in boxes):
        raise ValueError('expected a nonempty box selector')
    return dict(tabs=names, active=index, boxes=list(boxes))


def _clock_text(host, now):
    weekday = '一二三四五六日'[now.weekday()]
    prompt = f'[root@{host} ~]# '
    return f'{prompt}date\n{now:%Y年 %m月 %d日} 星期{weekday} {now:%H:%M:%S}\n{prompt}'


def dual(request):
    return request.right_input is not None or request.right_text is not None or request.clock


def configuration(plan, clock):
    args = plan.request
    paired = dual(args)
    if not paired and (args.right_tabs is not None or args.right_active_tab is not None or args.right_box
                       or args.focus == 'right' or args.split is not None):
        raise ValueError('supply --right-input, --right-text or --clock for a second terminal')
    if args.rows is not None and not 1 <= args.rows <= 512:
        raise ValueError('--rows must be between 1 and 512 for Xshell')
    if args.split is not None and not 20 <= args.split <= 80:
        raise ValueError('--split must be between 20 and 80 for Xshell')
    if args.plain_text:
        raise ValueError('Xshell replays terminal data and does not support --plain-text')

    def log(raw):
        return prepare_text(raw, ansi=True, decode=args.decode_escapes)

    left = _panel(args.tabs, args.active_tab, args.box, args.hostname or 'master')
    host = left['tabs'][left['active']]
    left['text'] = log(plan.raw)
    if args.command is not None:
        prompt = make_prompt(plan.system, args.shell, args.username, args.hostname or host, args.cwd,
                             args.command, 'xshell')
        left['text'] = prompt + ('\n' + left['text'] if left['text'] else '')
    panes = [left]
    if paired:
        right = _panel(args.right_tabs, args.right_active_tab, args.right_box, host)
        if args.clock:
            right['text'] = _clock_text(right['tabs'][right['active']], clock())
            right['boxes'] = right['boxes'] or ['# date..星期']
        else:
            right['text'] = log(read_source_text(args.right_input) if args.right_input else args.right_text)
        panes.append(right)
    return dict(frame=plan.frame, split=args.split or 72, width=plan.width, rows=args.rows,
                tabSize=args.tab_size, fontSize=plan.font_size, lineGap=plan.line_gap,
                font=args.font, focus=int(paired and args.focus != 'left'), panes=panes)
