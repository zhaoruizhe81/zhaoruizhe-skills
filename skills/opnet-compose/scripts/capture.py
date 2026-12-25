"""Capture native output through EOF, including writers inherited by a launcher."""

import os
import subprocess
import threading
import time

from diagnostics import EnvironmentFailure


def capture(stage, command, cwd, env, path, timeout, limit=2**22):
    process = subprocess.Popen(
        [str(x) for x in command],
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        bufsize=0,
    )
    deadline = time.monotonic() + timeout
    errors = []

    def drain():
        remaining = limit
        try:
            with process.stdout as stream, path.open("wb") as log:
                while data := stream.read(min(65536, remaining + 1)):
                    log.write(data[:remaining])
                    remaining -= len(data)
                    if remaining < 0:
                        raise EnvironmentFailure(f"{stage}: log limit")
        except (OSError, EnvironmentFailure) as exc:
            errors.append(exc)

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        reader.join(timeout)
        if reader.is_alive():
            raise EnvironmentFailure(f"{stage}: output timeout")
        if errors:
            raise errors[0]
        return process.wait(timeout=max(0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired as exc:
        raise EnvironmentFailure(f"{stage}: process timeout") from exc
    finally:
        if process.poll() is None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    timeout=8,
                    check=False,
                )
            else:
                process.kill()
            process.wait(timeout=5)
        reader.join(1)
