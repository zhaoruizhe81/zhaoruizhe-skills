"""本机命令行。始终将一个结构化结果写入 stdout。"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import xml.etree.ElementTree as ET
from importlib.metadata import version

from pkt_core.errors import PacketTracerError
from . import catalog, plan
from .build import build, write_json
from .verify import verify


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def _parser():
    p = _Parser(prog='pkt-compose', description='规划、构建、返修和推演 Packet Tracer 工程（默认 JSON）')
    commands = p.add_subparsers(dest='command', required=True)
    commands.add_parser('selfcheck', help='检查环境并实际编解码一个模板')
    q = commands.add_parser('templates', help='列出规划与参数模板')
    q.add_argument('directory', type=Path, nargs='?', default=Path('examples'))
    q = commands.add_parser('batch', help='按模板批量生成独立工程')
    q.add_argument('source', type=Path)
    q.add_argument('-o', '--out', type=Path, required=True)
    q = commands.add_parser('doctor', help='检查 Windows 交互桌面，或读取采集到的诊断记录')
    q.add_argument('record', type=Path, nargs='?')
    q.add_argument('--target', choices=catalog.TARGETS, default='8.2.0')
    q = commands.add_parser('run', help='执行 Windows 实测，或为交互桌面生成、回收一次性任务')
    q.add_argument('source', type=Path)
    q.add_argument('packet', type=Path)
    q.add_argument('-o', '--out', type=Path, required=True)
    q.add_argument('--cycle', action='store_true', help='重开后再断电复测')
    q.add_argument('--resaved', action='store_true', help='输入是 PT 已回存件，核对已知原生格式变化')
    q.add_argument('--host', help='已有 SSH 别名，用于传输，界面仍在 Windows 交互桌面执行')
    q.add_argument('--remote-dir', default=os.getenv('PT_REMOTE_DIR', 'C:/Users/Public'))
    mode = q.add_mutually_exclusive_group()
    mode.add_argument('--prepare', action='store_true', help='只生成 Windows 任务，保持待验')
    mode.add_argument('--collect', type=Path, nargs='?', const=Path('.'), metavar='RESULT.zip')
    q = commands.add_parser('accept', help='从规划生成实测用例，提供运行目录时逐项复核')
    q.add_argument('source', type=Path)
    q.add_argument('run_dir', type=Path, nargs='?')
    q = commands.add_parser('package', help='打包已复验的工程，或解压复核交付包')
    q.add_argument('source', type=Path)
    q.add_argument('run_dir', type=Path)
    mode = q.add_mutually_exclusive_group(required=True)
    mode.add_argument('-o', '--out', type=Path)
    mode.add_argument('--check', type=Path, metavar='ZIP')
    for name in ('models', 'ports', 'modules'):
        q = commands.add_parser(name, help='查询模板、接口或插槽')
        q.add_argument('model', nargs='?')
        q.add_argument('--target', default='8.2.0', choices=catalog.TARGETS)
        if name != 'models':
            q.add_argument('--module', action='append', default=[], metavar='SLOT:MODEL')
            q.add_argument('--slot', type=int)
    for name, desc in [('lint','校验 JSON 规划'), ('expand','展开设备、接口和配置'),
                       ('build','生成独立工程目录'),('verify','从磁盘回读并对照规划'),
                       ('inspect','查看原生工程'),('import','导出可改的原稿规划'),
                       ('patch','预览或另存原稿'),('diff','对照两份原稿或规划'),
                       ('layout','重排坐标并检查布局'), ('render','渲染 SVG 或 PNG'),
                       ('simulate','推演用例'),('diagnose','定位故障并给出修复建议'),('matrix','定向通信矩阵')]:
        q = commands.add_parser(name, help=desc)
        q.add_argument('source', type=Path, help='规划 JSON 或原生 .pkt')
        if name == 'verify':
            q.add_argument('packet', type=Path)
            q.add_argument('--resaved', action='store_true', help='容许 PT 回存时增加的已知缺省命令等差异')
        if name in ('diff', 'patch'):
            q.add_argument('other', type=Path)
        if name in ('build','expand','import','patch','layout','render'):
            q.add_argument('-o', '--out', type=Path, required=name in ('build','render'))
        if name == 'patch':
            q.add_argument('--dry-run', action='store_true', help='不指定 -o 时默认预览')
        if name == 'layout':
            q.add_argument('--style', choices=plan.STYLES)
            q.add_argument('--check', action='store_true', help='只检查现有坐标')
        if name in ('simulate', 'diagnose', 'matrix'):
            q.add_argument('--lease', action='append', default=[], metavar='ID=IPv4/PREFIX,GATEWAY',
                           help='补充实际测得的租约与网关，可重复')
            q.add_argument('--down', action='append', default=[], metavar='LINK_ID')
            q.add_argument('--protocol', choices=['icmp','icmp6','tcp','udp','http','dns','ftp'])
            q.add_argument('--family', type=int, choices=[4,6])
            if name != 'matrix':
                q.add_argument('--flows', type=Path, help='独立用例数组或含 flows 的规划')
                q.add_argument('--flow', help='只执行此用例 ID')
                q.add_argument('--src')
                q.add_argument('--dst')
                q.add_argument('--port', type=int)
    return p


def _inventory(a):
    if a.command == 'selfcheck':
        probes = [catalog.probe('2811', t) for t in catalog.TARGETS]
        return {'ok': all(p['roundtrip'] for p in probes), 'python': platform.python_version(),
                'pkt_core': version('packet-tracer-pkt-format'), 'pillow': version('pillow'),
                'models': len(catalog._templates()[0]), 'target_profiles': list(catalog.TARGETS)}
    if a.command == 'models':
        return {'models': catalog.models(a.target, a.model)}
    if not a.model:
        if a.command == 'modules' and not a.module and a.slot is None:
            return {'target': a.target, 'templates': sorted(catalog._templates()[1]), 'supported': catalog.CARDS}
        raise ValueError('需要指定设备型号')
    cards = []
    for card in a.module:
        slot, _, name = card.partition(':')
        if not name:
            raise ValueError('--module 需要 SLOT:MODEL，如 0:WIC-2T')
        cards.append({'slot': int(slot), 'model': name})
    info = catalog.probe(a.model, a.target, cards)
    if a.slot is not None:
        if not 0 <= a.slot < len(info['slots']):
            raise ValueError(f'不存在的插槽 {a.slot}')
        info['slots'] = [info['slots'][a.slot]]
        info['ports'] = [p for p in info['ports'] if p.count('/') == 2 and int(p.split('/')[1]) == a.slot]
    return info


def _load(path):
    if path.suffix.lower() == '.pkt':
        from .native import read_packet
        return read_packet(path)
    raw = plan.read_json(path)
    if isinstance(raw, dict) and 'source' in raw:
        return raw
    return plan.expand(raw)


def _publish(path, writer):
    if path.exists() or path.is_symlink():
        raise ValueError(f'文件已存在 {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        temp = Path(tmp) / path.name
        result = writer(temp)
        os.link(temp, path)
    return result


def _export(data, path):
    if path is None:
        return {'plan': data}
    if path.suffix.lower() != '.json':
        raise ValueError('规划输出须为 .json')
    _publish(path, lambda p: write_json(p, data))
    return {'output': str(path), 'devices': len(data['devices']), 'links': len(data['links']),
            'warnings': data.get('warnings', [])}


def _check_expectation(row, flow):
    if 'expect' not in flow:
        return
    row['expect'] = flow['expect']
    if 'expect_code' in flow:
        row['expect_code'] = flow['expect_code']
    if row['status'] == 'UNKNOWN':
        row['match'] = None
        return
    row['match'] = row['status'].lower() == flow['expect']
    if row['match'] and flow['expect'] == 'deny':
        required = flow.get('expect_code')
        row['match'] = row['code'] == required if required else row['code'] in plan.DENIAL_CODES
        if not row['match']:
            row['mismatch'] = f"实际中断原因 {row['code']} 未证明预期的拒绝原因 {required or plan.DENIAL_CODES}"


def _offline(a, data):
    from . import simulation
    devs = {d['id']: d for d in data['devices']}
    links = {link['id']: link for link in data['links']}
    supplied = set()
    for binding in a.lease:
        key, _, value = binding.partition('=')
        cidr, _, gateway = value.partition(',')
        if key in supplied or key not in devs or devs[key].get('ip') != 'dhcp' or '/' not in cidr:
            raise ValueError(f'--lease 需要唯一的 DHCP 客户端 ID 和实际租约 {binding}')
        plan._host({'ip':cidr, 'gateway':gateway})
        if not gateway:
            raise ValueError('--lease 请包括实际网关')
        devs[key].update(lease=str(ipaddress.IPv4Interface(cidr)), gateway=gateway)
        supplied.add(key)
    for key in a.down:
        if key not in links:
            raise ValueError(f'--down 没有对应链路 {key}')
        links[key]['down'] = True
    common = {'mode':'offline', 'leases':a.lease, 'down':a.down, 'delivery_ready':False}
    if a.command == 'matrix':
        rows = simulation.matrix(data, a.protocol or 'icmp', a.family or (6 if a.protocol == 'icmp6' else 4))
    else:
        flows = data.get('flows', [])
        if a.flows:
            raw = plan.read_json(a.flows)
            flows = raw.get('flows') if isinstance(raw, dict) else raw
        direct = bool(a.src or a.dst)
        if direct:
            if a.flows or a.flow or not a.src or not a.dst:
                raise ValueError('直接推演需要 --src 和 --dst，不能与 --flow 或 --flows 共用')
            flows = [{'id':'direct','src':a.src,'dst':a.dst,'protocol':a.protocol or 'icmp'}]
            if a.port is not None:
                flows[0]['port'] = a.port
            if a.family is not None:
                flows[0]['family'] = a.family
        elif a.port is not None or a.protocol or a.family:
            raise ValueError('--protocol/--family/--port 仅用于直接指定 --src 和 --dst')
        rows = []
        for flow in plan._rows({'flows': flows}, 'flows', plan.FLOW):
            if a.flow and flow['id'] != a.flow:
                continue
            plan.validate_flow(flow, devs, not direct)
            row = simulation.simulate(data, {k:v for k,v in flow.items() if k not in ('expect', 'expect_code')})
            _check_expectation(row, flow)
            rows.append(row)
    if not rows:
        raise ValueError('没有用例或可组成矩阵的设备，请检查地址族或指定 --flows 或 --src/--dst')
    failed = any(r.get('match') is False for r in rows)
    unknown = sum(r['status'] == 'UNKNOWN' for r in rows)
    return dict(common, rows=rows, unknown=unknown, ok=not (failed or unknown),
                status='FAIL' if failed else 'UNKNOWN' if unknown else 'PASS')


def _command(a):
    cmd = a.command
    if cmd in ('templates', 'batch'):
        from . import batch
        return batch.templates(a.directory) if cmd == 'templates' else batch.build_batch(a.source, a.out)
    if cmd == 'doctor':
        from .desktop import doctor
        return doctor(a.target, a.record)
    if cmd in ('accept', 'run', 'package') or (cmd == 'diff' and a.other.is_dir()):
        from . import acceptance, live
        data = plan.expand(plan.read_json(a.source))
        if cmd == 'package':
            from . import delivery
            if a.check:
                return delivery.check_package(a.check, data, a.run_dir)
            return delivery.package(data, a.run_dir, a.out)
        if cmd == 'run':
            from .desktop import run
            return run(data, a.packet, a.out, cycle=a.cycle, resaved=a.resaved, host=a.host, remote_dir=a.remote_dir,
                       prepare=a.prepare, collect=a.collect)
        if cmd == 'accept' and a.run_dir is None:
            return dict(cases=acceptance.cases(data), delivery_ready=False, stage='planned')
        return live.review(data, a.other if cmd == 'diff' else a.run_dir)
    if cmd in ('selfcheck','models','modules','ports'):
        return _inventory(a)
    if cmd in ('lint','expand','build','verify'):
        data = plan.expand(plan.read_json(a.source))
        if cmd == 'lint':
            return {k:len(data[k]) for k in ('devices','links','flows')} | {'target':data['target']}
        if cmd == 'expand':
            return _export(data, a.out)
        if cmd == 'build':
            return build(data, a.out)
        return verify(data, a.packet, a.resaved)
    if cmd in ('import','inspect','patch','diff'):
        from . import native
        if cmd == 'patch':
            return native.patch(a.source, plan.read_json(a.other), None if a.dry_run else a.out)
        if cmd == 'diff':
            changes = native.diff(_load(a.source), _load(a.other))
            return {'changes': changes, 'identical': not changes}
        data = native.read_packet(a.source)
        return _export(data, a.out if cmd == 'import' else None)
    data = _load(a.source)
    if cmd in ('layout','render'):
        from . import layout
        if cmd == 'render':
            if a.out.suffix.lower() not in ('.png','.svg'):
                raise ValueError('render 输出须为 .png 或 .svg')
            result = _publish(a.out, lambda p: layout.render(data, p))
            return dict(result, path=str(a.out))
        if not a.check:
            data = layout.arrange(data, a.style or data.get('layout', 'layered'))
        diagnostics = layout.check(data)
        if a.out and a.out.suffix.lower() == '.pkt':
            if a.source.suffix.lower() != '.pkt':
                raise ValueError('另存 .pkt 需要 .pkt 原稿，JSON 请先导出再 build')
            from .native import patch
            result = patch(a.source, data, a.out)
        else:
            result = _export(data, a.out) if not a.check or a.out else {}
        return dict(result, diagnostics=diagnostics)
    return _offline(a, data)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        a = _parser().parse_args([arg for arg in args if arg != '--json'])
        result = _command(a)
        result.setdefault('ok', True)
        result.setdefault('status', 'PASS' if result['ok'] else 'FAIL')
        result['command'] = a.command
        result['schema'] = 1
        code = 0 if result['ok'] else 3 if result['status'] == 'UNKNOWN' else 1
        output = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except (ValueError, OSError, PacketTracerError, ET.ParseError, KeyError, TypeError) as exc:
        code = 2
        output = json.dumps({'schema':1, 'ok':False, 'status':'ERROR', 'error':str(exc)}, ensure_ascii=False)
    print(output)
    return code
