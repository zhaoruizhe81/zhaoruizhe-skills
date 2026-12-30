"""Replay the archived F401 joint experiments without starting Proteus."""

import argparse
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import joint_bench as bench, joint_variants as variants
from proteus_compose import injection, wave
from proteus_compose.digital_wave import read_vcd
from proteus_compose.instruments import require, read_json
from proteus_compose.joint_display import _font, review_display
from proteus_compose.joint_memory import review_cases
from proteus_compose.motion import uart, review_motion, review_steps
from proteus_compose.pipeline import digest, EvidenceMissing
from proteus_compose.wave_raw import parse_group

BASE = ROOT / 'build/stm32f401/joint-servo'
DATA = ROOT / 'build/joint'
EXAMPLE = ROOT / 'examples/stm32f401/joint'
FONT = BASE / 'src/font.h'
COMPAT = ('original', 'hal', 'strcmp', 'cache')
TRIALS = {
    'motion1': ('motion', 'original'),
    'save1': ('save', 'original'),
    'wp1': ('wp', 'original'),
    'stop1': ('boot', 'stop'),
    'bad1': ('boot', 'bad'),
    'noi1': ('step', 'no_i'),
    'constant1': ('step', 'constant'),
    **{name + '1': ('compare', name) for name in COMPAT},
}


def builds():
    result = {}
    project = read_json(DATA / 'binaries/original/compile.json')['project']
    for name in sorted(variants.VARIANTS):
        path = DATA / 'binaries' / name
        log = (path / 'compile.txt').read_bytes()
        sha = digest(path / 'Joint.hex')
        files = {k: hashlib.sha256(v).hexdigest() for k, v in variants.variant(name).items()}
        compiler = 'V5.05 update 1 (build 106)'
        require(
            read_json(path / 'compile.json')
            == dict(
                name=name,
                exit=0,
                compiler=compiler,
                project=project,
                target='Joint',
                optim=4,
                c99=True,
                files=files,
                hex=sha,
            )
            and compiler.encode() in log
            and b'0 Error(s), 0 Warning(s)' in log,
            f'{name} 构建证据不符',
        )
        result[name] = sha
    require(len(set(result.values())) == len(result), '单变量固件重复')
    require(
        digest(bench.DRIVER) == bench.DRIVER_SHA and digest(wave.MODEL) == wave.MODEL_SHA256,
        '模型与实测版本不符',
    )
    for path in (BASE / 'base', BASE / 'sim', EXAMPLE, DATA / 'j1/out', DATA / 'wp/out'):
        require(digest(path / 'Joint.hex') == result['original'], f'{path} 固件不符')
    for name in ('board.json', 'term.json', 'wave.json'):
        require(digest(BASE / name) == digest(EXAMPLE / name), f'示例 {name} 与交接不符')
    return result


def terminal():
    folder = DATA / 'j1/out'
    src = folder / 'Servo.pdsprj'
    report = read_json(folder / 'Servo.report.json')
    artifacts = {
        name: digest(folder / name)
        for name in ('Joint.hex', 'Servo.pdsprj', 'Servo.preview.png', 'Servo.resolved.json')
    }
    require(
        report['exitCode'] == 0
        and report['checks']['readback']['status'] == 'pass'
        and report['inputs'] == dict(manifest=digest(EXAMPLE / 'board.json'), firmware=artifacts['Joint.hex'])
        and report['artifacts'] == artifacts,
        '重建工程与清单或构建报告不符',
    )
    plan_path, project = EXAMPLE / 'term.json', EXAMPLE / 'Servo.pdsprj'
    sdf = DATA / 'terminal/Servo.SDF'
    receipt = read_json(DATA / 'terminal/instrument.report.json')
    result = receipt['result']
    require(
        receipt['exitCode'] == 0
        and receipt['operation'] == 'inject'
        and all(
            receipt['checks'][k] == 'pass' for k in ('readback', 'firmwareCopy', 'nativeSdf', 'sdfComparison')
        )
        and receipt['inputs'] == dict(project=digest(src), plan=digest(plan_path))
        and result['projectSha256'] == digest(project)
        and result['sdfSha256'] == digest(sdf),
        '示例工程与终端注入报告不符',
    )
    before, _ = injection._read(src)
    after, _ = injection._read(project)
    plan, positions, records = injection._plan(plan_path, before)
    comparison = injection._readback(before, after, plan, positions, records)
    require(
        comparison == result['comparison'] and result['firmware'] == after['firmware'],
        '终端接线或固件发生变化',
    )
    injection._compare_sdf(sdf, project.name, after, plan)
    return comparison


