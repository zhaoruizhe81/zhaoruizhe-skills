"""Replay measured RobotStudio joint, part, flange and I/O samples against the source program."""

import json
import math
import uuid
from pathlib import PureWindowsPath

import numpy as np
from evidence import started_at
from planning import load, require

from . import assembly_audit
from .assembly import pose
from .project import file_digest, sha


def required_files(folder, mode):
    return [
        folder / name
        for name in (mode + '.json', mode + '.manifest.json', 'stage.json', 'launch.json', 'build.log')
    ]


def snapshot(path, mode):
    require(path.name == mode + '.json', '采集文件名与运行阶段不符')
    result = {}
    for item in required_files(path.parent, mode):
        name = item.name
        require(item.is_file() and not item.is_symlink(), f'缺少原始采集文件 {name}')
        result[name] = file_digest(item)
    return result


def _session(path, mode, files, data, name, plan, meta):
    folder = path.parent
    m = load(folder / (mode + '.manifest.json'))
    launch = load(folder / 'launch.json')
    source = load(folder / 'stage.json')
    require(
        str(uuid.UUID(m['run'])) == m['run'] and type(m['pid']) is int and m['pid'] > 0, '无效运行身份'
    )
    started_at(m['started'])
    expected = dict(
        mode=mode,
        run=m['run'],
        plan=plan,
        recipe=meta['recipe'],
        package=meta['package'],
        component=meta['component'],
    )
    require(
        all(data[k] == m[k] == v for k, v in expected.items()),
        '原生证据未绑定本次运行、规划、配方或候选包',
    )
    if mode == 'first':
        expected.update(package='', component='')
    require(source == expected and launch['stage'] == files['stage.json'], '启动目录与建站清单不匹配')
    require(
        all(launch[k] == m[k] for k in ('mode', 'run', 'pid', 'started'))
        and PureWindowsPath(launch['exe']).name.lower() == 'robotstudio.exe',
        '启动进程不匹配',
    )
    require(m['trace'] == files[path.name] and m['log'] == files['build.log'], '原始记录或日志摘要不符')
    wd = PureWindowsPath(m['workspace'])
    require(wd.is_absolute() and '..' not in wd.parts, '原生工作区路径不符')
    log = (folder / 'build.log').read_text(encoding='utf-8-sig').splitlines()
    header = f'Session mode={mode} run={m["run"]} pid={m["pid"]} started={m["started"]} workspace={wd}'
    require(
        log.count(header) == 1 and sum(s.startswith('Session mode=') for s in log) == 1,
        '日志与目标进程不符',
    )
    if mode == 'first':
        require(
            m['destination'] == '' and f'Packed {wd / "Output" / (name + ".rspag")}' in log,
            '缺少原站打包记录',
        )
    else:
        dest = wd / 'Reopened'
        require(
            PureWindowsPath(m['destination']) == dest
            and f'Unpacking {wd / "candidate.rspag"} in {dest}' in log,
            '独立解包路径或来源不符',
        )
        require(
            f'Active unpacked station {dest / "Stations" / (name + ".rsstn")} component={m["component"]}'
            in log,
            '缺少解包站与内嵌工艺组件记录',
        )
    require(
        data['ok'] is True and data['error'] is None and not any(s.startswith('FAILED') for s in log),
        str(data.get('error') or '原生执行失败'),
    )
    require(log[-1] == f'Recorded {mode} frames={len(data["frames"])} ok=True', '未记录原生仿真结束')
    selections = [s for s in log if s.strip().startswith('Component selection')]
    if 'choice' in data:
        selection = {k: data['choice'][k] for k in ('input', 'tick', 'high')}
        raw = json.dumps(selection, separators=(',', ':'))
        require(
            selections == [f'Component selection={raw} frame={selection["tick"]}']
            and log[-2] == selections[0],
            '原生分支日志缺失、重复或与实际锁存不符',
        )
    else:
        require(not selections, '未规划选择时出现原生分支日志')
    return {
        k: m[k]
        for k in ('mode', 'run', 'pid', 'started', 'workspace', 'destination', 'package', 'component')
    }


def _number(v):
    return type(v) in (int, float) and math.isfinite(v)


def _vector(v, n, label):
    require(
        isinstance(v, list) and len(v) == n and all(_number(x) for x in v), label + ' 缺值或含非数字'
    )
    return np.asarray(v, dtype=float)


