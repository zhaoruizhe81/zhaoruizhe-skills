"""把一台在线设备的 `display current-configuration` 打包成 eNSP 工程用的 `vrpcfg.zip`。

为什么需要它：AC6005 在 AP 在线时 `save` 一直报 `Error: System is busy`，
`display saved-configuration` 可能为空。先检查 Ctrl+S 写出的工程启动包。
缺失、损坏或没有保存最近修改时从 console 抓 current 配置，关闭工程后修复副本并重开核验。

用法（先设置 WIN_HOST 为 Windows 地址、AC_CONSOLE_PORT 为设备 com_port）：
    python3 tools/capture_vrpcfg.py --host "$WIN_HOST" --port "$AC_CONSOLE_PORT" \\
        --out out/ac-recovery/vrpcfg.zip

zip 格式（实测 eNSP 1.3.00.200T）：标准 deflate，单条目 `vrpcfg.cfg`，
正文 = `display current-configuration` 原样（首行版本头如 `[V200R007C10SPC300]`，
空行，`#` 分段，末尾 `#` + `return`）。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ensp_forge.driver.console import PROMPT_ANY, ConsoleConfig, ConsoleSession  # noqa: E402
from ensp_forge.compiler.startup import pack_startup  # noqa: E402

# 终端控制序列（CSI / 光标移动 / 退格删字），设备回显里会夹带
CSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][A-Za-z0-9]|\x1b[=>]|\x08")
VERSION_LINE = re.compile(r"^\[V\d{3}R\d{3}[^\]]*\]\s*$")


def clean(raw: str) -> str:
    """console 回显 -> vrpcfg.cfg 正文。"""
    # AC 翻页会回移、用空格擦除提示、再回移。保留其后的真实配置缩进。
    raw = re.sub(r'(?m)^ *\x1b\[(\d+)D +\x1b\[\1D', '', raw)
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
    if (not body.endswith("\nreturn") or len(re.findall(r'^[ \t]*sysname[ \t]+\S+$', body, re.M)) != 1
            or '---- More ----' in body or 'Error:' in body):
        raise ValueError('设备回显不完整或包含错误，保留原启动包')
    return "\n" + body + "\n"


def capture(host: str, port: int, timeout: float) -> str:
    with ConsoleSession(ConsoleConfig(host=host, port=port, timeout=timeout)) as c:
        c.ensure_user_view()
        # 用户视图下关分页；不支持也无妨，驱动会自动按空格翻页
        c.send_line("screen-length 0 temporary")
        c.read_until(PROMPT_ANY, timeout=5)
        c.send_line("display current-configuration")
        out = c.read_until(PROMPT_ANY, timeout=max(timeout, 60))
        # 版本头那行长得像提示符，read_until 可能提前返回；没读到 return 就继续读
        for _ in range(12):
            if re.search(r"^return\s*$", out, re.M):
                break
            out += c.read_until(PROMPT_ANY, timeout=5)
    return clean(out)


def pack(cfg_text: str, out_zip: Path) -> None:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    if out_zip.is_symlink() or clean(cfg_text) != cfg_text:
        raise ValueError('启动文件路径或配置格式异常')
    with tempfile.TemporaryDirectory(dir=out_zip.parent) as work:
        tmp = Path(work) / 'vrpcfg.zip'
        # AC6005 启动解析要求 VRP 行结束符，纯 LF 的 ZIP 会启动到空配置。
        data = cfg_text.lstrip('\n').replace('\n', '\r\n').encode()
        tmp.write_bytes(pack_startup(data))
        with zipfile.ZipFile(tmp) as z:
            if z.read('vrpcfg.cfg') != data:
                raise ValueError('启动包回读不一致')
        if out_zip.exists():
            with out_zip.open('rb') as src, tempfile.NamedTemporaryFile(
                    prefix=out_zip.name+'.', suffix='.bak', dir=out_zip.parent, delete=False) as dst:
                shutil.copyfileobj(src, dst)
        tmp.replace(out_zip)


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
