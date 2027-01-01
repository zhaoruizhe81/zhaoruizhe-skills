#!/usr/bin/env python3
"""Render a single request or a batch with one session and a shared output policy."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.core.manifest import cli_values, read_manifest
from scripts.core.resources import dependencies
from scripts.core.request import Request
from scripts.core.session import RenderSession


def _manifest_inputs(manifest, data, parser):
    # Preflight the effective jobs, never the unmerged defaults. Keep errors in render order.
    for _, values, _ in batch_items(manifest, parser, data=data, indexing=True):
        yield from dependencies(values)


def read_requests(argv, parser, *, protect=None):
    values = vars(parser.parse_args(argv))
    if 'batch' not in values:
        yield Request.from_values(cli_values(values, parser.option_specs))
        return
    if len(values) != 1 or len(argv) != (1 if argv[0].startswith('--batch=') else 2):
        raise ValueError('use manifest defaults for batch settings')
    yield from manifest_requests(values['batch'], parser, protect=protect)


def manifest_requests(path, parser, *, protect=None):
    manifest = path.expanduser()
    data = read_manifest(manifest)
    if protect is not None:
        protect(_manifest_inputs(manifest, data, parser), manifest=manifest)
    for index, fields, origins in batch_items(manifest, parser, data=data):
        yield Request.from_values(fields, origins=origins, index=index, base=manifest.parent)


def main(argv=None):
    parser = make_parser()
    try:
        with RenderSession() as session:
            for request in read_requests(sys.argv[1:] if argv is None else argv, parser,
                                         protect=session.output.protect_paths):
                session.render(request)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
