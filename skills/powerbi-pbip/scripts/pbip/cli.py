from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from zipfile import BadZipFile

from .pbix import inspect_pbix, patch_pbix, patch_titles
from .project import publish_validated
from .spec import _load_spec
from .validation import validate
from .verify import verify_model


def _check_config_output(config: str, output: str) -> None:
    out = Path(output)
    if out.exists() and out.samefile(config):
        raise ValueError(f'输出 PBIX 与配置文件指向同一文件，请另选输出路径：{output}')


def main() -> None:
    try:
        _run()
    except (ValueError, OSError, BadZipFile) as exc:
        print(f'[ERROR] {exc}', file=sys.stderr)
        raise SystemExit(1) from None


def _run() -> None:
    argv = sys.argv[1:]
    cmd = "gen"
    if argv and argv[0] in ("gen", "inspect", "title", "patch", "verify"):
        cmd = argv[0]
        argv = argv[1:]

    if cmd == 'verify':
        ap = argparse.ArgumentParser(prog='pbipgen.py verify', description='重开 PBIX，在刷新前核对 DAX 查询结果')
        ap.add_argument('pbix', type=Path)
        ap.add_argument('checks', type=Path)
        ap.add_argument('--report', type=Path, help='另存 JSON 报告，路径必须尚不存在')
        args = ap.parse_args(argv)
        report = verify_model(args.pbix, args.checks, args.report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if not report['passed']:
            raise SystemExit(1)
        return

    if cmd == "inspect":
        ap = argparse.ArgumentParser(prog="pbipgen.py inspect")
        ap.add_argument("pbix")
        inspect_pbix(ap.parse_args(argv).pbix)
        return

    if cmd == "patch":
        ap = argparse.ArgumentParser(prog="pbipgen.py patch")
        ap.add_argument("pbix")
        ap.add_argument("out")
        ap.add_argument("patch")
        a = ap.parse_args(argv)
        _check_config_output(a.patch, a.out)
        patch = json.loads(Path(a.patch).read_text(encoding="utf-8"))
        patch_pbix(a.pbix, a.out, patch)
        print(f"patched -> {a.out}")
        return

    if cmd == "title":
        ap = argparse.ArgumentParser(prog="pbipgen.py title")
        ap.add_argument("pbix")
        ap.add_argument("spec")
        ap.add_argument("out")
        a = ap.parse_args(argv)
        _check_config_output(a.spec, a.out)
        _, spec = _load_spec(a.spec)
        done = patch_titles(a.pbix, spec, a.out)
        print("patched: " + (",".join(done) if done else "0 (already matched)"))
        print(f"out: {a.out}")
        return

    ap = argparse.ArgumentParser(prog="pbipgen.py gen")
    ap.add_argument("spec")
    ap.add_argument("--out")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--strict", action="store_true", help="把 warning 也当失败")
    a = ap.parse_args(argv)

    _, spec = _load_spec(a.spec)
    errs, warns = validate(spec)
    for e in errs:
        print(f"[ERROR] {e}")
    for w in warns:
        print(f"[WARN ] {w}")
    if errs or (a.strict and warns):
        raise SystemExit(f"校验失败：{len(errs)} 个错误 / {len(warns)} 个警告")
    if a.validate_only:
        print("静态校验通过（未运行 Power Query 或 DAX）")
        return

    out = Path(a.out or spec.get('out') or spec['name'])
    publish_validated(spec, out)
    print(f"OK {out.resolve()}")
    if warns:
        print(f"（{len(warns)} 个警告未阻断生成）")
