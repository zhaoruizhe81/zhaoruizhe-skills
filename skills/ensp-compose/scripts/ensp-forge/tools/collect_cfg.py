"""从在线设备抓 `display current-configuration`，落成 vrpcfg.cfg。

不自己拼配置文本 —— 设备输出的就是 eNSP 工程里 vrpcfg.cfg 的格式，
自己转换只会引入格式差异。这里只补版本头和收尾。

用法（先设置 WIN_HOST 为 Windows 地址）：
    python3 tools/collect_cfg.py --topo X.topo --host "$WIN_HOST" -o out/vrpcfg
    python3 tools/collect_cfg.py --topo X.topo --host "$WIN_HOST" HQ-Core

--host 省略时读环境变量 ENSP_HOST，再省略为 127.0.0.1。
交换机的 saved 配置存在私有 flash.efz 里无法离线核对，这个脚本抓 current 配置做旁证；
给 AC 打包 vrpcfg.zip 用 capture_vrpcfg.py。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ensp_forge.driver.console import ConsoleConfig, ConsoleSession  # noqa: E402
from ensp_forge.driver.topology import reachable_devices  # noqa: E402

VERSION_HEADER = "[V200R003C00]"
# 设备自己输出里已经带了这些，抓回来要去掉
DROP_PREFIXES = ("<", "[", "display current-configuration", "return")


def clean(raw: str) -> str:
    """把 console 回显整理成 vrpcfg.cfg 正文。"""
    lines: list[str] = []
    started = False
    for line in raw.splitlines():
        s = line.rstrip()
        if not started:
            # 从版本头或第一个 # 开始收
            if s.strip() == VERSION_HEADER or s.strip() == "#":
                started = True
            else:
                continue
        if s.startswith(DROP_PREFIXES):
            continue
        # 回显里会把命令本身再吐一遍，含提示符的行已经滤掉，
        # 这里再排除以设备名开头的提示符残留
        if re.match(r"^[<\[]\S+[>\]]$", s.strip()):
            continue
        lines.append(s)

    body = "\n".join(lines).strip("\n")
    if not body.endswith("return"):
        body = body.rstrip("#").rstrip() + "\n#\nreturn"
    if VERSION_HEADER not in body:
        body = f"{VERSION_HEADER}\n#\n{body}"
    return "\n" + body + "\n"


def collect(name: str, port: int, host: str, out: Path) -> tuple[str, int] | None:
    try:
        with ConsoleSession(ConsoleConfig(host=host, port=port, timeout=40)) as c:
            c.ensure_user_view()
            raw = c.run("display current-configuration", check=False, timeout=60)
    except Exception as exc:  # noqa: BLE001
        print(f"  FAIL {name}: {exc}")
        return None

    text = clean(raw)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{name}.cfg"
    path.write_text(text, encoding="utf-8")
    return str(path), len(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="?", default="", help="只抓这一台设备")
    ap.add_argument("--topo", required=True, help="工程 .topo 路径（取 console 端口映射）")
    ap.add_argument("--host", default=os.environ.get("ENSP_HOST", "127.0.0.1"))
    ap.add_argument("-o", "--out", default=str(ROOT / "out/vrpcfg"))
    a = ap.parse_args()

    todo = [e for e in reachable_devices(Path(a.topo)) if not a.only or e.name == a.only]
    ok = 0
    for e in todo:
        if e.model.startswith("AP"):
            continue
        r = collect(e.name, e.com_port, a.host, Path(a.out))
        if r:
            print(f"  OK   {e.name:12} {e.model:8} :{e.com_port}  {r[1]} 字节")
            ok += 1
    print(f"\n抓取完成：{ok} 台 → {a.out}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
