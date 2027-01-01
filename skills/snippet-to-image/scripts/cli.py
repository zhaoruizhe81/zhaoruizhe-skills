"""Build argparse and the manifest vocabulary from the same typed groups."""
import argparse
from dataclasses import fields
from pathlib import Path

from .apps.catalog import DEFAULT_VIEWS, VIEW_NAMES
from .arguments import SnipParser
from .core.request import Request
from .parsers import THEMES
from .presets import PRESETS, SYSTEM_FONTS


SECTIONS = {group: group.cli_heading for group in Request.__bases__}
CHOICES = {'theme': THEMES, 'preset': (*PRESETS, *DEFAULT_VIEWS), 'view': VIEW_NAMES,
           'os': SYSTEM_FONTS, 'ui_os': SYSTEM_FONTS}

# Exact aliases preserve formerly unambiguous CLI abbreviations, never manifest keys.
ALIASES = {}
for _entry in fields(Request):
    if 'aliases' in _entry.metadata:
        ALIASES[_entry.name] = _entry.metadata['aliases']
    if 'choices' in _entry.metadata.get('arg', {}):
        CHOICES[_entry.name] = _entry.metadata['arg']['choices']


def make_parser():
    parser = SnipParser(prog='snip render',
                        usage='snip render [FILE] [-o PNG] [--app APP] [--view VIEW] [选项]',
                        description='生成无外边距 PNG。用 snip options 软件名 查看适用参数。',
                        argument_default=argparse.SUPPRESS)
    exclusive = {'source': parser.add_mutually_exclusive_group()}
    parser.add_argument('_file', metavar='FILE', nargs='?', type=Path, help='输入文件，等同于 --input')
    parser.add_argument('--json', dest='_json', action='store_true', help='列出生成的 PNG 绝对路径')
    parser.option_specs = {}
    for group, heading in SECTIONS.items():
        section = parser.add_argument_group(heading) if heading else parser
        for entry in fields(group):
            name = entry.name
            tag = entry.metadata['exclusive']
            if tag and tag not in exclusive:
                exclusive[tag] = section.add_mutually_exclusive_group()
            target = exclusive[tag] if tag else section
            kwargs = dict(entry.metadata['arg'])
            if name in CHOICES:
                kwargs['choices'] = CHOICES[name]
            flags = [_flag(name)]
            kwargs['dest'] = name
            if name == 'output':
                flags.insert(0, '-o')
            if name == 'preset':
                kwargs.update(metavar='APP', help='软件 ID 或样式名，优先显示工作区')
                kwargs['type'] = application_name
            parser.option_specs[name] = target.add_argument(*flags, **kwargs)
            if name in ALIASES:
                kwargs['help'] = argparse.SUPPRESS
                kwargs['dest'] = name
                target.add_argument(*(_flag(s) for s in ALIASES[name]), **kwargs)
    return parser


def application_name(name):
    from .apps.catalog import canonical_style
    try:
        return canonical_style(name, CHOICES['preset'])
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def public_name(name):
    return _flag(name)[2:].replace('-', '_')


def _flag(name):
    if name == 'preset':
        return '--app'
    return ('--plugin.' if name in ('app', 'json') else '--') + name.replace('_', '-')
