"""仅通过交互式 Power BI Desktop 保存原生容器。"""

import os
import shutil
import subprocess
from pathlib import Path


def run_desktop(path, action, *, query_dir=None, timeout=200):
    shell = shutil.which('pwsh') if os.name == 'nt' else None
    if not shell:
        raise ValueError('操作原生 PBIX 需要 Windows、PowerShell 7 和 Power BI Desktop。')
    script = Path(__file__).with_suffix('.ps1')
    try:
        command = [shell, '-NoProfile', '-MTA', '-File', str(script), str(path), action]
        if query_dir is not None:
            command.extend(['-QueryDirectory', str(query_dir)])
        result = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f'Desktop {action} 操作超时，未发布输出') from exc
    if result.returncode:
        raise ValueError(f'Desktop {action} 失败：{result.stderr.strip() or result.stdout.strip()}')
