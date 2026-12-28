"""Read the executable RAPID subset emitted by the RobotStudio 6.08 builder."""
import math
import re
from io import BytesIO
from zipfile import ZipFile

import station
from actions import points
from compile_plan import jobs, poses
from planning import AIR, COAT, GRIP, require


_FLAGS = re.ASCII | re.IGNORECASE | re.DOTALL
_ID = r'[a-z][a-z0-9_]*'
_SHARED_PORTS = {
    'pick': {'diPart':'diPart', 'doVac':'doVac', 'doDone':'doDone'},
    'spray': {'diPaint':'diPart', 'doSpray':'doSpray', 'doPaintDone':'doDone'},
}
_GRIP_PORTS = {s.split('.')[1]:s.split('.')[1] for pair in GRIP for s in pair if '.' in s}
_COAT_PORTS = {s.split('.')[1]:s.split('.')[1] for pair in COAT for s in pair if '.' in s}
_PORTS = {s.lower():s for ports in _SHARED_PORTS.values() for s in ports}
_PORTS.update({s.lower():s for s in _GRIP_PORTS})
_PORTS.update({s.lower():s for s in _COAT_PORTS})
_PORTS.update({s.split('.')[1].lower():s.split('.')[1] for pair in AIR for s in pair if '.' in s})
_LEGACY = {'pick': ('jPickClear','jPick','jPickClear','jClear{}','jPlace{}','jClear{}'),
           'spray': ('jClear','jStart','jEnd','jClear')}
_TARGETS = {s.lower():s for s in ('j','jPick','jPickClear','jClear','jPlace','jStart','jEnd')}


def _entries(z, names):
    """Follow the active configuration's references, ignoring unreferenced routines."""
    stations = [n for n in names if n.lower().endswith('.rsstn') or n == 'PIM.xml']
    require(len(stations) == 1, 'RAPID 需唯一工作站及仿真入口')
    if stations[0] == 'PIM.xml':
        data = station.read(z, 'PIM.xml', 48)
    else:
        with ZipFile(BytesIO(station.read(z, stations[0], 96))) as sub:
            require('PIM.xml' in station.scan(sub), '缺少仿真入口 PIM.xml')
            data = station.read(sub, 'PIM.xml', 48)
    doc = station.xml(data)
    items = doc.findall('Objects/*')
    objects = {obj.get('ID'):obj for obj in items}
    require(len(objects) == len(items), 'RAPID 仿真对象 ID 冲突')

    def val(obj, key, attr='Value'):
        fields = obj.findall(key)
        require(len(fields) == 1 and fields[0].get(attr), 'RAPID 仿真字段缺失或冲突 '+key)
        return fields[0].get(attr)

    roots = doc.findall('Objects/SimulationRoot')
    require(len(roots) == 1, 'RAPID 仿真配置缺失或冲突')
    active = objects.get(val(roots[0], 'ActiveConfiguration', 'ID'))
    require(active is not None and active.tag == 'SimulationConfiguration', 'RAPID 活动仿真配置缺失')
    vcs = doc.findall('Objects/IRC5Controller')
    labels = {val(o,'UniqueId'):val(o,'SystemPath').replace('\\','/').split('/')[-1].lower() for o in vcs}
    require(len(labels) == len(vcs) and '' not in labels, 'RAPID 控制器 ID 冲突')
    entries = {}
    for ref in active.findall('ControllerConfigurations/ObjectRef'):
        cfg = objects.get(ref.get('ID'))
        require(cfg is not None and cfg.tag == 'ControllerSimulationConfiguration'
                and val(cfg,'Parent','ID') == active.get('ID'), 'RAPID 控制器配置引用冲突')
        name = labels.get(val(cfg,'ControllerId'))
        require(name and name not in entries, 'RAPID 控制器缺失或冲突')
        require(val(cfg,'AutoStartProgram').lower() == 'true', name+' 未启用自动启动')
        entries[name] = {}
        for task_ref in cfg.findall('TaskConfigurations/ObjectRef'):
            task = objects.get(task_ref.get('ID'))
            require(task is not None and task.tag == 'TaskSimulationConfiguration'
                    and val(task,'Parent','ID') == cfg.get('ID'), name+' 任务配置引用冲突')
            key = val(task,'_taskName').lower()
            require(key not in entries[name] and val(task,'_active').lower() == 'true',
                    name+'/'+key+' 任务未启用或冲突')
            entries[name][key] = val(task,'_entryPoint')
    require(len(entries) == len(vcs), 'RAPID 控制器与仿真任务不符')
    return entries


