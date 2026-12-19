"""Shared options, output guards and machine-readable reports."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from name_codec import ENCODINGS
from zip_core import Job, inventory


def parse(command):
    parser = argparse.ArgumentParser(description={
        'diagnose': '只读诊断 ZIP 文件名及计划路径',
        'extract': '恢复 ZIP 文件名并解压到空目录',
        'repack': '将源目录或 ZIP 打包成经过校验的 UTF-8 ZIP',
    }[command])
    parser.add_argument('src', type=Path)
    parser.add_argument('--encoding', choices=ENCODINGS, default='auto')
    parser.add_argument('--on-conflict', choices=['rename', 'error'], default='rename')
    parser.add_argument('--json', action='store_true', help='标准输出只写 JSON')
    parser.add_argument('--report', type=Path, help='另存 JSON 到新文件')
    parser.add_argument('--max-entries', type=int, default=100000)
    parser.add_argument('--max-total-size', type=int, default=8 * 1024**3, help='累计字节上限')
    if command == 'diagnose':
        parser.add_argument('--raw-hex', action='store_true')
    else:
        parser.add_argument('--out', type=Path)
        parser.add_argument('--dry-run', action='store_true', help='只预览最外层路径和大小')
        parser.add_argument('--recursive', action=argparse.BooleanOptionalAction,
                            default=command == 'extract', help='递归处理内层 .zip')
        parser.add_argument('--max-depth', type=int, default=3)
        parser.add_argument('--verify', action='store_true', help='额外显示校验后的文件 SHA-256')
        if command == 'repack':
            parser.add_argument('--overwrite', action='store_true', help='校验后原子替换已有输出文件')
            parser.add_argument('--keep-metadata', action='store_true', help='保留 .DS_Store、Thumbs.db 和 ._* 文件')
    parser.set_defaults(command=command, dry_run=command == 'diagnose', max_depth=3,
                        raw_hex=False, overwrite=False, out=None, verify=False)
    args = parser.parse_args()
    if not 0 <= args.max_depth <= 32 or args.max_entries <= 0 or args.max_total_size < 0:
        parser.error('深度须在 0 到 32 之间，条目上限须为正数，字节上限须非负')
    return args


def guard(src, out):
    if out.is_symlink():
        raise ValueError(f'输出路径是符号链接 {out}')
    resolved = out.resolve()
    if src == resolved or (out.exists() and src.samefile(out)):
        raise ValueError('输出与输入指向同一文件或目录')
    if src.is_dir() and src in resolved.parents:
        raise ValueError('输出必须位于源目录外')
    return resolved


def destinations(args):
    src = args.src.expanduser()
    if src.is_symlink():
        raise ValueError('请直接指定源文件或目录，避免符号链接')
    src = src.resolve(strict=True)
    if not src.is_dir() and not src.is_file():
        raise ValueError('需要普通文件或目录')
    out = None
    if args.command != 'diagnose':
        suffix = '_recovered' if args.command == 'extract' else '_utf8.zip'
        destination = args.out.expanduser() if args.out else src.with_name(
            (src.name if src.is_dir() else src.stem) + suffix)
        out = guard(src, destination)
        if out.exists():
            if args.command == 'extract':
                if not out.is_dir() or any(out.iterdir()):
                    raise ValueError(f'解压目标须为空目录或新路径 {out}')
            elif not args.overwrite or not out.is_file():
                raise ValueError(f'输出已存在，请另选路径或指定 --overwrite {out}')
    if args.report:
        report = guard(src, args.report.expanduser())
        if report.exists() or (out and (report == out or out in report.parents or report in out.parents)):
            raise ValueError('报告应使用独立的新文件路径')
        args.report = report
    return src, out


def publish(staged, target, overwrite=False):
    if overwrite:
        os.replace(staged, target)
    else:
        # Unlike replace(), a hard link fails if another writer won the race.
        os.link(staged, target)


def show(args, result):
    if args.json:
        json.dump(result, sys.stdout, ensure_ascii=False)
        print()
        return
    if args.dry_run:
        for row in result['entries']:
            flags = ''
            if 'efs' in row:
                double = row['method'].startswith('double')
                flags = (f"EFS={'Y' if row['efs'] else 'N'} 2x?={'Y' if double else 'N'} "
                         f"{row['method']} ({row['confidence']}) ")
            print(flags + repr(row['path']), row.get('skipped', ''))
            if args.raw_hex:
                print('  raw hex:', row['raw_hex'])
            if row.get('warning') and len(row['candidates']) > 1:
                print('  候选', repr(row['candidates']))
    elif args.verify and result['published']:
        for row in result['entries']:
            if 'sha256' in row:
                print(row['sha256'], repr(row['scope'] + row['path']))
    for warning in result['warnings']:
        print('WARN', warning, file=sys.stderr)
    if not result['ok']:
        print('ERROR', result['error'], file=sys.stderr)
    else:
        print('预览' if args.dry_run else '校验通过', '扫描', len(result['entries']), '项',
              '跳过', result['skipped'], '项', result['total_size'], '字节', result.get('output') or '')


def run(command, operation=None):
    args = parse(command)
    job = Job(args)
    result = dict(ok=False, command=command, dry_run=args.dry_run, entries=job.rows,
                  warnings=job.warnings, total_size=0, published=False)
    try:
        src, out = destinations(args)
        result.update(source=str(src), output=str(out) if out else None)
        if args.dry_run:
            with inventory(job, src):
                pass
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            operation(job, src, out)
            result['published'] = True
        result.update(ok=True, total_size=job.total,
                      skipped=sum('skipped' in row for row in job.rows))
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=args.report.parent) as tmp:
                report = Path(tmp) / 'report.json'
                with report.open('x', encoding='utf-8') as stream:
                    json.dump(result, stream, ensure_ascii=False, indent=2)
                publish(report, args.report)
    except Exception as exc:
        result.update(ok=False, error=f'{type(exc).__name__}: {exc}', total_size=job.total)
        if result['published']:
            job.warnings.append('主输出已生成，另存报告失败')
    show(args, result)
    return 0 if result['ok'] else 1
