"""Keil µVision source and offline debug snapshots."""
import re

from scripts.apps.editor import bindings
from scripts.apps.ide import register_ide, workspace
from scripts.apps.registry import Template
from .document import PRESETS


def register(registry):
    template = Template('Keil µVision', 'keil', 'renderKeil', configuration,
                        lambda req: (1120, 13), min_width=560)
    register_ide(registry, template, {'editor': (), 'build': (), 'debug': ('register', 'variable', 'memory'),
                                      'registers': ('register',), 'watch': ('variable',), 'memory': ('memory',)},
                 shared=('run_name',))


def _memory(values):
    for value in values:
        address, sep, text = value.partition(':')
        tokens = text.split()
        if not sep or not re.fullmatch(r'(?:0[xX])?[0-9a-fA-F]{1,8}', address.strip()) or not tokens or any(
                not re.fullmatch('[0-9a-fA-F]{2}', b) for b in tokens):
            raise ValueError('--memory expects an address and hex bytes, e.g. 0x20000000: 48 69 00')
        start = int(address, 16)
        if start + len(tokens) > 2**32:
            raise ValueError('--memory exceeds the 32-bit address space')
        for offset in range(0, len(tokens), 16):
            chunk = [b.upper() for b in tokens[offset:offset + 16]]
            ascii_text = ''.join(chr(n) if 32 <= n <= 126 else '.' for n in bytes.fromhex(''.join(chunk)))
            yield dict(address=f'0x{start + offset:08X}', bytes=chunk, ascii=ascii_text)


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    data = workspace(plan, 'main.c', PRESETS['keil'], 'en-US')
    rows = (line.strip() for line in plan.raw.splitlines() if line.strip()) if view in ('registers', 'watch', 'memory') else ()
    if view == 'watch':
        data['variables'] = bindings((*req.variable, *rows))
    data['registers'] = bindings((*req.register, *rows) if view == 'registers' else req.register, 'register')
    data['memory'] = list(_memory((*req.memory, *rows) if view == 'memory' else req.memory))
    return data
