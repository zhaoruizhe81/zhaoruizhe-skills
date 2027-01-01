"""Build argparse and the manifest vocabulary from the same typed groups."""
import argparse
import sys
from collections import Counter
from dataclasses import fields
from pathlib import Path

from .apps import catalog
from .arguments import SnipParser
from .parsers import THEMES
from .plugins.lifecycle import scoped
from .plugins.namespaces import fields_for, owners, private_names, qualified_flag, qualify, sections


_LEGACY_FLAGS = {'--plugin.app': 'app', '--plugin.json': 'json'}


@scoped
def _choices():
    from .presets import PRESETS, SYSTEM_FONTS
    result = dict(theme=THEMES, preset=(*PRESETS, *catalog.DEFAULT_VIEWS), view=catalog.VIEW_NAMES,
                  os=SYSTEM_FONTS, ui_os=SYSTEM_FONTS)
    for name, entry in fields_for().items():
        if 'choices' in entry.metadata['arg']:
            result[name] = entry.metadata['arg']['choices']
    return result


def __getattr__(name):
    if name == 'SECTIONS':
        return sections()
    if name == 'CHOICES':
        return _choices()
    if name == 'ALIASES':
        return {key: f.metadata['aliases'] for key, f in fields_for().items() if 'aliases' in f.metadata}
    raise AttributeError(name)


class _OptionSpecs(dict):
    """Keep the original short-key mapping and retain every typed action by owner."""

    def __init__(self):
        super().__init__()
        self.local = {}

    def for_app(self, app):
        if app not in self.local:
            return self
        return {**self, **self.local[app]}


class _RenderParser(SnipParser):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.option_specs = _OptionSpecs()
        self.qualified = {}
        self.ambiguous = {}

    def parse_known_args(self, args=None, namespace=None):
        # Resolve overloaded spellings before argparse applies type, choices or arity.
        args = list(sys.argv[1:] if args is None else args)
        stop = args.index('--') if '--' in args else len(args)
        flags = [(i, s.partition('=')[0]) for i, s in enumerate(args[:stop]) if s.startswith('--')]
        if any(flag in self.ambiguous or flag in self.qualified or flag in _LEGACY_FLAGS for _, flag in flags):
            selector = SnipParser(add_help=False)
            selector.add_argument('--app', type=application_name)
            selected, _ = selector.parse_known_args(args[:stop])
            app = catalog.app_name(selected.app)
            for _, flag in flags:
                if flag in self.qualified:
                    app = qualify(app, self.qualified[flag], flag)
            for i, flag in flags:
                if app and flag in _LEGACY_FLAGS and _LEGACY_FLAGS[flag] not in private_names(app):
                    raise ValueError(f'{app} 不支持 {flag}')
                if choices := self.ambiguous.get(flag):
                    if app not in choices:
                        raise ValueError(f'{flag} 有歧义，请指定 --app 或使用 {"、".join(choices.values())}')
                    args[i] = choices[app] + args[i][len(flag):]
            if app and not selected.app:
                args[:0] = ['--app', app]
        return super().parse_known_args(args, namespace)

    def spellings(self, group, entry, counts):
        short, *aliases = _spellings(entry)
        qualified = {app: qualified_flag(app, entry.name) for app in owners(group, entry.name)}
        for app, flag in qualified.items():
            if flag not in _LEGACY_FLAGS:
                self.qualified[flag] = app
        for flag in (short, *aliases):
            if counts[flag] > 1:
                self.ambiguous.setdefault(flag, {}).update(qualified)
        flags = [short] if counts[short] == 1 else list(qualified.values())
        hidden = [flag for flag in aliases if counts[flag] == 1]
        # An alias unique to one owner must not acquire a sibling's type after
        # argparse has reduced both options to the same short destination.
        if hidden and entry.name not in fields_for():
            self.qualified.update(dict.fromkeys(hidden, group.cli_plugin))
        hidden.extend(flag for flag in qualified.values() if flag not in flags)
        return flags, hidden, qualified.keys()


def _spellings(entry):
    return [_flag(entry.name), *(_flag(s) for s in entry.metadata.get('aliases', ()))]


def make_parser():
    parser = _RenderParser(prog='snip render',
                           usage='snip render [FILE] [-o PNG] [--app APP] [--view VIEW] [选项]',
                           description='生成无外边距 PNG。用 snip options 软件名 查看适用参数。',
                           epilog='插件专属参数可写成 --插件ID.字段名。同名参数也可用 --app 指定所属软件。',
                           argument_default=argparse.SUPPRESS)
    exclusive = {'source': parser.add_mutually_exclusive_group()}
    parser.add_argument('_file', metavar='FILE', nargs='?', type=Path, help='输入文件，等同于 --input')
    parser.add_argument('--json', dest='_json', action='store_true', help='列出生成的 PNG 绝对路径')
    counts = Counter(flag for group in sections() for entry in fields(group) for flag in _spellings(entry))
    choices = _choices()
    for group, heading in sections().items():
        section = parser.add_argument_group(heading) if heading else parser
        for entry in fields(group):
            name = entry.name
            tag = entry.metadata['exclusive']
            if tag and tag not in exclusive:
                exclusive[tag] = section.add_mutually_exclusive_group()
            target = exclusive[tag] if tag else section
            kwargs = dict(entry.metadata['arg'])
            if name in choices:
                kwargs['choices'] = choices[name]
            flags, hidden, apps = parser.spellings(group, entry, counts)
            kwargs['dest'] = name
            if name == 'output':
                flags.insert(0, '-o')
            if name == 'preset':
                kwargs.update(metavar='APP', help='软件 ID 或样式名，优先显示工作区')
                kwargs['type'] = application_name
            action = target.add_argument(*flags, **kwargs)
            parser.option_specs.setdefault(name, action)
            for app in apps:
                parser.option_specs.local.setdefault(app, {})[name] = action
            if hidden:
                kwargs['help'] = argparse.SUPPRESS
                target.add_argument(*hidden, **kwargs)
    return parser


def application_name(name):
    try:
        return catalog.canonical_style(name, _choices()['preset'])
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def public_name(name):
    return _flag(name)[2:].replace('-', '_')


def _flag(name):
    if name == 'preset':
        return '--app'
    return ('--plugin.' if name in ('app', 'json') else '--') + name.replace('_', '-')
