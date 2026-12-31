"""Shared data for local editor templates. Source text never becomes HTML."""
import re
from scripts.parsers import parse_lines


def label(value, option):
    if not value.strip() or not value.isprintable():
        raise ValueError(f'--{option} requires a nonempty printable name')
    return value.strip()


def names(value, option):
    return [label(name, option) for name in value.split(',')]


def markers(req, count):
    current = req.current_line
    points = []
    if req.breakpoints is not None:
        parts = names(req.breakpoints, 'breakpoints')
        if any(not re.fullmatch('[1-9][0-9]*', part) for part in parts):
            raise ValueError('--breakpoints expects positive line numbers separated by commas')
        points = list(dict.fromkeys(map(int, parts)))
    if current is not None and not 1 <= current <= count:
        raise ValueError(f'--current-line outside the source (1–{count})')
    if any(point > count for point in points):
        raise ValueError(f'--breakpoints outside the source (1–{count})')
    return current, points


def bindings(values, option='variable'):
    result = {}
    for item in values:
        name, sep, value = item.partition('=')
        if not sep or not value.isprintable():
            raise ValueError(f'--{option} expects NAME=VALUE on one line')
        name = label(name, option)
        if name in result:
            raise ValueError(f'duplicate --{option} {name}')
        result[name] = value
    return [dict(name=k, value=v) for k, v in result.items()]


def settings(plan, fallback_tab):
    req = plan.request
    tabs = names(req.tabs, 'tabs') if req.tabs is not None else [fallback_tab]
    index = req.active_tab if req.active_tab is not None else 1
    if not 1 <= index <= len(tabs):
        raise ValueError('--active-tab outside the tab list (first tab is 1)')
    return dict(width=plan.width, frame=plan.frame, font=req.font, fontSize=plan.font_size,
                lineGap=plan.line_gap, tabSize=req.tab_size, tabs=tabs, activeTab=index)


def _span(span):
    data = {'text': span.text, 'fg': '#' + bytes(span.fg).hex()}
    if span.bg is not None:
        data['bg'] = '#' + bytes(span.bg).hex()
    for attr in ('bold', 'italic', 'underline', 'strike'):
        if getattr(span, attr):
            data[attr] = True
    return data


def span_lines(lines):
    return [[_span(span) for span in row] for row in lines] or [[]]


def styled_lines(text, theme, **options):
    return span_lines(parse_lines(text, theme, **options))
