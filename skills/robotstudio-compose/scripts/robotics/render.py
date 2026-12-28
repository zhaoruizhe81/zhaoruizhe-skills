"""Stream an offline replay to FFmpeg. Importing the simulator needs no video stack."""

import math
import shutil
import subprocess
import tempfile
from bisect import bisect_right
from fractions import Fraction
from itertools import chain
from pathlib import Path


def _timeline(frames, fps, speed):
    if type(fps) is not int or fps < 1:
        raise ValueError('video.fps 需要正整数')
    if type(speed) not in (int, float) or not math.isfinite(speed) or speed <= 0:
        raise ValueError('video.speed 需要有限正数')
    times = [f.get('t') for f in frames]
    if not times or times[0] != 0:
        raise ValueError('trace.frames 需要 t=0 的首帧')
    for i, t in enumerate(times):
        if type(t) not in (int, float) or not math.isfinite(t) or (i and t <= times[i - 1]):
            raise ValueError(f'trace.frames[{i}].t 需要严格递增的有限时间')
    # Use the last observed snapshot, never a future tool / grip / lock state.
    period = Fraction(str(speed)) / fps
    last = math.ceil(Fraction(str(times[-1])) / period)
    previous = (bisect_right(times, float(n * period)) - 1 for n in range(last))
    return chain(previous, (len(times) - 1,))


def _cover(frames):
    end = frames[-1]['t'] or 1

    def score(i):
        row = frames[i]
        activity = sum(
            2 * bool(r.get('tool'))
            + bool(r.get('held'))
            + (r.get('op') in ('navigate', 'move', 'scan', 'path', 'arc'))
            for r in row['robots'].values()
        )
        return activity - abs(row['t'] / end - 0.63)

    return max(range(len(frames)), key=score)


def _encode(ffmpeg, view, indices, cover, folder, fps):
    width, height = view.size
    cmd = [
        ffmpeg,
        '-nostdin',
        '-hide_banner',
        '-loglevel',
        'error',
        '-f',
        'rawvideo',
        '-pixel_format',
        'rgb24',
        '-video_size',
        f'{width}x{height}',
        '-framerate',
        str(fps),
        '-i',
        'pipe:0',
        '-an',
        '-c:v',
        'libx264',
        '-preset',
        'veryfast',
        '-crf',
        '17',
        '-pix_fmt',
        'yuv420p',
        '-movflags',
        '+faststart',
        '-n',
        str(folder / 'run.mp4'),
    ]
    previous, broken = -1, False
    # A seekable error stream avoids a deadlock if the encoder reports many errors.
    with (
        tempfile.TemporaryFile(dir=folder) as errors,
        subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors
        ) as process,
    ):
        try:
            with process.stdin:
                for count, i in enumerate(indices, 1):
                    if previous < cover < i:
                        view.frame(cover).save(folder / 'cover.png')
                    if i != previous:
                        image = view.frame(i)
                        if i == cover:
                            image.save(folder / 'cover.png')
                        pixels = image.tobytes()
                        previous = i
                    process.stdin.write(pixels)
        except BrokenPipeError:
            broken = True
        if process.wait() or broken:
            errors.seek(0)
            message = errors.read(4096).decode('utf-8', 'replace').strip()
            raise ValueError(f'run.mp4 编码失败 (FFmpeg {process.returncode}) {message}')
    image.save(folder / 'finish.png')
    return count


def export(p, trace, verdict, out: Path, *, fps=12, speed=2.0):
    """Export two snapshots and a silent, constant-frame-rate MP4; times are seconds."""
    frames = trace.get('frames', [])
    indices = _timeline(frames, fps, speed)
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise ValueError('run.mp4 需要 PATH 中的 FFmpeg（含 libx264）')
    try:
        from .draw import Replay

        view = Replay(p, trace, verdict, speed)
        cover = _cover(frames)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            folder = Path(tmp)
            count = _encode(ffmpeg, view, indices, cover, folder, fps)
            for name in ('cover.png', 'finish.png', 'run.mp4'):
                (folder / name).replace(out / name)
    except ImportError as exc:
        raise ValueError(f'视频复盘依赖 Pillow、NumPy，缺少 {exc.name}') from exc
    except OSError as exc:
        raise ValueError(f'视频导出失败 {out} {exc}') from exc
    return {
        'frames': count,
        'fps': fps,
        'speed': float(speed),
        'duration': count / fps,
        'sim_duration': frames[-1]['t'],
        'cover_time': frames[cover]['t'],
        'size': list(view.size),
    }
