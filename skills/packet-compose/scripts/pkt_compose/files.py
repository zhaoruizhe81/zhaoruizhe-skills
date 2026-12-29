"""同目录暂存，写入和回读全部成功后才以新文件名发布。"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile


def publish_file(path: Path, writer):
    if path.exists() or path.is_symlink():
        raise ValueError(f'文件已存在 {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        result = writer(staged)
        # 即使从预检到此刻有其他进程创建了目标文件，也保留对方的内容。
        os.link(staged, path)
    return result
