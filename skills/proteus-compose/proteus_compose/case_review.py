"""隔离运行已核验的受信案例。合集也会单独携带此文件，只依赖标准库。"""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def review(folder: Path, core: Path, *, pixels=False) -> dict:
    folder, core = folder.resolve(), core.resolve()
    manifest = json.loads((folder / 'manifest.json').read_bytes())
    name = manifest['case']
    digest = hashlib.sha256((core / 'manifest.json').read_bytes()).hexdigest()
    if manifest['coreManifestSha256'] != digest:
        raise ValueError(f'{name} 核心清单 SHA-256 不符')

    # 早期清单仅通过入口区分独立脚本和标准回执，未声明图像复核能力。
    entry = manifest.get('entry')
    legacy = manifest.get('legacy', entry == f'scripts/review_{name}.py')
    if pixels and not manifest.get('pixels', entry in ('scripts/review_joint.py', 'scripts/review_demo.py')):
        raise ValueError(f'{name} 不支持 --pixels 图像复核')
    with TemporaryDirectory() as work:
        target = Path(work).resolve() / 'result.json'
        command = [sys.executable, '-IB' if pixels else '-IBS', folder / 'review.py',
                   '--core', core, '-o', target]
        if pixels:
            command.append('--pixels')
        run = subprocess.run(command, cwd=work, capture_output=True)
        if run.returncode:
            detail = run.stderr.decode('utf-8', 'replace').strip()
            raise ValueError(f'{name} 复判退出 {run.returncode}，{detail}')
        if not target.is_file() or target.is_symlink():
            raise ValueError(f'{name} 复判未生成结果文件')
        try:
            result = json.loads(target.read_bytes())
            if not legacy:
                stdout = json.loads(run.stdout)
        except ValueError as exc:
            raise ValueError(f'{name} 复判结果 JSON 无效，{exc}') from exc

    if not isinstance(result, dict) or not result or result.get('status', 'pass') != 'pass':
        raise ValueError(f'{name} 复判结果无效')
    if legacy:
        # 旧脚本直接执行判据，没有逐次核心命令回执。
        return dict(case=name, source='replay', status='pass', coreManifestSha256=digest,
                    calls=[], checks=result)
    calls = result.get('calls')
    if (stdout != result or result.get('case') != name or result.get('source') != 'replay'
            or result.get('status') != 'pass'
            or result.get('coreManifestSha256') != digest or not isinstance(calls, list) or not calls
            or not isinstance(result.get('checks'), dict) or not result['checks']):
        raise ValueError(f'{name} 复判回执不符')
    return result
