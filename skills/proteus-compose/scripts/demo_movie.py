"""Derive the narration and check recorded frames against the independent desktop captures."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proteus_compose.instruments import read_json, require
from proteus_compose.pipeline import digest

LINES = {
    "circuit": "主从两块控制器通过串口交换位置。",
    "master": "主轴先寻零，按 K1。",
    "slave": "从轴开始寻零，按 K5。",
    "zero": "两轴已回零。",
    "menu-G": "在终端右键粘贴 G 和换行。",
    "close": "收到夹紧指令，等待两端反馈。",
    "single": "只合上 SW1，单端到位，禁止运动。",
    "positive": "合上 SW2，两端到位，主从位置同步上升。",
    "negative": "两轴换向，位置变为负值。",
    "limit": "按 K6，从轴限位触发双轴联停。",
    "stopped": "夹持保持，释放限位后输入 U 解锁。",
    "unlock": "输入 O，松开夹具。",
    "opened": "两端都已松开，输入 H 再次回零。",
    "again": "按 K1 确认主轴原点。",
    "second-slave": "按 K5 确认从轴原点。",
    "second-zero": "键入小写 g 并回车。",
    "second-close": "再次合上两端反馈开关。",
    "second-motion": "新命令启动了第二轮运动。",
    "before-restart": "保持开关闭合，停止后再运行。",
    "restart": "终端提示先松开两端，旧轨迹没有自动启动。",
    "scope": "这是测量副本的历史波形。对照 K6 限位和两端停机线的跳变。",
}


def stamp(t):
    s, ms = divmod(t, 1000)
    return f"{s // 3600:02}:{s // 60 % 60:02}:{s % 60:02},{ms:03}"


def audit(root):
    from PIL import Image, ImageChops, ImageStat

    src = root / "standalone"
    events = read_json(src / "desktop.json")["events"]
    clip = src / "demo.mp4"
    duration = round(
        1000
        * float(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                    clip,
                ]
            )
        )
    )
    marks = [e for e in events if e["name"] in LINES]
    require([m["name"] for m in marks] == list(LINES), "录像步骤缺失或顺序不符")
    timeline = []
    for i, e in enumerate(marks):
        name = e["name"]
        start = e["ms"]
        end = marks[i + 1]["ms"] if i + 1 < len(marks) else duration
        require(0 <= start < end <= duration, "录像时间不足")
        # The screenshot precedes its PNG write. Select a nearby encoded frame.
        if name == "scope":
            ref = Image.open(root / "scope.png").convert("L")
            region = (150, 80, 1750, 920)
        else:
            region = (
                (0, 0, 1920, 1040)
                if name in ("circuit", "before-restart")
                else (78, 169, 528, 419)
            )
            ref = Image.open(src / (name + ".png")).convert("L").crop(region)
        distances = []
        x, y, r, b = region
        for delta in [1300] if name == "scope" else [0, -140, 130, -300]:
            at = max(0, start + delta)
            # 4:2:0 subsamples green text chroma. Compare full-resolution luma at the exact (odd) y.
            raw = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ss",
                    str(at / 1000),
                    "-i",
                    clip,
                    "-frames:v",
                    "1",
                    "-vf",
                    f"crop={r - x}:{b - y}:{x}:{y}:exact=1",
                    "-pix_fmt",
                    "gray",
                    "-f",
                    "rawvideo",
                    "-",
                ]
            )
            shot = Image.frombytes("L", ref.size, raw)
            if name == "scope":
                # Tk decorations are outside the plot. Locate its distinctive interior.
                interior = ref.crop((10, 10, 1550, 760))
                distance = min(
                    ImageStat.Stat(
                        ImageChops.difference(
                            interior, shot.crop((10 + dx, 10 + dy, 1550 + dx, 760 + dy))
                        )
                    ).mean[0]
                    for dx in range(10)
                    for dy in range(20, 41)
                )
            else:
                distance = ImageStat.Stat(ImageChops.difference(ref, shot)).mean[0]
            distances.append((distance, at))
        error, at = min(distances)
        require(error < 3, f"{name} 录像抽帧与原图差异过大 {error:.2f}")
        timeline.append(
            dict(
                name=name,
                startMs=start,
                endMs=end,
                sampleMs=at,
                meanLumaError=round(error, 3),
                line=LINES[name],
            )
        )
    return dict(durationMs=duration, videoSha256=digest(clip), events=timeline)


def write(root, out):
    data = audit(root)
    out.mkdir(parents=True, exist_ok=False)
    (out / "timeline.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    cues = []
    script = [
        "# 双轴同步演示讲解稿",
        "",
        "本人音轨待补。原片为无声连续录屏，时间按录像进度计算。末段回放来自同版固件的独立测量副本 `sequence`，回放中的时间为仿真时间。",
        "",
    ]
    for i, r in enumerate(data["events"], 1):
        start, end = map(stamp, [r["startMs"], r["endMs"]])
        cues.append(f"{i}\n{start} --> {end}\n{r['line']}\n")
        script.append(f"- {start[3:8]}　{r['line']}")
    (out / "demo.srt").write_text("\n".join(cues), encoding="utf-8")
    (out / "讲解稿.md").write_text("\n".join(script) + "\n", encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("-o", "--out", type=Path, required=True)
    write(ROOT / "build/demo", p.parse_args().out)
