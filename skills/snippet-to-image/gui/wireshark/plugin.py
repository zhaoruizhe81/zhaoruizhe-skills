"""Prepare static Wireshark panes from display data. No packet capture or dissection."""
import csv
import io
import json
import re

from scripts.content.scene import fields
from scripts.apps.registry import WORKBENCH, Template, ViewSpec


VIEWS = ('packets', 'list', 'details', 'bytes')


def _rules(view, values):
    yield ('decode_escapes', 'os', 'ansi', 'plain_text', 'lexer', 'sql_file'), 'conflicts with literal Wireshark data'


def _validate(req, view):
    if req.input and req.input.suffix.lower() in ('.pcap', '.pcapng', '.cap'):
        raise ValueError('Wireshark expects JSON, exported columns or hex text, not a binary capture')


def _inherit(inherited, defaults, item):
    if any(item.get(k) is not None for k in ('input', 'text')):
        inherited.pop('packet_number', None)
        inherited.pop('packet_field', None)
    if 'packet_number' in item and item['packet_number'] != defaults.get('packet_number'):
        inherited.pop('packet_field', None)


def register(registry):
    template = Template('Wireshark', 'wireshark', 'renderWireshark', configuration,
                        lambda req: (760 if req.view == 'bytes' else 1280, 14), min_width=480)
    for view in VIEWS:
        frames = WORKBENCH if view == 'packets' else ('none', 'session', 'workspace')
        options = ('width', 'packet_number') if view == 'list' else ('width', 'packet_number', 'packet_field')
        registry.add(ViewSpec('wireshark', view, template, frames, options, rules=_rules, validate=_validate))
    registry.application('wireshark', default='packets', inherit=_inherit)


_COLUMNS = ('no', 'time', 'source', 'destination', 'protocol', 'length', 'info')
_COLORS = {'TCP': 'tcp', 'UDP': 'udp', 'DNS': 'dns', 'MDNS': 'dns', 'LLMNR': 'dns',
           'HTTP': 'http', 'HTTP2': 'http', 'ARP': 'arp', 'ICMP': 'icmp', 'ICMPV6': 'icmp',
           'TLS': 'tcp', 'TLSV1.2': 'tcp', 'TLSV1.3': 'tcp', 'QUIC': 'udp'}


def _columns(text):
    """Accept Wireshark's standard English headers, including reordered columns."""
    sep = '\t' if '\t' in text.partition('\n')[0] else ','
    reader = csv.reader(io.StringIO(text, newline=''), delimiter=sep, strict=True)
    try:
        header = [s.strip().lower().rstrip('.') for s in next(reader, [])]
        if not set(_COLUMNS) <= set(header) or len(set(header)) != len(header):
            raise ValueError('expected Wireshark CSV/TSV headers: No., Time, Source, Destination, Protocol, Length, Info')
        indexes = {k: header.index(k) for k in _COLUMNS}
        packets = []
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f'wrong column count at line {reader.line_num}')
            packet = {key: row[i] for key, i in indexes.items()}
            for key in ('no', 'length'):
                if not packet[key].strip().isdecimal():
                    raise ValueError(f'invalid {key} at line {reader.line_num}')
                packet[key] = int(packet[key])
            packets.append(packet)
    except csv.Error as exc:
        raise ValueError(f'invalid Wireshark export at line {reader.line_num}: {exc}') from exc
    return {'packets': packets}


def _scene(raw, view):
    text = raw.lstrip('\ufeff \t\r\n')
    if text.startswith(('{', '[')):
        data = json.loads(text)
        if isinstance(data, list):
            return {'packets': data}
        return data
    if view == 'bytes':
        return {'packets': [{'bytes': text}]}
    return _columns(text)


def _octets(text, label):
    try:
        return bytes.fromhex(text.replace(':', ' '))
    except ValueError as exc:
        raise ValueError(f'{label}.bytes expects hex pairs: {exc}') from exc


