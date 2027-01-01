#!/usr/bin/env python3
"""Time small, synthetic, offline CLI jobs. Each sample has a fresh process and cache."""
import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import PIL

if __package__:
    from .verify import ROOT, render_env, skill_entry
    from .visual_diff import read_png
else:
    from verify import ROOT, render_env, skill_entry
    from visual_diff import read_png

PAGE_SIZE = 50
TREE_INTERVAL_MS = 10


def positive(text):
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError('expected a positive integer')
    return number


def prepare(work, case, count):
    if case in ('text', 'gui'):
        if case == 'text':
            jobs = [{'plain_text': True, 'text': f'Job {i:06d}\nProcessed 24 records.', 'output': f'text-{i}.png'}
                    for i in range(1, count + 1)]
            if count == 1:
                job = jobs[0]
                return ['render', '--plain-text', '--text', job['text'], '--output', work / job['output']], {job['output']}
        else:
            jobs = [{'app': 'xshell', 'text': f'job {i}\n\x1b[32mOK\x1b[0m', 'output': f'gui-{i}.png'}
                    for i in range(1, count + 1)]
        batch = work / 'batch.json'
        batch.write_text(json.dumps({'version': 2, 'items': jobs}), encoding='utf-8')
        return ['batch', batch], {job['output'] for job in jobs}

    tabular = case in ('grid', 'mysql')
    source = work / ('input.csv' if tabular else 'input.log')
    with source.open('w', encoding='utf-8') as stream:
        if tabular:
            stream.write('id,group,score,status\n')
        for i in range(count):
            if tabular:
                stream.write(f'{i + 1},group-{i % 8},{i % 101},ok\n')
            else:
                if i:
                    stream.write('\n')
                stream.write(f'[{i + 1:06d}] \x1b[32mINFO\x1b[0m processed batch {i % 100:02d}')
    pages = (count + PAGE_SIZE - 1) // PAGE_SIZE
    mode = {'grid': ['--app', 'navicat', '--frame', 'none', '--grid'],
            'mysql': ['--app', 'mysql', '--frame', 'none', '--mysql-table'],
            'log': ['--ansi']}[case]
    return (['render', *mode, '--input', source, '--split-lines', str(PAGE_SIZE),
             '--output', work / 'page.png'], {f'page-{i:03d}.png' for i in range(1, pages + 1)})


def sample_tree(pid, psutil, stop):
    root_peak = children_peak = tree_peak = samples = denied = 0
    try:
        root = psutil.Process(pid)
        while not stop.is_set():
            root_rss = root.memory_info().rss
            children_rss = 0
            for child in root.children(recursive=True):
                try:
                    children_rss += child.memory_info().rss
                except psutil.NoSuchProcess:
                    continue
                except psutil.AccessDenied:
                    denied += 1
            samples += 1
            root_peak = max(root_peak, root_rss)
            children_peak = max(children_peak, children_rss)
            # The two components can peak at different times.
            tree_peak = max(tree_peak, root_rss + children_rss)
            stop.wait(TREE_INTERVAL_MS / 1000)
    except psutil.NoSuchProcess:
        pass
    except psutil.AccessDenied:
        denied += 1
    return dict(root_peak_rss_bytes=root_peak if samples else None,
                children_peak_rss_bytes=children_peak if samples else None,
                tree_peak_rss_bytes=tree_peak if samples else None,
                tree_samples=samples, tree_access_denied=denied)


