"""uCsim 0.9.12 的 GPIO 适配器。用户输入仅提交时间、字节值和注册过的端口。"""
import os
import shutil
from pathlib import Path

from .engine import RunPlan, require
from .evidence_io import sha
from .firmware import _verify
from .mcs51 import port_write_sites
from .peripheral_behavior import matrix_low_columns
from .ucsim import calibrate, identify, ports, run

READ_SITES = {'c52b2ef768f6060464d07edacda53dca4ec6298b3f14f20df1e460a86fdf5b7a': 0x13}
LEGACY = {'U1.P1': 'P1', 'U1.P3': 'P3'}


class _Expression:
    """uCsim operators for the shared matrix equation, using internal symbols only."""
    and_ = '({}&{})'.format
    ne = '({}!={})'.format
    mul = '({}*{})'.format
    or_ = '{}|{}'.format


def _feedback(plan):
    matrix = plan.matrix
    row, col = (int(plan.ports[matrix[k+'Port']][1:]) for k in ('rows', 'columns'))
    sites = port_write_sites(plan.image, plan.starts, {0x80 + 16*row, 0x80 + 16*col})
    setup = ['var mxlatch', 'mxlatch=255']
    contacts = [f'mx{i}' for i in range(len(matrix['columns']))]
    for name in contacts:
        setup += [f'var {name}', f'{name}=0']
    low = matrix_low_columns(f'port{row}_odr', contacts, matrix['columns'], ops=_Expression)
    # The write event fires before the latch commits. Read ODR at the following
    # fetch instead. The condition ends in zero so CPU time never stops for scans.
    expr = f'(mxlatch=port{col}_odr,pin{col}=(255^({low})),0)'
    setup.extend(f'break 0x{pc:x} if "{expr}"' for pc in sites)
    return setup, expr, sites


def _commands(batches, duration, mapping=LEGACY, feedback=None):
    # Repeated timed steps with uCsim's optional memory traps crash on 0.9.12.
    cmds = ['state', 'dump /h rom 0 0xfff 16']
    last = 0
    for batch in batches:
        at = batch['atMs']
        if at > last:
            cmds.extend([f'step {at-last} ms', 'state'])
        index = mapping[batch.get('port', 'U1.P1')][1:]
        if 'matrixMasks' in batch:
            cmds.extend(f'mx{i}={mask}' for i, mask in enumerate(batch['matrixMasks']))
            cmds.append('expression ' + feedback)
        else:
            cmds.append(f"set hw port[{index}] 0x{batch['value']:02x}")
        cmds.append(f'info hw port[{index}]')
        last = at
    return cmds + [f'step {duration-last} ms', 'state',
                   *(f'info hw port[{name[1:]}]' for name in mapping.values())]


def _observations(data, readings, batches, actions, mapping=LEGACY):
    signals = {label: data['signals'][f'port{port[1:]}_value'] for label, port in mapping.items()}
    end = data['stopUs'][-1]
    trace = {'endUs': end, 'signals': signals, 'actions': [None] * len(actions),
             'reads': [], 'readWindows': []}
    requested = sorted({b['atMs'] for b in batches if b['atMs']})
    times = {0: 0, **dict(zip(requested, data['stopUs'][1:-1]))}
    edges = {name: {t: v for t, v in rows[1:]} for name, rows in signals.items()}
    for group, reading in zip(batches, readings):
        port = group.get('port', 'U1.P1')
        at = times[group['atMs']]
        external, pins, latch = reading.split()
        if 'matrixMasks' in group:
            for index in group['indices']:
                trace['actions'][index] = dict(actions[index], requestedUs=group['atMs'] * 1000,
                    atUs=at, port=port, external=external, pins=pins, latch=latch, confirmed=False)
            continue
        mask = group.get('mask', 255)
        expected = f"{group['value']:02X}"
        edge = edges[port].get(at)
        # 同一端口可能同时驱动输出。只要求输入位释放锁存，仍须有实测跳变。
        ok = (external == expected and pins == edge and (int(latch, 16) & mask) == mask
              and (int(pins, 16) ^ group['value']) & mask == 0)
        if not group['indices']:
            require(ok, f'{port} 初始外部电平未生效')
        for index in group['indices']:
            record = dict(actions[index], requestedUs=group['atMs'] * 1000, atUs=at,
                          expected=expected, external=external, pins=pins, latch=latch,
                          edge=edge, confirmed=ok)
            if 'port' in group:
                record.update(port=port, mask=f'{mask:02X}')
            trace['actions'][index] = record
    if 'sample' in data['signals']:
        samples = data['signals']['sample']
        require(samples[:1] == [[0, '00']], 'CPU 采样计数未复位')
        trace['reads'] = samples[1:]
        if trace['reads'] and not any(int(pc, 16) == 0x13 for pc in data['pc'][1:-1]):
            trace['readWindows'] = [[0, end]]
    return trace


