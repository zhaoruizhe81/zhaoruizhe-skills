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
from .health_session import desktop_lock, paused_clock, read_journal
from .instruments import keys, read_json, require
from .pipeline import EvidenceMissing, digest, evidence_file
from .run_decode import Decoder
from .run_io import MODEL, MS, SHA, Stream, Wiring, integer, reply
from .run_steps import Engine


def register(sub):
    p = sub.add_parser("run", help="按仿真时间闭环操作并验收工程，或离线复判")
    p.add_argument("project", type=Path)
    p.add_argument("--scenario", required=True, type=Path)
    p.add_argument("--manifest", type=Path, help="核对 v3 节点与工程绑定")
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
        {"inputs", "decoders", "timeoutMs", "tickMs", "interactions"},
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
        if op in ("uart", "expectPosition", "regex", "oled", "pixel", "i2c", "pwm", "spi", "quadrature"):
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
        self.pauses = {}
        self.transitions = []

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
            sample = s.pot_sample(name, target)
            self.record([sample])
            if sample.get("status") == "waiting":
                return [], None
            volts = sample["value"]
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
            else self.engine.advance(now, self.buffer, s.channels, analog=s.analog)
        )
        self.buffer = []
        for r in self.engine.results[count:]:
            r["session"] = self.session - int(r["step"].get("action") in ("restart", "reopen"))
        step = actions[0] if actions else {}
        if actions:
            self.record(
                [{"ps": now, "kind": "action", "source": "controller", "value": step}]
            )
        # An immediate restart still needs a non-empty first VCD window.
        if step.get("action") in ("restart", "reopen"):
            self.restart_pending = step["action"]
        if now > 0 and (self.restart_pending or self.engine.status != "running"):
            require(not s.expected, "会话结束前仍有未执行输入")
            s.verify_inputs()
            self.record(s.input_events())
            self.record(self.decoder.update(s.channels, now, final=True))
            self.transitions.append(self.restart_pending or "stop")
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
        if self.desk.proc.poll() is not None or not self.desk.gui.IsWindow(self.h):
            raise EvidenceMissing("SESSION.EXIT 仿真窗口提前关闭")
        self.desk.gui.checked(self.h)
        if time.monotonic() > self.deadline:
            if not self.desk.gui.IsWindowEnabled(self.h):
                raise EvidenceMissing("SESSION.DIALOG 主窗被禁用，请核对模态窗口")
            if self.desk.journal.ps is None:
                raise EvidenceMissing("SESSION.FIRST_FRAME 超时前未收到可判读首帧")
            raise EvidenceMissing("SESSION.TIMEOUT 仿真墙钟超时")

    def cmd(self, code):
        self.desk.gui.PostMessage(self.h, self.desk.con.WM_COMMAND, code, 0)

    def send(self, now, edges, image):
        from core.driver import CMD_PAUSE_SIM, CMD_RUN_SIM

        log = self.desk.journal
        log.callback(now, f"T {now}")
        if edges:
            log.side_effects = True
            log.mark('dispatch', count=len(edges), step=self.ctrl.engine.index)
        if image:
            self.cmd(CMD_PAUSE_SIM)
        reply(self.folder, now, edges)
        if image:
            from .verify import capture_time, export_frame

            time.sleep(0.5)
            clock = self.ctrl.out / "screenshots" / ("clock-" + image)
            capture_time(self.desk.gui.checked(self.h), clock)
            timing = dict(requestedPs=now, **paused_clock(clock))
            self.ctrl.pauses[image] = timing
            log.mark('screenshot', image=image, clockSha256=digest(clock), **timing)
            self.guard()
            p = export_frame(self.h, self.pid, self.project, len(self.ctrl.images))
            p.rename(self.ctrl.out / "screenshots" / image)
            self.cmd(CMD_RUN_SIM)

    def session(self):
        from core.driver import CMD_RUN_SIM, CMD_STOP_SIM

        self.deadline = time.monotonic() + self.timeout
        path = self.folder / "stream.raw"
        require(not any(os.path.lexists(self.folder / n) for n in ('stream.raw', 'reply.txt', 'reply.tmp')),
                '会话目录有未归档输入或回调')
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
            self.desk.journal.mark('end', index=self.ctrl.session, transition=self.ctrl.transitions[-1],
                                   verdict=self.ctrl.engine.status)
        finally:
            if (
                path.exists()
                and not (self.folder / "reply.txt").exists()
                and self.ctrl.engine.status == "running"
                and len(self.ctrl.sessions) == getattr(self.ctrl, "session", -1)
            ):
                reply(self.folder, self.ctrl.stream.now, None)
            if self.desk.gui.owned(self.h):
                self.cmd(CMD_STOP_SIM)
                time.sleep(0.7)
        path.rename(self.folder / f"{len(self.ctrl.sessions) - 1}.raw")


