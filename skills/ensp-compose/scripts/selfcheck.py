"""ensp-compose 离线自检，检查技能文件、依赖和内置工具链。

    python3 scripts/selfcheck.py            # 全部
    python3 scripts/selfcheck.py --fast     # 跳过单测与构建

检查项：SKILL.md frontmatter 与目录名、SKILL.md 引用的 references 是否存在、
Python 依赖（openpyxl 必需，matplotlib 可选）、单测、示例规划校验、通信推演与构建、
下发预演、表格和图纸回读，已安装 matplotlib 时另测 PNG。
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORGE = ROOT / "scripts" / "ensp-forge"
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
fails: list[str] = []


def ok(msg: str) -> None:
    print(f"  OK   {msg}")


def bad(msg: str) -> None:
    fails.append(msg)
    print(f"  FAIL {msg}")


def check_skill_md() -> None:
    print("[skill]")
    skill = ROOT / "SKILL.md"
    if not skill.is_file():
        bad("SKILL.md 不存在")
        return
    text = skill.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        bad("SKILL.md 缺 frontmatter")
        return
    fm = m.group(1)
    name = re.search(r"^name:\s*(.+)$", fm, re.M)
    desc = re.search(r"^description:\s*(.+)$", fm, re.M | re.S)
    if not name:
        bad("frontmatter 缺 name")
    elif name.group(1).strip() != ROOT.name:
        bad(f"name={name.group(1).strip()} 与目录名 {ROOT.name} 不一致（显示名可不同，但建议一致）")
    else:
        ok(f"name={ROOT.name}")
    if not desc or len(desc.group(1).strip()) < 20:
        bad("description 缺失或过短，模型靠它决定是否加载")
    else:
        ok(f"description {len(desc.group(1).strip())} 字符")
    if not ID_RE.match(ROOT.name) or len(ROOT.name) > 64:
        bad(f"目录名 {ROOT.name} 不是合法 skill id")
    lines = text.count("\n") + 1
    if lines > 200:
        bad(f"SKILL.md {lines} 行，超过 200 行上限（细节应放 references/）")
    else:
        ok(f"SKILL.md {lines} 行")
    refs = sorted(set(re.findall(r"references/([A-Za-z0-9_\-]+\.md)", text)))
    if not refs:
        bad("SKILL.md 没有引用任何 references/*.md")
    for r in refs:
        if (ROOT / "references" / r).is_file():
            ok(f"references/{r}")
        else:
            bad(f"SKILL.md 引用的 references/{r} 不存在")
    for need in ("scripts/selfcheck.py", "agents/openai.yaml", "scripts/bridge.py",
                 "scripts/win/ensp_keys.ps1", "scripts/win/shot_upload.ps1",
                 "scripts/win/tshark_capture.ps1", "scripts/win/status.ps1", "scripts/win/sta.ps1",
                 "scripts/win/ar_boot.ps1", "scripts/ensp-forge/tools/capture_vrpcfg.py"):
        if (ROOT / need).is_file():
            ok(need)
        else:
            bad(f"缺文件 {need}")


def check_deps() -> None:
    print("[deps]")
    for mod, req in (("openpyxl", True), ("matplotlib", False)):
        if importlib.util.find_spec(mod):
            ok(f"import {mod}")
        elif req:
            bad(f"缺 {mod}：pip install openpyxl")
        else:
            print(f"  WARN 缺 {mod}：拓扑图 PNG 需要它（pip install matplotlib）")
    for tool in ("soffice", "tshark"):
        found = shutil.which(tool) is not None
        print(f"  INFO {tool}: {'found' if found else 'not on PATH（eNSP 在 Windows 上时不需要）'}")


def run(cmd: list[str], cwd: Path, ok_msg: str, timeout: int = 300) -> str | None:
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        bad(f"{ok_msg}：{exc}")
        return None
    out = r.stdout + r.stderr
    if r.returncode != 0:
        bad(f"{' '.join(cmd)} 退出码 {r.returncode}\n{out[-800:]}")
        return None
    ok(ok_msg)
    return out


def check_forge(fast: bool) -> None:
    print("[ensp-forge]")
    py = sys.executable
    plan = "examples/a1_chain_restaurant.json"
    if not fast:
        out = run([py, "-m", "unittest", "discover", "-s", "tests", "-q"], FORGE, "单测")
        if out:
            m = re.search(r"Ran (\d+) tests?\b", out)
            if m and int(m.group(1)):
                print(f"       {m.group(0)}")
                skipped = re.search(r'\bskipped=(\d+)', out)
                if skipped:
                    print(f"  SKIP 其中 {skipped.group(1)} 项跳过")
            else:
                bad("未发现单测")
    run([py, "-m", "ensp_forge.cli", "lint", plan, "--strict"], FORGE, "lint 严格校验示例规划")
    if fast:
        return
    simulate = [py, '-m', 'ensp_forge.cli', 'simulate']
    run([*simulate, 'examples/compose_smoke.json', '--json'], FORGE, 'ComposeQA 批量通信推演')
    run([py, '-m', 'ensp_forge.cli', 'matrix', 'examples/switch_smoke.json', '--json'],
        FORGE, '双栈终端通信矩阵')
    run([*simulate, plan, '--from', 'BR1-PC-Cashier', '--to', 'BR2-PC-Cashier', '--expect', 'allow', '--json'],
        FORGE, 'A1 跨店通信与内网 NAT 豁免推演')
    with tempfile.TemporaryDirectory() as td:
        out = run([py, "-m", "ensp_forge.cli", "build", plan, "--offline", "--strict", "-o", td], FORGE, "离线构建示例规划")
        root = Path(td)
        topos = list(root.glob("*.topo"))
        cfgs = list((root / "configs").glob("*.cfg")) if (root / "configs").is_dir() else []
        if len(topos) != 1:
            bad(f"build 应产出 1 个 .topo，实际 {len(topos)}")
        else:
            run([py, '-m', 'ensp_forge.cli', 'verify', plan, '--topo', str(topos[0]), '--strict', '--json'],
                FORGE, '逐设备回读并独立解析启动配置')
            run([*simulate, '--topo', str(topos[0]), '--from', 'BR1-PC-Cashier', '--to', 'Web-Server',
                 '--expect', 'allow', '--json'], FORGE, 'A1 从磁盘工程推演外网访问')
            run([py, '-m', 'ensp_forge.cli', 'provision', str(topos[0]), '--dry-run'],
                FORGE, '拓扑回读与下发预演')
        if len(cfgs) != 13:
            bad(f"configs 应有 13 份 cfg（13 台网络设备，AP/终端不生成），实际 {len(cfgs)}")
        else:
            ok("configs 13 份")
        if out is not None:
            try:
                from openpyxl import load_workbook
                book = load_workbook(next(root.glob('*.xlsx')))
                if not any(sheet.max_row > 1 for sheet in book):
                    bad('规划表内容为空')
                else:
                    ok(f'规划表回读 {len(book.sheetnames)} 张表')
                book.close()
                if ET.parse(next(root.glob('*.drawio'))).find('.//diagram') is None:
                    bad('drawio 缺 diagram')
                else:
                    ok('drawio 回读')
            except Exception as exc:
                bad(f'规划表或拓扑图回读失败：{exc!r}')
        if importlib.util.find_spec('matplotlib'):
            png = root / 'topology.png'
            result = run([py, '-m', 'ensp_forge.compiler.topo_png', plan, str(png)],
                         FORGE, 'PNG 渲染')
            if result is not None:
                try:
                    from PIL import Image
                    with Image.open(png) as image:
                        if image.format != 'PNG':
                            bad('拓扑图格式错误')
                        image.verify()
                    if 'missing from font' in result:
                        bad('PNG 渲染缺字，请安装中文字体')
                    else:
                        ok(f'PNG 回读 {image.width}×{image.height}')
                except (OSError, SyntaxError) as exc:
                    bad(f'PNG 回读失败：{exc}')
        else:
            print('  SKIP PNG（缺 matplotlib）')


def main() -> int:
    fast = "--fast" in sys.argv
    print(f"{ROOT.name} selfcheck  root={ROOT}")
    check_skill_md()
    check_deps()
    check_forge(fast)
    print()
    if fails:
        print(f"FAIL {len(fails)} 项：")
        for f in fails:
            print("  -", f.splitlines()[0])
        return 1
    print("ALL OK（仅离线自检）。启动设备后用 forge doctor 工程.topo --host Windows地址 检查 VRP。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
