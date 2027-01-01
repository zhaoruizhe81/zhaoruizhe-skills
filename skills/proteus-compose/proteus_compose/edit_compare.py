"""比较 extract 的语义，生成的网号、端子编号、实例 UID 和归档偏移均不作匹配键。"""

from collections import Counter

from .instruments import require
from .net_targets import Targets


def rows(data):
    return data['components'] + data['generators'] + data['terminals']


def component(data, ref):
    require(isinstance(ref, str) and ref, '位号必须是字符串')
    found = [r for r in rows(data) if r['ref'].casefold() == ref.casefold()]
    require(len(found) == 1, f'位号 {ref!r} 期望 1 个匹配，实际 {len(found)}')
    return found[0]


def summary(data):
    return dict(page='ROOT', source=data['source'], release=data.get('release'), fileVersion=data.get('fileVersion'),
                counts=data['counts'], complete=data['complete'], omissions=data['omissions'], firmware=data['firmware'])


def query(data, args):
    result = summary(data)
    if not data['complete']:
        return result
    all_rows = rows(data)
    if args.ref is not None:
        selected = [component(data, args.ref)]
        ids = {p['net'] for p in selected[0]['pins']}
    elif args.pin is not None or args.net is not None:
        if args.pin is not None:
            hits = [(r, p) for r in all_rows for p in r['pins']
                    if f"{r['ref']}.{p['name']}".casefold() == args.pin.casefold()]
            require(len(hits) == 1, f'引脚 {args.pin} 期望 1 个匹配，实际 {len(hits)}')
            (owner, pin), = hits
            result['pin'] = pin
            selected, ids = [owner], {pin['net']}
        else:
            ids = {Targets(data).net(args.net)['id']}
            selected = [r for r in all_rows if any(p['net'] in ids for p in r['pins'])]
    else:
        selected = all_rows
        ids = {n['id'] for n in data['nets']}
    endpoints = []
    for r in all_rows:
        for p in r['pins']:
            if p['net'] in ids:
                endpoints.append(dict(endpoint=r['ref'] + '.' + p['name'], kind=r['kind'], device=r['device'],
                                      unit=r['part'], **p))
    result.update(objects=selected, nets=[n for n in data['nets'] if n['id'] in ids], endpoints=endpoints,
                  terminals=[r for r in data['terminals'] if r['pins'][0]['net'] in ids], power=data['power'],
                  unconnected=[e['endpoint'] for e in endpoints if e['role'] == 'visible' and not e['wireOffset']],
                  unbonded=[e['endpoint'] for e in endpoints if e['role'] == 'unbonded'])
    return result


def _delta(left, right):
    return [dict(key=k, before=left.get(k), after=right.get(k)) for k in sorted(left.keys() | right.keys())
            if left.get(k) != right.get(k)]


def _bag(left, right):
    return dict(removed=sorted((left - right).elements()), added=sorted((right - left).elements()))


def network_counts(data):
    return Counter((n['rail'] or '', tuple(sorted(n['pins']))) for n in data['nets'])


def _nets(a, b):
    left, right = network_counts(a), network_counts(b)
    def records(missing):
        return [dict(rail=r or None, pins=list(p)) for r, p in sorted(missing.elements())]

    def peers(groups):
        result = {}
        for rail, pins in groups:
            for ep in pins:
                result[ep] = Counter(pins) + Counter(['@RAIL.' + rail] if rail else []) - Counter([ep])
        return result

    old, new = peers(left - right), peers(right - left)
    changed = [dict(endpoint=ep, **_bag(old.get(ep, Counter()), new.get(ep, Counter())))
               for ep in sorted(old.keys() | new.keys()) if old.get(ep) != new.get(ep)]
    return dict(removed=records(left - right), added=records(right - left), endpoints=changed)


def _parts(data):
    parts, props, places = {}, {}, {}
    for row in data['components'] + data['generators']:
        ref = row['ref']
        require(ref not in parts, f'位号有歧义 {ref}')
        pins = {p['name']: {k: p[k] for k in ('number', 'pads', 'role', 'type')} for p in row['pins']}
        parts[ref] = dict(kind=row['kind'], unit=row['part'], device=row['device'], pins=pins, ncPads=row['ncPads'])
        props[ref] = row['properties']
        places[ref] = dict(position=row['position'], rotation=row['rotation'],
                           pins={p['name']: [p['root'], p['tip'], p['direction']] for p in row['pins'] if 'tip' in p})
    return parts, props, places


def _geometry(data):
    def line(w):
        path = tuple(map(tuple, w['points']))
        return min(path, path[::-1])
    return dict(wires=Counter(map(line, data['wires'])),
                junctions=Counter((tuple(j['position']), len(j['wireOffsets'])) for j in data['junctions']),
                terminals=Counter((r['device'], r['properties']['LABEL'], tuple(r['position'])) for r in data['terminals']),
                annotations=Counter((r['text'], tuple(r['position'])) for r in data.get('annotations', [])))


def diff(a, b):
    result = dict(complete=a['complete'] and b['complete'], electricalEqual=None,
                  rule='ROOT / ref:unit.pin / actual rail + endpoint multiset, no power aliases',
                  unresolved=dict(before=a['omissions'], after=b['omissions']))
    if not result['complete']:
        return result
    left, props, places = _parts(a)
    right, more, moved = _parts(b)
    attributes = [dict(ref=ref, field=d['key'], before=d['before'], after=d['after'])
                  for ref in sorted(left.keys() & right.keys()) for d in _delta(props[ref], more[ref])]
    ga, gb = _geometry(a), _geometry(b)
    geometry = {k: _bag(ga[k], gb[k]) for k in ga if ga[k] != gb[k]}
    if places != moved:
        geometry['objects'] = _delta(places, moved)
    def terminals(data):
        return Counter((r['device'], r['properties']['LABEL']) for r in data['terminals'])
    result.update(components=_delta(left, right), properties=attributes, power=_delta(a['power'], b['power']),
                  terminals=_bag(terminals(a), terminals(b)), nets=_nets(a, b), geometry=geometry,
                  firmware=_delta({f['ref']: f for f in a['firmware']}, {f['ref']: f for f in b['firmware']}))
    result['electricalEqual'] = not (result['components'] or attributes or result['power'] or result['firmware']
                                     or any(result['terminals'].values()) or any(result['nets'].values()))
    return result
