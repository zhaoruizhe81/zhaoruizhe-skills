"""uCsim 0.9.12. One timed step per cold launch, with a separate uninstrumented run."""
import re

from . import ucsim
from .engine import require
from .firmware import _verify
from .pipeline import digest, evidence_file
from .snapshots import fingerprint

PINS = tuple(f'port{i}_value' for i in range(4))
FILES = ('run.sim', 'input.hex', 'console.log', 'pins.vcd')


def _keys(p):
    if 'register' in p:
        return ['(dptr[1]<<8)+dptr[0]' if p['register'] == 'DPTR' else p['register']]
    return [f"{p['space']}[{a}]" for a in range(p['address'], p['address']+p['bits']//8)]


def _addresses(p):
    # Banked registers and the bit-addressable region have other write paths.
    if p.get('space') == 'iram' and p['address'] >= 0x30:
        return range(p['address'], p['address']+p['bits']//8)
    return ()


def _runs(points):
    for at in sorted({p['atUs'] for p in points}):
        group = [p for p in points if p['atUs'] == at]
        keys = sorted({k for p in group for k in _keys(p)} | {'PC'})
        for probe in (False, True):
            name = f'{at}-' + ('observed' if probe else 'control')
            setup = []
            addresses = sorted({a for p in group for a in _addresses(p)}) if probe else []
            for a in addresses:
                setup.extend([f'var wc{a}', f'wc{a}=0', f'break iram w {a} if "(wc{a}=wc{a}+1,0)"'])
            fields = keys + [f'wc{a}' for a in addresses]
            commands = ['state', 'dump /h rom 0 0xfff 16', f'step {at} us', 'state', 'info break',
                        *([f'expr /x {k}' for k in fields] * (2 if probe else 1)),
                        *(f'info hw port[{i}]' for i in range(4))]
            yield name, at, group, probe, setup, commands, fields, addresses


def capture(engine, binary, points, out):
    files = {}
    for name, _, _, _, setup, commands, _, _ in _runs(points):
        data, _ = ucsim.run(engine.sim, out, name, binary, commands, PINS, setup=setup)
        files[name] = dict(exitCode=data['exitCode'], files={f: digest(out/name/f) for f in FILES})
    return files


def review(files, source, program, points):
    binary, image, starts = program
    samples, comparisons = {}, []
    for name, at, group, probe, setup, commands, fields, addresses in _runs(points):
        directory = source / name
        require(not directory.is_symlink() and name in files and set(files[name]['files']) == set(FILES),
                f'{name} 证据目录或文件清单缺失')
        code = files[name]['exitCode']
        require(type(code) is int and code == 0, f'{name} 进程未成功退出')
        for f in FILES:
            evidence_file(directory, f, files[name]['files'][f] or '')
        require((directory/'input.hex').read_bytes() == binary and
                (directory/'run.sim').read_bytes() == ucsim.script_bytes(commands, PINS, setup),
                f'{name} 固件或脚本不一致')
        detail = {}
        data, log = ucsim.decode_run(directory, name, code, binary, commands, PINS)
        _verify(data, log, image, starts, at, detail, signals=PINS)
        active = re.findall(r'^\d+\s+event\s+keep\s+1\s+1\s+0x([0-9a-f]+) write\s*\n +cond="(.*)"$', log, re.M)
        require([(int(a, 16), cond) for a, cond in active] == [(a, f'(wc{a}=wc{a}+1,0)') for a in addresses],
                f'{name} 写计数器未完整生效')
        rows = re.findall(r'^\d+> expr /x (.+)\n([0-9a-f]+)$', log, re.M)
        require([k for k, _ in rows] == fields*(2 if probe else 1), f'{name} 读数不全或顺序不符')
        actual = {k: int(v, 16) for k, v in rows}
        if actual['PC'] != int(data['pc'][-1], 16):
            raise ValueError(f'{name} PC 与 state 不一致')
        state = dict(pc=actual['PC'], endUs=data['stopUs'][-1], instructions=detail['instructions'],
                     gpioSha256=fingerprint(data['signals']), romSha256=detail['romSha256'])
        if not probe:
            control, once = state, actual
            continue
        if state != control:
            raise ValueError(f'{name} 观察引入差异，对照 {control}，观察 {state}')
        if rows[:len(fields)] != rows[len(fields):]:
            raise ValueError(f'{name} 暂停重读结果不同')
        for key, value in once.items():
            if actual[key] != value:
                raise ValueError(f'{name} {key} 观察引入差异，对照 {value:#x}，观察 {actual[key]:#x}')
        comparisons.append(dict(state, requestedUs=at, deltaUs=0, deltaInstructions=0,
                                controlSha256=fingerprint(control), measuredSha256=fingerprint(state)))
        for p in group:
            keys = _keys(p)
            row = dict(atUs=state['endUs'], pc=state['pc'], evidence=f'{name}/console.log', expressions=keys)
            if 'register' in p:
                row['value'] = actual[keys[0]]
                require(0 <= row['value'] < (65536 if p['register'] in ('PC', 'DPTR') else 256), '寄存器越界')
            else:
                values = [actual[k] for k in keys]
                require(all(0 <= b <= 255 for b in values), '内存读数越界')
                buf = bytes(values)
                row.update(value=int.from_bytes(buf, p['endian']), bytes=buf.hex())
                if p['space'] == 'rom':
                    require(all(image.get(p['address']+i, 255) == b for i, b in enumerate(buf)), 'ROM 与固件不符')
                if _addresses(p):
                    counts = [actual[f'wc{a}'] for a in _addresses(p)]
                    require(all(n <= 2*state['instructions'] for n in counts), '8051 字节写次数超出指令上限')
                    row.update(writes=sum(counts), writtenBytes=sum(n > 0 for n in counts), byteWrites=counts)
            samples[p['id']] = row
    return samples, comparisons
