"""Export the running OLED on a translated copy of the comparison circuit."""

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import time
from unittest.mock import patch

from joint_bench import DRIVER, DRIVER_SHA, digest, main, prepare, require, plan
from proteus_compose import injection, wave
from proteus_compose.verify import capture_time, export_frame


def record(source, dest, interval):
    from scripts.verify_instruments import Desktop
    from core.driver import CMD_RUN_SIM, CMD_STOP_SIM, CMD_PAUSE_SIM
    from core.dsn_builder import DsnBuilder

    require(digest(DRIVER) == DRIVER_SHA and digest(wave.MODEL) == wave.MODEL_SHA256, '模型不符')
    base = dest / 'base/Servo.pdsprj'
    dest.mkdir(parents=True)
    # The default bitmap clips the OLED. Translate the entire sheet, preserving routes.
    with patch.object(DsnBuilder, '_compute_centering_shift', return_value=(70, 49)):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = main(['compose', str(source), '-o', str(base)])
        require(not code, buf.getvalue()[-1000:])
    folder = dest / 'test'
    bench = prepare(base, folder, 'compare')
    settings = folder / 'wave.json'
    args = argparse.Namespace(project=bench, out=dest / 'view', plan=settings)
    paths = dict(project=bench, plan=settings)
    report = dict(command='frames', checks={}, inputs={k: digest(p) for k, p in paths.items()})
    spec = plan('compare')
    project, taps, after, unchanged = injection._prepare(
        args, report, paths, lambda _, b: wave._taps(b, spec['channels'], spec['endPs'])
    )
    desk = Desktop(wave.desktop_path(None))
    for model in (wave.MODEL, DRIVER):
        shutil.copyfile(model, project.parent / model.name)
    env = dict(os.environ, PRQ_WAVE_DIR=str(project.parent), PRQ_JOINT_INPUT=str(folder / 'input.txt'))
    raw = [project.parent / f'group-{i:02d}.raw' for i in range(len(taps.instruments))]
    images = {}
    with desk.open(project, env=env) as (h, pid):
        sdf = project.with_suffix('.SDF')
        desk.export(h, pid, sdf)
        injection._compare_sdf(sdf, project.name, after, taps)
        try:
            for i in range(50):
                desk.gui.PostMessage(h, desk.con.WM_COMMAND, CMD_RUN_SIM, 0)
                time.sleep(interval)
                require(desk.owner(h) == pid, '窗口已关闭')
                desk.gui.PostMessage(h, desk.con.WM_COMMAND, CMD_PAUSE_SIM, 0)
                time.sleep(0.4)
                stamp = project.parent / f'time-{i}.png'
                capture_time(h, stamp)
                export_frame(h, pid, project, i)
                image = project.parent / f'frame-{i}.png'
                images.update({p.name: digest(p) for p in (image, stamp)})
                print(i, [p.stat().st_size if p.exists() else 0 for p in raw], flush=True)
                if all(wave._finished(p) for p in raw):
                    break
            else:
                raise TimeoutError('未采满窗口')
        finally:
            desk.gui.PostMessage(h, desk.con.WM_COMMAND, CMD_STOP_SIM, 0)
            time.sleep(0.6)
    require(unchanged(), '原件发生变化')
    images.update({p.name: digest(p) for p in [project, project.parent / 'Joint.hex', sdf, *raw]})
    (dest / 'frames.json').write_bytes(json.dumps(images, indent=2).encode())


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest', type=Path)
    p.add_argument('-o', type=Path, required=True)
    p.add_argument('--interval', type=float, default=1.8)
    args = p.parse_args()
    record(args.manifest, args.o.resolve(), args.interval)
