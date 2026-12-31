"""Command-line access to the native SPSS desktop."""

import argparse
import json
import sqlite3
import sys
import uuid
from pathlib import Path

from . import data, journal, targets
from .bridge import call
from .desktop import doctor, launch, windows
from .errors import AppError, NotDispatched
from .swing import desktop
from .workflow import Run, check_out, choose, exclusive


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, self.default) is not self.default:
            raise argparse.ArgumentError(self, "同一参数只能指定一次")
        setattr(namespace, self.dest, values)


def _json_value(raw):
    try:
        return data.strict_json(raw)
    except (ValueError, RecursionError) as exc:
        raise argparse.ArgumentTypeError(f"无效 JSON {exc}") from exc


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise AppError(2, message)


def parser(*, json_errors=False):
    cls = _Parser if json_errors else argparse.ArgumentParser
    p = cls(prog="spssq", description="SPSS 后台计算、SPV 文件与原生桌面操作", allow_abbrev=False)
    p.add_argument("--json", action="store_true", help="输出单行 JSON")
    p.add_argument("--action-id", help="本机唯一动作标识，重复使用会阻止派发")
    p.add_argument("--question", help="题号，写入本机动作记录并绑定新运行目录")
    p.add_argument("--assignment-id", help="作业清单的 assignment_id，与题号一起绑定新运行目录")
    commands = p.add_subparsers(dest="cmd", required=True)

    def command(name, help_text, *, exe=False, hwnd=False, bound=False):
        sub = commands.add_parser(name, help=help_text, allow_abbrev=False)
        if exe:
            sub.add_argument("--exe", help="SPSS 安装目录或 stats.exe")
        if hwnd:
            sub.add_argument("--hwnd", type=lambda n: int(n, 0), help="目标窗口句柄")
            sub.add_argument("--pid", type=int, help="目标 SPSS 进程")
        if bound:
            sub.add_argument("--run-dir", type=Path, required=True, help="open 返回的运行目录")
        return sub

    assignment = command("assignment", "检查作业清单、验收证据或比较两次快照").add_subparsers(
        dest="action", required=True
    )
    for op in ("check", "verify"):
        action = assignment.add_parser(op, allow_abbrev=False)
        action.add_argument("plan", type=Path)
        if op == "verify":
            action.add_argument("--out", type=Path, help="另存完整验收快照到新 JSON 文件")
    diff = assignment.add_parser("diff", allow_abbrev=False)
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    evidence = command("evidence", "按题号记录窗口或统计表截图并复核文件").add_subparsers(
        dest="action", required=True
    )
    capture = evidence.add_parser("capture", allow_abbrev=False)
    capture.add_argument("--pid", type=int, required=True)
    capture.add_argument("--hwnd", type=lambda n: int(n, 0), required=True)
    capture.add_argument("--out", type=Path, required=True)
    capture.add_argument("--title", help="补充窗口的精确标题")
    capture.add_argument("--run-dir", type=Path)
    capture.add_argument("--index", type=int)
    evidence.add_parser("verify", allow_abbrev=False).add_argument("directory", type=Path)
    engine = command("engine", "通过 IBM 后台引擎执行语法或检查回执").add_subparsers(
        dest="action", required=True
    )
    for op in ("submit", "start"):
        submit = engine.add_parser(op, allow_abbrev=False)
        submit.add_argument("syntax", type=Path, help="可信的 UTF-8 .sps，按本机用户权限执行")
        submit.add_argument("--sav", type=Path, help="执行前载入的 SAV 副本")
        submit.add_argument("--out", type=Path, required=True, help="新建的专用目录")
        submit.add_argument("--language", choices=["zh", "en"], default="zh")
        submit.add_argument("--exe")
        submit.add_argument("--timeout", type=int, default=180)
    for op in ("check", "status", "cancel", "recover"):
        engine.add_parser(op, allow_abbrev=False).add_argument("--run-dir", type=Path, required=True)

    def parameters(verb):
        src = verb.add_mutually_exclusive_group()
        src.add_argument("--params", type=_json_value, action=_Once, default={})
        src.add_argument(
            "--params-file", type=Path, action=_Once, default=argparse.SUPPRESS, help="UTF-8 JSON 对象"
        )

    stats = command("stats", "独立复算 SAV，可同时核对 IBM OXML 和 SPV")
    stats.add_argument(
        "action",
        choices=(
            "one-sample-t",
            "paired-t",
            "independent-t",
            "anova",
            "pearson",
            "regression",
            "chi-square",
            "reliability",
            "correlations",
            "factor",
        ),
    )
    stats.add_argument("--sav", type=Path, required=True)
    stats.add_argument("--xml", type=Path)
    stats.add_argument("--spv", type=Path)
    parameters(stats)
    spv = command("spv", "离线读写 SPV 或通过 IBM 查看器复验").add_subparsers(
        dest="action", required=True
    )
    edit = spv.add_parser("edit", allow_abbrev=False)
    edit.add_argument("sources", type=Path, nargs="+")
    edit.add_argument("--out", type=Path, required=True)
    parameters(edit)
    for op in ("inspect", "outline", "table", "bars", "series", "write", "chart", "native", "render"):
        verb = spv.add_parser(op, allow_abbrev=False)
        verb.add_argument(
            "file", type=Path, help="输入 JSON" if op in ("write", "chart") else "输入 SPV"
        )
        if op == "table":
            verb.add_argument("--member", required=True)
        if op in ("bars", "series", "render"):
            verb.add_argument("--index", type=int, required=True)
        if op == "render":
            verb.add_argument("--png", type=Path, required=True, help="IBM 查看器导出的原始 PNG")
        if op in ("write", "chart", "native"):
            verb.add_argument(
                "--out", type=Path, required=True, help="新文件" if op != "native" else "新建验收目录"
            )
        if op == "native":
            verb.add_argument("--run-dir", type=Path, required=True, help="GUI open 的运行目录")
            verb.add_argument(
                "--edit-copy",
                action="store_true",
                help="修改测试副本的表格底色与图表宽度，另存并重开复验",
            )
    oxml = command("oxml", "读取 OMS XML，核对频率、描述统计、交叉表或一元线性回归").add_subparsers(
        dest="action", required=True
    )
    oxml.add_parser("inspect").add_argument("file", type=Path)

    def analysis(name):
        action = oxml.add_parser(name, allow_abbrev=False)
        action.add_argument("file", type=Path)
        action.add_argument("--sav", type=Path, required=True)
        action.add_argument("--spv", type=Path, help="一并核对查看器表格和未舍入数值")
        return action

    freq = analysis("frequencies")
    for action in (freq, analysis("descriptives")):
        action.add_argument("--variables", nargs="+", required=True)
    regression = analysis("regression")
    regression.add_argument("--dependent", required=True)
    regression.add_argument("--predictor", required=True)
    cross = analysis("crosstabs")
    cross.add_argument("--row", required=True)
    cross.add_argument("--column", required=True)
    freq.add_argument(
        "--bar-data", action="store_true", help="要求每个变量各有一张单系列频数条形图，核对类别与柱高"
    )
    command("doctor", "检查桌面、版本及自动化接口", exe=True)
    command("launch", "启动或定位可见客户端", exe=True).add_argument(
        "--new-instance", action="store_true"
    )
    history = command("history", "按动作标识、运行目录或 PID 查询操作回执")
    history.add_argument("--id")
    history.add_argument("--run-dir", type=Path)
    history.add_argument("--pid", type=int)
    history.add_argument("--limit", type=int, default=25)
    window = command("window", "更改指定文档窗口的状态", hwnd=True)
    window.add_argument("action", choices=["minimize", "maximize", "restore", "close"])
    window.add_argument("--title")
    command("rebind", "核对工作副本后恢复窗口绑定", hwnd=True, bound=True)
    command("menu", "按逐级标签点击一个叶菜单", hwnd=True).add_argument("labels", nargs="+")
    for kind, help_text, verbs in [
        (
            "form",
            "按窗口操作一个通用对话框",
            [
                "inspect",
                "click",
                "open-child",
                "toggle",
                "input",
                "select",
                "ok",
                "cancel",
                "reset",
                "continue",
                "paste",
                "transfer",
            ],
        ),
        (
            "table",
            "按 1 起始位置操作数据区域或变量属性",
            [
                "read",
                "write",
                "insert-rows",
                "delete-rows",
                "insert-columns",
                "delete-columns",
                "property",
            ],
        ),
        ("viewer", "查看器项目与显示", None),
        ("pivot", "透视表内容与样式", None),
        ("chart", "原生图表与导出", None),
        ("syntax", "原生语法编辑器", None),
    ]:
        family = command(kind, help_text, hwnd=kind == "form", bound=kind != "form")
        family.add_argument("action", choices=verbs)
        parameters(family)
    command("instances", "按进程列出 SPSS 实例")
    win = command("windows", "列出 SPSS 窗口", hwnd=True)
    win.add_argument("--owner", type=int)
    command("focus", "激活指定窗口", hwnd=True)
    command("probe", "核对 IBM 实际连接的数据编辑器", hwnd=True)
    command("view", "切换数据编辑器视图", hwnd=True).add_argument("view", choices=["data", "variables"])
    popup = command("popup", "读取弹窗或显式关闭", hwnd=True)
    popup.add_argument("action", choices=["inspect", "dismiss"])
    popup.add_argument("--token")
    popup.add_argument("--button")
    ctrl = command("control", "按路径操作一个 JAB 控件", hwnd=True)
    ctrl.add_argument("action", choices=["inspect", "click", "toggle", "input", "select", "open-child"])
    ctrl.add_argument(
        "--path", type=_json_value, action=_Once, default=argparse.SUPPRESS, required=True
    )
    ctrl.add_argument("--name", required=True)
    ctrl.add_argument("--role", required=True)
    ctrl.add_argument("--value", action=_Once)
    command("status", "查看环境及运行状态").add_argument("--run-dir", type=Path)
    command("menus", "枚举菜单", hwnd=True)
    command("ui", "读取控件树或窗口属性", hwnd=True).add_argument("action", choices=["tree", "inspect"])
    run = command("run", "仅保留原作业 JSON 的静态检查")
    run.add_argument("job", type=Path)
    run.add_argument("--check", action="store_true", required=True, help="仅校验 JSON 和路径")
    op = command("open", "建立运行目录并打开 SAV 副本", exe=True, hwnd=True)
    op.add_argument("file", type=Path)
    op.add_argument("--new-instance", action="store_true")
    for sub in (op, run):
        sub.add_argument("--out", type=Path, default=Path("runs"))
    command("variables", "读取本次副本的变量字典", bound=True)
    for kind in ("cell", "variable"):
        edit = command(kind, "读写单个数据值" if kind == "cell" else "读写变量属性", bound=True)
        edit.add_argument("action", choices=["get", "set"])
        edit.add_argument("variable")
        if kind == "cell":
            edit.add_argument("--row", type=int, required=True)
        else:
            edit.add_argument("--field", choices=["name", "type", "format", "label", "measure"])
        values = edit.add_mutually_exclusive_group()
        values.add_argument(
            "--value", type=_json_value, action=_Once, default=argparse.SUPPRESS, help="JSON 值"
        )
        values.add_argument(
            "--text", dest="value", action=_Once, default=argparse.SUPPRESS, help="原样文本"
        )
    command("save-data", "另存并复核已编辑的工作副本", bound=True)
    command("checkpoint", "读取最后持久化的操作与待核验状态", bound=True)
    command("resume", "核验一个中断动作的结果，不重放提交或写入", bound=True).add_argument(
        "action",
        choices=["prepare", "dialog", "submission", "save", "export", "edit", "raw-save", "raw-export"],
    )
    dialog = command("dialog", "操作本次频率对话框", bound=True)
    actions = dialog.add_subparsers(dest="action", required=True)
    actions.add_parser("open").add_argument("procedure", choices=["frequencies"])
    actions.add_parser("set", allow_abbrev=False).add_argument("--variables", nargs="+", required=True)
    for action in ("inspect", "submit", "cancel"):
        actions.add_parser(action)
    output = command("output", "操作专用查看器", bound=True)
    actions = output.add_subparsers(dest="action", required=True)
    actions.add_parser("select").add_argument("index", type=int)
    for action in ("list", "save", "export", "designate", "snapshot", "raw-save", "raw-export"):
        actions.add_parser(action)
    capture = command("capture", "截取本次目标窗口", bound=True)
    capture.add_argument("name")
    capture.add_argument("--target", choices=["editor", "dialog", "viewer"], default="editor")
    return p


