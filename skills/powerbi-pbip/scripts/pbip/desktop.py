"""仅通过交互式 Power BI Desktop 保存原生容器。"""

import os
import shutil
import subprocess
from pathlib import Path


def run_desktop(path, action):
    shell = shutil.which('pwsh') if os.name == 'nt' else None
    if not shell:
        raise ValueError('修改原生 PBIX 需要 Windows、PowerShell 7 和 Power BI Desktop。也可在 PBIP 工程中修改后由 Desktop 另存。')
    script = Path(__file__).with_suffix('.ps1')
    try:
        result = subprocess.run([shell, '-NoProfile', '-MTA', '-File', str(script), str(path), action],
                                capture_output=True, encoding='utf-8', errors='replace', timeout=200)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f'Desktop {action} 操作超时，未发布输出') from exc
    if result.returncode:
        raise ValueError(f'Desktop {action} 失败：{result.stderr.strip() or result.stdout.strip()}')
