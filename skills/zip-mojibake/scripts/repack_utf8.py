#!/usr/bin/env python3
"""Repack from a tree or a ZIP, preserving nesting unless deep repair is requested."""
import hashlib
import tempfile
import zipfile
from pathlib import Path

from cli import publish, run
from verify import verify as verify, verify_archive
from zip_core import check_space, digest_stream, inventory, nested, open_member


def write_file(job, archive, name, stream, size):
    with archive.open(name, 'w', force_zip64=size >= zipfile.ZIP64_LIMIT) as dst:
        return size, digest_stream(stream, size, dst, job)


def write_nested(job, archive, member, stream, parent, depth, scope):
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        original = Path(tmp) / 'original.zip'
        repaired = Path(tmp) / 'repaired.zip'
        check_space(parent, member.size)
        with original.open('xb') as dst:
            member.row['source_sha256'] = digest_stream(stream, member.size, dst, job)
        build(job, original, repaired, depth + 1, scope + member.name + '!/')
        size = repaired.stat().st_size
        with repaired.open('rb') as data:
            return write_file(job, archive, member.name, data, size)


def build(job, src, stage, depth=0, scope=''):
    expected = {}
    with inventory(job, src, scope) as (zf, members, _):
        keep = [m for m in members if 'skipped' not in m.row]
        check_space(stage.parent, sum(m.size for m in keep))
        with zipfile.ZipFile(stage, 'x', zipfile.ZIP_DEFLATED) as archive:
            for member in keep:
                if member.directory:
                    name = member.name + '/'
                    archive.writestr(name, b'')
                    expected[name] = (0, hashlib.sha256(b'').hexdigest())
                    continue
                with open_member(zf, member) as stream:
                    if nested(job, member, depth):
                        record = write_nested(job, archive, member, stream, stage.parent, depth, scope)
                    else:
                        record = write_file(job, archive, member.name, stream, member.size)
                expected[member.name] = record
                member.row.update(output_size=record[0], sha256=record[1])
    verify_archive(stage, expected, job.args.max_entries, job.args.max_total_size)


def repack(job, src, out):
    with tempfile.TemporaryDirectory(dir=out.parent, prefix='.repack-') as tmp:
        stage = Path(tmp) / 'verified.zip'
        build(job, src, stage)
        publish(stage, out, job.args.overwrite)


if __name__ == '__main__':
    raise SystemExit(run('repack', repack))