def _section(text, name):
    rows = []
    active = seen = False
    for line in re.sub(r'\\[ \t]*\r?\n', ' ', text).splitlines():
        line = line.strip()
        if line == '#' or line.endswith(':'):
            active = line.upper() == name+':'
            require(not (active and seen), name+' 配置重复')
            seen |= active
        elif active and line and not line.startswith('#'):
            rows.append(line)
    require(rows, name+' 配置缺失')
    return rows


def _signals(text):
    signals = {}
    for line in _section(text, 'EIO_SIGNAL'):
        fields = {}
        for key, value in re.findall(r'-(\w+)\s+"([^"]*)"', line):
            key = key.lower()
            require(key not in fields, 'EIO 字段重复 '+line[:100])
            fields[key] = value
        port = fields.get('name','').lower()
        kind = fields.get('signaltype','').upper()
        require(re.fullmatch(r'(?:-\w+\s+"[^"]*"\s*)+', line) and re.fullmatch(_ID, port)
                and fields.keys() <= {'name','signaltype','access'} and fields.get('access','all').lower() == 'all'
                and kind in ('DI','DO'), 'EIO 未解析 '+line[:100])
        require(port not in signals, 'EIO 信号冲突 '+fields['name'])
        require(port not in _PORTS or port[:2].upper() == kind, 'EIO 类型错误 '+fields['name'])
        signals[port] = (_PORTS.get(port, fields['name']), kind)
    return signals


def _modules(info, files, tasks):
    # TASKn is a backup slot. Bind it to the name recorded in the manifest.
    loaded = {}
    slots = set()
    task = None
    for line in info.splitlines():
        line = line.strip().lower()
        if line.startswith('>>'):
            task = None
            if line.startswith('>>task'):
                header = re.fullmatch(r'>>(task[12]):\s*\((t_rob[12]),,\)', line)
                require(header and header[1] not in slots and header[2] not in loaded, '备份任务映射冲突 '+line)
                slot, task = header.groups()
                slots.add(slot)
                loaded[task] = []
        elif task and line:
            match = re.fullmatch(r'(progmod/[^/]+\.mod|sysmod/[^/]+\.sys)\s*@', line.replace('\\','/'))
            require(match, '未解析备份模块 '+line[:100])
            loaded[task].append('rapid/'+slot+'/'+match[1])
    require(loaded.keys() == tasks.keys() and 'task1' in slots and all(loaded.values()), '备份任务缺失或冲突')
    actual = [n for n in files if n.startswith('rapid/')]
    require(sorted(path for paths in loaded.values() for path in paths) == sorted(actual), 'RAPID 任务模块清单与备份不符')
    return loaded


_DECL = re.compile(rf'(?P<storage>VAR|PERS|CONST)\s+(?P<kind>{_ID})\s+(?P<name>{_ID})\s*'
                   r'(?::=(?P<value>[^;]+))?;\s*', _FLAGS)
_PROC = re.compile(rf'(LOCAL\s+)?PROC\s+(?P<name>{_ID})\s*\(([^()]*)\)(.*?)\bENDPROC\b\s*', _FLAGS)
_NUMBER = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:E[+-]?\d+)?'
_AXES = rf'\[\s*({_NUMBER}(?:\s*,\s*{_NUMBER}){{5}})\s*\]'
_JOINTTARGET = re.compile(rf'\s*\[\s*{_AXES}\s*,\s*{_AXES}\s*\]\s*', _FLAGS)
_VEC3 = rf'\[\s*({_NUMBER}(?:\s*,\s*{_NUMBER}){{2}})\s*\]'
_QUAT = rf'\[\s*({_NUMBER}(?:\s*,\s*{_NUMBER}){{3}})\s*\]'
_TOOL = re.compile(rf'\s*\[\s*TRUE\s*,\s*\[\s*{_VEC3}\s*,\s*{_QUAT}\s*\]\s*,\s*'
                   rf'\[\s*({_NUMBER})\s*,\s*{_VEC3}\s*,\s*{_QUAT}\s*,\s*'
                   rf'({_NUMBER}(?:\s*,\s*{_NUMBER}){{2}})\s*\]\s*\]\s*', _FLAGS)


