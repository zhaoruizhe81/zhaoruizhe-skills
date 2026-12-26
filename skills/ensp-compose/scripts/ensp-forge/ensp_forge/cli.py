"""ensp-forge 命令行入口。

    forge validate <plan.json>        只检查规划，不产出文件
    forge lint <plan.json> [--strict] [--json]  追加网络逻辑检查
    forge simulate [plan.json] [--topo 工程.topo] [--from 源 --to 目的] [--json]  离线推演通信
    forge matrix   [plan.json] [--topo 工程.topo] [--family 4|6] [--json]  终端通信矩阵
    forge efz boot.cfg [--base old.efz] -o new.efz  新建或更新镜像
    forge build    <plan.json> -o out 生成 .topo + 每设备配置 + 说明
    forge build    <plan.json> --offline -o new 另外生成 UUID 启动文件
    forge inspect  <工程.topo>         只读提取设备、端口、连线和配置
    forge verify   <plan.json> --topo <工程.topo> [--strict]  对照规划回读磁盘
    forge diff     <plan.json> --topo <工程.topo> [--runtime report.json] [--require-runtime]
    forge package  <plan.json> --topo <工程.topo> -o delivery.zip
    forge topo     <plan.json> -o out 只生成 .topo
    forge config   <plan.json> -o out 只生成配置
    forge models   [--category r]     列出机型表
    forge ports    AR2220             列出某机型的接口与扁平索引
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
import sys
from xml.etree.ElementTree import ParseError
from pathlib import Path

from .lib.models import get_spec, list_models, ports_of
from .lib.serializer import RenderOptions
from .spec import loader
from .spec.model import SpecError
from .spec.validate import Issue, errors
from .spec.lint import check_plan


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(argv)
    except (OSError, ValueError, ParseError) as exc:
        print(f"输入或文件操作失败：{exc}", file=sys.stderr)
        return 2


def _run(argv: list[str] | None) -> int:
    ap = argparse.ArgumentParser(prog="forge", description="把网络规划编译成 eNSP 工程")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="检查规划文件")
    p_val.add_argument("plan")
    lint_cmd = sub.add_parser('lint', help='校验规划并检查跨设备网络逻辑')
    lint_cmd.add_argument('plan')
    lint_cmd.add_argument('--json', action='store_true', help='输出 JSON 到标准输出')
    lint_cmd.add_argument('--strict', action='store_true', help='有提示也返回 3')

    sim = sub.add_parser('simulate', help='只读推演规划中的通信路径和策略')
    matrix = sub.add_parser('matrix', help='列出所有终端之间的双向 ICMP 推演结果')
    for cmd in (sim, matrix):
        cmd.add_argument('plan', nargs='?')
        cmd.add_argument('--topo', type=Path, help='以磁盘工程为准，规划仅提供批量 flows')
        cmd.add_argument('--family', type=int, choices=(4, 6))
        cmd.add_argument('--json', action='store_true', help='输出 JSON 到标准输出')
    sim.add_argument('--from', dest='source', help='源设备名，省略时批量检查 flows')
    sim.add_argument('--to', dest='destination', help='目的终端名或 IP')
    sim.add_argument('--protocol', choices=('icmp', 'tcp', 'udp'), help='省略时需按协议匹配的规则待验')
    sim.add_argument('--source-port', type=int)
    sim.add_argument('--destination-port', type=int)
    sim.add_argument('--expect', choices=('allow', 'deny'))
    sim.add_argument('--control', help='阻断对照设备名')
    sim.add_argument('--failure', action='append', help='可重复：device:设备、link:设备:接口、route:设备:前缀[:下一跳]')

    for name, help_text in (("build", "生成完整工程"), ("topo", "只生成 .topo"),
                            ("config", "只生成配置")):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("plan")
        sp.add_argument("-o", "--out", default="out", help="输出目录")
        sp.add_argument("--lf", action="store_true", help="用 LF 换行（默认 CRLF）")
        sp.add_argument("--system-mac", action="store_true", help="在 dev 上写 system_mac")
        sp.add_argument("--poe", action="store_true", help="在 dev 上写 poe 属性")
        sp.add_argument("--bootmode", type=int, default=0)
        if name == 'build':
            sp.add_argument('--strict', action='store_true', help='有提示也停止构建')
            sp.add_argument('--offline', action='store_true',
                            help='预置交换机、路由器、AC 和 Server 配置，仅用于新空目录')

    p_efz = sub.add_parser('efz', help='从 VRP 启动配置生成交换机 flash.efz')
    p_efz.add_argument('--base', type=Path, help='从已有镜像更新启动配置，输出到新文件')
    p_efz.add_argument('cfg', type=Path)
    p_efz.add_argument('-o', '--out', type=Path, required=True)

    p_mod = sub.add_parser("models", help="列出支持的机型")
    p_mod.add_argument("--category", default="")

    p_ports = sub.add_parser("ports", help="列出机型的接口与扁平索引")
    p_ports.add_argument("model")

    diag = sub.add_parser('doctor', help='在线检查控制台是否已进入 VRP')
    target = diag.add_mutually_exclusive_group(required=True)
    target.add_argument('topo', nargs='?', help='当前工程的 .topo 路径')
    target.add_argument('--port', type=int, help='单台设备的控制台端口')
    diag.add_argument('--host', default='127.0.0.1')
    diag.add_argument('--jobs', type=int, default=4)
    diag.add_argument('--wait', type=int, default=0, help='每台设备的重试窗口秒数，默认只测一次')

    p_prov = sub.add_parser("provision", help="把配置下发到运行中的 eNSP 设备")
    p_prov.add_argument("project", help="工程目录或 .topo 路径")
    p_prov.add_argument("--configs", default="", help="配置目录，默认 <工程>/configs")
    p_prov.add_argument("--host", default="127.0.0.1")
    p_prov.add_argument("--jobs", type=int, default=6)
    p_prov.add_argument("--no-save", action="store_true", help="下发后不执行 save")
    p_prov.add_argument("--dry-run", action="store_true", help="检查全部脚本和端口映射，不连接设备")

    term = sub.add_parser('terminal', help='直接读写 Windows eNSP 内置 PC 命令行')
    actions = term.add_subparsers(dest='action', required=True)
    for action in ('list', 'inspect', 'exec', 'ping'):
        sp = actions.add_parser(action)
        sp.add_argument('--json', action='store_true')
        sp.add_argument('--pid', type=int, help='限定 eNSP_Client 的进程 ID')
        if action != 'list':
            sp.add_argument('name', help='区分大小写的 PC 名称')
        if action in ('exec', 'ping'):
            sp.add_argument('--timeout', type=float, default=30)
        if action == 'exec':
            sp.add_argument('command', choices=('ipconfig',))
            sp.add_argument('--renew', action='store_true', help='显式执行 ipconfig /renew')
        if action == 'ping':
            sp.add_argument('target', help='IPv4 或 IPv6 单播地址')

    sta = sub.add_parser('sta', help='按名称定位 Windows 无线终端，扫描、关联并与 AC 交叉核验')
    commands = sta.add_subparsers(dest='action', required=True)
    for action in ('inspect', 'scan', 'connect', 'exec', 'ping', 'verify'):
        sp = commands.add_parser(action)
        sp.add_argument('name', help='区分大小写的 STA 名称')
        sp.add_argument('--pid', type=int)
        sp.add_argument('--json', action='store_true')
        if action != 'inspect':
            sp.add_argument('--timeout', type=float, default=5 if action == 'scan' else 30)
        if action in ('connect', 'verify'):
            sp.add_argument('--ssid', required=True)
            sp.add_argument('--bssid', help='同名网络用 VAP MAC 指定射频')
        if action == 'exec':
            sp.add_argument('command', choices=('ipconfig',))
            sp.add_argument('--renew', action='store_true')
        if action == 'ping':
            sp.add_argument('target')
        if action == 'verify':
            sp.add_argument('--topo', required=True)
            sp.add_argument('--ac', required=True, help='拓扑中的 AC6005 名称')
            sp.add_argument('--vlan', required=True, type=int)
            sp.add_argument('--gateway', help='业务网关 IPv4/前缀，省略时核对 AC 的业务 Vlanif')
            sp.add_argument('--target', required=True, help='从 STA 实测的单播地址')
            sp.add_argument('--ap', help='限定 AP 名称')

    p_acc = sub.add_parser("accept", help="对运行中的工程跑验收断言")
    p_acc.add_argument("plan")
    p_acc.add_argument("--topo", required=True, help="已生成的 .topo 路径")
    p_acc.add_argument('--saved-project', help='从 eNSP 保存后回收的工程目录，核验 AC 的 UUID/vrpcfg.zip 和启动路径')
    p_acc.add_argument("--host", default="127.0.0.1")
    p_acc.add_argument("--jobs", type=int, default=4)
    p_acc.add_argument('--endpoints', action='store_true', help='同机核对 Windows PC 地址并实测 ICMP flows')
    p_acc.add_argument("--json", default="", help="把完整结果（含设备输出）写入新文件")
    select = p_acc.add_mutually_exclusive_group()
    select.add_argument('--changed', type=Path, help='旧规划，仅检查受影响项')
    select.add_argument('--resume', type=Path, help='同工程的上次验收报告')

    for name, desc in [('converge', '等待 VRP、OSPF、DHCP 和无线 AP 就绪'),
                       ('run', '离线生成、传输、启动、收敛、验收和取证')]:
        sp = sub.add_parser(name, help=desc)
        sp.add_argument('plan')
        sp.add_argument('--host', default='127.0.0.1')
        sp.add_argument('--jobs', type=int, default=4)
        sp.add_argument('--wait', type=float, default=180)
        sp.add_argument('--interval', type=float, default=3)
        if name == 'converge':
            sp.add_argument('--topo', type=Path, required=True)
            sp.add_argument('--json', action='store_true')
        else:
            sp.add_argument('-o', '--out', required=True, type=Path)
            sp.add_argument('--deploy', type=Path, help='新建的 Windows 工程目录')
            sp.add_argument('--ensp', type=Path, help='eNSP_Client.exe 的路径')
            sp.add_argument('--retry-neighbors', action='store_true', help='启动时限时清理 VirtualBox 专用网卡的失效邻居，需管理员')
            sp.add_argument('--evidence', type=Path, help='终端截图任务 JSON')
            sp.add_argument('--endpoints', action='store_true', help='验收时读取内置 PC 地址及 ICMP 回显')
            sp.add_argument('--dry-run', action='store_true', help='实际构建、复验、打包，跳过在线阶段')
    bench = sub.add_parser('benchmark', help='实测离线阶段或汇总 run/accept/converge 记录')
    source = bench.add_mutually_exclusive_group(required=True)
    source.add_argument('plan', nargs='?')
    source.add_argument('--report', type=Path)
    ev = sub.add_parser('evidence', help='运行 Windows 终端任务并归档截图')
    ev.add_argument('tasks', type=Path)
    ev.add_argument('-o', '--out', type=Path, required=True)
    ev.add_argument('--dry-run', action='store_true')
    cap = sub.add_parser('capture', help='抓到完整协议交换即结束，或从历史包提取')
    src = cap.add_mutually_exclusive_group(required=True)
    src.add_argument('--interface')
    src.add_argument('--read', type=Path)
    cap.add_argument('--until', choices=['icmp', 'ospf', 'dhcp'], required=True)
    cap.add_argument('--timeout', type=int, default=60)
    cap.add_argument('--tshark', default='tshark')
    cap.add_argument('-o', '--out', type=Path, required=True)

    p_patch = sub.add_parser("patch", help="更新已有工程的终端/AP 参数和 Server PC.xml")
    p_patch.add_argument("plan")
    p_patch.add_argument("topo", help="eNSP 已保存的 .topo（UUID 不动，保住已下发的配置）")
    p_patch.add_argument("-o", "--out", default="", help="输出路径，默认原地更新并备份原件")

    for name, desc in [('inspect', '读取拓扑和脱敏启动配置'), ('verify', '回读磁盘工程并对照规划'),
                       ('diff', '比较规划、文件和运行回显'), ('package', '复验并打包原生工程')]:
        cmd = sub.add_parser(name, help=desc)
        cmd.add_argument('--json', action='store_true', help='向标准输出写入紧凑 JSON')
        if name == 'inspect':
            cmd.add_argument('topo', type=Path)
        else:
            cmd.add_argument('plan')
            cmd.add_argument('--topo', type=Path, required=True)
        if name == 'diff':
            cmd.add_argument('--runtime', type=Path, help='accept 输出的 JSON')
            cmd.add_argument('--require-runtime', action='store_true', help='每项自动检查均需运行证据')
        if name == 'verify':
            cmd.add_argument('--strict', action='store_true', help='独立解析磁盘启动配置并检查机型及命令')
        if name == 'package':
            cmd.add_argument('-o', '--out', type=Path, required=True)

    args = ap.parse_args(argv)
    if args.cmd in ('terminal', 'sta'):
        from .driver.terminal import terminal
        from .driver.sta import station
        from .driver.console import ConsoleError
        try:
            result = (station if args.cmd == 'sta' else terminal)(args)
        except (ValueError, OSError, ParseError, ConsoleError) as exc:
            result = dict(ok=False, error=str(exc))
        if args.json or 'output' not in result:
            print(json.dumps(result, ensure_ascii=False, indent=None if args.json else 2))
        else:
            print(result['output'])
            if 'error' in result:
                print(result['error'], file=sys.stderr)
        return 0 if result['ok'] else 11
    if args.cmd in ('simulate', 'matrix'):
        return _simulate(args)
    if args.cmd in ('inspect', 'verify', 'diff', 'package'):
        return _artifacts(args)
    if args.cmd == 'efz':
        from .compiler.efz import from_config
        cfg = args.cfg.read_bytes()
        if args.base:
            from .compiler.efz import update_efz
            image = update_efz(args.base.read_bytes(), cfg)
        else:
            image = from_config(cfg)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open('xb') as dest:
            dest.write(image)
        print(f'{args.out}  {len(image)} 字节')
        return 0
    if getattr(args, "jobs", 1) < 1:
        print("--jobs 必须为正整数", file=sys.stderr)
        return 2

    if args.cmd == 'doctor':
        from .driver.doctor import doctor
        return doctor(args)
    if args.cmd == 'capture':
        from .capture import capture
        result = capture(args)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result['ok'] else 10
    if args.cmd in ('run', 'evidence', 'benchmark'):
        from .workflow import execute
        return execute(args)

    if args.cmd == "provision":
        return _cmd_provision(args)

    if args.cmd == "models":
        for m in list_models(args.category):
            s = get_spec(m)
            flag = "" if s.verified else "  (编号未在真机核对)"
            print(f"{m:<10} {s.category:<9} {s.port_count:>2} 口{flag}")
        return 0

    if args.cmd == "ports":
        try:
            spec = get_spec(args.model)
        except KeyError as e:
            print(e.args[0], file=sys.stderr)
            return 1
        for g in spec.groups:
            print(f"  {g.sztype}/{g.name} × {g.count}   ← {g.cli}{g.first}..")
        print()
        for i, port in enumerate(ports_of(args.model)):
            print(f"  [{i:>2}] {port}")
        return 0

    # ── 需要读规划的命令 ──
    try:
        plan = loader.load(args.plan)
    except (SpecError, KeyError, TypeError, OverflowError, ValueError, OSError) as e:
        if args.cmd == 'lint' and args.json:
            print(json.dumps({'ok': False, 'network_checked': False,
                              'issues': [{'level': 'error', 'where': args.plan, 'message': str(e)}]},
                             ensure_ascii=False))
            return 2
        print(f"规划解析失败：{e}", file=sys.stderr)
        return 2

    issues, checked = check_plan(plan, network=args.cmd in ('build', 'lint'))
    if args.cmd == 'lint':
        failed = bool(errors(issues) or (args.strict and issues))
        if args.json:
            print(json.dumps({'ok': not failed, 'network_checked': checked,
                              'issues': [asdict(i) for i in issues]}, ensure_ascii=False))
        else:
            _print_issues(issues)
            if not checked:
                print('基础校验失败，跳过跨设备检查。', file=sys.stderr)
            print(f'lint 共 {len(errors(issues))} 个错误，{len(issues)-len(errors(issues))} 条提示')
        return 3 if failed else 0
    if args.cmd == 'converge' and args.json and errors(issues):
        print(json.dumps({'ok': False, 'issues': [asdict(i) for i in issues]}, ensure_ascii=False))
        return 3
    if args.cmd != 'converge' or not args.json:
        _print_issues(issues)
    if errors(issues) or (getattr(args, 'strict', False) and issues):
        print(f"\n{len(errors(issues))} 个错误，{len(issues)-len(errors(issues))} 条提示，编译中止。", file=sys.stderr)
        return 3

    if args.cmd == "validate":
        return 0

    if args.cmd == "accept":
        return _cmd_accept(args, plan)
    if args.cmd == 'converge':
        from .driver.converge import converge
        result = converge(plan, args.topo, host=args.host, jobs=args.jobs, wait=args.wait, interval=args.interval)
        print(json.dumps(result, ensure_ascii=False) if args.json else
              f"{result['rounds']} 轮，{result['seconds']:.2f} 秒，" + ('已就绪' if result['ok'] else '待就绪 ' + ' '.join(result['pending'])))
        return 0 if result['ok'] else 7

    if args.cmd == "patch":
        from .compiler.topo import patch_topo_file
        src = Path(args.topo)
        if args.out and Path(args.out).exists():
            raise FileExistsError(f'另存目标已存在 {args.out}，原地更新请省略 -o')
        changed, backup = patch_topo_file(src, plan, args.out or None)
        dst = Path(args.out) if args.out else src
        if backup:
            print(f"原件备份 → {backup}")
        if not changed and not dst.exists():
            print(f"{src.name} 参数已一致，未创建新文件")
        else:
            print(f"{src.name} 更新了 {changed} 台终端/AP → {dst}")
        return 0

    opt = RenderOptions(
        newline="\n" if args.lf else "\r\n",
        include_system_mac=args.system_mac,
        include_poe=args.poe,
        bootmode=args.bootmode,
    )

    from .compiler import project as project_mod
    from .compiler.config import compile_all
    from .compiler.topo import write_topo

    outdir = Path(args.out)

    try:
        if args.cmd == "topo":
            target = outdir / f"{_slug(plan.name)}.topo"
            project_mod.check_outputs(outdir, [target])
            outdir.mkdir(parents=True, exist_ok=True)
            path = write_topo(plan, str(target), opt)
            print(f"\n拓扑 → {path}")
        elif args.cmd == "config":
            cfgs, notes = compile_all(plan)
            cfgdir = outdir / "configs"
            project_mod.write_configs(cfgdir, cfgs)
            print(f"\n配置 → {cfgdir}（{len(cfgs)} 个文件，{len(notes)} 台终端）")
        else:
            res = project_mod.build(plan, outdir, opt, offline=args.offline, strict=args.strict)
            print(f"\n工程 → {res.root}")
            print(f"  拓扑    {res.topo.name}")
            print(f"  规划表  {res.xlsx.name if res.xlsx else '—'}")
            print(f"  拓扑图  {res.drawio.name if res.drawio else '—'}")
            print(f"  配置    {len(res.configs)} 个")
            for path in res.startup_files:
                print(f'  启动    {path.relative_to(res.root)}')
            print(f"  说明    {res.readme.name}")
            if res.notes:
                print(f"  终端    {', '.join(n.device for n in res.notes)}")
    except (ValueError, KeyError) as e:
        print(f"编译失败：{e}", file=sys.stderr)
        return 4
    return 0


def _simulate(args):
    from .simulation import matrix, simulate
    from .simulation.report import render
    report = {'evidence': 'simulation', 'input': 'topo' if args.topo else 'plan',
              'ok': False, 'issues': [], 'flows': []}
    try:
        if args.topo:
            from .artifacts import _read
            from .native import recover
            endpoints = []
            plan = recover(_read(args.topo, endpoints=endpoints), endpoints)
            if args.plan and args.cmd == 'simulate' and not args.source:
                plan.flows = loader.load(args.plan).flows
            issues = []
        elif args.plan:
            plan = loader.load(args.plan)
            issues, _ = check_plan(plan)
        else:
            raise ValueError('需要规划文件或 --topo 工程路径')
        report['issues'] = [asdict(i) for i in issues]
        code = 3
        if not errors(issues) and args.cmd == 'matrix':
            report.update(matrix(plan, args.family))
            code = 0 if report['ok'] else 9
        elif not errors(issues):
            query = {k: v for k, v in vars(args).items() if k not in ('json', 'cmd', 'plan', 'topo', 'failure') and v is not None}
            if query:
                if not args.source or not args.destination:
                    raise ValueError('单条查询必须同时指定 --from 和 --to')
                if args.control and (args.control == args.source or args.control not in {d.name for d in plan.devices}):
                    raise ValueError('--control 应为另一台规划设备')
                for port in (args.source_port, args.destination_port):
                    if port is not None and (args.protocol not in ('tcp', 'udp') or not 1 <= port <= 65535):
                        raise ValueError('端口仅限 TCP/UDP 的 1..65535')
                if not args.family and ':' in args.destination:
                    query['family'] = 6
            report.update(simulate(plan, failures=args.failure, **query))
            code = 0 if report['ok'] else 9
            if not report['flows']:
                report['issues'].append(asdict(Issue('warning', 'flows', '没有通信条件，请指定 --from 和 --to')))
    except (OSError, ValueError, ParseError, KeyError, TypeError, OverflowError) as exc:
        code = 2
        report['issues'].append(asdict(Issue('error', str(args.topo or args.plan or args.cmd), str(exc))))
    print(json.dumps(report, ensure_ascii=False) if args.json else render(report))
    return code


def _artifacts(args):
    from . import artifacts
    code = 0
    try:
        if args.cmd == 'inspect':
            result = artifacts.inspect(args.topo)
        else:
            plan = loader.load(args.plan)
            issues, _ = check_plan(plan, network=True)
            if errors(issues):
                result = {'ok': False, 'issues': [asdict(i) for i in issues]}
                code = 3
            elif args.cmd == 'package':
                result = artifacts.package(plan, args.topo, args.out)
                result['output'] = str(args.out)
            else:
                record = getattr(args, 'runtime', None)
                runtime = json.loads(record.read_text(encoding='utf-8-sig')) if record else None
                result = artifacts.compare(plan, args.topo, runtime=runtime, diff=args.cmd == 'diff',
                                           strict=getattr(args, 'strict', False),
                                           require_runtime=getattr(args, 'require_runtime', False))
                code = 0 if result['ok'] else 8
    except (OSError, ValueError, ParseError, KeyError, TypeError, OverflowError, SpecError) as exc:
        result = {'ok': False, 'error': str(exc)}
        code = 2
    print(json.dumps(result, ensure_ascii=False, indent=None if args.json else 2))
    return code


def _cmd_provision(args) -> int:
    from .driver.provision import provision_all, report

    target = Path(args.project)
    if target.is_dir():
        topos = sorted(target.glob("*.topo"))
        if not topos:
            print(f"{target} 里没有 .topo", file=sys.stderr)
            return 2
        if len(topos) > 1:
            print(f"{target} 里有多个拓扑，请指定一个 .topo 文件", file=sys.stderr)
            return 2
        topo = topos[0]
        cfg_dir = Path(args.configs) if args.configs else target / "configs"
    else:
        topo = target
        cfg_dir = Path(args.configs) if args.configs else target.parent / "configs"

    if not cfg_dir.is_dir():
        print(f"配置目录不存在：{cfg_dir}", file=sys.stderr)
        return 2

    print(f"拓扑 {topo.name}  配置 {cfg_dir}")
    results = provision_all(
        str(topo), str(cfg_dir),
        host=args.host, jobs=args.jobs,
        save=not args.no_save, dry_run=args.dry_run,
    )
    print()
    print(report(results))
    return 0 if results and all(r.ok for r in results) else 5


def _cmd_accept(args, plan) -> int:
    import os
    import tempfile

    from .driver.acceptance import derive_checks, run_checks, uncovered_items
    from .driver.selection import changed, identity, resume
    from time import perf_counter

    if args.json:
        out = Path(args.json)
        if out.exists() or out.is_symlink() or out.resolve() in (Path(args.plan).resolve(), Path(args.topo).resolve()):
            raise ValueError(f'验收报告必须写入新文件，目标已占用 {out}')
        out.parent.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    endpoints = getattr(args, 'endpoints', False)
    fingerprint = identity(plan, args.topo, args.host, args.saved_project, endpoints=endpoints)
    project_id = identity(plan, args.topo, endpoints=endpoints)
    devices = None
    if endpoints:
        if args.host not in ('127.0.0.1', 'localhost', '::1') or sys.platform != 'win32':
            raise ValueError('--endpoints 请在 eNSP 所在 Windows 上使用本机控制台')
        from .artifacts import _read
        devices = _read(Path(args.topo))['devices']
    checks = derive_checks(plan, endpoints=devices)
    total = len(checks)
    reused = []
    if args.changed:
        old_plan = loader.load(args.changed)
        planned = checks
        checks = changed(old_plan, plan, planned, endpoints=devices)
        additions = sum(c.kind == 'route_added' for c in checks)
        removals = sum(c not in planned for c in checks) - additions
        print(f'局部验收 {len(checks)-removals-additions}/{total} 条，另查撤销 {removals} 条、新增路由 {additions} 条，未选项不计入通过')
    if args.resume:
        previous = json.loads(args.resume.read_text(encoding='utf-8-sig'))
        if isinstance(previous, dict) and 'resume_id' in previous and previous.get('project_id') != project_id:
            raise ValueError('续验报告缺少匹配的工程指纹，请重新验收')
        if isinstance(previous, dict) and previous.get('endpoints', False) is not endpoints:
            raise ValueError('续验的 --endpoints 模式须与原报告一致')
        checks, reused = resume(checks, previous, fingerprint)
        print(f'复用 {len(reused)} 条，未通过项重新执行')
    auto = [c for c in checks if not c.manual]
    print(f"验收用例 {len(checks)} 条（自动 {len(auto)}，手工 {len(checks) - len(auto)}）")
    rep = run_checks(args.topo, checks, host=args.host, jobs=args.jobs, saved_project=args.saved_project)
    rep.results.extend(reused)
    rep.metadata.update(project_id=project_id, resume_id=fingerprint, scope='changed' if args.changed else 'full',
                        planned=total, endpoints=devices is not None, reused=len(reused), seconds=perf_counter()-start)
    if args.changed:
        rep.metadata['removal_total'] = removals
        rep.metadata['route_added_total'] = additions
    if args.changed and loader.load(args.changed) != old_plan:
        raise ValueError('验收中对照规划发生变化，请重试')
    if fingerprint != identity(loader.load(args.plan), args.topo, args.host, args.saved_project, endpoints=endpoints):
        raise ValueError('验收中工程文件发生变化，请重试')
    rep.uncovered = uncovered_items(plan)
    print()
    print(rep.text())
    if args.json:
        with tempfile.TemporaryDirectory(dir=out.parent) as stage:
            tmp = Path(stage) / 'report.json'
            tmp.write_text(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2), encoding='utf-8')
            os.link(tmp, out)
        print(f"结果 → {out}")
    return 0 if rep.all_ok else 6


def _slug(name: str) -> str:
    keep = [c if (c.isalnum() or c in "-_") else "_" for c in name]
    return "".join(keep).strip("_") or "topology"


def _print_issues(issues: list[Issue]) -> None:
    errs = [i for i in issues if i.level == "error"]
    warns = [i for i in issues if i.level == "warning"]
    if errs:
        print(f"错误 {len(errs)} 条：")
        for i in errs:
            print(i)
    if warns:
        print(f"提示 {len(warns)} 条：")
        for i in warns:
            print(i)
    if not issues:
        print("规划检查通过。")


if __name__ == "__main__":
    raise SystemExit(main())
