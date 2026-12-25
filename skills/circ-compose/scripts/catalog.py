"""Query and expand the built-in component registry without loading the toolkit."""

from copy import deepcopy

import generic


EXTRA = frozenset({'DFlipFlop', 'Decoder', 'Comparator', 'Shifter', 'ROM'})


def describe(name):
    if name not in generic.COMPONENTS:
        raise ValueError(f'unknown component type {name!r}')
    entry = deepcopy(generic.COMPONENTS[name])
    definitions = generic.REGISTRY['parameters']
    entry['parameters'] = {key: deepcopy(definitions[ref]) for key, ref in entry['parameters'].items()}
    required = [key for key, rule in entry['parameters'].items() if 'default' not in rule]
    return dict(version=generic.REGISTRY['version'], type=name, requiredParameters=required, **entry)


def components():
    return dict(version=generic.REGISTRY['version'],
                components={name: describe(name) for name in generic.COMPONENTS})


def extra_instance(spec, path):
    """Expand instance parameters. The generic connection pass validates each signal."""
    kind = spec['type']
    entry = describe(kind)
    rules = entry['parameters']
    generic._object(spec, path, ['id', 'type', 'in', *entry['requiredParameters']], ['repeat', *rules])
    params = {}
    for key, rule in rules.items():
        value = spec.get(key, rule.get('default'))
        if rule['type'] == 'integer':
            generic._number(value, f'{path}.{key}', rule['minimum'], rule['maximum'])
        if 'enum' in rule and value not in rule['enum']:
            raise ValueError(f"{path}.{key}: expected one of {rule['enum']}, got {value!r}")
        params[key] = value

    attrs = entry.get('attrs', {})
    count = 1
    if kind == 'Decoder':
        attrs['select'] = params['selectBits']
        count = 1 << attrs['select']
    elif kind == 'ROM':
        bits, width, words = params['addressBits'], params['width'], params['contents']
        if not isinstance(words, list) or not 1 <= len(words) <= 1 << bits:
            raise ValueError(f'{path}.contents: expected 1..{1 << bits} words')
        for i, word in enumerate(words):
            generic._number(word, f'{path}.contents[{i}]', 0, (1 << width) - 1)
        # Native ROM contents are a multiline hex attribute, in increasing address order.
        lines = [' '.join(f'{word:x}' for word in words[i:i + 8]) for i in range(0, len(words), 8)]
        attrs.update(addrWidth=bits, dataWidth=width,
                     contents=f'addr/data: {bits} {width}\n' + '\n'.join(lines) + '\n')
    else:
        attrs.update(params)
        if kind == 'Shifter':
            params['distanceBits'] = max(1, (params['width'] - 1).bit_length())

    def ports(direction):
        return {port.format(i=i): params.get(width, width)
                for port, width in entry[direction].items()
                for i in range(count if '{i}' in port else 1)}

    return generic.Instance(spec, ports('inputs'), ports('outputs'), attrs, {})