def _tool_frame(name, storage, value):
    match = _TOOL.fullmatch(value or '')
    require(storage.lower()=='pers' and match, 'RAPID tooldata '+name+' 需手持工具、静态 TCP 与完整载荷声明')
    xyz, quat, mass, cog, axes, inertia = ([float(x) for x in group.split(',')] for group in match.groups())
    require(all(math.isfinite(x) for x in xyz+quat) and abs(math.hypot(*quat)-1)<1e-6,
            'RAPID tooldata '+name+' TCP 非有限值或四元数未归一')
    require(all(math.isfinite(x) for x in mass+cog+axes+inertia) and mass[0]>0 and
            min(inertia)>=0 and abs(math.hypot(*axes)-1)<1e-6, 'RAPID tooldata '+name+' 载荷字段无效')
    return dict(name=name, xyz_mm=xyz, quat=quat)


def _degrees(name, storage, value):
    match = _JOINTTARGET.fullmatch(value or '')
    require(storage.lower() in ('pers','const') and match, 'RAPID jointtarget '+name+' 需 PERS/CONST 六轴常量及六个外轴值')
    angles = [float(v) for v in match[1].split(',')]
    require(all(math.isfinite(v) for v in angles), 'RAPID jointtarget '+name+' 关节角非有限值')
    require(all(float(v) == 9e9 for v in match[2].split(',')), 'RAPID jointtarget '+name+' 仅支持未使用的外轴')
    return angles


def _source_map(source, clean, module, code, proc):
    """Record one-based ranges in the actual backup, including inactive IF arms."""
    inner=module[2]
    offset=len(clean)-len(clean.lstrip())+module.start(2)+len(inner)-len(inner.lstrip())
    lines=clean.splitlines()
    first=clean.count('\n',0,offset+proc.start())+1
    last=clean.count('\n',0,offset+proc.end(4))+1
    def span(start,end):
        line=lines[start-1]
        return [start,len(line)-len(line.lstrip())+1,end,len(lines[end-1].rstrip())]
    ranges=[span(first,last)]
    ranges.extend(span(i,i) for i in range(first+1,last) if lines[i-1].strip())
    waits=[]
    for branch in _GRIP_BRANCH.finditer(code,proc.start(4),proc.end(4)):
        def row(pos):
            return clean.count('\n',0,offset+pos)+1
        ranges.append(span(row(branch.start()),row(branch.start()+len(branch[0].rstrip())-1)))
        waits.append({branch[i].lower():row(branch.start(i+1)) for i in (2,4)})
    source.update(module=module[1],routine=proc['name'],ranges=ranges,waits=waits,
                  unrolled=_FOR.search(proc[4]) is None)
    pulses=[clean.count('\n',0,offset+m.start(1))+1 for m in _FLOW.finditer(code,proc.start(4),proc.end(4))]
    if pulses:
        source['flow_lines']=pulses


