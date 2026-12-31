"""Time the closed-loop run without changing the recorded inputs or the simulated clock."""

import argparse, sys, json, time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proteus_compose import scenario_run as run
from proteus_compose.cli import main


def acquire(project, case, out, timeout, pause_at=None, delay=0):
    original = run.DesktopLink.send
    start = time.monotonic_ns()
    timeline = []
    paused = False

    def timed(self, now, edges, image):
        nonlocal paused
        timeline.append([now, time.monotonic_ns() - start])
        if pause_at is not None and now >= pause_at * 10**9 and not paused:
            from core.driver import CMD_PAUSE_SIM

            self.cmd(CMD_PAUSE_SIM)
            paused = True
            self.deadline = min(self.deadline, time.monotonic() + 3)
        if delay:
            time.sleep(delay / 1000)
        return original(self, now, edges, image)

    def guard(self):
        if time.monotonic() > self.deadline:
            from PIL import ImageGrab

            if paused:
                data = (self.folder / "stream.raw").read_bytes().splitlines()
                last = next(
                    int(line[2:]) for line in reversed(data) if line.startswith(b"T ")
                )
                timeline.append([last, time.monotonic_ns() - start])
            box = self.desk.gui.GetWindowRect(self.h)
            if self.desk.owner(self.desk.gui.GetForegroundWindow()) == self.pid:
                ImageGrab.grab(bbox=box).save(out / "timeout.png")
        check(self)

    check = run.DesktopLink.guard
    with (
        patch.object(run.DesktopLink, "send", timed),
        patch.object(run.DesktopLink, "guard", guard),
    ):
        try:
            return main(
                [
                    "run",
                    str(project),
                    "--scenario",
                    str(ROOT / f"examples/demo/cases/{case}.json"),
                    "-o",
                    str(out),
                    "--timeout",
                    str(timeout),
                ]
            )
        finally:
            if out.is_dir():
                with (out / "clock.json").open("x") as f:
                    json.dump(
                        dict(
                            ticksPsNs=timeline,
                            totalNs=time.monotonic_ns() - start,
                            pauseAtMs=pause_at,
                            replyDelayMs=delay,
                        ),
                        f,
                    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("project", type=Path)
    p.add_argument("case")
    p.add_argument("-o", type=Path, required=True)
    p.add_argument("--timeout", type=int, default=720)
    p.add_argument("--pause-at-ms", type=int)
    p.add_argument("--reply-delay-ms", type=int, default=0)
    a = p.parse_args()
    if a.o.exists():
        raise FileExistsError(a.o)
    sys.exit(
        acquire(a.project, a.case, a.o, a.timeout, a.pause_at_ms, a.reply_delay_ms)
    )