def replay(project, plan, capture, out):
    with contextlib.redirect_stdout(io.StringIO()) as log:
        code = bench.main(
            ['wave', str(project), '--plan', str(plan), '--replay', str(capture), '-o', str(out)]
        )
    report = json.loads(log.getvalue())
    require(
        code == 0 and report == read_json(out / 'wave.report.json'),
        f'{capture} 回调复判失败 {report.get("error")}',
    )
    require(digest(out / 'wave.vcd') == digest(capture / 'wave.vcd'), f'{capture} VCD 不符')
    return read_vcd((out / 'wave.vcd').read_text(encoding='utf-8'))[0]


def power(temp):
    audit = read_json(DATA / 'j1/audit.json')
    require(audit['default'] == audit['DIL16'], '默认封装不符')
    for package, vs, vss, ground in [
        ('DIL16', 8, 16, [4, 5, 12, 13]),
        ('SO20W', 10, 20, [4, 5, 6, 7, 14, 15, 16, 17]),
    ]:
        row = audit[package]
        require(
            row['package'] == package
            and row['library'] == 'ANALOG.LIB'
            and row['hidden'] == {}
            and [row['pads'][pin] for pin in ('VS', 'VSS', 'GND')]
            == [[str(vs)], [str(vss)], list(map(str, ground))],
            f'{package} 供电脚不符',
        )
    manifest = read_json(BASE / 'board.json')
    manifest['nets'][manifest['nets'].index(['GND', 'U3.WP'])] = ['VCC', 'U3.WP']
    require(read_json(DATA / 'wp/board.json') == manifest, 'WP 对照存在额外改动')
    for path in (BASE / 'base', DATA / 'j1/out', DATA / 'wp/out'):
        sheet, _ = injection._read(path / 'Servo.pdsprj')
        rails = {pin: n['rail'] for n in sheet['nets'] for pin in n['pins']}
        require(
            [rails[k] for k in ('U2.VS', 'U2.VSS', 'U2.GND', 'U3.WP')]
            == ['+5V', '+5V', 'GND', 'VCC/VDD' if path == DATA / 'wp/out' else 'GND'],
            f'{path} 供电异常',
        )
    fresh = DATA / 'j1/fresh'
    ref = replay(BASE / 'base/Servo.pdsprj', BASE / 'wave.json', BASE / 'capture', temp / 'handoff')
    actual = replay(DATA / 'j1/out/Servo.pdsprj', EXAMPLE / 'wave.json', fresh, temp / 'fresh')
    require(digest(BASE / 'capture/Servo.SDF') == digest(fresh / 'Servo.SDF'), '重建 SDF 不同')
    shifts = {}
    for name, series in ref.items():
        other = actual[name]
        require([v for t, v in series] == [v for t, v in other], f'{name} 电平序列不一致')
        shifts[name] = max(abs(x[0] - y[0]) for x, y in zip(series, other))
        require(not shifts[name] or name in ('A', 'B') and shifts[name] < 100_000, f'{name} 边沿偏差异常')
    return dict(
        sdf=digest(fresh / 'Servo.SDF'), maxShiftPs=shifts, originalVcd=digest(temp / 'handoff/wave.vcd')
    )


def check_bench(folder, source, scene, image, work):
    require(
        (folder / 'input.txt').read_bytes() == bench.stimulus(scene).encode('ascii')
        and read_json(folder / 'wave.json') == bench.plan(scene),
        f'{folder} 输入或通道不符',
    )
    recreated = bench.prepare(source, work, scene)
    project = folder / 'bench/Servo.pdsprj'
    require(
        digest(folder / 'bench/Joint.hex') == image
        and injection._read(recreated)[1] == injection._read(project)[1],
        f'{folder} 输入工程或固件不符',
    )
    return project