def _entry(modules, entry, source=None):
    body = None
    symbols = {}
    joints = {}
    tools = {}
    for path, text in modules:
        # Mask strings before interpreting comments or looking for procedure boundaries.
        clean = re.sub(r'"[^"\r\n]*"|![^\r\n]*', lambda m: '""' if m[0][0] == '"' else '', text)
        module = re.fullmatch(rf'MODULE\s+({_ID})\b(?:\s*\(\s*SYSMODULE\s*\))?(.*)\bENDMODULE', clean.strip(), _FLAGS)
        require(module and module[1].lower() == path.split('/')[-1][:-4], 'RAPID 未解析模块 '+path)
        code = module[2].strip()
        pos = 0
        while pos < len(code):
            decl = _DECL.match(code, pos)
            match = decl or _PROC.match(code, pos)
            require(match, 'RAPID 未解析声明 '+code[pos:pos+100])
            name = match['name'].lower()
            require(name not in symbols, 'RAPID 重名冲突 '+name)
            symbols[name] = decl['kind'].lower() if decl else 'proc'
            if decl and symbols[name] == 'jointtarget':
                joints[name] = decl['storage'], decl['value']
            elif decl and symbols[name] == 'tooldata':
                tools[name] = decl['storage'], decl['value']
            elif not decl:
                require(not re.search(r'\b(?:PROC|MODULE|ENDMODULE)\b', match[4], _FLAGS), 'RAPID 过程边界冲突 '+name)
                if name == entry.lower():
                    require('/progmod/' in path and not match[1] and not match[3].strip(), 'RAPID 入口需全局无参过程')
                    body = match[4].strip()
                    if source is not None:
                        _source_map(source,clean,module,code,match)
            pos = match.end()
    require(body, 'RAPID 入口缺失或为空 '+entry)
    return body, symbols, joints, tools


_SECONDS = r'([0-9]{1,10}(?:\.[0-9]{1,3}0*)?|\.[0-9]{1,3}0*)'
_FLOW = re.compile(rf'SetDO\s+do(?:Pick|Spray)Flow\s*,\s*1\s*;\s*(WaitTime)\s+{_SECONDS}\s*;',_FLAGS)
_SIGNAL = re.compile(rf'(WaitDI|SetDO)\s+({_ID})\s*,\s*([01])(?:\s*\\MaxTime\s*:=\s*{_SECONDS})?', _FLAGS)
_DELAY = re.compile(rf'WaitTime\s+{_SECONDS}', _FLAGS)
_MOVE = re.compile(rf'(?:MoveAbsJ\s+({_ID})|MoveL\s+CalcRobT\s*\(\s*({_ID})\s*,\s*({_ID})\s*\))'
                   rf'\s*,\s*v([1-9][0-9]{{0,8}})\s*,\s*fine\s*,\s*({_ID})', _FLAGS)
_FOR = re.compile(rf'FOR\s+({_ID})\s+FROM\s+([0-9]{{1,9}})\s+TO\s+([0-9]{{1,9}})\s+DO\b\s*', _FLAGS)
_END = re.compile(r'ENDFOR\b\s*', _FLAGS)
# The only accepted IF has two complete output pulses. The falling edge must
# address the same DO, including in the arm that a particular part didn't use.
_GRIP_BRANCH = re.compile(
    rf'IF\s+({_ID})\s*=\s*1\s+THEN\s+'
    rf'SetDO\s+({_ID})\s*,\s*1\s*;\s*WaitTime\s+{_SECONDS}\s*;\s*SetDO\s+\2\s*,\s*0\s*;\s*'
    rf'ELSE\s+SetDO\s+({_ID})\s*,\s*1\s*;\s*WaitTime\s+{_SECONDS}\s*;\s*SetDO\s+\4\s*,\s*0\s*;\s*'
    r'ENDIF\b\s*', _FLAGS)
_LIMIT = 50000


def _milliseconds(text):
    whole, _, fraction = text.partition('.')
    return int(whole or 0)*1000 + int((fraction+'000')[:3])


def _target(name):
    base = name.rstrip('0123456789')
    return _TARGETS.get(base.lower(), base)+name[len(base):]


