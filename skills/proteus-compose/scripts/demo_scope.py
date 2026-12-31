"""Render the recorded control frames and pins in a separate, labelled replay window."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proteus_compose.digital_wave import read_vcd
from proteus_compose.dual_trace import decode
from proteus_compose.pipeline import digest


def plot(source, target):
    import matplotlib as mpl

    mpl.use("Agg")
    import matplotlib.pyplot as plt

    mpl.rcParams["font.sans-serif"] = [
        "Heiti SC",
        "Microsoft YaHei",
        "Noto Sans CJK SC",
        "DejaVu Sans",
    ]
    mpl.rcParams["axes.unicode_minus"] = False
    s, _, end = read_vcd(source.read_text(encoding="utf-8"))
    axes = decode(s, end_ps=end)
    fig, (p, q) = plt.subplots(
        2, 1, figsize=(16, 8.4), dpi=100, height_ratios=[1.35, 1], sharex=True
    )
    fig.subplots_adjust(left=0.11, right=0.962, top=0.825, bottom=0.15, hspace=0.12)
    fig.text(
        0.045,
        0.92,
        "双轴位置与限位联锁    /    独立测量副本 · 历史波形回放",
        fontsize=26,
        weight="bold",
    )
    fig.text(
        0.046,
        0.868,
        "同版固件   ·   顺序回零、单端夹持、双端同步、K6 限位、解除与释放   ·   横轴为仿真时间",
        fontsize=16,
    )
    colors = ["#1563af", "#cc530f"]
    for i, label in enumerate(("主轴 M", "从轴 S"), 1):
        rows = axes[i]["frames"]
        p.plot(
            [r["ps"] / 1e9 for r in rows],
            [r["pos"] for r in rows],
            color=colors[i - 1],
            label=label,
            lw=2.5,
            linestyle="-" if i == 1 else "--",
        )
    p.legend(loc="upper right", fontsize=16)
    p.set_ylabel("节点位置 (°)", fontsize=16)
    labels = ["K6 低有效", "主轴停驱", "从轴停驱", "主轴夹持", "从轴夹持"]
    for k, key in enumerate(["LIMIT2", "STOP1", "STOP2", "CLAMP1", "CLAMP2"]):
        rows = s[key] + [[end, s[key][-1][1]]]
        q.step(
            [t / 1e9 for t, v in rows],
            [4 - k + (0.62 * int(v) if v in "01" else float("nan")) for t, v in rows],
            where="post",
            lw=2.2,
            color=("#992658" if not k else colors[(k - 1) % 2]),
        )
    q.set_yticks([4.3 - k for k in range(5)], labels)
    q.set_xlabel("仿真时间 (ms)", fontsize=15)
    t = next(t / 1e9 for t, v in s["LIMIT2"] if t > 1e9 and v == "0")
    for ax in (p, q):
        ax.set_xlim(0, end / 1e9)
        ax.grid(alpha=0.28)
        ax.tick_params(labelsize=14)
        ax.axvline(t, color="#992658", ls=":", lw=2)
    p.text(t + 35, 58, f"K6   {t:.0f} ms", color="#992658", fontsize=16)
    fig.text(
        0.045,
        0.036,
        f"来源   build/demo/sequence/wave.vcd     SHA-256   {digest(source)[:16]}…       位置取自双端 UART 帧，数字通道取自引脚。",
        fontsize=14,
    )
    fig.savefig(target)
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", type=Path, required=True)
    plot(ROOT / "build/demo/sequence/wave.vcd", ap.parse_args().o)
