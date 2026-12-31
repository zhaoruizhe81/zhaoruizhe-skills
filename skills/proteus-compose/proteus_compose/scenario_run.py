"""One simulation-time control loop for live Proteus and deterministic replay."""

import html
import json
import os
import re
import shutil
import time
from argparse import Namespace
from pathlib import Path

from . import injection
from .instrument_cli import desktop_path
from .digital_wave import to_vcd
from .instruments import keys, read_json, require
from .pipeline import EvidenceMissing, digest, evidence_file
from .run_decode import Decoder
from .run_io import MODEL, MS, SHA, Stream, Wiring, integer, reply
from .run_steps import Engine


def register(sub):
    p = sub.add_parser("run", help="按仿真时间闭环操作并验收工程，或离线复判")
    p.add_argument("project", type=Path)
    p.add_argument("--scenario", required=True, type=Path)
    p.add_argument("-o", "--out", required=True, type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--replay", type=Path)
    g.add_argument("--pds", type=Path)
    p.add_argument("--timeout", type=int, default=600, help="单次运行的墙钟上限，秒")


def save(path, obj):
    with path.open("xb") as f:
        f.write(
            (
                json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
            ).encode()
        )


def validate(plan):
    keys(
        plan,
        {"schemaVersion", "channels", "steps"},
        {"inputs", "decoders", "timeoutMs", "tickMs"},
        "run",
    )
    require(integer(plan["schemaVersion"], 1, 1), "需要 schemaVersion=1")
    engine = Engine(plan)
    wiring = Wiring(plan)
    decoder = Decoder(plan.get("decoders", {}))
    require(decoder.positions.keys() <= wiring.channels.keys(), "解码引脚未定义")
    images = set()
    sources = {k: v["type"] for k, v in plan.get("decoders", {}).items()}
    for op, spec in engine.operations():
        if op in ("uart", "expectPosition", "regex", "oled", "pixel", "i2c", "pwm"):
            kind = {"expectPosition": "uart", "regex": "uart", "pixel": "oled"}.get(
                op, op
            )
            source = spec.get("source", spec.get("pwm"))
            require(
                any(
                    t == kind and (source is None or name == source)
                    for name, t in sources.items()
                ),
                f"{op} 缺少匹配的解码器",
            )
        if "gpio" in spec:
            names = [spec["gpio"]] if isinstance(spec["gpio"], str) else spec["gpio"]
            require(set(names) <= wiring.channels.keys(), "未定义 GPIO")
        if "screenshot" in spec:
            name = spec["screenshot"].casefold()
            require(
                name not in images and not name.startswith("clock-"),
                "重复或保留的截图名称",
            )
            images.add(name)
    return engine, wiring


class Controller:
    def __init__(self, plan, out):
        self.engine, self.wiring = validate(plan)
        self.plan = plan
        self.out = out
        self.events = []
        self.sessions = []
        self.images = {}

    def begin(self):
        self.decoder = Decoder(self.plan.get("decoders", {}))
        self.stream = Stream(self.wiring)
        self.session = len(self.sessions)
        self.busy = 0
        self.buffer = []
        self.pot = None
        self.restart_pending = False

    def record(self, events):
        self.events.extend(dict(session=self.session, **e) for e in events)

    def advance(self, now, lines):
        s = self.stream
        s.tick(lines)
        require(s.now == now, "仿真时间步长不符")
        events = self.decoder.update(s.channels, now)
        self.record(events)
        self.buffer.extend(events)
        if self.pot:
            name, target = self.pot
            volts = s.analog[self.wiring.analog[name] - 64]
            self.record(
                [{"ps": now, "kind": "voltage", "source": name, "value": volts}]
            )
            require(
                abs(volts * 1000 - target)
                <= self.wiring.inputs[name].get("toleranceMv", 20),
                f"{name} 滑端实测 {volts} V，期望 {target} mV",
            )
            self.pot = None
        if now < self.busy:
            return [], None
        count = len(self.engine.results)
        actions = (
            []
            if self.restart_pending
            else self.engine.advance(now, self.buffer, s.channels)
        )
        self.buffer = []
        for r in self.engine.results[count:]:
            r["session"] = self.session - int(r["step"].get("action") == "restart")
        step = actions[0] if actions else {}
        if actions:
            self.record(
                [{"ps": now, "kind": "action", "source": "controller", "value": step}]
            )
        # An immediate restart still needs a non-empty first VCD window.
        self.restart_pending = self.restart_pending or step.get("action") == "restart"
        if now > 0 and (self.restart_pending or self.engine.status != "running"):
            require(not s.expected, "会话结束前仍有未执行输入")
            s.verify_inputs()
            self.record(self.decoder.update(s.channels, now, final=True))
            self.sessions.append(
                {
                    "index": self.session,
                    "endPs": now,
                    "frames": s.frames,
                    "inputs": len(s.issued),
                }
            )
            (self.out / f"wave-{self.session}.vcd").write_bytes(
                to_vcd(s.channels, 0, now).encode()
            )
            return None, None
        edges, self.busy = self.wiring.action(step, now)
        if now == 0:
            initial = self.wiring.initial()
            edges = [
                e for e in initial if not any(q[:2] == e[:2] for q in edges)
            ] + edges
        if "setPot" in step:
            self.pot = step["setPot"], edges[-1][2]
        s.sent(edges)
        return edges, step.get("screenshot")

    def pump(self, path, live=None):
        self.begin()
        lines = []
        decision = []
        with path.open("rb") as stream:
            while True:
                if live:
                    live.guard()
                pos = stream.tell()
                line = stream.readline(200)
                if not line.endswith(b"\n"):
                    if not live or len(line) >= 200:
                        raise EvidenceMissing("原始回调截断或缺失 END")
                    stream.seek(pos)
                    time.sleep(0.002)
                    continue
                if line.startswith(b"END "):
                    require(
                        decision is None
                        and int(line[4:]) == self.stream.now
                        and not lines
                        and not stream.read(1),
                        "结束标记不符",
                    )
                    return
                require(decision is not None, "结束之后仍有记录")
                if not line.startswith(b"T "):
                    lines.append(line.decode("ascii"))
                    continue
                now = int(line[2:])
                decision, image = self.advance(now, lines)
                lines = []
                if live:
                    live.send(now, decision, image)
                if image:
                    p = evidence_file(self.out / "screenshots", image)
                    clock = evidence_file(self.out / "screenshots", "clock-" + image)
                    for png in (p, clock):
                        with png.open("rb") as f:
                            require(
                                f.read(16) == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                                and png.stat().st_size >= 45,
                                "截图格式不符",
                            )
                            f.seek(-8, 2)
                            require(f.read() == b"IEND\xaeB`\x82", "截图截断")
                    self.images[image] = {
                        "session": self.session,
                        "requestedPs": now,
                        "sha256": digest(p),
                        "clockSha256": digest(clock),
                    }

    def publish(self):
        save(self.out / "events.json", self.events)
        text = "".join(e["value"] for e in self.events if e["kind"] == "uart")
        (self.out / "serial.log").write_bytes(text.encode("utf-8"))
        shutil.copyfile(self.out / "wave-0.vcd", self.out / "wave.vcd")
        result = {
            "verdict": self.engine.status,
            "steps": self.engine.results,
            "sessions": self.sessions,
            "screenshots": self.images,
        }
        rows = "".join(
            f"<tr><td>{r['index'] + 1}</td><td>{r['session']}</td><td>{r['endPs'] / MS:.6f}</td>"
            f"<td>{html.escape(json.dumps(r['step'], ensure_ascii=False))}</td><td>{r['status']}</td></tr>"
            for r in self.engine.results
        )
        links = " ".join(
            f'<a href="wave-{i}.vcd">会话 {i} 波形</a>'
            for i in range(len(self.sessions))
        )
        page = f"""<!doctype html><meta charset="utf-8"><title>仿真验收</title>
        <style>body{{font:16px system-ui;max-width:1000px;margin:3em auto;color:#153442}}td,th{{text-align:left;padding:.55em;border-bottom:1px solid #ddd}}table{{width:100%}}pre{{white-space:pre-wrap}}img{{max-width:100%}}</style>
        <h1>仿真验收 · {self.engine.status}</h1><p>{links} · <a href="events.json">事件</a> · <a href="report.json">报告</a></p>
        <table><tr><th>步骤<th>会话<th>仿真时间 ms<th>操作或条件<th>结论</tr>{rows}</table><h2>串口</h2><pre>{html.escape(text)}</pre>"""
        from urllib.parse import quote

        for image in self.images:
            page += f'<h2>{html.escape(image)}</h2><img src="screenshots/clock-{quote(image)}"><br><img src="screenshots/{quote(image)}">'
        (self.out / "report.html").write_bytes(page.encode())
        return result


class DesktopLink:
    def __init__(self, desk, h, pid, project, ctrl, timeout):
        self.desk = desk
        self.h = h
        self.pid = pid
        self.project = project
        self.ctrl = ctrl
        self.timeout = timeout
        self.folder = ctrl.out / "raw"

    def guard(self):
        if time.monotonic() > self.deadline or self.desk.owner(self.h) != self.pid:
            raise EvidenceMissing("仿真窗口退出或墙钟超时")

    def cmd(self, code):
        self.desk.gui.PostMessage(self.h, self.desk.con.WM_COMMAND, code, 0)

    def send(self, now, edges, image):
        from core.driver import CMD_PAUSE_SIM, CMD_RUN_SIM

        if image:
            self.cmd(CMD_PAUSE_SIM)
        reply(self.folder, now, edges)
        if image:
            from .verify import capture_time, export_frame

            time.sleep(0.5)
            capture_time(self.h, self.ctrl.out / "screenshots" / ("clock-" + image))
            p = export_frame(self.h, self.pid, self.project, len(self.ctrl.images))
            p.rename(self.ctrl.out / "screenshots" / image)
            self.cmd(CMD_RUN_SIM)

    def session(self):
        from core.driver import CMD_RUN_SIM, CMD_STOP_SIM

        self.deadline = time.monotonic() + self.timeout
        path = self.folder / "stream.raw"
        self.cmd(CMD_RUN_SIM)
        try:
            # Proteus sometimes reopens in the debugger, paused at t=0.
            # Resume only this process and only before the first callback.
            resumed = False
            opened = None
            while not path.exists() or path.stat().st_size == 0:
                self.guard()
                if path.exists():
                    opened = opened or time.monotonic()
                    if not resumed and time.monotonic() - opened > 1.5:
                        self.cmd(CMD_RUN_SIM)
                        resumed = True
                time.sleep(0.02)
            self.ctrl.pump(path, self)
        finally:
            if (
                path.exists()
                and not (self.folder / "reply.txt").exists()
                and self.ctrl.engine.status == "running"
                and len(self.ctrl.sessions) == getattr(self.ctrl, "session", -1)
            ):
                reply(self.folder, self.ctrl.stream.now, None)
            self.cmd(CMD_STOP_SIM)
            time.sleep(0.7)
        path.rename(self.folder / f"{len(self.ctrl.sessions) - 1}.raw")


def restore(src, out, project, binding):
    saved = read_json(evidence_file(src, "replay.json"))
    keys(saved, {"binding", "files", "result", "events", "waves"}, set(), "replay")
    recorded = saved["binding"]
    keys(recorded, set(binding), set(), "binding")
    require(
        recorded == dict(binding, project=recorded["project"]),
        "工程、固件、场景或模型摘要不符",
    )
    require(
        isinstance(recorded["project"], str)
        and re.fullmatch("[a-f0-9]{64}", recorded["project"]),
        "原生工程摘要无效",
    )
    report = read_json(evidence_file(src, "report.json"))
    require(
        isinstance(report, dict)
        and report.get("command") == "run"
        and report.get("protocolVersion") == 1
        and report.get("inputs") == binding["inputs"]
        and report.get("result") == saved["result"],
        "原始运行报告不匹配",
    )
    checks = report.get("checks")
    verdict = (
        saved["result"].get("verdict") if isinstance(saved["result"], dict) else None
    )
    code = (
        {"pass": 0, "fail": 1, "untested": 3}.get(verdict)
        if isinstance(verdict, str)
        else None
    )
    require(
        code is not None
        and report.get("exitCode") == code
        and report.get("status") == verdict
        and report.get("stage") == ("complete" if not code else "assert")
        and isinstance(checks, dict)
        and checks.get("function") == verdict
        and all(
            checks.get(k) == "pass"
            for k in ("readback", "sdfComparison", "nativeSdf", "execution")
        )
        and (not binding["firmware"] or checks.get("firmwareCopy") == "pass"),
        "缺少对应原生采集的检查结果",
    )
    require(not (src / "project").is_symlink(), "工程目录不应为链接")
    # zlib versions can encode the same members differently. Validate the
    # exact archived copy and compare every extracted member to today's build.
    original = evidence_file(src / "project", project.name, recorded["project"] or "")
    require(
        injection._read(original)[1] == injection._read(project)[1],
        "采集工程内容与重建接线不符",
    )
    shutil.copyfile(original, project)
    binding["project"] = recorded["project"]
    require(isinstance(saved["files"], dict), "证据目录应为对象")
    for folder in ("raw", "screenshots"):
        root = src / folder
        require(not root.is_symlink(), "证据目录不应为链接")
        if root.exists():
            require(
                all(f"{folder}/{p.name}" in saved["files"] for p in root.iterdir()),
                "证据目录含未登记文件",
            )
    for name, sha in saved["files"].items():
        require(
            re.fullmatch(
                r"raw/(?:project\.SDF|[0-9]+\.raw)|screenshots/[^/\\:]+\.[pP][nN][gG]",
                name,
            )
            and isinstance(sha, str)
            and re.fullmatch("[a-f0-9]{64}", sha),
            "无效证据路径或摘要",
        )
        shutil.copyfile(evidence_file(src, name, sha), out / name)
    return saved


def execute(args, report):
    plan = read_json(args.scenario)
    out = args.out.resolve()
    source = args.project.resolve()
    require(integer(args.timeout, 1, 7200), "timeout 需要 1–7200 秒")
    ctrl = Controller(plan, out)
    out.mkdir(parents=True)
    raw = out / "raw"
    raw.mkdir()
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
    sdf = raw / "project.SDF"
    checks = report["checks"]
    binding = {
        "version": 1,
        "inputs": inputs,
        "model": SHA,
        "project": digest(project),
        "firmware": {f["program"]: f["sha256"] for f in after["firmware"]},
    }
    if args.replay:
        report["stage"] = "replay"
        saved = restore(args.replay.resolve(), out, project, binding)
        injection._compare_sdf(evidence_file(raw, sdf.name), project.name, after, taps)
        checks["sdfComparison"] = "pass"
        while ctrl.engine.status == "running":
            ctrl.pump(evidence_file(raw, f"{len(ctrl.sessions)}.raw"))
    else:
        from .desktop import Desktop

        desk = Desktop(desktop_path(args.pds))
        model = evidence_file(MODEL.parent, MODEL.name, SHA)
        shutil.copyfile(model, project.parent / model.name)
        with desk.open(project, env=dict(os.environ, PRQ_RUN_DIR=str(raw))) as (h, pid):
            desk.export(h, pid, sdf)
            injection._compare_sdf(sdf, project.name, after, taps)
            checks["nativeSdf"] = checks["sdfComparison"] = "pass"
            report["stage"] = "capture"
            link = DesktopLink(desk, h, pid, project, ctrl, args.timeout)
            while ctrl.engine.status == "running":
                link.session()
        checks["execution"] = "pass"
    require(unchanged() and digest(project) == binding["project"], "工程发生变化")
    for name, signature in binding["firmware"].items():
        evidence_file(project.parent, name, signature)
    files = {
        p.relative_to(out).as_posix(): digest(p)
        for folder in (raw, out / "screenshots")
        for p in folder.iterdir()
    }
    expected = {"raw/project.SDF", *(f"raw/{i}.raw" for i in range(len(ctrl.sessions)))}
    for name in ctrl.images:
        expected.update((f"screenshots/{name}", f"screenshots/clock-{name}"))
    require(expected == files.keys(), "会话、原始回调或截图集合不符")
    result = ctrl.publish()
    receipt = {
        "binding": binding,
        "files": files,
        "result": result,
        "events": digest(out / "events.json"),
        "waves": [digest(out / f"wave-{i}.vcd") for i in range(len(ctrl.sessions))],
    }
    if args.replay:
        require(receipt == saved, "重新计算的步骤、事件、截图或波形不匹配")
        for name in [
            "events.json",
            "serial.log",
            "wave.vcd",
            *(f"wave-{i}.vcd" for i in range(len(ctrl.sessions))),
        ]:
            if (args.replay / name).exists() or (args.replay / name).is_symlink():
                evidence_file(args.replay, name, digest(out / name))
    report["source"] = "replay" if args.replay else "vsm"
    save(out / "replay.json", receipt)
    report["result"] = result
    checks["function"] = ctrl.engine.status
    if ctrl.engine.status != "pass":
        last = ctrl.engine.results[-1]
        report["evaluation"] = {
            "firstDifference": {
                "signal": f"steps[{last['index']}]",
                "expected": last["step"],
                "actual": last.get("evidence"),
                "session": last["session"],
                "ps": last["endPs"],
                "reason": "仿真等待超时",
            }
        }
        report.update(stage="assert", error=f"步骤 {ctrl.engine.index + 1} 条件超时")
        return 3 if ctrl.engine.status == "untested" else 1
    report["stage"] = "complete"
    return 0