def _instruction(text, signals, symbols):
    if m := _SIGNAL.fullmatch(text):
        op, kind = ('wait','DI') if m[1].lower() == 'waitdi' else ('set','DO')
        port = signals.get(m[2].lower())
        require(port and port[1] == kind, 'EIO 缺少或类型错误 '+m[2]+' '+kind)
        require(not m[4] or op == 'wait', '未解析 SetDO 参数 '+text)
        return [op, port[0], int(m[3])] + ([_milliseconds(m[4])] if m[4] else [])
    if m := _DELAY.fullmatch(text):
        return ['delay', _milliseconds(m[1])]
    if m := _MOVE.fullmatch(text):
        target, tool = m[1] or m[2], m[5].lower()
        require(symbols.get(target.lower()) == 'jointtarget', '未解析运动目标 '+target)
        require(symbols.get(tool) == 'tooldata' and (not m[3] or m[3].lower() == tool), '运动工具冲突 '+text)
        require('v'+m[4] not in symbols and 'fine' not in symbols, 'RAPID 速度或转弯区定义冲突 '+text)
        return ['joint' if m[1] else 'linear', _target(target), int(m[4]), tool]
    raise ValueError('RAPID 未解析指令 '+text[:100])


def _expand(body, signals, symbols):
    actions, loops = [], []
    pos = 0
    while pos < len(body):
        if m := _FOR.match(body, pos):
            var = m[1].lower()
            require(var not in signals and var not in symbols and not re.fullmatch(r'v\d+|fine', var), 'FOR 标识符冲突 '+var)
            count = int(m[3])-int(m[2])+1
            require(0 < count <= _LIMIT and len(loops) < 32, '未支持的 FOR 范围或嵌套深度')
            loops.append((len(actions), count))
            pos = m.end()
        elif m := _GRIP_BRANCH.match(body, pos):
            pins=[]
            for key,kind in ((1,'DI'), (2,'DO'), (4,'DO')):
                port=signals.get(m[key].lower())
                require(port and port[1]==kind, '条件分支 EIO 端口错误 '+m[key])
                pins.append(port[0])
            kind='coat_branch' if pins[0]=='diCoated' else 'grip_branch'
            ports=_COAT_PORTS if kind=='coat_branch' else _GRIP_PORTS
            require(len(actions)<_LIMIT and len(set(pins))==3 and set(pins)<=ports.keys(),
                    '条件分支端口错误、重复输出或指令超限')
            actions.append([kind,pins[0],pins[1],_milliseconds(m[3]),pins[2],_milliseconds(m[5])])
            pos=m.end()
        elif m := _END.match(body, pos):
            require(loops, '多余 ENDFOR')
            start, count = loops.pop()
            block = actions[start:]
            require(block and start+len(block)*count <= _LIMIT, 'FOR 为空或展开超限')
            actions.extend(step.copy() for _ in range(count-1) for step in block)
            pos = m.end()
        else:
            end = body.find(';', pos)
            require(end >= 0, 'RAPID 未解析指令 '+body[pos:pos+100])
            require(len(actions) < _LIMIT, 'RAPID 指令超限')
            actions.append(_instruction(body[pos:end].strip(), signals, symbols))
            pos = end+1
            while pos < len(body) and body[pos].isspace():
                pos += 1
    require(not loops, '缺少 ENDFOR')
    return actions


def _motion_tasks(text, tasks):
    motion = {}
    group = rf'-UseMechanicalUnitGroup\s+"({_ID})"'
    for row in _section(text, 'CAB_TASKS'):
        # 6.08 emits the group before -MotionTask. Require exactly one flag in either ordering.
        match = re.fullmatch(r'-Name\s+"(T_ROB[12])"\s+-Type\s+"NORMAL"\s+'
                             rf'(?:{group}\s+-MotionTask|-MotionTask(?:\s+{group})?)', row, _FLAGS)
        require(match, 'SYS.cfg 未解析运动任务 '+row[:100])
        task = match[1].lower()
        require(task not in motion, 'SYS.cfg 运动任务重复 '+task)
        motion[task] = (match[2] or match[3] or '').lower()
    require(motion.keys() == tasks.keys(), 'SYS.cfg 运动任务不符')
    if len(tasks) == 1:
        require(not any(motion.values()), 'SYS.cfg 单任务不应绑定机械单元组')
        return

    refs = set(motion.values())
    require('' not in refs and len(refs) == 2, 'SYS.cfg 机械单元组缺失或冲突')
    groups = {}
    for row in _section(text, 'MECHANICAL_UNIT_GROUP'):
        match = re.fullmatch(rf'-Name\s+"({_ID})"\s+-Robot\s+"({_ID})"\s+-UseMotionPlanner\s+"({_ID})"', row, _FLAGS)
        require(match, 'SYS.cfg 未解析机械单元组 '+row[:100])
        name, robot, planner = (field.lower() for field in match.groups())
        require(name not in groups, 'SYS.cfg 机械单元组重复 '+name)
        groups[name] = (robot, planner)
    require(groups.keys() == refs, 'SYS.cfg 机械单元组声明与任务引用不符')
    for task, name in motion.items():
        index = task[-1]
        require(groups[name] == ('rob_'+index, 'motion_planner_'+index),
                'SYS.cfg '+task+' 机械单元组 '+name+' 的机器人或运动规划器不符')