def trial(name, temp, images):
    folder = DATA / name
    scene, variant = TRIALS[name]
    source = DATA / ('wp' if scene == 'wp' else 'j1') / 'out/Servo.pdsprj'
    record = read_json(folder / 'bench.json')
    require(
        record['scene'] == scene
        and record['driver'] == bench.DRIVER_SHA
        and record['source'] == digest(source)
        and record['input'] == digest(folder / 'input.txt')
        and record['report'] == digest(folder / 'capture/wave.report.json'),
        f'{name} 采集绑定错误',
    )
    project = check_bench(folder, source, scene, images[variant], temp / (name + '-stim'))
    require(digest(folder / 'capture/Joint.hex') == images[variant], f'{name} 测量固件不符')
    signals = replay(project, folder / 'wave.json', folder / 'capture', temp / name)
    check_inputs(signals, scene)
    return signals


def check_inputs(signals, scene):
    for i, key in enumerate(('RX', 'HOME', 'MIN', 'MAX')):
        if key not in bench.plan(scene)['channels']:
            continue
        # The three pulled-up key nets start high and switch 700 ps after the driver in 8.17.
        expected = [[0, 'z' if key == 'RX' else '1']]
        for line in bench.stimulus(scene).splitlines():
            at, channel, state = line.split()
            if int(channel) == i and state != expected[-1][1]:
                expected.append([int(at) + (0 if key == 'RX' else 700), state])
        require(signals[key] == expected, f'{scene} {key} 边沿与输入不符')


def compatibility(groups):
    result = {}
    for name in COMPAT:
        s = groups[name + '1']
        rx, tx = [bytes(b for _, b in uart(s[key])).decode('ascii') for key in ('RX', 'TX')]
        require(
            rx == 'Q-1000\rQ0\rQ'
            and s['RX'] == groups['original1']['RX']
            and s['HOME'] == groups['original1']['HOME'],
            f'{name} 测试输入不同',
        )
        display = review_display(s, FONT)
        checks = display['checks']
        targets = [int(x) for x in re.findall(r' SET (-?\d+) PWM ', tx)]
        if name == 'hal':
            require(
                not tx
                and [v for t, v in s['TX']] == ['z', '0']
                and not checks['initialization']
                and len(s['OSCL']) == len(s['SCL']) == 2,
                'HAL 无输出对照不符',
            )
        else:
            expected = [0, -1000, -1000] + ([-1000, -1000] if name == 'strcmp' else [0, 0])
            require(
                targets == expected
                and 'HOME ZERO SAVED' in tx
                and checks['initialization']
                and checks['protocol'],
                f'{name} 应答或初始化不符',
            )
            if name == 'cache':
                require(not display['rows'] and display['tail'] is None, '缓存对照应只见初始化')
            elif name == 'strcmp':
                require(
                    not checks['longToShort']
                    and all(v for k, v in checks.items() if k != 'longToShort')
                    and display['frames'][-1]['lines'][0].endswith(' SET -1000'),
                    '命令对照不符',
                )
            else:
                require(not display['errors'] and all(checks.values()), '基准未完成长短行切换')
        result[name] = dict(
            rx=rx, tx=tx, targets=targets, display=display, expectedFailure=name != 'original'
        )
    return result


# Nanoseconds read from the paused status bars in frames/view/time-*.png.
TIMES = {3: 120727920, 8: 312839848, 12: 514337785, 16: 757898215, 19: 943679365}


def pixels(path, text):
    from PIL import Image

    with Image.open(path) as im:
        require(im.size == (2021, 1421), '原生位图尺寸改变')
        gray = im.convert('L')
    # Sample the centres of the 128 x 8 display dots on the translated 200 DPI sheet.
    actual = bytes(
        sum((gray.getpixel((round(820 + 2.68 * x), round(620 + 2.54 * y))) > 128) << y for y in range(8))
        for x in range(128)
    )
    glyphs = {c: b for b, c in _font(FONT).items()}
    expected = b''.join(glyphs[c] + b'\0' for c in text).ljust(128, b'\0')
    require(actual == expected, f'{path.name} 首行像素或尾列与总线不符')


