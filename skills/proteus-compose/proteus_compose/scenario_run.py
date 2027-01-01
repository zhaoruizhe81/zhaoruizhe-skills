"""run 命令入口。按同一份接线准备工程，选择桌面采集或离线复判。"""

import time
from argparse import Namespace
from pathlib import Path

from . import injection
from .backend_registry import desktop_path
from .command_registry import add_command
from .evidence_io import digest
from .run_decode import Decoder
from .run_io import MODEL, MS, SHA, Stream, Wiring, integer, reply
from .run_replay import Controller, finish, replay, restore, save
from .run_scheduler import first_difference as _step_difference
from .run_scheduler import validate
from .run_steps import Engine
from .validation import read_json, require

__all__ = [
    'MODEL', 'MS', 'SHA', 'Controller', 'Decoder', 'Engine', 'Stream', 'Wiring',
    'execute', 'integer', 'register', 'reply', 'restore', 'save', 'time', 'validate',
]


def __getattr__(name):
    # 桌面验收脚本会替换 DesktopLink.send，回放时无需导入窗口适配器。
    if name in ("DesktopLink", "_capture"):
        from . import run_desktop

        return getattr(run_desktop, name)
    raise AttributeError(name)


def register(sub):
    p = add_command(sub, 'run')
    p.add_argument("project", type=Path)
    p.add_argument("--scenario", required=True, type=Path)
    p.add_argument("--manifest", type=Path, help="核对 v3 节点与工程绑定")
    p.add_argument("-o", "--out", required=True, type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--replay", type=Path)
    g.add_argument("--pds", type=Path)
    p.add_argument("--timeout", type=int, default=600, help="单次运行的墙钟上限，秒")


def execute(args, report):
    plan = read_json(args.scenario)
    out = args.out.resolve()
    source = args.project.resolve()
    require(integer(args.timeout, 1, 7200), "timeout 需要 1–7200 秒")
    ctrl = Controller(plan, out)
    out.mkdir(parents=True)
    (out / "raw").mkdir()
    (out / "screenshots").mkdir()
    report["reportPath"] = str(out / "report.json")
    paths = {"project": source, "plan": args.scenario}
    inputs = report["inputs"] = {k: digest(v) for k, v in paths.items()}
    prep = {"command": "run", "checks": report["checks"], "inputs": inputs}
    report["stage"] = "prepare"
    project, taps, after, unchanged = injection._prepare(
        Namespace(project=source, out=out / "project", plan=args.scenario),
        prep,
        paths,
        ctrl.wiring.bind,
    )
    checks = report["checks"]
    binding = {
        "version": 1,
        "inputs": inputs,
        "model": SHA,
        "project": digest(project),
        "firmware": {f["program"]: f["sha256"] for f in after["firmware"]},
    }
    saved = None
    if args.replay:
        saved = replay(args.replay, ctrl, project, binding, after, taps, report,
                       compare_sdf=injection._compare_sdf)
    else:
        from .run_desktop import capture

        capture(desktop_path(args.pds), ctrl, project, binding, after, taps, unchanged,
                report, args.timeout, respond=reply, compare_sdf=injection._compare_sdf)
    receipt = finish(ctrl, project, binding, unchanged, report, args.replay, saved)
    report["source"] = "replay" if args.replay else "vsm"
    save(out / "replay.json", receipt)
    report["result"] = receipt["result"]
    checks["function"] = ctrl.engine.status
    if ctrl.engine.status != "pass":
        last = ctrl.engine.results[-1]
        diff = _step_difference(last, ctrl.stream.channels)
        report["evaluation"] = {"firstDifference": diff}
        reason = diff['reason'] if 'event' in diff else '条件超时'
        report.update(stage="assert", error=f"步骤 {ctrl.engine.index + 1} {reason}")
        return 3 if ctrl.engine.status == "untested" else 1
    report["stage"] = "complete"
    return 0