def _read_controller(z, files, name, tasks):
    def data(path):
        require(path in files, '缺少备份 '+path)
        return station.read(z, files[path])

    def text(path):
        return data(path).decode('latin1')

    labels = station.xml(data('system.xml')).findall('SystemName')
    require(len(labels) == 1 and (labels[0].text or '').lower() == name, 'system.xml 控制器名冲突')
    _motion_tasks(text('syspar/sys.cfg'), tasks)
    signals = _signals(text('syspar/eio.cfg'))
    loaded = _modules(text('backinfo/backinfo.txt'), files, tasks)
    return signals, loaded


def _read_task(modules, signals, entry, ports, read_tools, source=None):
    body, symbols, joints, tools = _entry(modules, entry, source)
    require(signals.keys().isdisjoint(symbols), 'EIO 与 RAPID 标识符冲突 '+str(signals.keys() & symbols.keys()))
    actions = _expand(body, signals, symbols)
    used = {step.pop() for step in actions if step[0] in ('joint','linear')}
    frame = None
    if read_tools:
        require(len(used)==1, 'RAPID 每项运动任务需绑定同一工具')
        name = used.pop()
        frame = _tool_frame(name, *tools[name])
    if ports:
        # Validate physical ownership before mapping both tasks to the same logical names.
        for port in ports:
            require(port.lower() in signals, 'EIO 缺少任务端口 '+port)
        for step in actions:
            if step[0] in ('wait','set'):
                require(step[1] in ports, 'EIO 非本任务端口 '+step[1])
                step[1] = ports[step[1]]
            if step[0] in ('grip_branch','coat_branch'):
                require(all(step[i] in ports for i in (1,2,4)), 'EIO 非本任务条件分支')
    refs = {step[1].lower():step[1] for step in actions if step[0] in ('joint','linear')}
    return actions, {ref:_degrees(ref, *joints[key]) for key, ref in refs.items()}, frame


def _label(c):
    return f"{c['name']}/{c['task']}/{c['entry']}"