def restore(src, out, project, binding):
    saved = read_json(evidence_file(src, "replay.json"))
    keys(saved, {"binding", "files", "result", "events", "waves"}, set(), "replay")
    recorded = saved["binding"]
    keys(recorded, set(binding), {'windows'}, "binding")
    if 'windows' in recorded:
        windows = recorded['windows']
        require(isinstance(windows, list) and windows, '原生窗口记录无效')
        for window in windows:
            keys(window, {'file', 'sha256'}, set(), 'window')
            name = window['file']
            require(isinstance(name, str) and re.fullmatch(r'desktop-[a-f0-9]{32}\.jsonl', name)
                    and not (out / name).exists(), '原生窗口文件路径无效或重复')
            shutil.copyfile(evidence_file(src, name, window['sha256'] or ''), out / name)
        binding['windows'] = windows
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
                r"raw/(?:project\.SDF|window-[1-9][0-9]*\.SDF|[0-9]+\.raw)|screenshots/[^/\\:]+\.[pP][nN][gG]",
                name,
            )
            and isinstance(sha, str)
            and re.fullmatch("[a-f0-9]{64}", sha),
            "无效证据路径或摘要",
        )
        shutil.copyfile(evidence_file(src, name, sha), out / name)
    return saved


def _sdf_name(i):
    return 'project.SDF' if i == 0 else f'window-{i}.SDF'


