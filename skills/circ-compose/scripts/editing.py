"""Port-level comparison and staged edits of self-contained Logisim projects."""

from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from logisim import edit, geometry, io, netlist

from merge_pins import merge
from models import fields, integer


def _load(path):
    data = Path(path).read_bytes()
    root = ET.fromstring(data)
    libs = root.findall('lib')
    ids = {lib.get('name') for lib in libs}
    if (root.get('source') != '3.9.0' or len(ids) != len(libs) or None in ids
            or any(not lib.get('desc', '').startswith('#') for lib in libs)):
        raise ValueError('expected a self-contained 3.9.0 project with unique library IDs')
    for element in root.findall('circuit/comp'):
        keys = [a.get('name') for a in element.findall('a')]
        if len(keys) != len(set(keys)):
            raise ValueError(f'duplicate attribute at {element.get("loc")}')
    project = io.loads(data)
    names = set(project.circuit_names())
    if len(names) != len(project.circuits) or len(root.findall('main')) != 1 or project.main not in names:
        raise ValueError('expected unique circuits and one valid main')
    for circ in project.circuits:
        seen = set()
        for comp in circ.components:
            if comp.lib not in ids and not project.is_subcircuit(comp):
                raise ValueError(f'{circ.name}: unknown component {comp}')
            key = (project.lib_desc(comp), comp.name, comp.loc)
            if key in seen:
                raise ValueError(f'{circ.name}: ambiguous component {comp}')
            seen.add(key)
    return project


def _nets(project, circ):
    result = netlist.extract(project, circ)
    if result.unknown:
        raise ValueError(f'{circ.name}: unknown port geometry for {circ.components[result.unknown[0]]}')
    if len(result.port_net) != sum(len(n.ports) for n in result.nets):
        raise ValueError(f'{circ.name}: ambiguous port names')
    return result


def _pins(project, circ):
    return [c for c in circ.components if c.name == 'Pin' and project.lib_desc(c) == '#Wiring']


def _snapshot(project, circ):
    components, hierarchy, interface = {}, {}, {}
    for comp in circ.components:
        loc = io.format_point(comp.loc)
        if comp.lib is None:
            hierarchy[loc] = comp.name
        key = f'{project.lib_desc(comp) or "instance"}/{comp.name}@{loc}'
        components[key] = comp.attrs
    for pin in _pins(project, circ):
        output = pin.get('output') == 'true' or pin.get('type') == 'output'
        interface[io.format_point(pin.loc)] = [pin.label, 'out' if output else 'in', int(pin.get('width', '1'))]
    # Labels and port positions are diagnostics. Match instance ports by the
    # corresponding child pin so that a label change alone is not a rewire.
    child_pins = {name: {p.label: p.loc for p in _pins(project, project.circuit(name)) if p.label}
                  for name in set(hierarchy.values())}
    networks = {}
    for net in _nets(project, circ).nets:
        if not net.ports:
            continue
        members = set()
        for ref in net.ports:
            comp = circ.components[ref.comp]
            port = ref.port.name
            if comp.lib is None:
                port = child_pins[comp.name].get(port, port)
            members.add((project.lib_desc(comp), comp.name, comp.loc, port))
        networks[frozenset(members)] = sorted(p.describe(circ) for p in net.ports)
    return dict(components=components, interface=interface, hierarchy=hierarchy, networks=networks)


def _delta(left, right):
    return {key: {'before': left.get(key), 'after': right.get(key)}
            for key in sorted(left.keys() | right.keys()) if left.get(key) != right.get(key)}


