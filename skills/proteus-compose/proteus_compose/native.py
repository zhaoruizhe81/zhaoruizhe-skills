"""Proteus 8.17 screen evidence. Re-evaluate the pixels, never a cached verdict."""
from pathlib import Path
import json
import re
import shutil
from zipfile import BadZipFile, ZipFile
import zlib

from .evidence_io import EvidenceMissing, digest, dump


# Measured 100% DPI ANIMATING glyphs. Refuse a different theme/font rather
# than interpolating missing digits or substituting elapsed desktop time.
_PREFIX = (0x108498c23fa423c0, 0x38c498c704262420, 0x28c498c504262800,
           0x28a4954504252804, 0x44a49548842528e0, 0x7c94954f8424a820,
           0x449c96488424e820, 0xc68c9258c4246460, 0x828c9050442463e4)
_DIGITS = (0x1e492cf3cd249e, 0x4704104104104, 0x1e48308631843f,
           0x1c48208e083c9e, 0x618e396dbf186, 0x1e4107920c3c9e,
           0xe490c3ec9348e, 0x3f04208410c208, 0xe49248c4b349e, 0x1c4b24df0c249c)
_LEVEL = {(255, 64, 64): 'H', (64, 64, 255): 'L'}

# Proteus 8.17 Virtual Terminal, Windows 100% DPI, 6 x 12 cells.
_FONT = dict(zip((
    0x10428a2917d1440000, 0x791451791451780000, 0x391450410451380000, 0x712451451452700000,
    0x7d04107904107c0000, 0x7d0410790410400000, 0x391450413453340000, 0x4514517d1451440000,
    0x384104104104380000, 0x82082082492300000, 0x492514614512480000, 0x4104104104107c0000,
    0x4516db6d5555540000, 0x4596555554d3440000, 0x391451451451380000, 0x791451790410400000,
    0x391451451552340000, 0x791451792451440000, 0x391448102451380000, 0x7c4104104104100000,
    0x451451451451380000, 0x45144a28a104100000, 0x55555554a28a280000, 0x45128a10a291440000,
    0x45128a104104100000, 0x7c10821082107c0000, 0x312492492492300000, 0x10c104104104100000,
    0x312482108210780000, 0x312482302492300000, 0x8618a2927c2080000, 0x79041c482492300000,
    0x312490712492300000, 0x782084104208200000, 0x312492312492300000, 0x312492382492300000,
    0x78001e000000000, 0xc300000, 0x3f000, 0x41047c4104000000, 0x780000000000, 0,
), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789=._+- ', strict=True))


def terminal_text(image):
    if image.size != (450, 250):
        raise EvidenceMissing('终端需要默认尺寸 450×250 和 100% 缩放')
    pixels = image.convert('RGB').load()
    lines = []
    for top in range(37, 229, 12):
        row = []
        for left in range(12, 420, 6):
            bits = 0
            for y in range(top, top+12):
                for x in range(left, left+6):
                    r,g,b = pixels[x,y]
                    bits = bits*2 + (g > 140 and r < 64 and b < 64)
            row.append(_FONT.get(bits, '?'))
        lines.append(''.join(row).rstrip())
    return '\n'.join(lines).rstrip()


def clock_us(image):
    """Decode a raw status bar, a complete screenshot or a historical screen crop."""
    region = image.crop((0, max(0, image.height - 32), min(820, image.width), image.height))
    width = region.width
    bits = region.convert('L').point(lambda v: int(v < 156)).tobytes()
    prefix = bytes(int(i) for i in f'{_PREFIX[0]:064b}')
    pos = bits.find(prefix)
    while pos >= 0:
        if pos % width + 147 <= width and all(
                bits[pos+i*width:pos+i*width+64] == bytes(int(b) for b in f'{row:064b}')
                for i, row in enumerate(_PREFIX)):
            break
        pos = bits.find(prefix, pos+1)
    if pos < 0:
        raise EvidenceMissing('未识别运行状态 ANIMATING，请核对窗口、字体和 DPI')

    def glyph(x, n=6):
        value = 0
        for i in range(9):
            start = pos + 66 + x + i*width
            for b in bits[start:start+n]:
                value = value*2 + b
        return value

    def digit(x):
        value = glyph(x)
        # ClearType blends the last pixel of zero with an adjacent four.
        return 0 if value == 0x1e492cf3cd349e else _DIGITS.index(value)

    def number(x, n):
        try:
            return int(''.join(str(digit(x+6*i)) for i in range(n)))
        except ValueError:
            raise EvidenceMissing('时间数字不完整或字体不匹配') from None

    if glyph(6, 3) == 2 and number(0, 1) == 0:
        return number(9, 9) // 1000
    if (glyph(12, 3), glyph(27, 3), glyph(42, 3)) != (0x10002, 0x10002, 2):
        raise EvidenceMissing('仿真时间格式不支持')
    h, m, s = (number(i, 2) for i in (0, 15, 30))
    if m >= 60 or s >= 60:
        raise EvidenceMissing('无效时间')
    return ((h*60+m)*60+s)*1000000 + number(45, 6)


def _require(ok, msg):
    if not ok:
        raise ValueError(msg)


def validate(plan):
    _require(isinstance(plan, dict) and set(plan) == {'version', 'size', 'probes', 'toleranceMs', 'steps'}
             and type(plan['version']) is int and plan['version'] == 1, '需要 native v1 场景')
    size, probes, steps = plan['size'], plan['probes'], plan['steps']
    _require(isinstance(size, list) and len(size) == 2 and all(type(i) is int and 200 <= i <= 8192 for i in size), 'size')
    _require(type(plan['toleranceMs']) is int and 0 <= plan['toleranceMs'] <= 2000, 'toleranceMs')

    def point(xy):
        return isinstance(xy, list) and len(xy) == 2 and all(type(i) is int and 0 <= i < limit for i, limit in zip(xy, size))

    _require(isinstance(probes, dict) and all(k and k not in ('KEY','ADC') and point(p) for k,p in probes.items())
             and len(set(map(tuple, probes.values()))) == len(probes), 'probes 坐标无效或重复')
    _require(isinstance(steps, list) and 2 <= len(steps) <= 50, '需要 2 至 50 步')
    down = None
    last = -1
    inputs, outputs = set(), set()
    for s in steps:
        _require(isinstance(s, dict) and not set(s)-{'atMs', 'press', 'release', 'click', 'input', 'expect', 'uart'}, '未知步骤字段')
        t = s.get('atMs')
        _require(type(t) is int and last < t <= 120000, 'atMs 必须递增且不超过 120000')
        last = t
        ops = set(s) & {'press', 'release', 'click'}
        if ops:
            _require(len(s) == 2 and len(ops) == 1, '操作和观测须分步')
            op, = ops
            _require(point(s[op]) and (down == s[op] if op == 'release' else down is None), '按下与松开不匹配')
            down = s[op] if op == 'press' else None
            continue
        for key in ('input', 'expect'):
            values = s.get(key, {})
            _require(isinstance(values, dict) and all(p in probes and v in ('H', 'L') for p, v in values.items()), key)
        inputs.update(s.get('input', {}))
        outputs.update(s.get('expect', {}))
        _require(not inputs & outputs, '输入与输出不能是同一探针')
        _require(s.get('input') or s.get('expect') or 'uart' in s, '观测步骤需要探针或串口字段')
        if 'uart' in s:
            u = s['uart']
            _require(isinstance(u, dict) and u and all(re.fullmatch('[A-Z][A-Z0-9_]*', k)
                     and isinstance(v, str) and re.fullmatch('[A-Za-z0-9.+_-]+', v) for k, v in u.items()), 'uart')
    _require(down is None and not any(set(x) & {'press','release','click'} for x in (steps[0], steps[-1])),
             '需要起止观测帧，按键必须松开')
    return plan


def _serial(text):
    # Only the LAST non-empty row. An earlier successful line can be stale.
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return {}
    if not re.fullmatch(r'(?:[A-Z][A-Z0-9_]*\s*=\s*[A-Za-z0-9.+_-]+(?:\s+|$))+', lines[-1]):
        return {}
    pairs = re.findall(r'\b([A-Z][A-Z0-9_]*)\s*=\s*([A-Za-z0-9.+_-]+)', lines[-1])
    return dict(pairs) if len(dict(pairs)) == len(pairs) else {}


def _file(root, name, sha):
    path = root/name
    if not path.is_file() or path.is_symlink():
        raise EvidenceMissing(f'缺少证据 {name}')
    _require(sha == digest(path), f'证据已变化 {name}')
    return path


def review(root, plan, trace):
    from PIL import Image
    validate(plan)
    steps = plan['steps']
    frames = trace.get('samples')
    _require(isinstance(frames,list) and len(frames) <= len(steps), '记录格式错误或有额外记录')
    discarded = trace.get('unclocked', [])
    _require(isinstance(discarded, list) and len(discarded) <= 8 * len(steps), '时钟缺失帧记录格式错误')
    attempts = {}
    for row in discarded:
        _require(isinstance(row, dict) and isinstance(row.get('image'), str), '缺少时钟缺失帧名称')
        match = re.fullmatch(r'((?:frame|after)-(\d{2}))-unclocked-([0-3])\.png', row['image'])
        _require(match and int(match[2]) < len(steps) and int(match[3]) == attempts.get(match[1], 0),
                 '时钟缺失帧序号不符')
        attempts[match[1]] = int(match[3]) + 1
        with Image.open(_file(root, row['image'], row.get('sha256'))) as image:
            size = plan['size'] if match[1].startswith('frame') else [min(plan['size'][0], 820), 32]
            _require(list(image.size) == size and image.format == 'PNG', '时钟缺失帧尺寸或格式不符')
            try:
                clock_us(image)
            except EvidenceMissing as exc:
                _require(str(exc) == row.get('reason'), '时钟缺失原因不符')
            else:
                raise ValueError('可读时钟帧不得丢弃')
    _require({p.name for p in root.glob('*-unclocked-*.png')} == {r['image'] for r in discarded},
             '时钟缺失帧集合不符')
    samples, errors, gaps = [], [], []
    last = -1
    pending = False
    previous_input = {}
    previous_uart = None
    observed_outputs = 0
    for i, (step, raw) in enumerate(zip(steps, frames)):
        _require(isinstance(raw,dict) and {'atUs','sha256'} <= raw.keys(), '缺少时间或帧摘要')
        path = _file(root, f'frame-{i:02}.png', raw['sha256'])
        with Image.open(path) as image:
            _require(list(image.size) == plan['size'] and image.format == 'PNG', '画面尺寸或类型已变化')
            now = clock_us(image)
            levels = {k: _LEVEL.get(image.getpixel(tuple(p)), '?') for k,p in plan['probes'].items()}
        _require(now == raw['atUs'] and now > last, '仿真时间倒退、停滞或记录不符')
        last = now
        delay = now - step['atMs']*1000
        if not 0 <= delay <= plan['toleranceMs']*1000:
            gaps.append(f'第 {i+1} 步超出时间窗')
        sample = dict(atUs=now, delayUs=delay, levels=levels)
        samples.append(sample)
        ops = set(step) & {'press','release','click'}
        _require(('action' in raw) == bool(ops) and (not ops or 'uartImage' not in raw), '意外操作或采样')
        if ops or 'uart' in step:
            with Image.open(_file(root, f'after-{i:02}.png', raw.get('afterSha256'))) as bar:
                _require(bar.format == 'PNG' and bar.size == (min(plan['size'][0],820),32), '无效的时钟截图')
                last = clock_us(bar)
            _require(now <= last == raw.get('afterUs'), '操作或串口采集后的时间不符')
            sample['afterUs'] = last
            if last > (step['atMs']+plan['toleranceMs'])*1000:
                gaps.append(f'第 {i+1} 步结束时间超窗')
        if ops:
            op, = ops
            _require(raw.get('action') == {op:step[op]}, '操作与计划不符')
            sample['action'] = raw['action']
            if pending:
                gaps.append(f'第 {i+1} 步前一个操作未确认')
            pending = True
            continue
        needs_response = pending or i == len(steps)-1
        before_outputs = observed_outputs
        actual = {k: levels[k] for k in step.get('input', {})}
        if actual != step.get('input', {}):
            gaps.append(f'第 {i+1} 步未观察到预期输入')
        elif pending and any(k in previous_input and previous_input[k] != v for k,v in actual.items()):
            pending = False
        # Only compare to the most recent observation, not an older baseline.
        current_input = dict(actual)
        for pin, expected in step.get('expect', {}).items():
            if levels[pin] == '?':
                gaps.append(f'第 {i+1} 步 {pin} 电平不明')
            elif levels[pin] != expected:
                errors.append(f'第 {i+1} 步 {pin} 实测 {levels[pin]}，预期 {expected}')
            observed_outputs += 1
        if 'uart' in step:
            with Image.open(_file(root, f'uart-{i:02}.png', raw.get('uartImage'))) as uart:
                _require(uart.format == 'PNG', '串口截图类型错误')
                decoded = terminal_text(uart)
            if 'uartText' not in raw:
                gaps.append(f'第 {i+1} 步串口识别中断')
                continue
            text = _file(root, f'uart-{i:02}.txt', raw.get('uartText')).read_text(encoding='utf-8')
            _require(decoded == text, '串口文本与截图不符')
            row = sample['uart'] = _serial(text)
            if not step['uart'].keys() <= row.keys() or previous_uart == text:
                gaps.append(f'第 {i+1} 步未读到新的完整串口行')
            else:
                inputs = {k:row[k] for k in ('ADC','KEY') if k in step['uart']}
                if any(v != step['uart'][k] for k,v in inputs.items()):
                    gaps.append(f'第 {i+1} 步串口输入与预期不符')
                elif pending and any(k in previous_input and v != previous_input[k] for k,v in inputs.items()):
                    pending = False
                current_input.update(inputs)
                outputs = step['uart'].keys() - inputs.keys()
                observed_outputs += len(outputs)
                if any(row[k] != step['uart'][k] for k in outputs):
                    errors.append(f'第 {i+1} 步串口不符，预期 {step["uart"]}')
            previous_uart = text
        previous_input = current_input
        if pending:
            gaps.append(f'第 {i+1} 步缺少操作前后的输入变化')
        if needs_response and observed_outputs == before_outputs:
            gaps.append(f'第 {i+1} 步缺少对应的输出断言')
    if pending or len(frames) != len(steps):
        gaps.append('输入未确认或记录不完整')
    if not observed_outputs:
        gaps.append('未声明输出断言')
    if 'video' in trace:
        _file(root, 'run.mp4', trace['video'])
    elif trace.get('videoRequested'):
        gaps.append('缺少录屏')
    if 'failureImage' in trace:
        _file(root, 'failure.png', trace['failureImage'])
    if trace.get('error'):
        gaps.append(trace['error'])
    execution = 'pass' if len(samples) >= 2 else 'untested'
    function = 'untested' if gaps else 'fail' if errors else 'pass'
    return dict(samples=samples, gaps=gaps, mismatches=errors, checks={'execution': {'status':execution},
                'function':{'status':function}}, exitCode={'pass':0, 'fail':1, 'untested':3}[function])


def program_file(project: Path) -> Path:
    """Resolve the single adjacent firmware used by a native run or replay."""
    _require(project.suffix.lower() == '.pdsprj', '工程格式不符')
    try:
        with ZipFile(project) as z:
            _require([n for n in z.namelist() if n.upper() == 'ROOT.DSN'] == ['ROOT.DSN'],
                     '工程中需要唯一的 ROOT.DSN')
            _require(z.getinfo('ROOT.DSN').file_size <= 16*1024**2, 'ROOT.DSN 过大')
            programs = re.findall(rb'\{PROGRAM=([^{}\r\n]+)\}', z.read('ROOT.DSN'), re.I)
    except (BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        raise ValueError(f'工程读取失败 {project.name} {exc}') from exc
    names = [v.decode('ascii') for v in programs if b'FILENAME,' not in v]
    _require(len(names)==1 and re.fullmatch(r'[\w. -]+\.(?:hex|elf|axf)', names[0], re.I), '需要单个同目录固件')
    fw = project.with_name(names[0])
    _require(not fw.is_symlink() and fw.is_file() and fw.stat().st_size, '缺少同目录普通固件文件')
    return fw


def run(args):
    project, scenario = args.project.resolve(), args.scenario.resolve()
    plan = validate(json.loads(scenario.read_text(encoding='utf-8-sig')))
    fw = program_file(project)
    inputs = dict(project=digest(project), firmware=digest(fw), scenario=digest(scenario))
    dst = args.output.resolve()
    dst.mkdir(parents=True, exist_ok=False)
    if args.replay:
        root = args.replay.resolve()
        trace = json.loads((root/'native.trace.json').read_text(encoding='utf-8'))
        _require(trace.get('inputs') == inputs and trace.get('version') == 1, '原工程、固件或场景与采集记录不符')
    else:
        from .native_desktop import collect
        root = dst
        for file, key in ((project,'project'), (fw,'firmware')):
            shutil.copyfile(file, dst/file.name)
            _file(dst, file.name, inputs[key])
        trace = dict(version=1, inputs=inputs, samples=[], videoRequested=args.video)
        try:
            collect(dst/project.name, plan, trace, args.video)
        except Exception as exc:
            trace['error'] = str(exc) or type(exc).__name__
        finally:
            dump(dst/'native.trace.json', trace)
    _require(digest(project)==inputs['project'] and digest(fw)==inputs['firmware'] and digest(scenario)==inputs['scenario'], '输入文件发生变化')
    report = review(root, plan, trace)
    report.update(command='native', inputs=inputs, source='replay' if args.replay else 'desktop',
                  traceSha256=digest(root/'native.trace.json'))
    from .diagnostics import finish
    dump(dst/'native.report.json', finish(report))
    return report
