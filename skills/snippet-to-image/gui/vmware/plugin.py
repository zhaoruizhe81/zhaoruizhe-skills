"""Static Workstation views. Only explicit logs, scenes and local screen images are read."""
import json
from pathlib import PureWindowsPath

from scripts.content.scene import IMAGE_MIMES, fields, local_image, strings
from scripts.content.source import prepare_text
from scripts.prompts import make_prompt
from scripts.apps.registry import TABS, WORKBENCH, Template, ViewSpec
from .options import DEVICES


_STATES = ('off', 'running', 'suspended')
_NETWORKS = {'nat': 'NAT', 'bridged': '桥接模式', 'host-only': '仅主机模式', 'custom': '自定义'}
_GUESTS = {'linux': 'Ubuntu 64 位', 'windows': 'Windows 11 x64', 'macos': 'macOS'}


def is_screen(path):
    return bool(path and path.suffix.lower() in IMAGE_MIMES)


def _inherit(inherited, defaults, item):
    if item.get('active_tab') is not None or 'tabs' in item:
        inherited.pop('vm_name', None)
    if item.get('vm_name') is not None or 'tabs' in item:
        inherited.pop('active_tab', None)
    source = inherited.get('input')
    if source and source.suffix.lower() == '.json':
        return  # Only a scene can describe both the machine and its screen.
    view = item.get('view', inherited.get('view')) or 'console'
    if defaults.get('preset') in ('vm', 'vmware') and view != (defaults.get('view') or 'console'):
        inherited.pop('text', None)
        inherited.pop('input', None)


def _rules(view, values):
    path = values.get('input')
    if view != 'console' or is_screen(path):
        yield ('ansi', 'decode_escapes', 'os', 'command', 'rows', 'box'), 'requires a VMware console log'
    elif path and path.suffix.lower() == '.json':
        yield ('decode_escapes',), 'conflicts with structured JSON'


def register(registry):
    template = Template('VMware Workstation', 'vmware', 'renderVMware', configuration,
                        lambda req: (880, 14) if req.view == 'settings' else (1280, 16), min_width=480)
    for view, frames, options in (
        ('summary', WORKBENCH, (*TABS, 'vm_name')),
        ('console', WORKBENCH, (*TABS, 'vm_name', 'rows', 'box')),
        ('settings', ('session', 'none', 'workspace'), ('width', 'vm_device')),
    ):
        registry.add(ViewSpec('vmware', view, template, frames, options, prompt=view == 'console',
                              allow_empty=True, external_tabs=True, rules=_rules, validate=validate, binary=is_screen,
                              modes=('ansi',) if view == 'console' else (),
                              assets=('screen',) if view != 'settings' else ()))
    registry.application('vmware', aliases=('vm',), default='console', inherit=_inherit)


def _terminal_options(req):
    return req.command is not None or req.ansi or req.os or req.decode_escapes or req.rows is not None or req.box


def validate(req, view):
    if req.lexer or req.sql_file or req.plain_text:
        raise ValueError('VMware accepts a console log, scene JSON or local screen image')
    if req.input and req.input.suffix.lower() in ('.vmx', '.vmdk', '.vmsn', '.vmem', '.iso', '.ova', '.ovf'):
        raise ValueError('VMware renders static views only. Supply a JSON scene, log or screen image')
    if is_screen(req.input) and view == 'settings':
        raise ValueError('VMware settings require a device or JSON, not a screen image')
    if (view != 'console' or is_screen(req.input)) and _terminal_options(req):
        raise ValueError('terminal options require a VMware console log')
    if req.input and req.input.suffix.lower() == '.json' and req.decode_escapes:
        raise ValueError('--decode-escapes conflicts with structured JSON')
    if req.rows is not None and not 1 <= req.rows <= 512:
        raise ValueError('--rows must be between 1 and 512')
    if any(not spec.strip() for spec in req.box):
        raise ValueError('expected a nonempty box selector')


def _name(name):
    if not name.strip() or not name.isprintable():
        raise ValueError('VM names must be printable and nonempty')
    return name.strip()


def _machines(data, req, view, system):
    library = {}
    for index, entry in enumerate(data['library'], 1):
        row = fields({'name': entry} if isinstance(entry, str) else entry,
                     f'library[{index}]', name='', state='off')
        key = _name(row['name'])
        if key in library or row['state'] not in _STATES:
            raise ValueError('library requires unique names with state off, running or suspended')
        library[key] = dict(name=key, state=row['state'])

    tabs = req.tabs.split(',') if req.tabs is not None else data['tabs']
    strings(tabs, 'tabs')
    tabs = [_name(tab) for tab in tabs]
    if len(set(tabs)) != len(tabs):
        raise ValueError('VMware tabs must have unique names')
    if req.active_tab is not None and not 1 <= req.active_tab <= (len(tabs) or 1):
        raise ValueError('--active-tab is outside the VMware tab list')
    if req.active_tab is not None and tabs:
        name = tabs[req.active_tab - 1]
        if req.vm_name is not None and _name(req.vm_name) != name:
            raise ValueError('--vm-name and --active-tab must identify the same machine')
    elif req.vm_name is not None or data['name']:
        name = _name(req.vm_name if req.vm_name is not None else data['name'])
    else:
        name = tabs[0] if tabs else next(iter(library), _GUESTS[system or 'linux'])
    if name not in tabs:
        tabs.append(name)
    for tab in tabs:
        library.setdefault(tab, dict(name=tab, state='off'))
    state = data['state'] or ('running' if view == 'console' else library[name]['state'])
    if state not in _STATES or (view == 'console' and state != 'running'):
        raise ValueError('state must be off, suspended or running. Console requires running')
    library[name]['state'] = state
    return dict(name=name, library=list(library.values()), tabs=[library[t] for t in tabs], state=state)


