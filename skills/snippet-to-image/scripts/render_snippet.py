#!/usr/bin/env python3
"""Render a single request or a batch with one session and a shared output policy."""
import sys
from itertools import chain
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.core.manifest import read_manifest, unpack
from scripts.core.request import Request
from scripts.core.session import RenderSession


def _manifest_inputs(manifest, data, parser):
    # Index paths up front without converting later items or changing error order.
    _, defaults, items = unpack(data)
    keys = {key for key, action in parser.option_specs.items()
            if action.type is Path and key not in ('output', 'output_dir')}
    for row in chain((defaults,), items):
        if isinstance(row, dict):
            for key in keys.intersection(row):
                names = row[key]
                for value in names if isinstance(names, list) else (names,):
                    if isinstance(value, str) and value:
                        yield manifest.parent / Path(value).expanduser()


def read_requests(argv, parser, *, protect=None):
    values = vars(parser.parse_args(argv))
    if 'batch' not in values:
        yield Request.from_values(values)
        return
    if len(values) != 1 or len(argv) != (1 if argv[0].startswith('--batch=') else 2):
        raise ValueError('use manifest defaults for batch settings')
    manifest = values['batch'].expanduser()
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
