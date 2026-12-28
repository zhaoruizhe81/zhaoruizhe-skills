"""Build a deterministic local catalogue from ordinary RobotStudio libraries."""

import os
from pathlib import Path

from planning import require

from robotics.equipment import extract


def index(root):
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), '设备库根目录须为普通目录')
    entries, ignored, errors = [], [], []
    pending = [root]
    while pending:
        folder = pending.pop()
        with os.scandir(folder) as contents:
            for entry in sorted(contents, key=lambda e: e.name):
                path = Path(entry.path)
                relative = path.relative_to(root).as_posix()
                if entry.is_symlink():
                    ignored.append(relative)
                elif entry.is_dir(follow_symlinks=False):
                    pending.append(path)
                elif path.suffix.lower() == '.rslib':
                    require(len(entries) + len(errors) < 1024, '一次最多索引 1024 个库件，请指定子目录')
                    try:
                        entries.append(dict(path=relative, **extract(path)))
                    except ValueError as exc:
                        errors.append(dict(path=relative, reason=str(exc)))
    require(entries or errors, '目录内未找到 .rslib 普通文件')
    entries.sort(key=lambda row: row['path'])
    return dict(
        ok=not errors,
        format='library',
        files=len(entries) + len(errors),
        entries=entries,
        errors=errors,
        skipped_links=ignored,
    )
