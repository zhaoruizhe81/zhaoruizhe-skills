"""Observe 24C02B persistence across Stop/Run and close/reopen on one project copy."""

from pathlib import Path
import argparse
import json
import os
import shutil
import sys
import time

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.joint_bench import DRIVER, DRIVER_SHA, ROOT, digest, drivers, prepare, require, plan, stimulus
from proteus_compose import injection, wave
from proteus_compose.digital_wave import to_vcd
from proteus_compose.engine import sha
from proteus_compose.injection_binary import inject
from proteus_compose.injection_route import make_router
from proteus_compose.instruments import keys, read_json, _parse_sdf
from proteus_compose.motion import uart
from proteus_compose.pipeline import EvidenceMissing
from proteus_compose.wave_raw import parse_group


TEMPLATE = ROOT / 'build/joint/j1/out'
WINDOWS = (('cycle', 'restart'), ('reopen',))
Signals = dict[str, list[list]]


def _signals(paths, channels, end):
    signals = {}
    for i, path in enumerate(paths):
        signals.update(parse_group(path, i, list(channels)[4 * i : 4 * i + 4], 0, end)[0])
    require(list(signals) == list(channels), '采集通道与清单顺序不符')
    return signals


def _copy(folder, before, original, bound):
    require(not folder.is_symlink(), f'{folder.name} 工程目录为符号链接')
    after, files = injection._read(wave._file(folder, 'Servo.pdsprj'))
    instruments, positions, records = bound
    injection._readback(before, after, instruments, positions, records)
    # 比较所有解压成员，忽略 ZIP 压缩器差异。
    expected = inject(original, list(instruments.instruments), make_router(before, positions))
    require(files == expected, f'{folder.name} 工程 ZIP 成员与重建结果不符')
    return after, files


def _projects(folder, log, spec):
    report = read_json(wave._file(TEMPLATE, 'Servo.report.json'))
    require(isinstance(report, dict) and isinstance(report.get('artifacts'), dict), 'J1 缺少产物摘要')
    artifacts = report['artifacts']
    source = wave._file(TEMPLATE, 'Servo.pdsprj', artifacts.get('Servo.pdsprj') or '')
    firmware = digest(wave._file(TEMPLATE, 'Joint.hex', artifacts.get('Joint.hex') or ''))
    before, original = injection._read(source)
    require(
        log['firmware'] == firmware
        and before['firmware'] == [dict(ref='U1', program='Joint.hex', status='present', sha256=firmware)],
        'J1 工程或会话固件绑定不符',
    )
    bench, files = _copy(folder / 'bench', before, original, drivers('cycle', before))
    taps = wave._taps(bench, spec['channels'], spec['endPs'])
    after, _ = _copy(folder / 'capture', bench, files, taps)
    require(after['source']['sha256'] == log['project'], '采集工程摘要不符')
    return after, taps[0]


def _check_sdf(sdf, after, taps):
    injection._compare_sdf(sdf, 'Servo.pdsprj', after, taps)
    _, parts, _ = _parse_sdf(sdf)
    for part in after['components']:
        props = parts[part['ref']][1]
        # 8.17 的逻辑 SDF 不把这三项导出为键值属性。
        for key, value in part['properties'].items():
            if key not in ('PRIMITIVE', 'MODFILE', 'VALUE'):
                require(props.get(key) == value, f'{sdf.name} {part["ref"]}.{key} 与工程不符')


