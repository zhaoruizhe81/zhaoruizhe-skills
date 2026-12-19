#!/usr/bin/env python3
"""Render snippets or a JSON batch as borderless PNGs."""
import argparse
import json
import locale
import math
import re
import sys
from pathlib import Path

from pygments.lexers import TextLexer, get_lexer_by_name, get_lexer_for_filename
from pygments.util import ClassNotFound

if __package__:
    from .fonts import FontSet
    from .grid import GRIDS, Grid, grid_fonts
    from .grid_data import parse_grid
    from .parsers import THEMES, parse_lines
    from .renderer import render_png
    from .pages import pages, wrap_line
    from .presets import PRESETS, SYSTEM_FONTS, font_candidates
    from .prompts import make_prompt, resolve_os
else:
    from fonts import FontSet
    from grid import GRIDS, Grid, grid_fonts
    from grid_data import parse_grid
    from parsers import THEMES, parse_lines
    from renderer import render_png
    from pages import pages, wrap_line
    from presets import PRESETS, SYSTEM_FONTS, font_candidates
    from prompts import make_prompt, resolve_os


def read_source_text(path):
    data = path.expanduser().read_bytes()
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16')
    for encoding in ('utf-8-sig', locale.getpreferredencoding(False), 'gb18030', 'utf-16'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f'could not decode text file: {path}')


ESCAPES = {r'\u001b': '\x1b', r'\x1b': '\x1b', r'\033': '\x1b', r'\e': '\x1b', r'\b': '\b',
           r'\t': '\t', r'\n': '\n', r'\r': '\r', '\\\\': '\\'}
ESCAPE_PATTERN = re.compile('|'.join(map(re.escape, ESCAPES)))
ANSI_PREFIX = re.compile(r'(?<!\\)\\(?:033|x1[bB]|u001[bB]|e)(?=\[[0-9;:]*[mK])')
ANSI_CONTROL = re.compile(r'\x1b\[[0-9;:]*[mK]|\x08|\r(?!\n)')


def prepare_text(text, *, ansi=False, decode=False):
    # A single pass keeps escaped backslashes literal. Never expand paths implicitly.
    if decode:
        text = ESCAPE_PATTERN.sub(lambda m: ESCAPES[m[0]], text)
    elif ansi:
        text = ANSI_PREFIX.sub('\x1b', text)
    return text.replace('\r\n', '\n')


def choose_lexer(args, text):
    if args.ansi or args.plain_text:
        return None
    options = dict(stripnl=False, ensurenl=False, tabsize=0)
    try:
        lexer = args.lexer or (PRESETS[args.preset].default_lexer if args.preset else None)
        if lexer:
            return get_lexer_by_name(lexer, **options)
        if args.input:
            return get_lexer_for_filename(args.input.name, text, **options)
    except ClassNotFound:
        if args.lexer:
            raise ValueError(f'unsupported lexer: {args.lexer}') from None
    return None