def _frames(a, p, reference, data, task=None):
    require(data['name'] == p['name'] and data['names'] == a.names, '站名或原生关节顺序不符')
    choice = p.get('native_choice')
    if choice:
        high = data['mode'] == 'first'
        selected = data.get('choice', {})
        require(
            selected == dict(choice, high=high)
            and selected['high'] is high
            and type(selected['tick']) is int,
            '组件没有在指定帧按实际输入锁存分支',
        )
        reference = reference['alternate'] if high else reference
        port = choice['input']
    else:
        require('choice' not in data, '出现未规划的输入决策')
    kinds = [row['joint'] for row in a.spec['links'] if row['joint'] != 'fixed']
    require(data['types'] == kinds and len(data['limits']) == len(a.limits), '原生关节类型或数量不符')
    for i, (pair, limits) in enumerate(zip(data['limits'], a.limits)):
        require(max(abs(_vector(pair, 2, '关节限位') - limits)) <= 1e-9, f'{a.names[i]} 原生限位不符')
    require(len(data['frames']) == len(reference['frames']), '原生采集不完整或多出控制帧')
    frames = []
    peaks = dict(q=0.0, links=0.0, tools=0.0, clock_ms=0.0)
    guards = 0
    for i, (row, ref) in enumerate(zip(data['frames'], reference['frames'])):
        label = f'原生帧 {i}'
        require(
            type(row['index']) is int and row['index'] == i and _number(row['ms']),
            label + ' 序号或时钟异常',
        )
        skew = abs(row['ms'] - 1000 * ref['t'])
        require(skew <= 1e-6, label + ' 原生时钟与控制节拍不符')
        peaks['clock_ms'] = max(peaks['clock_ms'], skew)
        q = _vector(row['q'], len(a.names), label + ' 关节')
        delta = float(max(abs(q - ref['q'])))
        require(delta <= 1e-8, label + ' 实测关节偏离控制目标')
        peaks['q'] = max(peaks['q'], delta)
        expected_outputs = ref['signals'].copy()
        if choice:
            expected_outputs.pop(port)
            expected_input = i > 0 and (high or i < choice['tick'] - 1)
            require(
                set(row['inputs']) == {port} and row['inputs'][port] is expected_input,
                label + ' 输入波形或锁存时刻不符',
            )
        require(
            row['signals'] == expected_outputs and all(type(v) is bool for v in row['signals'].values()),
            label + ' 信号电平或集合不符',
        )
        tools = {}
        for kind, expected in zip(('links', 'tools'), a.fk(q)):
            require(row[kind].keys() == expected.keys(), label + ' 缺失或多出原生部件 ' + kind)
            for key, world in expected.items():
                measured = _vector(row[kind][key], 16, label + ' ' + key).reshape(4, 4)
                error = float(np.max(abs(measured - world)))
                require(error <= 1e-8, f'{label} {key} 世界变换偏离正解 {error:.8g}')
                peaks[kind] = max(peaks[kind], error)
                if kind == 'tools':
                    tools[key] = pose(measured)
        require(len(row['guards']) == len(ref['guards']), label + ' 联锁读数缺失')
        for reading, expected in zip(row['guards'], ref['guards']):
            require(
                type(reading['joint']) is int
                and all(_number(reading[k]) and reading[k] == v for k, v in expected.items()),
                label + ' 联锁设置变化',
            )
            require(
                reading['ok'] is True
                and _number(reading['ms'])
                and _number(reading['actual'])
                and abs(reading['ms'] - row['ms'] - 1000 * p['dt']) <= 1e-6
                and abs(reading['actual'] - q[reading['joint']]) <= 1e-8
                and abs(reading['actual'] - reading['value']) <= reading['tolerance'],
                label + ' 联锁未按时实测到位',
            )
            guards += 1
        frames.append(
            dict(
                t=row['ms'] / 1000,
                q=q.tolist(),
                signals={**row['signals'], **row['inputs']} if choice else row['signals'],
                tools=tools,
                guards=row['guards'],
            )
        )
    # The program supplies event boundaries and criteria. Only measured states feed the checks.
    measured = dict(reference, frames=frames)
    result = assembly_audit.inspect(a, p, measured)
    if choice:
        result['choice'] = data['choice']
    if task is not None:
        from .synthesis import independent as judge

        result['task'] = judge(task, measured, p)
        if not result['task']['ok']:
            result.update(ok=False, first_unmet=result['task']['first_unmet'])
    return dict(result, peaks=peaks, guard_samples=guards)


def accept(a, p, tr, source, meta, trace_path, mode=None, *, task=None):
    try:
        data = load(trace_path)
        mode = mode or data['mode']
        require(mode in ('first', 'reopened') and data['mode'] == mode, '运行阶段错误')
        files = snapshot(trace_path, mode)
        require(load(trace_path) == data, '读取中轨迹变化')
        session = _session(trace_path, mode, files, data, p['name'], sha(source), meta)
        result = _frames(a, p, tr, data, task)
        require(files == snapshot(trace_path, mode), '复验期间原始证据变化')
        return dict(result, session=session, files=files)
    except (KeyError, ValueError, IndexError, TypeError, AttributeError, OSError, OverflowError) as exc:
        return dict(ok=False, first_unmet=dict(mode=mode, reason=str(exc)))


def independent(first, second):
    require(first['mode'] == 'first' and second['mode'] == 'reopened', '首跑与复开模式不符')
    require(
        first['run'] != second['run'] and started_at(first['started']) < started_at(second['started']),
        '复用进程或运行标识，缺少后续独立进程',
    )
    a, b = (PureWindowsPath(r['workspace']) for r in (first, second))
    require(a != b and a not in b.parents and b not in a.parents, '建站和解包工作区未隔离')
    require(
        first['package'] == second['package'] and first['component'] == second['component'],
        '两轮工程或组件变化',
    )