def sample(entry, case, count, memory, psutil=None):
    with tempfile.TemporaryDirectory(prefix='snippet-bench-') as tmp, ThreadPoolExecutor(max_workers=1) as pool:
        work = Path(tmp).resolve()
        args, expected = prepare(work, case, count)
        env = render_env(work)
        rss = None
        stop = Event()
        start = time.perf_counter()
        with subprocess.Popen([sys.executable, '-B', entry, *args], cwd=work, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
            sampler = pool.submit(sample_tree, process.pid, psutil, stop) if psutil else None
            try:
                if memory:
                    # Only this thread reaps the CLI. Even Popen.poll() can consume wait4's status.
                    _, status, usage = os.wait4(process.pid, 0)
                    process.returncode = os.waitstatus_to_exitcode(status)
                    rss = usage.ru_maxrss * (1024 if sys.platform == 'linux' else 1)
                else:
                    process.wait()
            finally:
                stop.set()
        elapsed = time.perf_counter() - start
        peaks = sampler.result() if sampler else {}
        outputs = list(work.glob('*.png'))
        valid = {p.name for p in outputs} == expected and all('error' not in read_png(p)[0] for p in outputs)
        return dict(case=case, count=count, returncode=process.returncode, ok=process.returncode == 0 and valid,
                    elapsed_s=elapsed, max_rss_bytes=rss, pngs=len(outputs), expected_pngs=len(expected),
                    output_bytes=sum(p.stat().st_size for p in outputs), **peaks)


def main(argv=None, *, prog=None, parser_class=argparse.ArgumentParser, emit=None):
    parser = parser_class(prog=prog, description=__doc__)
    parser.add_argument('--json', action='store_true', help='默认输出 JSON，参数错误也使用 JSON（snip）')
    parser.add_argument('--skill', type=Path, default=ROOT, help='Skill root containing scripts/snip.py')
    parser.add_argument('--case', choices=['log', 'grid', 'mysql', 'gui', 'text'], action='append',
                        help='Repeat to select cases (default: log, grid, gui)')
    parser.add_argument('--text-count', type=positive, default=1,
                        help='Plain text images per CLI invocation (default: 1, multiple images use one batch)')
    parser.add_argument('--lines', type=positive, default=24, help='ANSI log lines (default: 24)')
    parser.add_argument('--rows', type=positive, default=12, help='Grid or MySQL records (default: 12)')
    parser.add_argument('--gui-count', type=positive, default=1, help='Xshell screenshots per batch (default: 1)')
    parser.add_argument('--repeat', type=positive, default=1, help='Samples per case (default: 1)')
    parser.add_argument('--memory', action='store_true', help='Record wait4 peak RSS on macOS/Linux, not a process-tree total')
    parser.add_argument('--tree-memory', action='store_true',
                        help='Sample root, recursive children and tree RSS with psutil. Short peaks may be missed '
                             'and shared pages counted multiple times.')
    args = parser.parse_args(argv)
    entry = skill_entry(args.skill, parser)
    if args.memory and (not hasattr(os, 'wait4') or sys.platform not in ('darwin', 'linux')):
        parser.error('--memory requires wait4 on macOS or Linux')
    psutil = None
    if args.tree_memory:
        try:
            import psutil
        except ImportError:
            parser.error('--tree-memory requires psutil')
    sizes = dict(log=args.lines, grid=args.rows, mysql=args.rows, gui=args.gui_count, text=args.text_count)
    cases = dict.fromkeys(args.case or ('log', 'grid', 'gui'))
    samples = [sample(entry, case, sizes[case], args.memory, psutil) for case in cases
               for _ in range(args.repeat)]
    result = dict(ok=all(s['ok'] for s in samples), platform=sys.platform, machine=platform.machine(),
                  python=platform.python_version(), pillow=PIL.__version__, page_size=PAGE_SIZE,
                  timer='wall time from CLI launch to exit, excluding input setup and validation',
                  memory='wait4.ru_maxrss per invocation, not aggregate process-tree RSS' if args.memory else None,
                  samples=samples)
    if args.tree_memory:
        result['tree_memory'] = dict(psutil=psutil.__version__, interval_ms=TREE_INTERVAL_MS,
                                     method='Sampled peak RSS for the Python CLI, all descendants combined and '
                                            'their per-sample sum. The interval is a pause between scans. '
                                            'Short peaks may be missed and shared pages counted multiple times.')
    if emit is None:
        print(json.dumps(result))
    else:
        emit(result)
    return int(not result['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