def _read_programs(p, package, read_tools=False, sources=None):
    controllers = p['controllers']
    require(set(controllers) in ({'pick'}, {'pick','spray'}), '控制器角色冲突')
    shared = 'spray' in controllers and controllers['pick']['name'].lower() == controllers['spray']['name'].lower()
    if shared:
        require(controllers['pick']['entry'].lower() != controllers['spray']['entry'].lower(), '共享控制器入口重名')
    groups = {}
    for role, c in controllers.items():
        task = c['task'].lower()
        require(task == ('t_rob2' if shared and role == 'spray' else 't_rob1'), _label(c)+' 运动任务与角色不符')
        groups.setdefault(c['name'].lower(), {})[task] = role
    programs, targets, tools = {}, {}, {}
    with ZipFile(package) as z:
        members = station.scan(z)
        entries = _entries(z, members)
        backups = {}
        for member in members:
            parts = member.lower().split('/', 2)
            if len(parts) == 3 and parts[0] == 'backups' and not member.endswith('/'):
                backups.setdefault(parts[1], {})[parts[2]] = member
        require(groups.keys() == entries.keys() == backups.keys(), 'RAPID 控制器、任务或备份不匹配')
        for name, tasks in groups.items():
            require(tasks.keys() == entries[name].keys(), name+' RAPID 仿真任务不匹配')
            files = backups[name]
            try:
                signals, loaded = _read_controller(z, files, name, tasks)
            except ValueError as exc:
                labels = ', '.join(_label(controllers[role]) for role in tasks.values())
                raise ValueError(labels+' '+str(exc)) from exc
            for task, role in tasks.items():
                c = controllers[role]
                entry = entries[name][task]
                require(entry.lower() == c['entry'].lower(), _label(c)+' 仿真入口不符')
                modules = ((path, station.read(z, files[path]).decode('latin1')) for path in loaded[task])
                try:
                    ports = _SHARED_PORTS[role] if shared else None
                    if shared and role=='pick' and 'grip_check' in p.get('process',{}):
                        ports = {**ports,**_GRIP_PORTS}
                    if shared and role=='pick' and 'coat_check' in p.get('process',{}):
                        ports = {**ports,**_COAT_PORTS}
                    if shared and 'dispatch' in p.get('process',{}):
                        pins=(s.split('.')[1] for pair in AIR for s in pair if s.startswith(role+'.'))
                        ports={**ports,**{s:s for s in pins}}
                    source=sources.setdefault(c['name']+'/'+c['task'],{}) if sources is not None else None
                    programs[role], targets[role], tools[role] = _read_task(modules, signals, entry, ports, read_tools,source)
                except ValueError as exc:
                    raise ValueError(_label(c)+' '+str(exc)) from exc
    return programs, targets, tools


def read_programs(p, package):
    """Return only actions actually present in each configured controller's entry."""
    return _read_programs(p, package)[0]


def read_targets(p, package):
    """Return referenced jointtarget names and six robot angles in degrees per role."""
    return _read_programs(p, package)[1]


def _check_targets(p, role, targets, numbered):
    # The current builder interns identical XYZs as one jN. Older programs named
    # each slot's clearance separately, even for stacked slots in the same column.
    clear = {}
    if not numbered and role == 'pick' and 'process' in p:
        world = poses(p)
        clear = {f'jClear{i}':points(p, world, tray, slot)['slot_clear']
                 for i, (tray, slot, _) in enumerate(jobs(p), 1)}
    seen = {}
    for name, angles in targets.items():
        first = seen.setdefault(tuple(angles), name)
        require(name == first or (name in clear and clear[name] == clear.get(first)),
                f"{_label(p['controllers'][role])} RAPID 不同目标 {first} 与 {name} 的关节角相同")


def _fold(action):
    return [v.lower() if isinstance(v, str) else v for v in action]


def verify_programs(p, package, expected, *, include_targets=False, include_tools=False, sources=None):
    """Check every operand in order. Only the old builder's positional names alias jN."""
    actual, targets, tools = _read_programs(p, package, include_tools,sources)
    require(actual.keys() == expected.keys(), 'RAPID 任务集合不符')
    for role, steps in actual.items():
        wanted = expected[role]
        aliases = _LEGACY[role]
        numbered = any(s[0] in ('joint','linear') and re.fullmatch(r'j\d+', s[1], _FLAGS) for s in steps)
        moves = 0
        for i in range(max(len(steps), len(wanted))):
            raw = steps[i] if i < len(steps) else []
            goal = wanted[i] if i < len(wanted) else []
            got, want = _fold(raw), _fold(goal)
            if got and got[0] in ('joint','linear'):
                cycle, pos = divmod(moves, len(aliases))
                if (not numbered and raw[1] == aliases[pos].format(cycle+1) and len(want) == 3
                        and want[0] == got[0] and re.fullmatch(r'j[1-9]\d*', want[1])):
                    got[1] = want[1]
                moves += 1
            if got != want:
                raise ValueError(f"{_label(p['controllers'][role])} RAPID 第 {i+1} 步不符，预期 {goal}，实际 {raw}")
        _check_targets(p, role, targets[role], numbered)
    if include_tools:
        return actual, targets, tools
    return (actual, targets) if include_targets else actual
