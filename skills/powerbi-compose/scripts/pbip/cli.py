from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from zipfile import BadZipFile

from .pbix import inspect_pbix, repair_file
from .project import publish_validated
from .spec import _load_spec
from .validation import validate
from .verify import verify_model


COMMANDS = {
    'extend': '预览 PBIP 增量，或在独立新目录新增模型对象和页面',
    'run': '在新目录严格生成并回读 PBIP，可选 Windows 导出和验收',
    'gen': '按规格生成或安全重建 PBIP，可只做静态校验',
    'inspect': '只读盘点 PBIP 或 PBIR 格式 PBIX 的结构、绑定与布局',
    'diff': '只读对比两份 PBIP 或 PBIX，输出 JSON，默认预期无变化',
    'excel': '按工作表映射导出 CSV、表定义和来源行号',
    'recalc': '独立复算 Excel 映射、CSV 和内联行，不执行 M、DAX 或 Desktop',
    'patch': '局部返修 PBIX 视觉，先离线预览，实际修改原生文件需 Windows Desktop',
    'title': '按规格同步 PBIX 标题，先离线预览，实际修改原生文件需 Windows Desktop',
    'capture': '用 Windows Desktop 与 pbidriver 在临时副本上采集页面和操作记录',
    'verify': '用 Windows Desktop 重开 PBIX，刷新前查 DAX，可核对绑定与操作记录',
    'recheck': '离线复判 verify 原始报告，重新核对文件、返回行、绑定与操作记录',
    'pack': '离线打包指定报表、工程或验收证据，写入新 ZIP',
    'unpack': '解包到新目录并离线复验，可额外创建本机工作副本',
    'audit': '离线复查已解包目录的清单和随包证据',
}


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
    if argv in (['-h'], ['--help']):
        print('用法: pbipgen.py <命令> [参数]\n')
        for name, description in COMMANDS.items():
            print(f'  {name:9} {description}')
        print('\n查看参数: pbipgen.py <命令> --help')
        print('旧用法 pbipgen.py spec.json 等同于 pbipgen.py gen spec.json')
        return
    cmd = argv.pop(0) if argv and argv[0] in COMMANDS else 'gen'
    ap = argparse.ArgumentParser(prog=f'pbipgen.py {cmd}', description=COMMANDS[cmd])

    if cmd == 'excel':
        from .excel import import_excel
        ap.add_argument('mapping', type=Path, help='Excel 工作簿与工作表字段映射 JSON')
        ap.add_argument('--out', type=Path, required=True, help='导出到新目录')
        print(json.dumps(import_excel(**vars(ap.parse_args(argv))), ensure_ascii=False, indent=2))
        return

    if cmd == 'extend':
        from .extend import extend
        ap.add_argument('project', type=Path)
        ap.add_argument('delta', type=Path)
        dest = ap.add_mutually_exclusive_group(required=True)
        dest.add_argument('--preview', action='store_true', help='只显示变更清单')
        dest.add_argument('--out', type=Path, help='新目录，禁止原地变更')
        args = ap.parse_args(argv)
        print(json.dumps(extend(args.project, args.delta, args.out), ensure_ascii=False, indent=2))
        return

    if cmd in ('pack', 'unpack', 'audit'):
        from .delivery import pack, unpack, audit
        if cmd == 'pack':
            ap.add_argument('--pbix', type=Path, help='交付原始缓存文件')
            ap.add_argument('--project', type=Path, help='可编辑 PBIP 入口')
            ap.add_argument('--spec', type=Path, help='随包提供规格，支持重新生成工程')
            ap.add_argument('--include-data', action='store_true', help='允许随包分发规格引用的相对 CSV 和检查配置引用的工作簿')
            ap.add_argument('--checks', type=Path, help='验收检查配置')
            ap.add_argument('--capture', type=Path, help='verify 采集报告')
            ap.add_argument('--observations', type=Path, help='操作记录及其引用的页面截图')
            ap.add_argument('--run', type=Path, help='从 run.json 同目录选取已验收的报表和证据，配合 --checks，生成工程另传 --spec')
        else:
            ap.add_argument('archive' if cmd == 'unpack' else 'folder', type=Path)
            ap.add_argument('--local', type=Path, help='在包外新目录建立本机工作副本，重新绑定 CSV 路径')
        if cmd != 'audit':
            ap.add_argument('--out', type=Path, required=True, help='新 ZIP 路径或新的解包目录')
        result = {'pack': pack, 'unpack': unpack, 'audit': audit}[cmd](**vars(ap.parse_args(argv)))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result['passed']:
            raise SystemExit(1)
        return

    if cmd == 'capture':
        from .pages import capture_pages
        ap.add_argument('pbix', type=Path)
        ap.add_argument('--out', type=Path, required=True, help='本次截图和 observations.json 的新目录')
        ap.add_argument('--spec', type=Path, help='按规格中的页面内部名查漏')
        ap.add_argument('--plan', type=Path, help='页面计划 JSON，指定隐藏页或切片器操作')
        result = capture_pages(**vars(ap.parse_args(argv)))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result['pageEvidence']['errors']:
            raise SystemExit(1)
        return

    if cmd == 'recalc':
        from .recalc import recalculate
        ap.add_argument('spec', type=Path)
        ap.add_argument('plan', type=Path, help='复算方案 JSON，指定原始列和汇总规则')
        ap.add_argument('--baseline', type=Path, help='原版 spec.json，按键或原始位置比较行和分组')
        ap.add_argument('--checks', type=Path, help='核对 checks.json 中同名查询的预期值')
        ap.add_argument('--pbix', type=Path, help='对照采集报告时核验最终 PBIX 指纹')
        ap.add_argument('--capture', type=Path, help='verify 的原始采集报告，需同时提供 --pbix 和 --checks')
        ap.add_argument('--report', type=Path, help='另存 JSON 报告，只允许新文件')
        result = recalculate(**vars(ap.parse_args(argv)))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result['passed']:
            raise SystemExit(1)
        return

    if cmd == 'run':
        from .pipeline import run
        ap.add_argument('spec', type=Path, help='规格 JSON、已有 PBIP 或 PBIX')
        ap.add_argument('--source-file', type=Path, help='只在已有 PBIP 副本改写 FilePath 参数')
        ap.add_argument('--out', type=Path, required=True, help='本轮专用新目录或空目录')
        ap.add_argument('--export', action='store_true', help='用 Desktop 刷新、导出并核对 PBIX')
        ap.add_argument('--checks', type=Path, help='重开查缓存并对照指定 checks.json。已有 PBIX 仅验副本，不刷新')
        ap.add_argument('--observe-example', action='store_true', help='配合 --checks 采集仓库三个中文示例的页面读数')
        ap.add_argument('--page-plan', type=Path, help='用 pbidriver 采集画布，与 --observe-example 互斥。仅工程需要导出')
        ap.add_argument('--preflight-only', action='store_true', help='只自检并严格校验，不生成或启动 Desktop')
        ap.add_argument('--retry-from', type=Path, help='按上轮 run.json 核对输入指纹，在新目录重新运行')
        report = run(**vars(ap.parse_args(argv)))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if not report['passed']:
            raise SystemExit(1)
        return

    if cmd in ('verify', 'recheck'):
        ap.add_argument('pbix', type=Path)
        ap.add_argument('checks', type=Path)
        if cmd == 'recheck':
            ap.add_argument('evidence', type=Path, help='verify 采集的原始 JSON 报告')
        ap.add_argument('--observations', type=Path, help='该 PBIX 上实际执行的页面操作记录 JSON')
        ap.add_argument('--report', type=Path, help='另存 JSON 报告，路径必须尚不存在')
        args = ap.parse_args(argv)
        report = verify_model(args.pbix, args.checks, args.report, observations=args.observations,
                              evidence=getattr(args, 'evidence', None))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if not report['passed']:
            raise SystemExit(1)
        return

    if cmd == 'diff':
        from .differences import compare_reports
        ap.add_argument('before', type=Path)
        ap.add_argument('after', type=Path)
        ap.add_argument('--expect', action='append', default=[], help='预期变化的完整 JSON Pointer，可重复，默认不允许变化')
        args = ap.parse_args(argv)
        report = compare_reports(args.before, args.after, args.expect)
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        if not report['passed']:
            raise SystemExit(1)
        return

    if cmd == "inspect":
        ap.add_argument('file', help='PBIX 或 PBIP 工程入口（PBIP 默认 JSON）')
        ap.add_argument('--json', action='store_true', help='输出结构化报告，保留原始 PBIR、解析投影与模型状态')
        ap.add_argument('--spec', help='核对视觉类型、绑定与投影顺序，应用指定叠放例外，完全越界报错')
        args = ap.parse_args(argv)
        if args.json or Path(args.file).suffix.lower() == '.pbip':
            from .inspection import inspect_structure
            result = inspect_structure(args.file, args.spec)
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
            if result['errors']:
                raise SystemExit(1)
        else:
            inspect_pbix(args.file, args.spec)
        return

    if cmd in ('patch', 'title'):
        ap.add_argument('pbix', type=Path)
        for arg in (('out', 'config') if cmd == 'patch' else ('config', 'out')):
            if arg == 'out':
                ap.add_argument(arg, type=Path, help='新 PBIX 路径，保留原件和已有文件')
            else:
                ap.add_argument(arg, type=Path, metavar='spec' if cmd == 'title' else 'patch',
                                help='标题来源 spec.json' if cmd == 'title' else '按页面名/视觉名指定修改项的 JSON')
        ap.add_argument('--preview', action='store_true', help='只输出变更预览，不创建文件或启动 Desktop')
        ap.add_argument('--report', type=Path, help='变更记录的新路径，默认追加 .changes.json')
        ap.add_argument('--expect-sha256', help='执行前核对预览中的源文件 SHA-256')
        ap.add_argument('--checks', type=Path, help='发布前额外重开副本执行缓存验收，需要 Windows')
        a = ap.parse_args(argv)
        _check_config_output(a.config, a.out)
        result = repair_file(cmd, **vars(a))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return

    ap.add_argument('spec', help='JSON 规格，CSV 相对路径以规格所在目录为基准')
    ap.add_argument('--out', help='输出目录，默认取规格的 out 或项目名，相对当前工作目录')
    ap.add_argument('--validate-only', action='store_true', help='只做静态校验，不写工程，不执行 M 或 DAX')
    ap.add_argument('--strict', action='store_true', help='把警告也视为失败，待验项另行核实')
    a = ap.parse_args(argv)

    _, spec = _load_spec(a.spec)
    pending = []
    errs, warns = validate(spec, pending=pending)
    for e in errs:
        print(f"[ERROR] {e}")
    for w in warns:
        print(f"[WARN ] {w}")
    for note in pending:
        print(f"[待验] {note}")
    if errs or (a.strict and warns):
        raise SystemExit('校验失败，详见上方错误或严格模式警告')
    if a.validate_only:
        print("静态校验通过（未运行 Power Query 或 DAX）")
        return

    out = Path(a.out or spec.get('out') or spec['name'])
    publish_validated(spec, out)
    print(f"OK {out.resolve()}")
    if warns:
        print('（存在未阻断生成的警告）')
