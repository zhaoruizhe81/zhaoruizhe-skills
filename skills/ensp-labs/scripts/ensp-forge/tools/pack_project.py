"""把抓到的配置打包成 eNSP 工程目录结构。

产物布局（与 eNSP 官方样例一致）：
    <out>/<工程名>.topo
    <out>/<UUID>/vrpcfg.zip      内含 vrpcfg.cfg
    <out>/<UUID>/statemach.efs   从官方样例复制的通用模板

eNSP 打开这个目录里的 .topo，设备启动时会从 flash 加载 vrpcfg.zip，
配置直接生效，不需要 console 下发。

用法：
    python3 tools/pack_project.py <vrpcfg目录> <输出目录> [statemach.efs模板]
"""

from __future__ import annotations

import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TOPO = ROOT / "out/a1/A1_连锁餐饮企业园区网.topo"
VERSION_HEADER = "[V200R003C00]"

DEV_RE = re.compile(r'<dev\s+id="([^"]+)"\s+name="([^"]+)"')


def read_devices(topo: Path) -> list[tuple[str, str]]:
    """从 .topo 里按出现顺序取 (dev_id, name)。"""
    text = topo.read_text(encoding="utf-8", errors="replace")
    return DEV_RE.findall(text)


def to_config(text: str) -> list[str]:
    """把 CLI 脚本转成 VRP 配置态文本。

    我们生成的 cfg 是「命令脚本」（带 system-view / quit），
    而 vrpcfg.cfg 是「配置态快照」，靠顶格的命令开启新段落、用 # 分隔。
    VRP 加载 cfg 时逐行按配置解析，遇到 system-view 会报错。
    """
    out: list[str] = []
    for line in text.replace("\r\n", "\n").splitlines():
        s = line.rstrip()
        t = s.strip()
        if not t or t.startswith("!") or t.startswith("#"):
            continue
        if t in ("system-view", "return", "quit", "undo info-center enable"):
            continue
        if s[:1] in (" ", "\t"):
            out.append(s)          # 子命令保持缩进
        else:
            if out:
                out.append("#")
            out.append(t)          # 顶格命令开启新段落
    return out


def normalise(text: str) -> str:
    """保证 vrpcfg.cfg 的首行空行 + 版本头 + 结尾 return。"""
    if text.lstrip().startswith(VERSION_HEADER):
        return text if text.startswith("\n") else "\n" + text
    body = to_config(text)
    while body and body[-1] == "#":
        body.pop()
    return "\n" + VERSION_HEADER + "\n#\n" + "\n".join(body) + "\n#\nreturn\n"


def main() -> int:
    cfg_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "out/a1/vrpcfg"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "out/a1-pack"
    efs = Path(sys.argv[3]) if len(sys.argv) > 3 else None

    if not cfg_dir.is_dir():
        print(f"配置目录不存在：{cfg_dir}")
        return 1

    devices = read_devices(TOPO)
    if not devices:
        print("从 .topo 里没读到设备")
        return 1

    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(TOPO, out / TOPO.name)

    packed = skipped = 0
    for dev_id, name in devices:
        src = cfg_dir / f"{name}.cfg"
        if not src.is_file():
            skipped += 1
            continue
        d = out / dev_id
        d.mkdir(parents=True, exist_ok=True)
        text = normalise(src.read_text(encoding="utf-8"))
        with zipfile.ZipFile(d / "vrpcfg.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("vrpcfg.cfg", text)
        if efs and efs.is_file():
            shutil.copy2(efs, d / "statemach.efs")
        print(f"  OK   {name:12} {dev_id}")
        packed += 1

    print(f"\n打包 {packed} 台，跳过 {skipped} 台（无配置）→ {out}")
    if efs is None:
        print("注意：未提供 statemach.efs 模板，eNSP 打开时可能自己生成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
