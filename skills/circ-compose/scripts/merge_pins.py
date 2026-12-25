#!/usr/bin/env python3
"""Merge numbered Logisim output pins into a shared tunnel bus in one circuit."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
import re
import sys
from pathlib import Path
from xml.dom import minidom
from xml.parsers.expat import ExpatError


def _children(parent, tag):
    return [node for node in parent.childNodes if node.nodeType == node.ELEMENT_NODE and node.tagName == tag]


def _value(comp, name, default=None):
    attrs = [a for a in _children(comp, 'a') if a.getAttribute('name') == name]
    if not attrs:
        return default
    if len(attrs) != 1:
        raise SystemExit(f'duplicate {name} at {comp.getAttribute("loc")}')
    attr = attrs[0]
    if attr.hasAttribute('val'):
        return attr.getAttribute('val')
    return ''.join(n.data for n in attr.childNodes if n.nodeType in (n.TEXT_NODE, n.CDATA_SECTION_NODE))


def _select(text, prefix, count, label, circuit, *, merged):
    if count < 1 or not prefix.strip() or not label.strip() or prefix == label:
        raise SystemExit('expected positive count and distinct nonempty prefix and label')
    try:
        root = minidom.parseString(text).documentElement
    except ExpatError as exc:
        raise SystemExit(f'invalid XML: {exc}') from exc

    libs = _children(root, 'lib')
    wiring = {lib.getAttribute('name') for lib in libs if lib.getAttribute('desc') == '#Wiring'}
    numbered = re.compile(re.escape(prefix) + r'([0-9]+)')
    circuits = [root] if root.tagName == 'circuit' else _children(root, 'circuit')
    matches = []
    for scope in circuits:
        if circuit is not None and scope.getAttribute('name') != circuit:
            continue
        pins, tunnels, outputs = [], [], []
        for comp in _children(scope, 'comp'):
            lib = comp.getAttribute('lib')
            if not lib or (libs and lib not in wiring):
                continue  # A subcircuit can itself be named Pin or Tunnel.
            kind = comp.getAttribute('name')
            if kind == 'Pin':
                name = _value(comp, 'label', '')
                if match := numbered.fullmatch(name):
                    pins.append((int(match[1]), comp))
                elif name == prefix:
                    outputs.append(comp)
            elif kind == 'Tunnel' and _value(comp, 'label') == label:
                tunnels.append(comp)
        candidate = outputs and tunnels if merged else pins
        if circuit is not None or candidate:
            matches.append((scope, pins, tunnels, outputs))
    if not matches:
        raise SystemExit(f'no matching circuit for {circuit or prefix!r}')
    if len(matches) > 1:
        raise SystemExit('ambiguous circuit, specify a unique --circuit name')
    return matches[0]


def _width(comp):
    value = _value(comp, 'width', '1')
    if not re.fullmatch(r'[0-9]{1,2}', value) or not 1 <= int(value) <= 64:
        raise SystemExit(f'invalid width {value!r} at {comp.getAttribute("loc")}')
    return int(value)


def _output_width(pin):
    output, kind = _value(pin, 'output'), _value(pin, 'type')
    if (output, kind) not in {('true', None), (None, 'output'), ('true', 'output')}:
        raise SystemExit(f'{_value(pin, "label")} is not an unambiguous output Pin')
    return _width(pin)


def _point(node, key='loc'):
    value = node.getAttribute(key)
    match = re.fullmatch(r'\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)', value)
    if not match:
        raise SystemExit(f'invalid {key} coordinate {value!r}')
    return int(match[1]), int(match[2])


def _check_route(scope, output, locations):
    dest = _point(output)
    wires = [(w, _point(w, 'from'), _point(w, 'to')) for w in _children(scope, 'wire')]
    links = [(w, b if a == dest else a) for w, a, b in wires if dest in (a, b)]
    if len(links) != 1 or links[0][1] not in locations:
        raise SystemExit('expected one direct wire from the output to a bus tunnel')
    link, (x, y) = links[0]
    if dest[1] != y or dest[0] == x or (dest[0] - x) % 10:
        raise SystemExit('offset must be a nonzero multiple of 10 on a horizontal wire')

    # Allow existing wires to touch the anchor, but keep the entire extension clear.
    left, right = sorted((x, dest[0]))
    for comp in _children(scope, 'comp'):
        if comp is output:
            continue
        cx, cy = _point(comp)
        if cy == y and left <= cx <= right and cx != x:
            raise SystemExit(f'output wire collides with component at {(cx, cy)}')
    for wire, (ax, ay), (bx, by) in wires:
        if wire is link or not min(ay, by) <= y <= max(ay, by):
            continue
        lo, hi = max(left, min(ax, bx)), min(right, max(ax, bx))
        if lo <= hi and not lo == hi == x:
            raise SystemExit(f'output wire collides with wire from {(ax, ay)} to {(bx, by)}')


def _element(parent, tag, **attrs):
    node = parent.ownerDocument.createElement(tag)
    for name, value in attrs.items():
        node.setAttribute(name, str(value))
    parent.appendChild(node)
    return node


def _set_attrs(comp, **values):
    for name, value in values.items():
        _element(comp, 'a', name=name, val=value)


Reconnect = Mapping[tuple[str, str], Callable[[minidom.Element, minidom.Element], None]]


def _wire_ends(parent):
    return {tuple(sorted((_point(w, 'from'), _point(w, 'to')))) for w in _children(parent, 'wire')}


def _callers(scope, reconnect):
    name = scope.getAttribute('name')
    instances = {}
    for parent in _children(scope.ownerDocument.documentElement, 'circuit'):
        for comp in _children(parent, 'comp'):
            if comp.getAttribute('lib') or comp.getAttribute('name') != name:
                continue
            key = parent.getAttribute('name'), comp.getAttribute('loc')
            if key in instances:
                raise SystemExit(f'ambiguous {name} instance at {key}')
            instances[key] = parent, comp
    plan = {} if reconnect is None else reconnect
    if (not isinstance(plan, Mapping) or plan.keys() != instances.keys()
            or not all(callable(action) for action in plan.values())):
        sites = ', '.join(f'{parent} at {loc}' for parent, loc in instances)
        raise SystemExit(f'{name}: expected parent rewiring for exactly these instances: {sites or "none"}')
    return instances


def merge(text: str, prefix: str, count: int, label: str, width: int,
          offset: int, *, circuit: str | None = None, reconnect: Reconnect | None = None) -> str:
    """Require an explicit (parent name, instance loc) -> edit(parent, instance) plan.

    Edits run on the private DOM after the pin change. The caller must verify
    the resulting port mapping and electrical behavior before publication.
    """
    scope, numbered, _, _ = _select(text, prefix, count, label, circuit, merged=False)
    pins = dict(numbered)
    if len(pins) != len(numbered):
        raise SystemExit(f'duplicate {prefix} pin number')
    if len(pins) != count or max(pins) != count - 1:
        raise SystemExit(f'expected {prefix}0..{prefix}{count - 1}, found {sorted(pins)}')
    if any(_value(c, 'label') in (prefix, label) for c in _children(scope, 'comp')):
        raise SystemExit(f'label conflict with {prefix!r} or {label!r}')
    if not offset or offset % 10:
        raise SystemExit('offset must be a nonzero multiple of 10')
    for n, pin in pins.items():
        if _output_width(pin) != width:
            raise SystemExit(f'width mismatch on {prefix}{n}, expected {width}')

    callers = _callers(scope, reconnect)
    anchor = pins[0]
    x, y = _point(anchor)
    facing, away = ('west', 'east') if offset > 0 else ('east', 'west')
    output = _element(scope, 'comp', lib=anchor.getAttribute('lib'), name='Pin', loc=f'({x + offset},{y})')
    _set_attrs(output, appearance='classic', facing=facing, label=prefix, labelloc=away,
               output='true', width=width)
    _element(scope, 'wire', **{'from': anchor.getAttribute('loc'), 'to': output.getAttribute('loc')})
    for n, pin in pins.items():
        pin.setAttribute('name', 'Tunnel')
        for attr in _children(pin, 'a'):
            pin.removeChild(attr)
        _set_attrs(pin, facing='south' if n == 0 else facing, label=label, width=width)

    for key, (parent, instance) in callers.items():
        before = _wire_ends(parent)
        reconnect[key](parent, instance)
        if before == _wire_ends(parent):
            raise SystemExit(f'parent wiring unchanged at {key[0]} {key[1]}')

    result = scope.ownerDocument.toxml()
    check(result, prefix, count, label, circuit=scope.getAttribute('name'))
    return result


def check(text: str, prefix: str, count: int, label: str, *, circuit: str | None = None) -> None:
    scope, pins, tunnels, outputs = _select(text, prefix, count, label, circuit, merged=True)
    if pins or len(tunnels) != count or len(outputs) != 1:
        raise SystemExit(f'expected {count} {label} tunnels, one {prefix} Pin and no numbered Pins')
    width = _output_width(outputs[0])
    if any(_width(tunnel) != width for tunnel in tunnels):
        raise SystemExit(f'inconsistent width on {label} bus')
    locations = {_point(tunnel) for tunnel in tunnels}
    if len(locations) != count:
        raise SystemExit('duplicate tunnel location')
    _check_route(scope, outputs[0], locations)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('circ', type=Path)
    ap.add_argument('--prefix', default='Dout', help='pin prefix, e.g. Dout')
    ap.add_argument('--count', type=int, default=4, help='number of pins')
    ap.add_argument('--label', default='DOUT', help='shared tunnel label')
    ap.add_argument('--width', type=int, default=8, help='bus width of the pin')
    ap.add_argument('--offset', type=int, default=80, help='horizontal distance from tunnel to output pin')
    ap.add_argument('--circuit', help='target circuit name (required for ambiguous matches)')
    target = ap.add_mutually_exclusive_group()
    target.add_argument('--out', type=Path, help='new output file (default: *_merged.circ)')
    target.add_argument('--in-place', action='store_true')
    args = ap.parse_args(argv)

    text = args.circ.read_text(encoding='utf-8')
    result = merge(text, args.prefix, args.count, args.label, args.width, args.offset, circuit=args.circuit)
    dest = args.circ if args.in_place else args.out or args.circ.with_name(args.circ.stem + '_merged.circ')
    try:
        with dest.open('w' if args.in_place else 'x', encoding='utf-8') as output:
            output.write(result)
    except FileExistsError:
        raise SystemExit(f'choose a new output path: {dest}')
    print(f'wrote {dest}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
