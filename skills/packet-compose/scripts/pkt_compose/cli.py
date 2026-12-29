"""本机命令行。始终将一个结构化结果写入 stdout。"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import platform
import sys
import xml.etree.ElementTree as ET
from importlib.metadata import version

from pkt_core.errors import PacketTracerError
from . import catalog, plan
from .build import build, write_json
from .files import publish_file
from .verify import verify


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def _parser():
    p = _Parser(prog='pkt-compose', description='规划、构建、返修和推演 Packet Tracer 工程，检查 PKA 活动（默认 JSON）')
    commands = p.add_subparsers(dest='command', required=True)
    commands.add_parser('selfcheck', help='检查环境并实际编解码一个模板')
    activity = commands.add_parser('pka', help='检查题面、定位并编辑作答网络、核对持久化和 PT 评分')
    actions = activity.add_subparsers(dest='action', required=True)
    q = actions.add_parser('inspect', help='查看活动摘要或全部元素的字节索引')
    q.add_argument('source', type=Path)
    q.add_argument('--tree', action='store_true', help='列出所有元素、属性名和原始 XML 字节范围')
    q.add_argument('-o', '--out', type=Path, help='将结果另存为新 JSON 文件')
    q = actions.add_parser('requirements', help='按题面顺序列出最终要求、临时操作、保存点和待检查项')
    q.add_argument('source', type=Path)
    q.add_argument('-o', '--out', type=Path, help='另存目标模型 .json 或阅读版 .md')
    q = actions.add_parser('roundtrip', help='另存新 PKA 并从磁盘独立回读')
    q.add_argument('source', type=Path)
    q.add_argument('-o', '--out', type=Path, required=True)
    q.add_argument('--repack', action='store_true', help='使用原容器格式重新封装，默认原样复制')
    q = actions.add_parser('verify', help='逐字节核对解码内容及容器格式')
    q.add_argument('source', type=Path)
    q.add_argument('other', type=Path)
    q.add_argument('--exact', action='store_true', help='还要求两个文件的原始字节一致')
    q = actions.add_parser('locate', help='用 PT 未修改回存件和单项地址变更件定位作答网络')
    for key in ('source', 'control', 'probe'):
        q.add_argument(key, type=Path)
    q.add_argument('--device', required=True)
    q.add_argument('--address', required=True)
    q.add_argument('-o', '--out', type=Path, required=True)
    for action, desc in [('plan', '按可见题面生成原稿绑定的配置规划'), ('patch', '预览或按规划另存新活动'),
                         ('audit', '逐项核对运行、启动配置与接线'), ('persist', '持久化经 PT 学习并与网卡核对的 Sticky 地址')]:
        q = actions.add_parser(action, help=desc)
        q.add_argument('source', type=Path)
        for key in ('control', 'probe', 'binding'):
            q.add_argument('--' + key, type=Path, required=True)
        if action == 'patch':
            q.add_argument('plan', type=Path)
            q.add_argument('--running-only', action='store_true', help='保留原启动配置，单独诊断持久化')
        if action == 'persist':
            q.add_argument('edited', type=Path)
            q.add_argument('learned', type=Path)
        if action == 'audit':
            q.add_argument('--candidate', type=Path, help='候选活动，省略时检查原件')
        if action in ('patch', 'persist'):
            group = q.add_mutually_exclusive_group(required=True)
            group.add_argument('--dry-run', action='store_true')
            group.add_argument('-o', '--out', type=Path)
        else:
            q.add_argument('-o', '--out', type=Path, required=action == 'plan')
    q = actions.add_parser('score', help='从原生结果、计数和截图核对评分，传 --reopen 复验同一文件')
    q.add_argument('source', type=Path)
    q.add_argument('capture', type=Path)
    q.add_argument('--reopen', type=Path)
    q.add_argument('-o', '--out', type=Path)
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
        q.add_argument('source', type=Path, help='原生 .pkt 或 .pka' if name == 'inspect' else '规划 JSON 或原生 .pkt')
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


def _activity_task(a):
    from . import pka, pka_binding
    if a.action == 'score':
        from .pka_score import review
        result = review(a.source, a.capture, a.reopen)
    elif a.action == 'locate':
        result = pka_binding.locate(a.source, a.control, a.probe, a.device, a.address)
    else:
        proof = pka_binding.bind(a.source, a.control, a.probe, a.binding)
        ix = proof['index']
        original = pka.read_activity(a.source)
        if original.identity() != proof['source']:
            raise ValueError('定位后原稿发生变化')
        if a.action == 'plan':
            from .pka_edit import plan as activity_plan
            result = activity_plan(original, ix)
        elif a.action == 'patch':
            from .pka_edit import apply
            data = plan.read_json(a.plan)
            if not isinstance(data, dict) or data.get('source') != proof['source']:
                raise ValueError('修改规划未绑定此原稿')
            return apply(a.source, ix, data, a.out, persist=not a.running_only)
        elif a.action == 'persist':
            from .pka_persist import persist
            return persist(a.source, ix, a.edited, a.learned, a.out, native_index=proof['native_index'])
        else:
            from . import pka_audit, pka_requirements
            candidate = pka.read_activity(a.candidate) if a.candidate else original
            check = pka_binding.compare_definition(original, candidate, pka.read_activity(a.control), proof)
            if not check['ok']:
                result = dict(ok=False, status='FAIL', kind='activity-audit', delivery_ready=False,
                              reason='非作答区域与原稿及原生对照不符，已停止核对')
            else:
                result = pka_audit.audit(candidate, check['index'], requirements=pka_requirements.analyze(original))
            result['definition'] = check
    if a.out:
        if a.out.suffix.lower() != '.json':
            raise ValueError('报告输出须为 .json')
        publish_file(a.out, lambda p: write_json(p, result))
        result = {k: v for k, v in result.items() if k in ('ok', 'status', 'summary', 'reason', 'index',
                                                          'definition', 'review', 'kind', 'reopen_verified')}
        result['output'] = str(a.out)
    return result


def _activity(a):
    from . import pka
    if a.action in ('locate', 'plan', 'patch', 'audit', 'persist', 'score'):
        result = _activity_task(a)
    elif a.action == 'roundtrip':
        result = pka.roundtrip(a.source, a.out, repack=a.repack)
    elif a.action == 'verify':
        result = pka.verify(a.source, a.other, exact=a.exact)
    elif a.action == 'requirements':
        from .pka_requirements import analyze, markdown
        result = analyze(pka.read_activity(a.source))
        if a.out:
            if a.out.suffix.lower() == '.json':
                publish_file(a.out, lambda p: write_json(p, result))
            elif a.out.suffix.lower() == '.md':
                publish_file(a.out, lambda p: p.write_text(markdown(result), encoding='utf-8'))
            else:
                raise ValueError('题面要求须另存为 .json 或 .md')
            result = {k: result[k] for k in ('ok', 'status', 'summary', 'source', 'review')}
            result['output'] = str(a.out)
    else:
        activity = pka.read_activity(a.source)
        result = activity.inspect(tree=a.tree)
        if a.out:
            if a.out.suffix.lower() != '.json':
                raise ValueError('结构报告须另存为 .json')
            publish_file(a.out, lambda p: write_json(p, dict(result, schema=1)))
            result = dict(activity.identity(), output=str(a.out))
    return dict(result, action=a.action)


def _export(data, path):
    if path is None:
        return {'plan': data}
    if path.suffix.lower() != '.json':
        raise ValueError('规划输出须为 .json')
    publish_file(path, lambda p: write_json(p, data))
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
    if cmd == 'pka':
        return _activity(a)
    if getattr(a, 'source', None) and a.source.suffix.lower() == '.pka':
        if cmd == 'inspect':
            from .pka import read_activity
            return read_activity(a.source).inspect()
        raise ValueError('PKA 活动请使用 pkt-compose pka inspect 检查，再用 pkt-compose pka --help 选择操作')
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
            result = publish_file(a.out, lambda p: layout.render(data, p))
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