def _hardware(data, name, state, device):
    memory, cpu, cores, disk = (data[k] for k in ('memory_mb', 'processors', 'cores', 'disk_gb'))
    if min(memory, cpu, cores, disk) < 1:
        raise ValueError('memory_mb, processors, cores and disk_gb must be positive integers')
    if memory % 4:
        raise ValueError('memory_mb must be a multiple of 4 MB')
    if device not in DEVICES:
        raise ValueError('device must be one of ' + ', '.join(DEVICES))
    net, vmnet = data['network'], data['vmnet']
    if net not in _NETWORKS or (net == 'custom' and not vmnet.strip()):
        raise ValueError('network must be nat, bridged, host-only or custom with a vmnet name')
    path = data['config_path'] or str(PureWindowsPath('D:/Virtual Machines', name, name + '.vmx'))
    disk_path = data['disk_path'] or str(PureWindowsPath(path).with_suffix('.vmdk'))
    devices = [
        ('memory', '内存', f'{memory / 1024:.1f} GB' if memory % 1024 == 0 else f'{memory} MB'),
        ('cpu', '处理器', str(cpu * cores)), ('disk', '硬盘 (SCSI)', f'{disk} GB'),
        ('cdrom', 'CD/DVD (SATA)', '正在使用文件 ' + data['iso'] if data['iso'] else '自动检测'),
        ('network', '网络适配器', f'自定义 ({vmnet})' if net == 'custom' else _NETWORKS[net]),
        ('usb', 'USB 控制器', '存在'), ('sound', '声卡', '自动检测'), ('display', '显示', '自动检测')]
    if data['floppy']:
        devices.insert(4, ('floppy', '软盘', '正在使用文件 ' + data['floppy']))
    if data['iso2']:
        devices.insert(3, ('cdrom2', 'CD/DVD 2 (SATA)', '正在使用文件 ' + data['iso2']))
    return dict(devices=[dict(id=key, label=title, value=value) for key, title, value in devices],
                device=device, memory=memory, processors=cpu, cores=cores, disk=disk,
                diskPath=disk_path, path=path, network=net, vmnet=vmnet, iso=data['iso'],
                connected=state == 'running' and data['connected'], connectAtPowerOn=data['connect_at_power_on'],
                virtualize=data['virtualize'], description=data['description'], ip=data['ip'],
                compatibility=data['compatibility'])


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    path = req.input.expanduser() if req.input else None
    base = path.parent if path else req.base
    direct = path if is_screen(path) else None
    if direct:
        raw = {}
    elif path and path.suffix.lower() == '.json':
        raw = json.loads(plan.raw)
    elif view == 'console':
        raw = {'text': plan.raw}
    else:
        raw = {'device' if view == 'settings' else 'name': plan.raw.strip()} if plan.raw.strip() else {}
    data = fields(raw, 'vmware', name='', library=[], tabs=[], state='', description='', config_path='',
                  compatibility='Workstation 17.5 或更高版本虚拟机', ip='', memory_mb=4096, processors=1,
                  cores=4, disk_gb=60, disk_path='', network='nat', vmnet='VMnet2', iso='', connected=True,
                  connect_at_power_on=True, virtualize=False, device='memory', screen='', text='',
                  desktop='', time='', terminal_title='', iso2='', floppy='', show_library=True, annotate_start=False)
    info = _machines(data, req, view, plan.system)
    hardware = _hardware(data, info['name'], info['state'], req.vm_device or data['device'])
    if data['annotate_start'] and view == 'summary' and info['state'] != 'off':
        raise ValueError('annotate_start requires a powered-off machine')
    source = direct or data['screen']
    if source and view == 'console' and (data['text'] or _terminal_options(req) or data['desktop']):
        raise ValueError('choose a screen image or a VMware console log, not both')
    if data['desktop'] not in ('', 'ubuntu') or (data['desktop'] and plan.system not in (None, 'linux')):
        raise ValueError('desktop supports ubuntu with a Linux console')
    if (data['time'] or data['terminal_title']) and not data['desktop']:
        raise ValueError('time and terminal_title require an Ubuntu desktop')
    screen = local_image(source, base, 'screen') if source and view != 'settings' else ''
    text = prepare_text(data['text'], ansi=True, decode=req.decode_escapes)
    if req.command is not None:
        prompt = make_prompt(plan.system, req.shell, req.username, req.hostname, req.cwd, req.command, 'vmware')
        text = prompt + ('\n' + text if text else '')
    return dict(**info, **hardware, view=view, frame=plan.frame, width=plan.width, font=req.font,
                fontSize=plan.font_size, lineGap=plan.line_gap, tabSize=req.tab_size, screen=screen,
                rows=req.rows, boxes=list(req.box), text=text, desktop=data['desktop'], time=data['time'],
                terminalTitle=data['terminal_title'], showLibrary=data['show_library'],
                annotateStart=data['annotate_start'])