def frames(temp, image, verify_pixels):
    folder = DATA / 'frames'
    view = folder / 'view'
    evidence = read_json(folder / 'frames.json')
    names = {'Servo.pdsprj', 'Joint.hex', 'Servo.SDF', 'group-00.raw', 'group-01.raw'}
    names.update(f'{k}-{i}.png' for k in ('time', 'frame') for i in range(22))
    require(
        evidence.keys() == names and all(digest(view / n) == h for n, h in evidence.items()), '取屏档案不完整'
    )
    require(
        digest(view / 'Joint.hex') == digest(folder / 'base/Joint.hex') == image
        and digest(view / 'Servo.SDF') == digest(DATA / 'original1/capture/Servo.SDF'),
        '取屏副本固件或网表不同',
    )
    project = check_bench(folder / 'test', folder / 'base/Servo.pdsprj', 'compare', image, temp / 'screen')
    before, _ = injection._read(project)
    after, _ = injection._read(view / 'Servo.pdsprj')
    spec = bench.plan('compare')
    channels, end = spec['channels'], spec['endPs']
    taps, positions, records = wave._taps(before, channels, end)
    injection._readback(before, after, taps, positions, records)
    injection._compare_sdf(view / 'Servo.SDF', 'Servo.pdsprj', after, taps)
    signals = {}
    for i in range(2):
        signals.update(
            parse_group(view / f'group-{i:02d}.raw', i, list(channels)[4 * i : 4 * i + 4], 0, end)[0]
        )
    check_inputs(signals, 'compare')
    display = review_display(signals, FONT)
    require(
        not display['errors'] and bytes(b for _, b in uart(signals['RX'])) == b'Q-1000\rQ0\rQ',
        '取屏时输入或屏幕写入异常',
    )
    first = [r for r in display['rows'] if r['page'] == 0]
    output = []
    require(len(first) == len(TIMES), '首行提交数异常')
    for i, (idx, ns) in enumerate(TIMES.items()):
        row = first[i]
        until = first[i + 1]['startPs'] if i + 1 < len(first) else end
        require(row['endPs'] < ns * 1000 < until, f'{idx} 首行改写中')
        if verify_pixels:
            pixels(view / f'frame-{idx}.png', row['text'])
        output.append(dict(index=idx, timeNs=ns, text=row['text'], endPs=row['endPs']))
    return dict(firstRow=output, pixels='pass' if verify_pixels else 'untested')


def review(verify_pixels=False):
    from scripts.joint_session import replay as session

    with TemporaryDirectory() as work:
        temp = Path(work)
        images = builds()
        startup = power(temp)
        groups = {name: trial(name, temp, images) for name in TRIALS}
        memory = {name: groups[name + '1'] for name in ('save', 'wp', 'stop', 'bad')}
        memory.update(session(DATA / 'cycle1'))
        return dict(
            builds=images,
            startup=startup,
            terminal=terminal(),
            motion=review_motion(groups['motion1']),
            steps=review_steps(groups['motion1'], groups['noi1'], groups['constant1']),
            memory=review_cases(memory),
            compatibility=compatibility(groups),
            frames=frames(temp, images['original'], verify_pixels),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pixels', action='store_true', help='用 Pillow 核对五帧 OLED 首行像素')
    parser.add_argument('-o', type=Path, help='新建 JSON 报告')
    args = parser.parse_args()
    try:
        result = review(args.pixels)
        if args.o:
            args.o.parent.mkdir(parents=True, exist_ok=True)
            with args.o.open('x', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
        print(
            json.dumps(
                dict(
                    status='pass',
                    edges=result['motion']['edges'],
                    session=result['memory']['session'],
                    frames=result['frames'],
                ),
                ensure_ascii=False,
            )
        )
    except (ValueError, KeyError, IndexError, OSError, ImportError, EvidenceMissing) as exc:
        print(f'关节实验复判失败 {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