def manual(args, run):
    if args.cmd == "rebind":
        from .sessions import rebind

        if args.pid is None or args.hwnd is None:
            raise AppError(2, "请同时指定 --pid 和 --hwnd")
        return rebind(run, choose(windows(), args.hwnd, "editor", args.pid))
    if args.cmd == "resume":
        if args.action == "edit":
            from .edits import reconcile

            return reconcile(run)
        return run.reconcile(args.action)
    if "editor" not in run.s or "baseline" not in run.s:
        raise AppError(4, "尚未建立独立的工作数据与查看器")
    if args.cmd == "table":
        from .edits import table

        return table(run, args.action, args.params)
    if args.cmd in ("viewer", "pivot", "chart", "syntax"):
        run.check_files()
        run.viewer()
        if run.s.get("edit_state") not in (None, "saved", "clean"):
            raise AppError(4, "请先核验并保存工作副本")
        read = args.action in ("list", "inspect", "get", "xml")
        if not read and (
            run.s["submission"] == "submission_unknown" or run.s.get("dialog") or run.pending_writes()
        ):
            raise AppError(4, "请先核对待处理的对话框、提交或导出")
        result = run.ibm("document", family=args.cmd, op=args.action, params=args.params)
        if not read:
            run.record("document", family=args.cmd, op=args.action)
        return result
    if args.cmd == "variables":
        run.check_files()
        return dict(run.s["metadata"], file=run.s["work"], edit_state=run.s.get("edit_state", "clean"))
    if args.cmd in ("cell", "variable", "save-data"):
        from .edits import act

        if args.cmd == "save-data":
            return act(run, "save")
        if (args.action == "set") != hasattr(args, "value"):
            raise AppError(2, "set 必须指定 --value 或 --text，get 不接受值")
        return act(
            run,
            args.cmd + "-" + args.action,
            args.variable,
            getattr(args, "row", None),
            getattr(args, "field", None),
            getattr(args, "value", None),
        )
    if args.cmd == "capture":
        row = run.viewer() if args.target == "viewer" else run.s.get(args.target)
        if not row:
            raise AppError(4, "目标窗口未打开")
        return run.capture(args.name, row)
    if args.cmd == "dialog":
        if args.action == "open":
            return run.open_dialog()
        if args.action == "set":
            return run.set_variables(args.variables)
        if args.action == "inspect":
            return run.dialog().dialog_state()
        return run.submit() if args.action == "submit" else run.cancel()
    if args.action == "list":
        return run.items()
    if args.action == "snapshot":
        return run.snapshot()
    if args.action in ("raw-save", "raw-export"):
        return run.archive(args.action[4:])
    if args.action == "designate":
        viewer = run.viewer()
        run.check_files()
        run.ibm("designate")
        run.record("designated", hwnd=viewer["hwnd"])
        return viewer
    if args.action == "select":
        selected = run.ibm("select", index=args.index)
        desktop(run.viewer()).focus()
        run.record("located", **selected)
        return selected
    return run.deliver(args.action)