class UcsimEngine:
    matrix_feedback = True
    capabilities = {'engine': 'uCsim 0.9.12 C51', 'profiles': ['at89c51'], 'clockHz': 12000000,
                    'clocksPerCycle': 12, 'programBytes': 4096, 'ports': ['P0', 'P1', 'P2', 'P3'],
                    'stepAllowanceUs': 4, 'totalAllowanceUs': 50, 'drive': ['low', 'released'],
                    'cpuReads': 'P1 at verified firmware sites only'}

    def identify(self, executable):
        path = executable or os.getenv('UCSIM_51') or shutil.which('ucsim_51')
        if not path or not Path(path).is_file():
            raise OSError('未找到 uCsim 0.9.12，请用 --sim 指定 ucsim_51 可执行文件')
        self.sim = Path(path).resolve()
        return identify(self.sim)

    def calibrate(self, out):
        return calibrate(self.sim, out, observer_tests=False)

    def capture(self, plan: RunPlan, out, detail):
        require(all(p in self.capabilities['ports'] for p in plan.ports.values()), '未支持的端口')
        site = READ_SITES.get(sha(plan.binary))
        pins = tuple(f'port{p[1:]}_value' for p in plan.ports.values())
        setup, signals = (), pins
        if site is not None:
            # Watching the P1 SFR directly changes reads. Observe ACC after MOV A,P1 instead.
            setup = ('var sample', 'sample=0', f'break 0x{site:x} if (sample=((sample+256)&0x7fffff00)|ACC)==0')
            signals += ('sample',)
        detail.update(readSite=site, initialDrive=bool(plan.drives and not plan.drives[0]['atMs']))
        if plan.matrix:
            feedback_setup, expr, sites = _feedback(plan)
            require(site not in sites, '矩阵反馈和固件读值探针共用取指点')
            setup += tuple(feedback_setup)
            external = 'pin' + plan.ports[plan.matrix['columnsPort']][1:]
            signals += (external, 'mxlatch')
            detail['matrixSites'] = sites
            commands = _commands(plan.drives, plan.duration_ms, plan.ports, expr)
        else:
            commands = _commands(plan.drives, plan.duration_ms, plan.ports)
        data, log = run(self.sim, out, 'run', plan.binary, commands, signals, details=detail, setup=setup)
        _verify(data, log, plan.image, plan.starts, plan.duration_ms * 1000, detail,
                signals=pins, drive_count=len(plan.drives),
                boundaries=sorted({b['atMs'] * 1000 for b in plan.drives if b['atMs']}))
        detail['files'] = {f: sha((out / 'run' / f).read_bytes()) for f in
                           ('input.hex', 'pins.vcd', 'run.sim', 'console.log', 'observed.json')}
        trace = _observations(data, ports(log)[:-len(pins)], plan.drives, plan.actions, plan.ports)
        if plan.matrix:
            require(log.count('(cond="(mxlatch=') == len(sites), '矩阵反馈观察点未全部启用')
            trace['signals']['matrix.external'] = data['signals'][external]
            trace['signals']['matrix.latch'] = data['signals']['mxlatch']
            mask = sum(plan.matrix['columns'])
            require(all(int(v, 16) & mask == mask for _, v in data['signals']['mxlatch']),
                    '矩阵列锁存器未释放，不适用行输出、列输入模型')
        return trace