def make_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--batch', type=Path, help='JSON manifest with defaults and items')
    source.add_argument('--input', type=Path)
    source.add_argument('--text')
    parser.add_argument('--output', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--lexer', help='Pygments lexer (default: infer from filename)')
    mode.add_argument('--ansi', action='store_true')
    mode.add_argument('--plain-text', action='store_true')
    mode.add_argument('--grid', action='store_true', help='Render CSV, TSV or JSON as a Navicat result grid')
    parser.add_argument('--select-cell', metavar='ROW,COL', help='Highlight one grid cell (1-based)')
    colors = parser.add_mutually_exclusive_group()
    colors.add_argument('--theme', choices=THEMES)
    colors.add_argument('--preset', choices=PRESETS)
    env = parser.add_argument_group('Terminal appearance (no commands are executed)')
    env.add_argument('--os', choices=SYSTEM_FONTS, help='Target system for fonts and prompt')
    env.add_argument('--command', help='Display one command with a simulated prompt before the output')
    env.add_argument('--shell', choices=('cmd', 'powershell', 'bash', 'zsh'))
    env.add_argument('--username')
    env.add_argument('--hostname')
    env.add_argument('--cwd', help='Displayed working directory on the target system')
    parser.add_argument('--font', help='Installed font family')
    parser.add_argument('--font-size', type=int)
    parser.add_argument('--line-gap', type=int, help='Extra pixels between rows before scaling')
    parser.add_argument('--max-columns', type=int, help='Wrap at this display width')
    parser.add_argument('--split-lines', type=int, help='Visual rows per numbered PNG')
    parser.add_argument('--line-numbers', action='store_true')
    parser.add_argument('--tab-size', type=int, default=4, help='Tab stops in columns (default: 4)')
    parser.add_argument('--decode-escapes', action='store_true',
                        help=r'Expand literal \n, \r, \b, \t, \\ and ESC sequences once')
    parser.add_argument('--scale', type=float, default=1.0)
    parser.add_argument('--dpi', type=int, default=300)
    return parser


def resolve_fonts(visible, args, families):
    size = max(1, round(args.font_size * args.scale))
    if args.font is None:
        for family in families:
            try:
                return FontSet(visible, family, size)
            except ValueError:
                continue
    return FontSet(visible, args.font, size)


def prepare_grid(args, raw, preset):
    headers, rows, numeric = parse_grid(raw, args.input.suffix if args.input else '')
    selected = None
    if args.select_cell is not None:
        if not re.fullmatch(r'[1-9][0-9]*,[1-9][0-9]*', args.select_cell):
            raise ValueError('--select-cell expects ROW,COL starting at 1')
        selected = tuple(map(int, args.select_cell.split(',')))
        if selected[0] > len(rows) or selected[1] > len(headers):
            raise ValueError('--select-cell outside the result grid')
    fonts = resolve_fonts(raw, args, grid_fonts(args.os))
    return Grid(headers, rows, numeric, fonts, GRIDS[preset], scale=args.scale,
                line_gap=args.line_gap, tab_size=args.tab_size, max_columns=args.max_columns,
                selected=selected)


def render(args, written):
    if args.output is None:
        raise ValueError('--output is required')
    system = args.os
    prompt = None
    if args.command is not None:
        system = resolve_os(system, args.shell, args.cwd, args.preset)
        prompt = make_prompt(system, args.shell, args.username, args.hostname, args.cwd,
                             args.command, args.preset)
    elif any(v is not None for v in (args.shell, args.username, args.hostname, args.cwd)):
        raise ValueError('--shell, --username, --hostname and --cwd require --command')
    elif args.text is None and args.input is None:
        raise ValueError('supply --text, --input, --command or --batch')
    preset = args.preset
    if args.grid:
        preset = preset or 'navicat'
        if args.theme or preset not in GRIDS:
            raise ValueError('--grid supports --preset navicat or navicat-dark')
        if prompt is not None or args.decode_escapes:
            raise ValueError('--grid does not accept --command or --decode-escapes')
    elif args.select_cell is not None:
        raise ValueError('--select-cell requires --grid')
    if system and not (args.theme or preset):
        if system == 'windows':
            preset = 'cmd' if args.shell == 'cmd' else 'powershell'
        elif system == 'linux':
            preset = 'ubuntu'
    theme = PRESETS[preset] if preset else THEMES[args.theme or 'light']
    if args.font_size is None:
        args.font_size = getattr(theme, 'font_size', 18)
    if args.line_gap is None:
        args.line_gap = getattr(theme, 'line_gap', 4)
    if args.line_gap < 0:
        raise ValueError('--line-gap must be nonnegative')
    if args.max_columns is not None and args.max_columns < 2:
        raise ValueError('--max-columns must be at least 2')
    if args.split_lines is not None and args.split_lines <= 0:
        raise ValueError('--split-lines must be positive')
    for key in ('font_size', 'tab_size', 'scale', 'dpi'):
        value = getattr(args, key)
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"--{key.replace('_', '-')} must be positive and finite")
    output = args.output.expanduser()
    if output.suffix.lower() != '.png':
        raise ValueError('output path must end with .png')
    raw = read_source_text(args.input) if args.input else args.text or ''
    grid = None
    if args.grid:
        grid = prepare_grid(args, raw, preset)
        lines = grid.rows
    else:
        lines, fonts = prepare_lines(args, raw, prompt, system, preset, theme)
    output.parent.mkdir(parents=True, exist_ok=True)
    for start, path, rows in pages(lines, output, args.split_lines):
        key = path.resolve()
        if key in written:
            raise ValueError(f'duplicate batch output: {path}')
        written.add(key)
        if grid is not None:
            grid.save(rows, start, path, args.dpi)
        else:
            render_png(rows, fonts, theme, path, args.dpi, tab_size=args.tab_size,
                       line_numbers=args.line_numbers, scale=args.scale, line_gap=args.line_gap,
                       start_line=start, number_digits=len(str(len(lines))))
        print(f'Rendered {path}')