def _run(folder, row, name, window, sdf_sha, spec):
    keys(row, {'name', 'pid', 'window', 'elapsed', 'sdf', 'input', 'files'}, set(), name)
    require(
        row['name'] == name and type(row['window']) is int and row['window'] == window,
        f'{name} 会话顺序或窗口不符',
    )
    require(type(row['pid']) is int and row['pid'] > 0, f'{name} PID 无效')
    require(type(row['elapsed']) in (int, float) and 0 < row['elapsed'] < float('inf'), f'{name} 耗时无效')
    require(row['sdf'] == sdf_sha, f'{name} SDF 摘要不符')
    script = stimulus('cycle' if name == 'cycle' else 'resume')
    require(row['input'] == sha(script.encode('ascii')), f'{name} 输入摘要不符')

    dest = folder / name
    channels, end = spec['channels'], spec['endPs']
    groups = [f'group-{i:02d}.raw' for i in range((len(channels) + 3) // 4)]
    files = [*groups, 'wave.vcd']
    require(
        not dest.is_symlink() and {p.name for p in dest.iterdir()} == set(files), f'{name} 采集文件集合不符'
    )
    paths = {file: wave._file(dest, file) for file in files}
    require(row['files'] == {file: digest(path) for file, path in paths.items()}, f'{name} 采集摘要不符')
    signals = _signals([paths[file] for file in groups], channels, end)
    require(paths['wave.vcd'].read_bytes() == to_vcd(signals, 0, end).encode(), f'{name} 原始记录与 VCD 不符')
    # active.txt 在采集结束时删除，另从实际 RX 边沿确认本次激励。
    rx = [[0, 'z']]
    for line in script.splitlines():
        at, channel, level = line.split()
        if channel == '0' and level != rx[-1][1]:
            rx.append([int(at), level])
    require(signals['RX'] == rx, f'{name} RX 与输入不符')
    return signals


def replay(folder: Path) -> dict[str, Signals]:
    """只读复判同窗口 Stop/Run 和重开后的原生记录，返回按运行顺序重算的波形。"""
    try:
        log = read_json(wave._file(folder, 'session.json'))
        keys(log, {'driver', 'recorder', 'project', 'firmware', 'runs'}, set(), 'session')
        require(
            not os.path.lexists(folder / 'active.txt') and not any((folder / 'capture').glob('group-*.raw')),
            '会话尚有活动输入或未归档的原始记录',
        )
        for key, model, signature in (
            ('driver', DRIVER, DRIVER_SHA),
            ('recorder', wave.MODEL, wave.MODEL_SHA256),
        ):
            require(log[key] == signature, f'{model.name} 模型绑定不符')
            wave._file(model.parent, model.name, signature)
            if os.path.lexists(folder / 'capture' / model.name):
                wave._file(folder / 'capture', model.name, signature)
        spec = plan('cycle')
        wave._file(folder, 'wave.json', sha(json.dumps(spec, indent=2).encode('ascii')))
        wave._file(folder, 'input.txt', sha(stimulus('cycle').encode('ascii')))
        rows = log['runs']
        require(isinstance(rows, list) and len(rows) == 3, '会话必须恰有三次运行')
        results = {}
        sdfs = []
        for window, names in enumerate(WINDOWS):
            sdf = wave._file(folder, f'window-{window}.SDF')
            sdfs.append(sdf)
            sdf_sha = digest(sdf)
            for name in names:
                results[name] = _run(folder, rows[len(results)], name, window, sdf_sha, spec)
        require(rows[0]['pid'] == rows[1]['pid'] != rows[2]['pid'], '前两次须同 PID，重开须更换 PID')

        after, taps = _projects(folder, log, spec)
        for sdf in sdfs:
            _check_sdf(sdf, after, taps)
        return results
    except EvidenceMissing as exc:
        raise ValueError(f'会话证据缺失或格式错误 {exc}') from exc


def collect(source, folder):
    from scripts.verify_instruments import Desktop
    from core.driver import CMD_RUN_SIM, CMD_STOP_SIM

    require(digest(DRIVER) == DRIVER_SHA, '输入模型摘要不符')
    bench = prepare(source, folder, 'cycle')
    settings = folder / 'wave.json'
    args = argparse.Namespace(project=bench, out=folder / 'capture', plan=settings)
    paths = dict(project=bench, plan=settings)
    report = dict(command='session', checks={}, inputs={k: digest(p) for k, p in paths.items()})
    spec = plan('cycle')
    end = spec['endPs']
    channels = spec['channels']
    project, taps, after, unchanged = injection._prepare(
        args, report, paths, lambda _, b: wave._taps(b, channels, end)
    )
    record = report['result']
    desk = Desktop(wave.desktop_path(None))
    wave._file(wave.MODEL.parent, wave.MODEL.name, wave.MODEL_SHA256)
    for model in (wave.MODEL, DRIVER):
        shutil.copyfile(model, project.parent / model.name)
    raw = [project.parent / f'group-{i:02d}.raw' for i in range(len(taps.instruments))]
    log = dict(
        driver=DRIVER_SHA,
        recorder=wave.MODEL_SHA256,
        project=record['projectSha256'],
        firmware=digest(project.parent / 'Joint.hex'),
        runs=[],
    )
    current = folder / 'active.txt'
    env = dict(os.environ, PRQ_WAVE_DIR=str(project.parent), PRQ_JOINT_INPUT=str(current))
    for window, names in enumerate(WINDOWS):
        with desk.open(project, env=env) as (h, pid):
            sdf = folder / f'window-{window}.SDF'
            desk.export(h, pid, sdf)
            injection._compare_sdf(sdf, project.name, after, taps)
            for name in names:
                dest = folder / name
                dest.mkdir()
                current.write_bytes(stimulus('cycle' if name == 'cycle' else 'resume').encode('ascii'))
                require(not any(p.exists() for p in raw), '已有回调记录')
                start = time.monotonic()
                desk.gui.PostMessage(h, desk.con.WM_COMMAND, CMD_RUN_SIM, 0)
                try:
                    while not all(wave._finished(p) for p in raw):
                        require(desk.owner(h) == pid and time.monotonic() - start < 480, '窗口关闭或采集超时')
                        time.sleep(0.08)
                finally:
                    desk.gui.PostMessage(h, desk.con.WM_COMMAND, CMD_STOP_SIM, 0)
                    time.sleep(1)
                elapsed = time.monotonic() - start - 1
                signals = _signals((p.rename(dest / p.name) for p in raw), channels, end)
                (dest / 'wave.vcd').write_bytes(to_vcd(signals, 0, end).encode())
                require(unchanged() and digest(project) == log['project'], '输入或采集工程有改动')
                log['runs'].append(
                    dict(
                        name=name,
                        pid=pid,
                        window=window,
                        elapsed=elapsed,
                        sdf=digest(sdf),
                        input=digest(current),
                        files={p.name: digest(p) for p in dest.iterdir()},
                    )
                )
                print(name, elapsed, bytes(b for _, b in uart(signals['TX'])), flush=True)
                (folder / 'session.json').write_bytes(json.dumps(log, indent=2).encode())
    current.unlink()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('project', type=Path, nargs='?')
    mode.add_argument('--replay', type=Path, help='离线复判含 session.json 的会话目录')
    p.add_argument('-o', type=Path)
    args = p.parse_args()
    if args.replay:
        if args.o:
            p.error('离线复判无需 -o')
        try:
            for name, signals in replay(args.replay).items():
                print(name, bytes(b for _, b in uart(signals['TX'])))
        except (ValueError, OSError) as exc:
            p.error(str(exc))
    elif not args.o:
        p.error('采集需要 -o')
    else:
        collect(args.project, args.o.resolve())