def _existing_run(args):
    run = Run.load(args.run_dir.resolve())
    journal.bind_context(args, run.s)
    journal.bind(run)
    return run


def execute(args):
    if args.cmd == "assignment":
        from . import assignment

        if args.action == "check":
            report = assignment.check(args.plan)
        elif args.action == "diff":
            from .impact import compare

            report = compare(assignment.read(args.before), assignment.read(args.after))
        else:
            from .acceptance import verify

            report = verify(args.plan)
        journal.bind_context(args, report, evidence=True)
        if args.action == "verify" and args.out:
            if args.out.suffix.casefold() != ".json" or args.out.resolve() in {
                (args.plan.resolve().parent / f["path"]).resolve() for f in report["files"]
            }:
                raise AppError(2, "快照需使用独立的新 JSON 文件")
            with args.out.open("x", encoding="utf-8") as out:
                json.dump(report, out, ensure_ascii=False, indent=2, allow_nan=False)
        return report
    if args.cmd == "evidence":
        from . import evidence

        if args.action == "verify":
            receipt = evidence.verify(args.directory)
            journal.bind_context(args, receipt["binding"], evidence=True)
            return receipt
        if not args.question:
            raise AppError(2, "截图需要 --question 题号")
        with exclusive():
            run = _existing_run(args) if args.run_dir else None
            return evidence.capture_window(
                pid=args.pid,
                hwnd=args.hwnd,
                out=args.out,
                question=args.question,
                assignment_id=run.s.get("assignment_id") if run else args.assignment_id,
                action_id=args.action_id,
                run=run,
                index=args.index,
                title=args.title,
            )
    if args.cmd == "stats":
        from .workflow import digest

        if args.spv and not args.xml:
            raise AppError(2, "--spv 需要对应的 --xml")
        if args.action in ("reliability", "correlations", "factor"):
            from .questionnaire import analyze
        else:
            from .inference import analyze
        inputs = [p for p in (args.sav, args.xml, args.spv) if p]
        hashes = [digest(p) for p in inputs]
        result = analyze(args.sav, args.action, args.params, args.xml, args.spv)
        if hashes != [digest(p) for p in inputs]:
            raise AppError(5, "核对期间输入文件已改变")
        return result
    if args.cmd == "engine":
        from . import engine

        if args.action not in ("submit", "start"):
            journal.bind_context(args, engine.load(args.run_dir.resolve()))
        if args.action == "check":
            return engine.check(args.run_dir)
        if args.action == "submit":
            return engine.submit(
                args.syntax,
                args.sav,
                args.out,
                args.language,
                args.exe,
                args.timeout,
                question=args.question,
                assignment_id=args.assignment_id,
            )
        from . import engine_jobs

        if args.action == "start":
            return engine_jobs.start(
                args.syntax,
                args.sav,
                args.out,
                args.language,
                args.exe,
                args.timeout,
                question=args.question,
                assignment_id=args.assignment_id,
            )
        return {
            "status": engine_jobs.status,
            "cancel": engine_jobs.cancel,
            "recover": engine_jobs.recover,
        }[args.action](args.run_dir)
    if args.cmd == "oxml":
        from .oxml import inspect_oxml, verify_frequencies

        if args.action == "inspect":
            return inspect_oxml(args.file)
        if args.action != "frequencies":
            from .pivot_check import verify_analysis

            return verify_analysis(args)
        if args.bar_data and not args.spv:
            raise AppError(2, "--bar-data 需要指定 --spv")
        parsed = verify_frequencies(args.file, args.sav, args.variables, args.spv, args.bar_data)
        return dict(
            tables_verified=True,
            spv_tables_verified=args.spv is not None,
            bar_data_verified=args.bar_data,
            results=parsed,
        )
    if args.cmd == "spv":
        from .spv import inspect_spv

        if args.action == "inspect":
            return inspect_spv(args.file)
        if args.action in ("outline", "edit"):
            from . import spv_edit

            if args.action == "outline":
                return spv_edit.outline(args.file)
            return spv_edit.edit(args.sources, args.out, args.params)
        if args.action == "bars":
            from .spv_chart import read_bars

            return read_bars(args.file, args.index)
        if args.action == "series":
            from .spv_chart import read_series

            return read_series(args.file, args.index)
        if args.action == "table":
            from .light_table import read_table

            return read_table(args.file, args.member)
        if args.action == "render":
            from .render_check import verify

            return verify(args.file, args.index, args.png)
        if args.action == "native":
            from .native_check import verify

            with exclusive():
                return verify(_existing_run(args), args.file, args.out, args.edit_copy)
        if args.action == "write":
            from .spv_write import write_spv as create
        else:
            from .spv_chart import write_chart as create
        try:
            spec = data.strict_json(args.file.read_text(encoding="utf-8-sig"))
            return create(spec, args.out)
        except (ValueError, RecursionError) as exc:
            raise AppError(2, f"输入 JSON 错误 {exc}") from exc
    if args.cmd == "doctor":
        return doctor(args.exe)
    if args.cmd == "instances":
        return targets.instances(windows())
    if args.cmd == "windows":
        return [
            w
            for w in windows()
            if all(getattr(args, k) in (None, w[k]) for k in ("pid", "hwnd", "owner"))
        ]
    if args.cmd == "checkpoint":
        run = _existing_run(args)
        return dict(
            run.summary(),
            published_files=run.published_files(),
            last=run.s["history"][-1],
            last_confirmed=next(
                (
                    e
                    for e in reversed(run.s["history"])
                    if e["action"]
                    not in {
                        "failed",
                        "preparing",
                        "submitting",
                        "edit_unknown",
                        "save_unknown",
                        "not_dispatched",
                        "selecting",
                        "raw-save",
                        "raw-export",
                    }
                    and not (e["action"] in ("save", "export") and "path" in e)
                ),
                None,
            ),
            selection=run.s.get("selection"),
            pending_edits=run.s.get("pending_edits", []),
        )
    if args.cmd == "status":
        info = doctor()
        if args.run_dir:
            run = _existing_run(args)
            info.update(
                run=run.summary(),
                last=run.s["history"][-1],
                bound=run.s.get("editor") in info["windows"],
            )
        return info
    if args.cmd in ("menus", "ui"):
        row = choose(windows(), args.hwnd, None if args.hwnd is not None else "editor", args.pid)
        return getattr(desktop(row), "menus" if args.cmd == "menus" else args.action)()
    if args.cmd in ("focus", "probe", "view", "popup", "control", "menu", "form", "window"):
        if args.hwnd is None or args.pid is None:
            raise AppError(2, "请同时指定 --pid 和 --hwnd")
        with exclusive():
            before = windows()
            row = choose(
                before, args.hwnd, "editor" if args.cmd in ("view", "probe") else None, args.pid
            )
            if args.cmd == "probe":
                if any(w["kind"] == "dialog" and w["exe"] == row["exe"] for w in before):
                    raise AppError(4, "请先检查同一安装下打开的对话框")
                doc = call(row["exe"], "identify")
                after = windows()

                def editors(rows):
                    titles = {doc["title"]}
                    if doc.get("modified"):
                        titles.add("*" + doc["title"])
                    return [w for w in rows if w["kind"] == "editor" and w["title"] in titles]

                matches = editors(after)
                connected = (
                    matches[0]
                    if len(matches) == 1 and editors(before) == matches and doc["visible"]
                    else None
                )
                return dict(matched=connected == row, target=row, connected=connected, document=doc)
            if args.cmd == "focus":
                desktop(row).focus()
                return row
            if args.cmd == "window":
                from .sessions import window

                return window(row, args.action, args.title)
            if args.cmd in ("menu", "form"):
                from . import controls

                if args.cmd == "menu":
                    return controls.menu(row, args.labels)
                return controls.dialog(row, args.action, args.params)
            if args.cmd == "view":
                desktop(row).view(args.view)
                return dict(hwnd=row["hwnd"], view=args.view)
            if args.cmd == "popup":
                if args.action == "inspect":
                    return targets.inspect_popup(row)
                if not args.button or not args.token:
                    raise AppError(2, "dismiss 需要 --token 和 --button")
                return targets.dismiss(row, args.token, args.button)
            from .controls import act

            return act(row, args.action, args.path, args.name, args.role, args.value)
    job = None
    if args.cmd == "run":
        job = data.load_job(args.job)
        source = data.resolve_input(job, args.job)
        if args.check:
            check_out(args.out.resolve())
            return {
                "checked": True,
                "source": str(source),
                "out": str(args.out.resolve()),
                "steps": job["steps"],
            }
    elif args.cmd == "open":
        if args.new_instance and (args.pid is not None or args.hwnd is not None):
            raise AppError(2, "新实例不接受已有的 PID 或 HWND")
        source = data.resolve_input({"input": str(args.file)}, Path.cwd() / "job.json")
    with exclusive():
        if args.cmd == "launch":
            if args.new_instance:
                from .sessions import spawn

                return spawn(args.exe)
            return launch(args.exe)
        new = args.cmd == "open"
        run = (
            Run.create(
                args.out.resolve(),
                source,
                job,
                question=args.question,
                assignment_id=args.assignment_id,
            )
            if new
            else _existing_run(args)
        )
        previous_events = len(run.s["history"])
        try:
            if new:
                journal.bind(run)
                run.start(args.exe, args.hwnd, args.pid, args.new_instance)
                return run.summary()
            return manual(args, run)
        except (Exception, KeyboardInterrupt) as exc:
            code = exc.code if isinstance(exc, AppError) else 5 if isinstance(exc, OSError) else 4
            detail = str(exc) or type(exc).__name__
            # Only promote an explicit preflight rejection for this whole action.
            preflight = (
                isinstance(exc, NotDispatched)
                and not new
                and len(run.s["history"]) > previous_events
                and run.s["status"] == "not_dispatched"
            )
            error_type = NotDispatched if preflight else AppError
            error = error_type(
                code,
                f"{run.s['question']} {args.cmd} {getattr(args, 'action', '')} "
                f"[{run.s['status']}, {run.s['submission']}] {detail} ({run.root})",
            )
            try:
                run.fail(error)
            except Exception as diag:
                print(f"诊断记录不完整 {diag}", file=sys.stderr)
            raise error from exc


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Permit run selection after the nested verb as well as before it.
    if "--json" in argv:
        argv.remove("--json")
        argv.insert(0, "--json")
    offset = int(argv[:1] == ["--json"])
    for flag in ("--action-id", "--question", "--assignment-id"):
        if flag not in argv:
            continue
        idx = argv.index(flag)
        pair = argv[idx : idx + 2]
        del argv[idx : idx + 2]
        argv[offset:offset] = pair
        offset += 2
    if argv[offset : offset + 1] in (["dialog"], ["output"]) and "--run-dir" in argv:
        idx = argv.index("--run-dir")
        if idx > offset + 1 and idx + 1 < len(argv):
            pair = argv[idx : idx + 2]
            del argv[idx : idx + 2]
            argv[offset + 1 : offset + 1] = pair
    json_errors = "--json" in argv
    try:
        args = parser(json_errors=json_errors).parse_args(argv)
        if args.question is not None or args.assignment_id is not None:
            from .assignment import identifier

            if args.question is not None:
                identifier(args.question)
            if args.assignment_id is not None:
                identifier(args.assignment_id)
                if not args.question and (
                    args.cmd == "open" or (args.cmd == "engine" and args.action in ("submit", "start"))
                ):
                    raise AppError(2, "按作业创建运行目录时必须指定 --question")
        if args.cmd == "evidence" and args.action == "capture" and not args.action_id:
            args.action_id = uuid.uuid4().hex
        if getattr(args, "params_file", None):
            try:
                args.params = data.strict_json(args.params_file.read_text(encoding="utf-8-sig"))
            except (ValueError, RecursionError) as exc:
                raise AppError(2, f"无效 JSON {exc}") from exc
        if not isinstance(getattr(args, "params", {}), dict):
            raise AppError(2, "参数必须是 JSON 对象")
        result = journal.perform(args, execute)
        print(json.dumps(result, ensure_ascii=False, indent=None if args.json else 2))
        return journal.exit_code(args, result)
    except (AppError, OSError, KeyboardInterrupt, sqlite3.Error) as exc:
        code = exc.code if isinstance(exc, AppError) else 5 if isinstance(exc, OSError) else 4
        message = str(exc) or type(exc).__name__
        print(
            json.dumps({"code": code, "error": message}, ensure_ascii=False)
            if json_errors
            else message,
            file=sys.stderr,
        )
        return code
