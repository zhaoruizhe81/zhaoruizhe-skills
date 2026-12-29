"""仅通过交互式 Power BI Desktop 保存原生容器。"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path


OBSERVER = Path(__file__).resolve().parents[2] / 'tests' / 'observe_examples.ps1'


def _powershell(script, args, action, timeout):
    shell = shutil.which('pwsh') if os.name == 'nt' else None
    if not shell:
        raise ValueError('操作原生 PBIX 需要 Windows、PowerShell 7 和 Power BI Desktop。')
    try:
        command = [shell, '-NoProfile', '-MTA', '-File', str(script), *args]
        result = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f'Desktop {action} 操作超时，未发布输出') from exc
    if result.returncode:
        detail = re.sub(r'\x1b\[[0-9;]*m', '', result.stderr.strip() or result.stdout.strip())
        raise ValueError(f'Desktop {action} 失败：{detail}')
    return result.stdout


def run_desktop(path, action, *, query_dir=None, timeout=200):
    args = [str(path), action]
    if query_dir is not None:
        args.extend(['-QueryDirectory', str(query_dir)])
    return _powershell(Path(__file__).with_suffix('.ps1'), args, action, timeout)


def probe_desktop(spec_path, *, query):
    if os.name != 'nt':
        raise ValueError('导出需要 Windows 交互桌面，离线生成请省略 --export 和 --checks')
    if not shutil.which('pwsh'):
        raise ValueError('导出缺少 PowerShell 7，请检查 PATH 中的 pwsh')
    action = 'probeQuery' if query else 'probe'
    return json.loads(run_desktop(spec_path, action, timeout=30))


def observe_example(path):
    _powershell(OBSERVER, [str(path)], '观察示例', 180)
