"""ensp-forge 命令行入口。

    forge validate <plan.json>        只检查规划，不产出文件
    forge build    <plan.json> -o out 生成 .topo + 每设备配置 + 说明
    forge topo     <plan.json> -o out 只生成 .topo
    forge config   <plan.json> -o out 只生成配置
    forge models   [--category r]     列出机型表
    forge ports    AR2220             列出某机型的接口与扁平索引
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .lib.models import get_spec, list_models, ports_of
from .lib.serializer import RenderOptions
from .spec import loader
from .spec.model import SpecError
from .spec.validate import Issue, errors, validate


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="forge", description="把网络规划编译成 eNSP 工程")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="检查规划文件")
    p_val.add_argument("plan")

    for name, help_text in (("build", "生成完整工程"), ("topo", "只生成 .topo"),
                            ("config", "只生成配置")):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("plan")
        sp.add_argument("-o", "--out", default="out", help="输出目录")
        sp.add_argument("--lf", action="store_true", help="用 LF 换行（默认 CRLF）")
        sp.add_argument("--system-mac", action="store_true", help="在 dev 上写 system_mac")
        sp.add_argument("--poe", action="store_true", help="在 dev 上写 poe 属性")
        sp.add_argument("--bootmode", type=int, default=0)

    p_mod = sub.add_parser("models", help="列出支持的机型")
    p_mod.add_argument("--category", default="")

    p_ports = sub.add_parser("ports", help="列出机型的接口与扁平索引")
    p_ports.add_argument("model")

    p_prov = sub.add_parser("provision", help="把配置下发到运行中的 eNSP 设备")
    p_prov.add_argument("project", help="工程目录或 .topo 路径")
    p_prov.add_argument("--configs", default="", help="配置目录，默认 <工程>/configs")
    p_prov.add_argument("--host", default="127.0.0.1")
    p_prov.add_argument("--jobs", type=int, default=6)
    p_prov.add_argument("--no-save", action="store_true", help="下发后不执行 save")
    p_prov.add_argument("--dry-run", action="store_true", help="只列出将要下发的设备")

    p_acc = sub.add_parser("accept", help="对运行中的工程跑验收断言")
    p_acc.add_argument("plan")
    p_acc.add_argument("--topo", required=True, help="已生成的 .topo 路径")
    p_acc.add_argument("--host", default="127.0.0.1")
    p_acc.add_argument("--jobs", type=int, default=4)
    p_acc.add_argument("--json", default="", help="把完整结果（含设备输出）写成 JSON")

    p_patch = sub.add_parser("patch", help="只替换已有工程里终端/AP 的 settings，其它字节原样保留")
    p_patch.add_argument("plan")
    p_patch.add_argument("topo", help="eNSP 已保存的 .topo（UUID 不动，保住已下发的配置）")
    p_patch.add_argument("-o", "--out", default="", help="输出路径，默认原地覆盖")

    args = ap.parse_args(argv)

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
    except SpecError as e:
        print(f"规划解析失败：{e}", file=sys.stderr)
        return 2

    issues = validate(plan)
    _print_issues(issues)
    if errors(issues):
        print(f"\n{len(errors(issues))} 个错误，编译中止。", file=sys.stderr)
        return 3

    if args.cmd == "validate":
        return 0

    if args.cmd == "accept":
        return _cmd_accept(args, plan)

    if args.cmd == "patch":
        from .compiler.topo import patch_settings
        src = Path(args.topo)
        raw = src.read_bytes().decode("utf-8")
        new, changed = patch_settings(raw, plan)
        dst = Path(args.out) if args.out else src
        dst.write_bytes(new.encode("utf-8"))   # 按字节写回，换行符不动
        print(f"{src.name}: 改了 {changed} 台终端/AP 的 settings → {dst}")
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
    outdir.mkdir(parents=True, exist_ok=True)

    try:
        if args.cmd == "topo":
            path = write_topo(plan, str(outdir / f"{_slug(plan.name)}.topo"), opt)
            print(f"\n拓扑 → {path}")
        elif args.cmd == "config":
            cfgs, notes = compile_all(plan)
            cfgdir = outdir / "configs"
            cfgdir.mkdir(exist_ok=True)
            for c in cfgs:
                (cfgdir / c.filename).write_text(c.text, encoding="utf-8")
            print(f"\n配置 → {cfgdir}（{len(cfgs)} 个文件，{len(notes)} 台需手工配置）")
        else:
            res = project_mod.build(plan, outdir, opt)
            print(f"\n工程 → {res.root}")
            print(f"  拓扑    {res.topo.name}")
            print(f"  规划表  {res.xlsx.name if res.xlsx else '—'}")
            print(f"  拓扑图  {res.drawio.name if res.drawio else '—'}")
            print(f"  配置    {len(res.configs)} 个")
            print(f"  说明    {res.readme.name}")
            if res.notes:
                print(f"  手工    {', '.join(n.device for n in res.notes)}")
    except (ValueError, KeyError) as e:
        print(f"编译失败：{e}", file=sys.stderr)
        return 4
    return 0


def _cmd_provision(args) -> int:
    from .driver.provision import provision_all, report

    target = Path(args.project)
    if target.is_dir():
        topos = sorted(target.glob("*.topo"))
        if not topos:
            print(f"{target} 里没有 .topo", file=sys.stderr)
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
    if args.dry_run:
        return 0
    print()
    print(report(results))
    return 0 if all(r.ok for r in results) else 5


def _cmd_accept(args, plan) -> int:
    import json

    from .driver.acceptance import derive_checks, run_checks

    checks = derive_checks(plan)
    auto = [c for c in checks if not c.manual]
    print(f"验收用例 {len(checks)} 条（自动 {len(auto)}，手工 {len(checks) - len(auto)}）")
    rep = run_checks(args.topo, checks, host=args.host, jobs=args.jobs)
    print()
    print(rep.text())
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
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
