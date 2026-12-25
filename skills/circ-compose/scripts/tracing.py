"""Walk structural fan-in on the actual project, keeping instance scopes separate."""

from collections import deque

from logisim import geometry, io

from editing import _load, _nets, _pins


def upstream(path, selected, output):
    project = _load(path)
    # Native 3.9.0 omits enable=false when saving. The toolkit defaults it
    # to true and would otherwise invent an unconnected MUX enable port.
    for definition in project.circuits:
        for comp in definition.components:
            if comp.name == 'Multiplexer' and project.lib_desc(comp) == '#Plexers':
                comp.attrs.setdefault('enable', 'false')
    root = project.circuit(selected if selected is not None else project.main)
    if root is None:
        raise ValueError(f'unknown circuit {selected}')
    definitions = {}
    pending = deque()
    networks = {}
    probes = {}

    def ports(circ):
        if circ.name not in definitions:
            nl = _nets(project, circ)
            pins = _pins(project, circ)
            index = {id(c): i for i, c in enumerate(circ.components)}
            by_name = {c.label: index[id(c)] for c in pins}
            if len(by_name) != len(pins) or '' in by_name:
                raise ValueError(f'{circ.name}: trace requires unique pin labels')
            definitions[circ.name] = nl, by_name
        return definitions[circ.name]

    def connect(scope, circ, index, port):
        nl, _ = ports(circ)
        net = nl.net_of(index, port)
        if net is None:
            raise ValueError(f'{circ.name}: missing network for {circ.components[index]}.{port}')
        prefix = ''.join(io.format_point(c.loc) + '/' for _, c, _ in scope)
        key = f'{prefix}net{net.id}'
        if key not in networks:
            networks[key] = {'circuit': circ.name, 'instance': prefix.rstrip('/'),
                             'tunnels': sorted(net.tunnels), 'drivers': []}
            pending.append((scope, circ, net, prefix, networks[key]))
        return key

    nl, pins = ports(root)
    if output not in pins or not any(ref.comp == pins[output] for ref in nl.net_of(pins[output], 'p').sinks()):
        raise ValueError(f'{root.name}: unknown output pin {output!r}')
    start = connect((), root, pins[output], 'p')
    # A register may feed its own D input. Edges point into a finite graph,
    # so the same network is sampled once even across a feedback path.
    while pending:
        scope, circ, net, prefix, node = pending.popleft()
        for ref in net.ports:
            comp = circ.components[ref.comp]
            split = comp.name == 'Splitter' and project.lib_desc(comp) == '#Wiring'
            if ref.port.dir != 'out' and not split:
                continue
            anchor = prefix + io.format_point(comp.loc)
            def sample(port):
                watch = prefix + '@' + io.format_point(port.pos)
                probes[watch] = None
                return watch

            inputs = {}
            entry = {'component': comp.name, 'label': comp.label, 'path': anchor,
                     'port': ref.port.name, 'sample': sample(ref.port), 'inputs': inputs}
            if split:
                entry['passive'] = True
            node['drivers'].append(entry)
            if project.is_subcircuit(comp):
                child = project.circuit(comp.name)
                if child == root or any(child == parent for parent, _, _ in scope):
                    raise ValueError(f'recursive instance {anchor}')
                _, names = ports(child)
                inner = scope + ((circ, comp, ref.comp),)
                entry['childOutput'] = connect(inner, child, names[ref.port.name], 'p')
            elif comp.name == 'Pin' and project.lib_desc(comp) == '#Wiring':
                if scope:
                    parent, _, index = scope[-1]
                    entry['parentInput'] = connect(scope[:-1], parent, index, comp.label)
            else:
                for port in geometry.ports(project, comp):
                    if split:
                        # Follow the opposite side of this passive device only.
                        if (ref.port.name == 'comb') == (port.name == 'comb'):
                            continue
                    elif port.dir != 'in':
                        continue
                    inputs[port.name] = {'sample': sample(port),
                                         'network': connect(scope, circ, ref.comp, port.name)}
    return {'output': output, 'start': start, 'networks': networks, 'probes': list(probes)}
