"""Build argparse and the manifest vocabulary from the same typed groups."""
import argparse
from dataclasses import fields
from pathlib import Path

from .apps.catalog import DEFAULT_VIEWS, VIEW_NAMES
from .apps.vmware import DEVICES
from .core import options
from .parsers import THEMES
from .presets import PRESETS, SYSTEM_FONTS


SECTIONS = {
    options.InputOptions: None,
    options.StyleOptions: 'Style and layout',
    options.WindowOptions: 'Window and capture',
    options.TerminalOptions: 'Terminal (display only)',
    options.XshellOptions: 'Xshell terminal',
    options.DatabaseOptions: 'Access, Navicat, SSMS and SQL',
    options.JavaOptions: 'IntelliJ IDEA and Eclipse',
    options.NotebookOptions: 'Jupyter Notebook',
    options.PacketOptions: 'Wireshark',
    options.MachineOptions: 'VMware Workstation',
    options.NetworkOptions: 'Windows Server and network nodes',
    options.ClusterOptions: 'Spark',
}
CHOICES = {'theme': THEMES, 'preset': (*PRESETS, *DEFAULT_VIEWS), 'view': VIEW_NAMES,
           'os': SYSTEM_FONTS, 'ui_os': SYSTEM_FONTS, 'vm_device': DEVICES}

# Exact aliases preserve formerly unambiguous CLI abbreviations, never manifest keys.
ALIASES = {'username': ('u',), 'view': ('v',), 'preset': ('pr',), 'command': ('co',),
           'project': ('pro', 'proj', 'proje', 'projec'), 'split_lines': ('split-',),
           'active_tab': ('ac', 'act', 'acti', 'activ', 'active', 'active-'),
           'ansi': ('an',), 'result': ('re',), 'ui_os': ('ui', 'ui-'), 'notebook_name': ('n', 'no'),
           'structure': ('st',), 'input': ('i',), 'shell': ('sh',)}


def make_parser():
    parser = argparse.ArgumentParser(description='Render snippets or a JSON batch as borderless PNGs.',
                                     argument_default=argparse.SUPPRESS)
    exclusive = {'source': parser.add_mutually_exclusive_group()}
    exclusive['source'].add_argument('--batch', type=Path, help='JSON manifest with defaults and items')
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
            parser.option_specs[name] = target.add_argument('--' + name.replace('_', '-'), **kwargs)
            if name in ALIASES:
                kwargs['help'] = argparse.SUPPRESS
                target.add_argument(*('--' + s for s in ALIASES[name]), dest=name, **kwargs)
    return parser