def verify_windows(folder, sessions, transitions, images, binding):
    windows = binding.get('windows')
    pauses = {}
    if 'windows' not in binding:
        require('reopen' not in transitions, '缺少关闭重开的原生进程记录')
        return pauses
    require(isinstance(windows, list) and len(sessions) == len(transitions) and
            len(windows) == 1 + transitions.count('reopen'), '原生窗口数量不符')
    index = 0
    previous_pid = None
    for i, window in enumerate(windows):
        require(isinstance(window, dict) and isinstance(window.get('file'), str)
                and re.fullmatch(r'desktop-[a-f0-9]{32}\.jsonl', window['file'])
                and isinstance(window.get('sha256'), str), '窗口证据路径或摘要无效')
        rows = read_journal(evidence_file(folder, window['file'], window['sha256']))
        cleanup = rows[-1]
        pid, hwnd = cleanup.get('pid'), cleanup.get('hwnd')
        require(len(rows) >= 4 and type(pid) is int and pid > 0 and pid != previous_pid and type(hwnd) is int and hwnd > 0
                and cleanup.get('exited') is True and cleanup.get('forced') is False and cleanup.get('exitCode') == 0
                and rows[0].get('projectSha256') == binding['project'] and rows[0]['stage'] == 'queued'
                and rows[0]['kind'] == 'run' and rows[2].get('pid') == pid
                and all(r.get('pid') == pid and r.get('hwnd') == hwnd for r in rows[3:]), '窗口归属、工程摘要或退出状态异常')
        previous_pid = pid
        sdf = _sdf_name(i)
        require([r.get('sha256') for r in rows if r['stage'] == 'sdf' and r.get('file') == sdf] ==
                [digest(evidence_file(folder / 'raw', sdf))], '窗口与 SDF 不匹配')
        expected = ['queued', 'launch', 'launched', 'open', 'export', 'sdf']
        first = index
        while index < len(sessions):
            expected.extend(['run', 'firstCallback', 'end', 'stop'])
            transition = transitions[index]
            index += 1
            if transition != 'restart':
                break
        expected.extend(['identity', 'close', 'cleanup'])
        require([r['stage'] for r in rows if r['stage'] not in ('resume', 'dispatch', 'pause', 'screenshot')] == expected,
                '原生会话动作顺序不符')
        require([r.get('index') for r in rows if r['stage'] == 'end'] == list(range(first, index)),
                '原生窗口内会话编号错位')
        identity = rows[-3]
        require(identity.get('projectSha256') == binding['project'] and identity.get('firmware') == binding['firmware'],
                '窗口结束时的工程或固件不符')
        expected_segment = -1
        for r in rows:
            if r['stage'] == 'run':
                expected_segment += 1
            require(r['segment'] == expected_segment, '窗口内会话编号不连续')
            if r['stage'] == 'firstCallback':
                require(r['simPs'] == 0, '会话未从零开始')
            if r['stage'] == 'end':
                j = r.get('index')
                require(type(j) is int and 0 <= j < len(sessions) and r['simPs'] == sessions[j]['endPs']
                        and r.get('transition') == transitions[j], '分段时刻或重启方式与原始记录不符')
            if r['stage'] == 'screenshot':
                image = r.get('image')
                require(image in images and image not in pauses and images[image]['clockSha256'] == r.get('clockSha256')
                        and images[image]['session'] == first + expected_segment
                        and images[image]['requestedPs'] == r.get('requestedPs') == r['simPs'] and type(r.get('pausedPs')) is int
                        and r.get('resolutionPs') in (1000, 10**6) and r['pausedPs'] + r['resolutionPs'] > r['requestedPs'],
                        '暂停原图与截图请求不符')
                pauses[image] = {key: r[key] for key in ('requestedPs', 'pausedPs', 'resolutionPs')}
    require(index == len(sessions) and pauses.keys() == images.keys(), '会话或截图时刻记录缺失')
    return pauses


def _capture(desk, project, raw, ctrl, binding, after, taps, unchanged, report, timeout):
    def identity():
        require(unchanged() and digest(project) == binding['project'], '重开前后工程发生变化')
        for name, signature in binding['firmware'].items():
            evidence_file(project.parent, name, signature)
        evidence_file(project.parent, MODEL.name, SHA)

    windows = binding['windows'] = []
    with desktop_lock():
        while ctrl.engine.status == 'running':
            identity()
            sdf = raw / _sdf_name(len(windows))
            report['stage'] = 'export'
            with desk.open(project, env=dict(os.environ, PRQ_RUN_DIR=str(raw))) as (h, pid):
                desk.export(h, pid, sdf)
                injection._compare_sdf(sdf, project.name, after, taps)
                report['checks']['nativeSdf'] = report['checks']['sdfComparison'] = 'pass'
                report['stage'] = 'capture'
                link = DesktopLink(desk, h, pid, project, ctrl, timeout)
                while ctrl.engine.status == 'running':
                    link.session()
                    if ctrl.restart_pending == 'reopen':
                        break
                identity()
                desk.journal.mark('identity', projectSha256=binding['project'], firmware=binding['firmware'])
            identity()
            path = desk.journal.path
            windows.append(dict(file=path.name, sha256=digest(path)))