def _tree(nodes, chosen, size, label, depth=0):
    """Return visible rows and a selected field, opening its ancestors if needed."""
    if depth > 32:
        raise ValueError(f'{label}: protocol tree too deep')
    rows, selection = [], None
    for i, node in enumerate(nodes):
        path = f'{label}[{i}]'
        if isinstance(node, str):
            node = {'text': node}
        item = fields(node, path, text='', field='', children=[], expanded=True, link=False, offset=0, length=0)
        if not item['text'].strip():
            raise ValueError(f'{path}.text must not be empty')
        span = None
        if 'offset' in node or 'length' in node:
            start, count = item['offset'], item['length']
            if 'offset' not in node or start < 0 or count <= 0 or start + count > size:
                raise ValueError(f'{path}: offset and length must identify a range within {size} bytes')
            span = [start, start + count]
        children, child_selection = _tree(item['children'], chosen, size, path + '.children', depth + 1)
        selected = bool(chosen and item['field'] == chosen)
        expanded = bool(children and (item['expanded'] or child_selection))
        if selected or child_selection:
            if selection or (selected and child_selection):
                raise ValueError(f'field {chosen!r} is ambiguous in this packet')
            selection = (item['text'], span) if selected else child_selection
        rows.append(dict(text=item['text'], depth=depth, branch=bool(children) or 'expanded' in node,
                         expanded=expanded, selected=selected, link=item['link']))
        if expanded:
            rows.extend(children)
    return rows, selection


def _summary(packet, size, label):
    if packet['no'] < 1 or packet['length'] < size:
        raise ValueError(f'{label} requires a positive no and length >= supplied byte count ({size})')
    if packet['marker'] not in ('', 'request', 'response', 'line'):
        raise ValueError(f'{label}.marker expects request, response or line')
    color = packet['color'] or _COLORS.get(packet['protocol'].upper(), 'default')
    if color not in (*_COLORS.values(), 'default', 'error'):
        raise ValueError(f'{label}: unsupported row color {color!r}')
    return dict({key: packet[key] for key in _COLUMNS}, color=color, marker=packet['marker'])


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    data = _scene(plan.raw, view)
    scene = fields(data, 'Wireshark', packets=[], selected=0, filter='', language='zh', filename='',
                   profile='Default', total=0, displayed=0)
    if scene['language'] not in ('zh', 'en'):
        raise ValueError('Wireshark language must be zh or en')
    if not scene['packets']:
        raise ValueError('Wireshark requires at least one packet')
    number = req.packet_number if req.packet_number is not None else scene.get('selected')
    if req.packet_number is None and 'selected' not in data:
        number = None
    if req.packet_field is not None and not req.packet_field.strip():
        raise ValueError('--packet-field requires a nonempty field name')
    summaries, seen = [], set()
    active = None
    for index, record in enumerate(scene['packets'], 1):
        label = f'packets[{index - 1}]'
        item = fields(record, label, no=index, source='', destination='', protocol='', time='', info='',
                      length=0, marker='', color='', details=[], bytes='', field='')
        octets = _octets(item['bytes'], label)
        if 'length' not in record:
            item['length'] = len(octets)
        summary = _summary(item, len(octets), label)
        if item['no'] in seen:
            raise ValueError(f'duplicate packet number {item["no"]}')
        seen.add(item['no'])
        if number is None:
            number = item['no']
        summary['selected'] = number == item['no']
        summaries.append(summary)
        chosen = req.packet_field if summary['selected'] and req.packet_field else item['field']
        details, selection = _tree(item['details'], chosen, len(octets), label + '.details')
        if chosen and not selection:
            raise ValueError(f'{label}: field {chosen!r} not found in packet {item["no"]}')
        if summary['selected']:
            active = (details, octets, chosen, selection)
    if active is None:
        raise ValueError(f'packet number {number} not in the displayed list')
    details, octets, chosen, selection = active
    if view == 'details' and not details or view == 'bytes' and not octets:
        raise ValueError(f'packet {number} has no {view} data')
    displayed = data.get('displayed', len(summaries))
    total = data.get('total', max(displayed, max(seen)))
    if displayed < len(summaries) or total < max(displayed, max(seen)):
        raise ValueError('Wireshark counts require total >= displayed >= row count and total >= largest No.')
    status, highlight = scene['filename'], None
    if selection:
        text, highlight = selection
        status = f'{text.partition(":")[0]} ({chosen})'
        if highlight:
            length = highlight[1] - highlight[0]
            status += f', {length} ' + ('bytes' if length != 1 else 'byte')
    return dict(width=plan.width, fontSize=plan.font_size, font=req.font, lineGap=plan.line_gap,
                frame=plan.frame, view=view, language=req.locale[:2] if req.locale else scene['language'], filter=scene['filter'],
                filename=scene['filename'], total=total, displayed=displayed, profile=scene['profile'],
                packets=summaries, details=details, bytes=list(octets), highlight=highlight, status=status)
