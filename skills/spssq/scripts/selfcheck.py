"""Read-only spssq prerequisites and bundled example checks. Never dispatch CLI actions."""

import argparse
import json
import math
import re
import sys
from importlib import import_module, metadata, util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODES = ("offline", "engine", "gui")
# Mirror the simple minimums in pyproject.toml, including on Python 3.10 without tomllib.
OFFLINE = {
    "pyreadstat": ("1.3.1", "pyreadstat"),
    "pandas": ("2.1", "pandas"),
    "numpy": ("1.24", "numpy"),
    "scipy": ("1.11", "scipy.stats"),
    "pypdf": ("5", "pypdf"),
    "Pillow": ("11.2.1", "PIL.Image"),
    "reportlab": ("4.2", "reportlab.pdfgen.canvas"),
}
WINDOWS = {"pywin32": ("306", "win32api")}
GUI = {
    "pywinauto": ("0.6.9", "pywinauto"),
    "Pillow": (OFFLINE["Pillow"][0], "PIL.ImageGrab"),
    **{name: OFFLINE[name] for name in ("pyreadstat", "pypdf", "reportlab")},
}


def packages(requirements, missing):
    versions = {}
    for name, (minimum, module) in requirements.items():
        try:
            version = versions[name] = metadata.version(name)
            release = re.match(r"\d+(?:\.\d+)*", version)
            floor = tuple(map(int, minimum.split(".")))
            if not release or tuple(map(int, release[0].split("."))) < floor:
                missing.append(f"{name}>={minimum}，当前 {version}")
            # Avoid initializing COM or generating type libraries through pywinauto.
            if module == "pywinauto":
                if util.find_spec(module) is None:
                    raise ImportError(module)
            else:
                import_module(module)
        except metadata.PackageNotFoundError:
            missing.append(f"{name}>={minimum}")
        except Exception as exc:
            missing.append(f"{name} ({module}) {type(exc).__name__} {exc}")
    return versions


def example_checks(folder, missing):
    from spssq import data, spv_chart, spv_write

    def frequencies():
        counts = data.expected(folder / "data/练习 01.sav", ["group"])["group"]
        if counts != {"valid": 5, "missing": 1, "counts": [2, 3]}:
            raise ValueError("group 频数与示例不符")

    def factor():
        from spssq import questionnaire

        params = json.loads((folder / "verify-factor.json").read_bytes())
        result = questionnaire.analyze(folder / "data/survey.sav", "factor", params)
        if result["n"] != 60 or not math.isclose(result["statistics"]["kmo"], 0.773325684947683):
            raise ValueError("样本量或 KMO 与示例不符")

    def report():
        spec = json.loads((folder / "report.json").read_bytes())
        if not spec.get("title") or not spec.get("tables") or not spec.get("charts"):
            raise ValueError("缺少标题、表格或图表")
        for i, table in enumerate(spec["tables"]):
            spv_write._validate_table(table, f"tables[{i}]")
        for chart in spec["charts"]:
            spv_chart.validate_chart(chart)

    def syntax(name):
        text = (folder / name).read_text(encoding="utf-8-sig").strip()
        if not text.endswith(".") or "\0" in text:
            raise ValueError("示例语法为空、含空字符或缺少结束符")

    checks = {
        "data/练习 01.sav": frequencies,
        "data/survey.sav + verify-factor.json": factor,
        "report.json": report,
        "frequencies.sps": lambda: syntax("frequencies.sps"),
        "questionnaire/factor.sps": lambda: syntax("questionnaire/factor.sps"),
    }
    passed = []
    for name, check in checks.items():
        try:
            check()
            passed.append(name)
        except Exception as exc:
            missing.append(f"examples/{name} {type(exc).__name__} {exc}")
    return passed


def section(missing, **details):
    return dict(ok=not missing, status="missing" if missing else "ok", missing=missing, **details)


def windows_checks(common, exe):
    if sys.platform != "win32":
        reason = f"需要 Windows，当前平台为 {sys.platform}"
        return tuple(dict(ok=False, status="unsupported", missing=[reason]) for _ in range(2))

    shared = common.copy()
    versions = packages(WINDOWS, shared)
    path = None
    try:
        from spssq.win32desktop import resolve_exe

        path = resolve_exe(exe, [])
        if not path:
            shared.append("IBM SPSS Statistics stats.exe，非默认安装请用 --exe 指定")
        elif not Path(path).with_name("statisticspython3.bat").is_file():
            shared.append("statisticspython3.bat")
    except Exception as exc:
        shared.append(f"IBM SPSS Statistics {exc}")

    engine = shared.copy()
    if "pywin32" in versions:
        for module in ("win32con", "win32event", "win32job", "win32process"):
            try:
                import_module(module)
            except Exception as exc:
                engine.append(f"异步监护 {module} {exc}")

    gui = shared.copy()
    gui_versions = packages(GUI, gui)
    if sys.maxsize <= 2**32:
        gui.append("64 位 Python")
    if path and not (Path(path).parent / "JRE/bin/WindowsAccessBridge-64.dll").is_file():
        gui.append("JRE/bin/WindowsAccessBridge-64.dll")
    try:
        from spssq.win32desktop import native

        native().check_session()
    except Exception as exc:
        gui.append(f"已解锁的 Windows 交互桌面 {exc}")
    return (
        section(engine, exe=path, packages=versions, unverified=["IBM 许可", "引擎启动"]),
        section(
            gui,
            exe=path,
            packages={**versions, **gui_versions},
            unverified=["IBM 许可", "UIA/JAB 连接"],
        ),
    )


def check(require="offline", exe=None):
    common = []
    if sys.version_info < (3, 10):
        common.append("Python >= 3.10")
    try:
        from spssq import cli

        if Path(cli.__file__).resolve() != (ROOT / "spssq/cli.py").resolve() or not callable(cli.main):
            raise ImportError("当前技能目录缺少可用的 spssq.cli:main")
        cli.parser()
    except Exception as exc:
        common.append(f"spssq.cli {type(exc).__name__} {exc}")

    missing = common.copy()
    versions = packages(OFFLINE, missing)
    for module in ("acceptance", "evidence", "impact", "inference", "spv_edit"):
        try:
            import_module(f"spssq.{module}")
        except Exception as exc:
            missing.append(f"spssq.{module} {type(exc).__name__} {exc}")
    examples = []
    try:
        examples = example_checks(ROOT / "examples", missing)
    except Exception as exc:
        missing.append(f"spssq 示例模块 {type(exc).__name__} {exc}")
    engine, gui = windows_checks(common, exe)
    groups = dict(
        offline=section(missing, packages=versions, examples=examples), engine=engine, gui=gui
    )
    return dict(
        ok=groups[require]["ok"],
        require=require,
        platform=sys.platform,
        python=sys.version.split()[0],
        **groups,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="只读检查 spssq 环境和示例，不启动 SPSS")
    parser.add_argument("--json", action="store_true", help="输出单行 JSON")
    parser.add_argument(
        "--require", choices=MODES, default="offline", help="按所选能力决定退出码，默认 offline"
    )
    parser.add_argument("--exe", help="Windows 上的 SPSS 安装目录或 stats.exe")
    args = parser.parse_args(argv)
    result = check(args.require, args.exe)
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"spssq | {result['platform']} | Python {result['python']} | --require {args.require}")
        for key in MODES:
            item = result[key]
            print(key, item["status"], *item["missing"], sep="  ")
            if item.get("unverified"):
                print("  待核实", "、".join(item["unverified"]))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(ROOT))
    sys.exit(main())
