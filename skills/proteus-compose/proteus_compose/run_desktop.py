"""Proteus 窗口的打开、重启、闭环应答与异常归档。"""

import os
import shutil
import time

from .evidence_io import EvidenceMissing, digest, evidence_file
from .health_session import classify, desktop_lock, paused_clock
from .health_session import sdf_name as _sdf_name
from .injection_review import compare_sdf as _compare_sdf
from .run_io import reply
from .runtime import RUN_MODEL as MODEL
from .runtime import RUN_SHA256 as SHA
from .validation import require


class DesktopLink:
    def __init__(self, desk, h, pid, project, ctrl, timeout, *, respond=reply):
        self.respond = respond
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
        self.respond(self.folder, now, edges)
        if image:
            from .desktop_windows import capture_time, export_frame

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
                self.respond(self.folder, self.ctrl.stream.now, None)
            if self.desk.gui.owned(self.h):
                self.cmd(CMD_STOP_SIM)
                time.sleep(0.7)
        path.rename(self.folder / f"{len(self.ctrl.sessions) - 1}.raw")


def _capture(desk, project, raw, ctrl, binding, after, taps, unchanged, report, timeout,
             *, respond=reply, compare_sdf=_compare_sdf):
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
                compare_sdf(sdf, project.name, after, taps)
                report['checks']['nativeSdf'] = report['checks']['sdfComparison'] = 'pass'
                report['stage'] = 'capture'
                link = DesktopLink(desk, h, pid, project, ctrl, timeout, respond=respond)
                while ctrl.engine.status == 'running':
                    link.session()
                    if ctrl.restart_pending == 'reopen':
                        break
                identity()
                desk.journal.mark('identity', projectSha256=binding['project'], firmware=binding['firmware'])
            identity()
            path = desk.journal.path
            windows.append({'file': path.name, 'sha256': digest(path)})


def capture(exe, ctrl, project, binding, after, taps, unchanged, report, timeout,
            *, respond=reply, compare_sdf=_compare_sdf):
    from .desktop import Desktop

    out = ctrl.out
    raw = out / 'raw'
    desk = Desktop(exe)
    model = evidence_file(MODEL.parent, MODEL.name, SHA)
    shutil.copyfile(model, project.parent / model.name)
    try:
        _capture(desk, project, raw, ctrl, binding, after, taps, unchanged, report, timeout,
                 respond=respond, compare_sdf=compare_sdf)
    except Exception as exc:
        completed = ctrl.sessions[:len(list(raw.glob('[0-9]*.raw')))]
        report['partial'] = {
            'completed': completed,
            'fault': classify(exc, stage=report['stage']),
            'files': {f"raw/{s['index']}.raw": digest(raw / f"{s['index']}.raw") for s in completed},
            'logs': sorted(p.name for p in out.glob('desktop-*.jsonl')),
        }
        ctrl.save_partial()
        raise
    report["checks"]["execution"] = "pass"
