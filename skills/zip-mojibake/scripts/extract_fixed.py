#!/usr/bin/env python3
"""Stage the entire extraction before publishing a verified directory."""
import os
import tempfile
from pathlib import Path

from cli import run
from zip_core import check_space, digest_stream, inventory, nested, open_member


def extract_zip(job, src, root, depth=0, scope=''):
    root.mkdir()
    with inventory(job, src, scope) as (zf, members, plan):
        check_space(root, sum(m.size for m in members))
        for member in members:
            target = root / member.name
            if member.directory:
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with open_member(zf, member) as stream, target.open('xb') as dst:
                expected = digest_stream(stream, member.size, dst, job)
            magic = b''
            with target.open('rb') as stream:
                if digest_stream(stream, member.size) != expected:
                    raise ValueError(f'解压文件校验失败 {member.name!r}')
                if nested(job, member, depth):
                    stream.seek(0)
                    magic = stream.read(4)
            member.row['sha256'] = expected
            if magic in (b'PK\x03\x04', b'PK\x05\x06', b'PK\x06\x06'):
                directory = plan.reserve_dir(member.name[:-4] + '_extracted')
                member.row['expanded'] = directory
                extract_zip(job, target, root / directory, depth + 1,
                            scope + member.name + '!/')


def extract(job, src, out):
    with tempfile.TemporaryDirectory(dir=out.parent, prefix='.recover-') as tmp:
        stage = Path(tmp) / 'files'
        extract_zip(job, src, stage)
        if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
            raise ValueError('目标目录在解压期间发生变化')
        # Windows rename requires an absent directory, even for an empty target.
        if os.name == 'nt' and out.exists():
            out.rmdir()
            try:
                stage.rename(out)
            except BaseException:
                out.mkdir(exist_ok=True)
                raise
        else:
            stage.rename(out)


if __name__ == '__main__':
    raise SystemExit(run('extract', extract))
