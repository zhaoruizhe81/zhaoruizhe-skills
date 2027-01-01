"""Minimal external provider using the same text handling as built-in views."""
from scripts.content.source import prepare_text


def configure(plan, clock=None):
    text = prepare_text(plan.raw, decode=plan.request.decode_escapes)
    return {
        'caption': plan.request.log_caption or '实验记录',
        'events': [line.split(' ', 1) if ' ' in line else ['', line] for line in text.splitlines()],
        'size': plan.font_size,
    }