def _step_difference(last, channels):
    if 'interact' in last['step']:
        from .interaction import difference
        return difference(last, channels)
    signal = f"steps[{last['index']}]"
    evidence = last.get('evidence')
    common = dict(session=last['session'], ps=last['endPs'])
    if 'stimulus' not in last['step'] or not isinstance(evidence, dict) or not evidence.get('firstDifference'):
        return dict(common, signal=signal, expected=last['step'], actual=evidence, reason='仿真等待超时')

    event = evidence['firstDifference']
    uncertain = last['status'] == 'untested'
    common.update(step=last['index'], stage=evidence['stage'], event=event)
    if evidence['stage'] == 'response':
        response = event['response']
        reason = response.get('reason') or ('响应缺少有效观测' if uncertain else '未在指定时间内观察到响应')
        common['ps'] = response.get('responsePs') or min(last['endPs'], response.get('deadlinePs', last['endPs']))
        return dict(common, signal=','.join(response['expected']), expected=response['expected'], actual=response.get('actual'),
                    reason=reason)
    if 'row' in event:
        # Locate a late deselection without changing the historical replay receipt.
        trace = channels.get(event['row'], [])
        start = event['scheduledPs']
        level = next((v for t, v in reversed(trace) if t <= start), None)
        if level is None or event['rowLevels'] != ['0']:
            common['ps'] = start
            if level == '0':
                common['ps'] = next(t for t, v in trace if t > start and v != '0')
            return dict(common, signal=event['row'], expected=['0'], actual=event['rowLevels'] if level is not None else None,
                        reason='行选通证据不足' if uncertain else '矩阵行未在整个驱动窗口内选通')
    common['ps'] = event.get('violationPs', event['samplePs'])
    return dict(common, signal=event['pin'], expected=event['expected'],
                actual=event.get('violationLevel', event['observed']),
                reason='输入电平缺少有效观测' if uncertain else '输入回读与驱动不符')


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
        for i in range(len(binding.get('windows', [None]))):
            injection._compare_sdf(evidence_file(raw, _sdf_name(i)), project.name, after, taps)
        checks["sdfComparison"] = "pass"
        while ctrl.engine.status == "running":
            ctrl.pump(evidence_file(raw, f"{len(ctrl.sessions)}.raw"))
    else:
        from .desktop import Desktop

        desk = Desktop(desktop_path(args.pds))
        model = evidence_file(MODEL.parent, MODEL.name, SHA)
        shutil.copyfile(model, project.parent / model.name)
        try:
            _capture(desk, project, raw, ctrl, binding, after, taps, unchanged, report, args.timeout)
        except Exception as exc:
            from .health_session import classify
            completed = ctrl.sessions[:len(list(raw.glob('[0-9]*.raw')))]
            report['partial'] = dict(completed=completed, fault=classify(exc, stage=report['stage']),
                                     files={f"raw/{s['index']}.raw": digest(raw / f"{s['index']}.raw") for s in completed},
                                     logs=sorted(p.name for p in out.glob('desktop-*.jsonl')))
            save(out / 'partial-events.json', ctrl.events)
            raise
        checks["execution"] = "pass"
    ctrl.pauses = verify_windows(out, ctrl.sessions, ctrl.transitions, ctrl.images, binding)
    if ctrl.pauses:
        report['screenshotTimes'] = ctrl.pauses
    require(unchanged() and digest(project) == binding["project"], "工程发生变化")
    for name, signature in binding["firmware"].items():
        evidence_file(project.parent, name, signature)
    files = {
        p.relative_to(out).as_posix(): digest(p)
        for folder in (raw, out / "screenshots")
        for p in folder.iterdir()
    }
    expected = {"raw/project.SDF", *(f"raw/{i}.raw" for i in range(len(ctrl.sessions)))}
    expected.update('raw/' + _sdf_name(i) for i in range(1, len(binding.get('windows', []))))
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
        diff = _step_difference(last, ctrl.stream.channels)
        report["evaluation"] = {"firstDifference": diff}
        reason = diff['reason'] if 'event' in diff else '条件超时'
        report.update(stage="assert", error=f"步骤 {ctrl.engine.index + 1} {reason}")
        return 3 if ctrl.engine.status == "untested" else 1
    report["stage"] = "complete"
    return 0