def diff(beforePath, afterPath):
    """Return only changed circuits. Network entries describe whole sets of endpoints."""
    before, after = _load(beforePath), _load(afterPath)
    left, right = [{c.name: _snapshot(p, c) for c in p.circuits} for p in (before, after)]
    circuits = {}
    connectivity = False
    for name in sorted(left.keys() | right.keys()):
        a, b = left.get(name, {}), right.get(name, {})
        change = {}
        if not a or not b:
            change['status'] = 'added' if b else 'removed'
        for field in ('interface', 'components', 'hierarchy'):
            delta = _delta(a.get(field, {}), b.get(field, {}))
            if delta:
                change[field] = delta
        old, new = a.get('networks', {}), b.get('networks', {})
        if old.keys() != new.keys():
            connectivity = True
            change['networks'] = {'removed': sorted(old[k] for k in old.keys() - new.keys()),
                                  'added': sorted(new[k] for k in new.keys() - old.keys())}
        if change:
            circuits[name] = change
    return {'changed': bool(circuits) or before.main != after.main, 'connectivityChanged': connectivity,
            'main': {'before': before.main, 'after': after.main}, 'circuits': circuits}


def _name(name):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*', name):
        raise ValueError(f'invalid pin name: {name!r}')
    return name


def _edit_target(project, target, spec):
    pins = _pins(project, target)
    labels = {p.label for p in pins}
    if len(labels) != len(pins) or '' in labels:
        raise ValueError(f'{target.name}: expected unique named pins')
    if 'rename' in spec:
        mapping = spec['rename']
        if not isinstance(mapping, dict) or not mapping or not mapping.keys() <= labels:
            raise ValueError(f'{target.name}: rename must map existing pin names')
        for pin in pins:
            if pin.label in mapping:
                pin.label = _name(mapping[pin.label])
        if len({p.label for p in pins}) != len(pins):
            raise ValueError(f'{target.name}: duplicate pin after rename')
        return mapping

    bus = spec['bus']
    fields(bus, ['prefix', 'count', 'label', 'width'], ['offset'])
    prefix = _name(bus['prefix'])
    count = integer(bus, 'count', 2, 256)
    integer(bus, 'width', 1, 64)
    if not isinstance(bus['label'], str) or ('offset' in bus and type(bus['offset']) is not int):
        raise ValueError('expected string label and integer offset')
    # Keep library IDs in scope. Parent wires are rebuilt together per circuit below.
    isolated = io.to_element(project)
    for child in isolated.findall('circuit'):
        if child.get('name') != target.name:
            isolated.remove(child)
    isolated.find('main').set('name', target.name)
    try:
        text = merge(ET.tostring(isolated, encoding='unicode'), circuit=target.name,
                     **{'offset': 80, **bus})
    except SystemExit as exc:
        raise ValueError(str(exc)) from exc
    merged = io.loads(text).circuit(target.name)
    target.components, target.wires = merged.components, merged.wires
    return {f'{prefix}{i}': prefix for i in range(count)}


def _parents(project, name, mapping, supplied):
    required = {}
    callers = defaultdict(set)
    for circ in project.circuits:
        for i, comp in enumerate(circ.components):
            if comp.lib is None and comp.name == name:
                loc = io.format_point(comp.loc)
                callers[circ.name].add(i)
                required[circ.name, loc] = dict(circuit=circ.name, loc=loc, ports=mapping.copy())
    if not isinstance(supplied, list):
        raise ValueError('parents must be an array')
    seen, issues = set(), []
    for row in supplied:
        fields(row, ['circuit', 'loc', 'ports'])
        key = row['circuit'], row['loc']
        if not all(isinstance(k, str) for k in key) or key not in required or key in seen:
            raise ValueError(f'unknown or duplicate parent instance {key}')
        seen.add(key)
        if row['ports'] != mapping:
            issues.append(f'incomplete or incorrect mapping for {key[0]}/{name}@{key[1]}: expected {mapping}')
    for parent, loc in sorted(required.keys() - seen):
        issues.append(f'missing parent mapping for {parent}/{name}@{loc}: expected {mapping}')
    return callers, list(required.values()), issues


def _groups(nl, translations):
    """Map old endpoints to new ones, joining nets that now share an endpoint."""
    links = netlist.UnionFind()
    for key, nid in nl.port_net.items():
        for new in translations.get(key, [key]):
            links.union(nid, new)
    groups = defaultdict(set)
    for key, nid in nl.port_net.items():
        groups[links.find(nid)].update(translations.get(key, [key]))
    return groups, links


