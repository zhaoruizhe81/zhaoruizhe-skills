#!/usr/bin/env python3
"""Compile built-in typed declarations. External packages never run in this build step."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from scripts.plugins.declarations import GENERATED, compile_entry
from scripts.plugins.discovery import GUI_ROOT, read_plugin
from scripts.plugins.options import export_groups


def compiled(plugin):
    data = dict(plugin.data)
    if data.get('provider') == 'registry':
        _, registered = compile_entry(plugin)
        for key in (*GENERATED, 'option_groups'):
            data.pop(key, None)
        data.update(registered)
        if groups := export_groups(plugin.id):
            data['option_groups'] = groups
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    paths = sorted(GUI_ROOT.glob('*/plugin.json'))
    changed = []
    for path in paths:
        plugin = read_plugin(path.parent, builtin=True)
        data = compiled(plugin)
        if data != plugin.data:
            changed.append(plugin.id)
            if not args.check:
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(paths)} plugins, {len(changed)} differences', *changed)
    return int(args.check and bool(changed))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as isolated:
        os.environ['SNIPPET_PLUGIN_HOME'] = isolated
        raise SystemExit(main())
