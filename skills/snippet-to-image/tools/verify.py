#!/usr/bin/env python3
"""Render repository examples in disposable copies and check the named PNGs at 300 DPI."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__:
    from .visual_diff import BLOCK, compare, compare_fingerprint
else:
    from visual_diff import BLOCK, compare, compare_fingerprint

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples'
REFERENCE = ROOT / 'references' / 'verification.json'


def load_suites(path):
    def unique_names(pairs):
        if len({key.casefold() for key, _ in pairs}) != len(pairs):
            raise ValueError('duplicate suite name')
        return dict(pairs)

    suites = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_names)
    if not isinstance(suites, dict) or not suites:
        raise ValueError('expected a nonempty suite inventory')
    seen = set()
    for name, files in suites.items():
        if not name.strip() or Path(name).name != name or not isinstance(files, list) or not files:
            raise ValueError('expected a local suite name and a nonempty output list')
        for filename in files:
            if (not isinstance(filename, str) or Path(filename).name != filename
                    or Path(filename).suffix.lower() != '.png' or filename.casefold() in seen):
                raise ValueError('expected unique local PNG names')
            seen.add(filename.casefold())
    return suites


SUITES = load_suites(Path(__file__).with_name('suites.json'))


def skill_entry(skill, parser):
    entry = skill.expanduser().resolve() / 'scripts' / 'snip.py'
    if not entry.is_file():
        parser.error('skill is missing scripts/snip.py')
    return entry


def render_env(work):
    env = os.environ.copy()
    browsers = env.get('PLAYWRIGHT_BROWSERS_PATH')
    if browsers and browsers != '0':
        env['PLAYWRIGHT_BROWSERS_PATH'] = str((Path(env.get('INIT_CWD') or '.') / browsers).resolve())
    elif not browsers and sys.platform == 'linux':
        cache = Path(env.get('XDG_CACHE_HOME') or Path.home() / '.cache')
        env['PLAYWRIGHT_BROWSERS_PATH'] = str(cache.resolve() / 'ms-playwright')
    env.update(XDG_CACHE_HOME=str(work / 'cache'), SNIPPET_CACHE_HOME=str(work / 'cache' / 'snippet'),
               SNIPPET_PLUGIN_HOME=str(work / 'plugin-home'),
               PYTHONDONTWRITEBYTECODE='1')
    return env


def copy_inputs(destination):
    def ignore(folder, names):
        if Path(folder) == EXAMPLES:
            return [name for name in names if name.lower().endswith('.png')]
        return []

    shutil.copytree(EXAMPLES, destination, ignore=ignore)


def check_targets(manifest):
    # A changed example must not direct a render back into the working tree.
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    for fields in [data.get('defaults', {}), *data['items']]:
        target = fields.get('output')
        if target and (Path(target).name != target or target.startswith('~')):
            raise ValueError('expected a local output name')
        if fields.get('output_dir') not in (None, '.'):
            raise ValueError('expected a local output directory')


def png_names(folder):
    return {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.suffix.lower() == '.png' and p.is_file()}


def check_report(report, baseline, selected):
    # Both directories are resolved by main. A pre-existing link can alias another baseline file.
    masks = report / 'diffs'
    for protected in (EXAMPLES.resolve(), baseline):
        if masks.is_relative_to(protected) or (masks.exists() and protected.exists() and masks.samefile(protected)):
            raise ValueError('choose a report directory separate from the baseline and examples')
    if masks.is_symlink():
        raise ValueError('the report diffs directory must not be a link')
    targets = [report / 'report.json', *(masks / f for name in selected for f in SUITES[name])]
    for path in targets:
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink > 1)):
            raise ValueError('report files must be regular files without links')


def verify_suite(name, entry, baseline, report, strict_bytes, *, fingerprints=None):
    expected = SUITES[name]
    with tempfile.TemporaryDirectory(prefix='snippet-verify-') as tmp:
        work = Path(tmp).resolve()
        folder = work / 'examples'
        manifest = folder / f'{name}.json'
        row = dict(name=name, returncode=None, files=[])
        inputs = set()
        try:
            copy_inputs(folder)
            inputs = png_names(folder)
            check_targets(manifest)
            run = subprocess.run([sys.executable, '-B', entry, 'batch', manifest], cwd=folder,
                                 env=render_env(work), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            row['returncode'] = run.returncode
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            row['error'] = type(exc).__name__
        generated = png_names(folder) - inputs
        row['generated'] = len(generated)
        row['missing'] = sorted(set(expected) - generated)
        row['unexpected'] = sorted(generated.difference(expected))
        for filename in expected:
            mask = Path('diffs') / filename
            if fingerprints is not None:
                result = compare_fingerprint(fingerprints[filename], folder / filename,
                                             strict_bytes=strict_bytes, dpi=300)
            else:
                result = compare(baseline / filename, folder / filename, output=report / mask,
                                 strict_bytes=strict_bytes, dpi=300)
                if result['pixel_diff']:
                    result['mask'] = mask.as_posix()
            row['files'].append(dict(name=filename, **result))
        row['ok'] = (row['returncode'] == 0 and not row['missing'] and not row['unexpected']
                     and all(f['ok'] for f in row['files']))
        return row


def summarize(rows):
    files = [f for row in rows for f in row['files']]
    return dict(ok=all(row['ok'] for row in rows), suites=len(rows), expected=len(files),
                generated=sum(row['generated'] for row in rows), passed=sum(f['ok'] for f in files),
                render_failures=sum(row['returncode'] != 0 for row in rows),
                missing=sum(len(row['missing']) for row in rows),
                missing_baselines=sum('baseline_missing' in f['issues'] for f in files),
                unexpected=sum(len(row['unexpected']) for row in rows),
                dpi_failures=sum(any(s.endswith('_dpi') for s in f['issues']) for f in files),
                byte_diffs=sum(f['byte_diff'] is True for f in files),
                pixel_diffs=sum(f['pixel_diff'] is True for f in files))


def main(argv=None, *, prog=None, parser_class=argparse.ArgumentParser, emit=None):
    parser = parser_class(prog=prog, description=__doc__)
    parser.add_argument('--json', action='store_true', help='默认输出 JSON，参数错误也使用 JSON（snip）')
    parser.add_argument('--skill', type=Path, default=ROOT, help='Skill root containing scripts/snip.py')
    parser.add_argument('--baseline', type=Path, help='PNG 基准目录，省略时使用仓库原图或安装包内的像素摘要')
    parser.add_argument('--report', type=Path, help='Directory for report.json and difference masks (default: new temporary directory)')
    parser.add_argument('--strict-bytes', action='store_true', help='Fail even if only the PNG encoding differs')
    parser.add_argument('--suite', choices=SUITES, action='append', help='Repeat to select multiple suites (default: all)')
    args = parser.parse_args(argv)
    entry = skill_entry(args.skill, parser)
    baseline = (args.baseline or EXAMPLES).expanduser().resolve()
    selected = dict.fromkeys(args.suite or SUITES)
    report = (args.report.expanduser() if args.report else Path(tempfile.mkdtemp(prefix='snippet-report-'))).resolve()
    try:
        check_report(report, baseline, selected)
        report.mkdir(parents=True, exist_ok=True)
        fingerprints = None
        if args.baseline is None and not (ROOT / 'tools' / 'fingerprints.py').exists():
            fingerprints = json.loads(REFERENCE.read_text(encoding='utf-8')).get('images', {})
            if not all(f in fingerprints for name in selected for f in SUITES[name]):
                raise ValueError('安装包缺少基准图摘要，请更新安装或使用 --baseline')
        rows = [verify_suite(name, entry, baseline, report, args.strict_bytes, fingerprints=fingerprints)
                for name in selected]
        summary = summarize(rows)
        data = dict(summary=summary, comparison='sha256' if fingerprints else 'png',
                    strict_bytes=args.strict_bytes, dpi=300, suites=rows, mask_block_px=BLOCK,
                    mask_colors=dict(yellow='changed', red='removed', cyan='added'))
        path = report / 'report.json'
        path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    except ValueError as exc:
        parser.error(str(exc))
    except OSError as exc:
        parser.error(f'report error: {exc.strerror}')
    result = dict(**summary, report=str(path))
    if emit is None:
        print(json.dumps(result))
    else:
        emit(result)
    return int(not summary['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