def prepare_lines(args, raw, prompt, system, preset, theme):
    text = prepare_text(raw, ansi=args.ansi, decode=args.decode_escapes)
    lexer = choose_lexer(args, text)
    if not (args.lexer or args.plain_text or args.ansi):
        literal = (lexer is None or isinstance(lexer, TextLexer)) and ANSI_PREFIX.search(text)
        args.ansi = bool(ANSI_CONTROL.search(text) or literal)
        if args.ansi and not args.decode_escapes:
            text = prepare_text(text, ansi=True)
    lines = parse_lines(text, theme, lexer=None if args.ansi else lexer, ansi=args.ansi,
                        tab_size=args.tab_size)
    # Keep literal command paths outside escape decoding and terminal replay.
    if prompt is not None:
        lines = parse_lines(prompt, theme) + (lines if text else [])
    visible = ''.join(span.text for line in lines for span in line)
    fonts = resolve_fonts(visible, args, font_candidates(system, preset))
    if args.max_columns:
        lines = [row for line in lines for row in wrap_line(line, args.max_columns, args.tab_size)]
    return lines, fonts


def batch_args(manifest):
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or set(data) - {'defaults', 'items'}:
        raise ValueError('expected a JSON object with defaults and items')
    defaults, items = data.get('defaults', {}), data.get('items')
    if not isinstance(defaults, dict) or not isinstance(items, list) or not items:
        raise ValueError('expected defaults object and nonempty items array')
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f'item {index} must be an object')
        options = {**defaults, **item}
        modes = {'mode', 'lexer', 'plain_text', 'ansi', 'grid'}
        if modes & item.keys():
            for key in modes - item.keys():
                options.pop(key, None)
        if 'mode' in options:
            mode = options.pop('mode')
            if mode not in ('auto', 'plain', 'ansi', 'code', 'grid'):
                raise ValueError(f'item {index}: invalid mode')
            if mode in ('plain', 'ansi', 'grid'):
                options['plain_text' if mode == 'plain' else mode] = True
        if not options.get('grid') and 'select_cell' not in item:
            options.pop('select_cell', None)
        if 'preset' in item and 'theme' not in item:
            options.pop('theme', None)
        if 'theme' in item and 'preset' not in item:
            options.pop('preset', None)
        args = []
        for key, value in options.items():
            if key in ('line_numbers', 'decode_escapes', 'plain_text', 'ansi', 'grid'):
                if not isinstance(value, bool):
                    raise ValueError(f'item {index}: {key} requires a boolean')
                if value:
                    args.append('--' + key.replace('_', '-'))
                continue
            if key in ('os', 'shell', 'username', 'hostname', 'cwd', 'command', 'select_cell'):
                if not isinstance(value, str):
                    raise ValueError(f'item {index}: {key} requires a string')
            elif key not in ('input', 'text', 'output', 'lexer', 'theme', 'preset', 'font',
                           'font_size', 'line_gap', 'tab_size', 'max_columns', 'split_lines',
                           'scale', 'dpi') or type(value) not in (int, float, str):
                raise ValueError(f'item {index}: invalid option {key}')
            if key in ('input', 'output'):
                value = manifest.parent / Path(str(value)).expanduser()
            args.append(f"--{key.replace('_', '-')}={value}")
        yield args


def main(argv=None):
    parser = make_parser()
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    try:
        if args.batch:
            if len(argv) != (1 if argv[0].startswith('--batch=') else 2):
                raise ValueError('use manifest defaults for batch settings')
            written = set()
            for job in batch_args(args.batch.expanduser()):
                render(parser.parse_args(job), written)
        else:
            render(args, set())
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
