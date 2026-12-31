"""Offline Ubuntu 22.04 desktop scenes and framed GNOME Terminal transcripts."""
import json

from scripts.apps.registry import TABS, Template, ViewSpec
from scripts.apps.windows import inherit_selection
from scripts.content.scene import fields
from scripts.content.source import prepare_text
from scripts.prompts import make_prompt


def _rules(view, values):
    if view != 'terminal':
        yield ('decode_escapes',), 'conflicts with Ubuntu scene JSON'
    if values.get('os') not in (None, 'linux'):
        yield ('os',), 'must be linux for Ubuntu workspaces'


def _defaults(req):
    if req.view == 'terminal':
        return (1280 if req.frame == 'workspace' else 920, 16)
    return (1280 if req.view == 'desktop' or req.frame == 'workspace' else 1000, 15)


def register(registry):
    template = Template('Ubuntu', 'ubuntu', 'renderUbuntu', configuration, _defaults, min_width=480)
    for view in ('desktop', 'files', 'settings'):
        options = ('width', 'node') if view == 'desktop' else ('width', 'node', 'panel')
        frames = ('workspace', 'none') if view == 'desktop' else ('session', 'workspace', 'none')
        registry.add(ViewSpec('ubuntu', view, template, frames, options, allow_empty=True,
                              isolated_source=True, rules=_rules))
    registry.add(ViewSpec('ubuntu', 'terminal', template, ('workspace', 'session'), (*TABS, 'rows', 'box'),
                          prompt=True, allow_empty=True, rules=_rules, modes=('ansi',)), framed=True)
    registry.application('ubuntu', inherit=inherit_selection)


def _terminal(plan):
    req = plan.request
    if plan.system not in (None, 'linux'):
        raise ValueError('Ubuntu Terminal requires a Linux session')
    if req.rows is not None and not 1 <= req.rows <= 512:
        raise ValueError('--rows must be between 1 and 512')
    if any(not box.strip() for box in req.box):
        raise ValueError('expected a nonempty box selector')
    text = prepare_text(plan.raw, ansi=True, decode=req.decode_escapes)
    title = 'admin@ubuntu: ~'
    if req.command is not None:
        prompt = make_prompt('linux', req.shell, req.username, req.hostname, req.cwd, req.command, 'ubuntu')
        # Strip only the prompt's trailing marker and space, never the displayed command.
        caption = prompt.removesuffix(req.command)[:-2]
        title = caption.replace(':', ': ', 1)
        if req.shell != 'zsh' and req.username != 'root':
            host, _, path = caption.partition(':')
            prompt = f'\033[1;92m{host}\033[0m:\033[1;94m{path}\033[0m$ {req.command}'
        text = prompt + ('\n' + text if text else '')
    tabs = [label.strip() for label in req.tabs.split(',')] if req.tabs is not None else [title]
    if any(not label or not label.isprintable() for label in tabs):
        raise ValueError('Ubuntu tab names must be printable and nonempty')
    active = 0 if req.active_tab is None else req.active_tab - 1
    if not 0 <= active < len(tabs):
        raise ValueError('--active-tab is outside the Ubuntu tab list')
    return dict(tabs=tabs, active=active, rows=req.rows, tabSize=req.tab_size, focus=0,
                panes=[dict(text=text, boxes=list(req.box))])


def _items(raw, key, selected):
    items = []
    names = set()
    for i, entry in enumerate(raw, 1):
        label = f'{key}[{i}]'
        if key == 'settings':
            item = fields(entry, label, name='', value='', group='')
        else:
            if isinstance(entry, str):
                entry = dict(name=entry.rstrip('/'), type='folder' if entry.endswith('/') else 'file')
            item = fields(entry, label, name='', type='file', size='', modified='')
            if item['type'] not in ('file', 'folder', 'home', 'image', 'archive', 'pdf', 'code', 'text'):
                raise ValueError(f'{label}.type must be file, folder, home, image, archive, pdf, code or text')
        name = item['name']
        if not name.strip() or name in names:
            raise ValueError(f'{label}.name must be nonempty and unique')
        names.add(name)
        items.append(dict(item, selected=name == selected))
    if selected and selected not in names:
        raise ValueError(f'--node or selected must match a name in {key}: {selected!r}')
    return items


def _settings(panel, en):
    def row(zh, name, value, group=''):
        return dict(name=name if en else zh, value=value, group=group)

    if panel == 'network':
        return [row('有线', 'Wired', 'Connected – 1000 Mb/s' if en else '已连接 – 1000 Mb/s'),
                row('VPN', 'VPN', 'Not set up' if en else '未设置', 'VPN'),
                row('网络代理', 'Network Proxy', 'Off' if en else '关闭', 'Proxy')]
    return [row('设备名称', 'Device Name', 'ubuntu'),
            row('硬件型号', 'Hardware Model', 'Dell Inc. Latitude 5420', 'hardware'),
            row('内存', 'Memory', '16.0 GiB', 'hardware'),
            row('处理器', 'Processor', '11th Gen Intel® Core™ i5-1135G7 @ 2.40GHz × 8', 'hardware'),
            row('显卡', 'Graphics', 'Mesa Intel® Xe Graphics (TGL GT2)', 'hardware'),
            row('磁盘容量', 'Disk Capacity', '512.1 GB', 'hardware'),
            row('操作系统名称', 'OS Name', 'Ubuntu 22.04.5 LTS', 'system'),
            row('操作系统类型', 'OS Type', '64-bit' if en else '64 位', 'system'),
            row('GNOME 版本', 'GNOME Version', '42.9', 'system'),
            row('窗口系统', 'Windowing System', 'Wayland', 'system')]


def _scene(view, raw, req, en):
    if view == 'settings':
        data = fields(raw, view, time='', selected='', panel='about', settings=[])
        panel = req.panel or data['panel']
        if panel not in ('about', 'network'):
            raise ValueError('Ubuntu settings --panel must be about or network')
        rows = data['settings'] if 'settings' in raw else _settings(panel, en)
        return dict(time=data['time'], panel=panel, settings=_items(rows, 'settings', req.node or data['selected']))

    home = 'Home' if en else '主目录'
    if view == 'desktop':
        data = fields(raw, view, time='', selected='', files=[dict(name=home, type='home')])
    else:
        folders = ('Desktop', 'Documents', 'Downloads', 'Music', 'Pictures', 'Public', 'Templates', 'Videos') if en else (
            '公共的', '模板', '视频', '图片', '文档', '下载', '音乐', '桌面')
        data = fields(raw, view, time='', selected='', path=home, panel='icons',
                      files=[dict(name=name, type='folder') for name in folders])
        data['panel'] = req.panel or data['panel']
        if data['panel'] not in ('icons', 'list'):
            raise ValueError('Ubuntu files --panel must be icons or list')
        if not data['path'].strip():
            raise ValueError('files.path must be nonempty')
    selected = data.pop('selected')
    data['files'] = _items(data['files'], 'files', req.node or selected)
    return data


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    config = dict(view=view, frame=plan.frame, width=plan.width, locale=req.locale or 'zh-CN',
                  version='22.04', font=req.font, fontSize=plan.font_size, lineGap=plan.line_gap)
    if view == 'terminal':
        return config | _terminal(plan)
    raw = json.loads(plan.raw) if plan.raw.strip() else {}
    return config | _scene(view, raw, req, config['locale'] == 'en-US')
