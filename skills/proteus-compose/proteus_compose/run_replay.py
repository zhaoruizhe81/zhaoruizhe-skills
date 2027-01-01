"""按原始回调重建会话，实采和回放共用同一份证据格式与校验。"""

import html
import json
import re
import shutil

from .digital_wave import to_vcd
from .evidence_io import digest, evidence_file
from .health_session import sdf_name as _sdf_name
from .health_session import verify_windows
from .injection_review import compare_sdf as _compare_sdf
from .project_io import read_project
from .run_io import pump
from .run_scheduler import Scheduler
from .signal_time import MS
from .validation import keys, read_json, require


def save(path, obj):
    with path.open("xb") as f:
        f.write(
            (
                json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
            ).encode()
        )


class Controller(Scheduler):
    def __init__(self, plan, out):
        super().__init__(plan)
        self.out = out
        self.images = {}
        self.pauses = {}

    def advance(self, now, lines):
        decision, image = super().advance(now, lines)
        if decision is None:
            wave = self.out / f"wave-{self.session}.vcd"
            wave.write_bytes(to_vcd(self.stream.channels, 0, now).encode())
        return decision, image

    def pump(self, path, live=None):
        self.begin()
        pump(path, self.advance, self.screenshot, live)

    def save_partial(self):
        save(self.out / 'partial-events.json', self.events)

    def screenshot(self, image, now):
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
        read_project(original)[1] == read_project(project)[1],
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


def replay(src, ctrl, project, binding, after, taps, report, *, compare_sdf=_compare_sdf):
    """从原生回执逐段恢复。不沿用原报告的实采检查状态。"""
    report["stage"] = "replay"
    raw = ctrl.out / 'raw'
    saved = restore(src.resolve(), ctrl.out, project, binding)
    for i in range(len(binding.get('windows', [None]))):
        compare_sdf(evidence_file(raw, _sdf_name(i)), project.name, after, taps)
    report["checks"]["sdfComparison"] = "pass"
    while ctrl.engine.status == "running":
        ctrl.pump(evidence_file(raw, f"{len(ctrl.sessions)}.raw"))
    return saved


def finish(ctrl, project, binding, unchanged, report, src=None, saved=None):
    out = ctrl.out
    raw = out / 'raw'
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
    if src:
        require(receipt == saved, "重新计算的步骤、事件、截图或波形不匹配")
        for name in [
            "events.json",
            "serial.log",
            "wave.vcd",
            *(f"wave-{i}.vcd" for i in range(len(ctrl.sessions))),
        ]:
            if (src / name).exists() or (src / name).is_symlink():
                evidence_file(src, name, digest(out / name))
    return receipt