def _check_groups(project, circ, expected):
    actual, _ = _groups(_nets(project, circ), {})
    if set(map(frozenset, actual.values())) != set(map(frozenset, expected.values())):
        raise ValueError(f'{circ.name}: unexpected port connectivity after patch')


def _reconnect(before, after, parent, instances, mapping):
    old = _nets(before, parent)
    circ = after.circuit(parent.name)
    translations, dirty, changes = {}, set(), []
    for i in sorted(instances):
        comp = circ.components[i]
        for port in geometry.ports(before, comp):
            name = mapping.get(port.name, port.name)
            dest = geometry.port(after, comp, name)
            if (dest.dir, dest.width) != (port.dir, port.width):
                raise ValueError(f'{parent.name}: incompatible port {comp}.{name}')
            key = i, port.name
            translations[key] = [(i, name)]
            if port.name != name or dest.pos != port.pos:
                peers = sorted(p.describe(parent) for p in old.net_of(*key).ports
                               if (p.comp, p.port.name) != key)
                changes.append({'circuit': parent.name, 'loc': io.format_point(comp.loc),
                                'before': f'{port.name}@{io.format_point(port.pos)}',
                                'after': f'{name}@{io.format_point(dest.pos)}', 'peers': peers})
            if dest.pos != port.pos:
                dirty.add(old.port_net[key])

    groups, links = _groups(old, translations)
    changed = {links.find(nid) for nid in dirty}
    removed = {w for n in old.nets if links.find(n.id) in changed for w in n.wires}
    circ.wires = [wire for index, wire in enumerate(circ.wires) if index not in removed]
    # The pinned toolkit's grid includes all retained wires, port stubs and component bounds.
    grid, _, next_net = edit._build_grid(after, circ)
    for nid, group in enumerate(sorted(changed), next_net):
        ends = []
        for index, name in sorted(groups[group]):
            comp = circ.components[index]
            port = geometry.port(after, comp, name)
            ends.append((port, geometry.shape(after, comp)))
        ends.sort(key=lambda item: item[0].dir != 'out')
        source = ends[0][0].pos
        sinks = [(p.pos, shape, p.name) for p, shape in ends[1:]]
        edit._route_fanout(after, circ, grid, nid, source, sinks)
    _check_groups(after, circ, groups)
    return changes


def patch(sourcePath, spec, destPath=None):
    """Plan or stage one atomic interface edit. Publication belongs to circq."""
    fields(spec, ['circuit'], ['bus', 'rename', 'parents'])
    if ('bus' in spec) == ('rename' in spec):
        raise ValueError('specify exactly one of bus and rename')
    before = _load(sourcePath)
    name = spec['circuit']
    if not before.has_circuit(name):
        raise ValueError(f'unknown circuit {name!r}')
    after = before.copy()
    mapping = _edit_target(after, after.circuit(name), spec)
    callers, parents, issues = _parents(before, name, mapping, spec.get('parents', []))
    plan = dict(deepcopy(spec), parents=parents, ready=not issues, issues=issues)
    if issues:
        if destPath is not None:
            raise ValueError('; '.join(issues))
        return plan

    target = before.circuit(name)
    translations = {}
    if 'bus' in spec:
        # merge replaces pins in place with tunnels and appends a single new output.
        output = len(target.components), 'p'
        for i, comp in enumerate(target.components):
            if comp.name == 'Pin' and before.lib_desc(comp) == '#Wiring' and comp.label in mapping:
                translations[i, 'p'] = [(i, 'io'), output]
    expected, _ = _groups(_nets(before, target), translations)
    _check_groups(after, after.circuit(name), expected)
    plan['connections'] = []
    for parent, indices in callers.items():
        plan['connections'].extend(_reconnect(before, after, before.circuit(parent), indices, mapping))
    if destPath is not None:
        text = io.dumps(after)
        with Path(destPath).open('x', encoding='utf-8') as out:
            out.write(text)
    return plan
