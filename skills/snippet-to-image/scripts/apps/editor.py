"""Shared data for local editor templates. Source text never becomes HTML."""
from scripts.parsers import parse_lines


def label(value, option):
    if not value.strip() or not value.isprintable():
        raise ValueError(f'--{option} requires a nonempty printable name')
    return value.strip()


def names(value, option):
    return [label(name, option) for name in value.split(',')]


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


def styled_lines(text, theme, **options):
    return [[_span(span) for span in row] for row in parse_lines(text, theme, **options)] or [[]]
