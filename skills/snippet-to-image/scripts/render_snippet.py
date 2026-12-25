#!/usr/bin/env python3
"""Render a single request or a batch with one session and a shared output policy."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.core.request import Request
from scripts.core.session import RenderSession


def read_requests(argv, parser):
    values = vars(parser.parse_args(argv))
    if 'batch' not in values:
        yield Request.from_values(values)
        return
    if len(values) != 1 or len(argv) != (1 if argv[0].startswith('--batch=') else 2):
        raise ValueError('use manifest defaults for batch settings')
    manifest = values['batch'].expanduser()
    for index, fields, origins in batch_items(manifest, parser):
        yield Request.from_values(fields, origins=origins, index=index, base=manifest.parent)


def main(argv=None):
    parser = make_parser()
    try:
        with RenderSession() as session:
            for request in read_requests(sys.argv[1:] if argv is None else argv, parser):
                session.render(request)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
