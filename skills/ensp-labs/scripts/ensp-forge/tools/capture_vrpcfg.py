"""把一台在线设备的 `display current-configuration` 打包成 eNSP 工程用的 `vrpcfg.zip`。

为什么需要它：AC6005 在 AP 在线时 `save` 一直报 `Error: System is busy`，
`display saved-configuration` 永远为空；eNSP 的 Ctrl+S 会拿这块空 flash 重写
工程目录里的 `<UUID>/vrpcfg.zip`，重开工程后 AC 就变成出厂默认。
绕过办法：从 console 抓 current 配置，自己打成 eNSP 认的 zip，在最后一次
Ctrl+S **之后**覆盖工程目录里的那份。AR/AP 同样适用。

用法：
    python3 tools/capture_vrpcfg.py --host 192.168.1.142 --port 2004 \\
        --out D:/ensp/a1pack/FC160D45-674F-4ED0-819A-6E69EE631E57/vrpcfg.zip

zip 格式（实测 eNSP 1.3.00.200T）：标准 deflate，单条目 `vrpcfg.cfg`，
正文 = `display current-configuration` 原样（首行版本头如 `[V200R007C10SPC300]`，
空行，`#` 分段，末尾 `#` + `return`）。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ensp_forge.driver.console import PROMPT_ANY, ConsoleConfig, ConsoleSession  # noqa: E402

# 终端控制序列（CSI / 光标移动 / 退格删字），设备回显里会夹带
CSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][A-Za-z0-9]|\x1b[=>]|\x08")
VERSION_LINE = re.compile(r"^\[V\d{3}R\d{3}[^\]]*\]\s*$")


def clean(raw: str) -> str:
    """console 回显 -> vrpcfg.cfg 正文。"""
    text = CSI.sub("", raw.replace("\x00", ""))
    lines: list[str] = []
    started = False
    for line in text.splitlines():
        s = line.rstrip()
        st = s.strip()
        if not started:
            if VERSION_LINE.match(st) or st == "#":
                started = True
            else:
                continue  # 命令回显、提示符、空行都在正文之前
        if st.startswith("<") and st.endswith(">"):
            continue  # 用户视图提示符
        if re.match(r"^\[[A-Za-z0-9\-_.]+\]$", st) and not VERSION_LINE.match(st):
            continue  # 系统视图提示符（设备名），版本头除外
        lines.append(s)
    body = "\n".join(lines).strip("\n")
    if not body.endswith("\nreturn"):
        body = body.rstrip("#").rstrip() + "\n#\nreturn"
    return "\n" + body + "\n"


def capture(host: str, port: int, timeout: float) -> str:
    with ConsoleSession(ConsoleConfig(host=host, port=port, timeout=timeout)) as c:
        c.ensure_user_view()
        # 用户视图下关分页；不支持也无妨，驱动会自动按空格翻页
        c.send_line("screen-length 0 temporary")
        c.read_until(PROMPT_ANY, timeout=5)
        out = c.run("display current-configuration", check=False, timeout=max(timeout, 60))
        # 版本头那行长得像提示符，read_until 可能提前返回；没读到 return 就继续读
        for _ in range(12):
            if re.search(r"^return\s*$", out, re.M):
                break
            out += c.read_until(PROMPT_ANY, timeout=5)
    text = clean(out)
    if "sysname" not in text and "vlan" not in text:
        raise SystemExit(f"输出不像配置，前 200 字符：{out[:200]!r}")
    return text


def pack(cfg_text: str, out_zip: Path) -> None:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_zip.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("vrpcfg.cfg", cfg_text)
    tmp.replace(out_zip)
    # 读回核对，别让半截文件进工程目录
    with zipfile.ZipFile(out_zip) as z:
        assert z.read("vrpcfg.cfg").decode("utf-8") == cfg_text
        assert z.testzip() is None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=os.environ.get("ENSP_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, required=True, help="设备 console 端口，见 .topo 的 com_port")
    ap.add_argument("--out", required=True, help="输出的 vrpcfg.zip 路径（可直接指向工程目录 <UUID>/vrpcfg.zip）")
    ap.add_argument("--cfg", help="顺带把 vrpcfg.cfg 文本也存一份")
    ap.add_argument("--timeout", type=float, default=40.0)
    a = ap.parse_args()

    text = capture(a.host, a.port, a.timeout)
    pack(text, Path(a.out))
    if a.cfg:
        Path(a.cfg).write_text(text, encoding="utf-8")
    names = re.findall(r"^\s*(ap-name|sysname)\s+(\S+)", text, re.M)
    print(f"OK {a.out}  {len(text)} 字符  {' '.join(f'{k}={v}' for k, v in names[:8])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
