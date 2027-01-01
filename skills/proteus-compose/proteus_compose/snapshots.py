"""Free-standing circuit data. Consumers do not import the Proteus engine."""
from __future__ import annotations

import math
from copy import deepcopy

from . import __version__
from .evidence_io import digest, dump, fingerprint
from .stm32 import is_arm
from .validation import _snapshot_object as _unique  # noqa: F401 - legacy snapshot hook
from .validation import read_snapshot_json as read_json

# The v1 board has exactly one 5 V rail. These aliases do not generalize to multi-supply designs.
SUPPLY_ALIASES = {'VCC': ['VCC', 'VDD', '+5V', 'VCC/VDD'], 'GND': ['GND', 'VSS', '0V', 'GROUND']}
ARM_ALIASES = {'3V3': ['3V3', '+3.3V', 'VDD', 'VDDA', 'VCC/VDD'],
               '5V': ['5V', '+5V', 'VCC'], 'GND': ['GND', 'VSS', 'VSSA', '0V', 'GROUND']}
VOLTAGE = {'3V3': 3.3, '5V': 5.0, 'GND': 0.0}


def resolved(manifest, sch, origins):
    components = {}
    v2 = manifest['schemaVersion'] == 2
    for ref, part in sorted(sch.components.items()):
        pointer = origins[ref]
        module = 'mcu' if pointer == '/mcu' else ref
        if pointer.startswith('/modules/'):
            module = manifest['modules'][int(pointer.split('/')[2])]['id']
        for key, val in part.properties.items():
            try:
                val.encode('latin1')
            except UnicodeEncodeError:
                raise ValueError(f'{pointer} {ref}.{key} 无法无损编码') from None
        components[ref] = dict(device=part.device, kind=part.footprint.kind, part=part.part,
                               properties=part.properties, origin=pointer, module=module,
                               at=part.pos, rotation=part.rotation, layerHint=part.layer_hint)
    nets = []
    for net in sch.nets:
        row = dict(supply=sch.rail(net) if hasattr(sch, 'rail') else (
                       'VCC' if net.is_power else 'GND' if net.is_ground else None),
                   pins=sorted(map(str, net.pins)))
        if v2:
            row['name'] = net.name
        nets.append(row)
    result = dict(name=sch.name, components=components, nets=sorted(nets, key=lambda n: n['pins']))
    if v2 and 'mcu' in manifest:
        from .signals import CircuitMap
        result['signals'] = CircuitMap(manifest).describe()
    return result


def seal(kind, **fields):
    doc = dict(schemaVersion=1, kind=kind, generatorVersion=__version__, **fields)
    doc['digest'] = fingerprint(doc)
    return doc


def _library(sch):
    files = {'SYSTEM.LIB'} | {part.footprint.library for part in sch.components.values()}
    return {name: digest(sch.scanner.lib_dir / name) for name in sorted(files)}


def _pin_use(manifest):
    uses = {}
    for module in manifest.get('modules', []):
        for bit in range(module['start'], module['start'] + module['count']):
            uses[f"{module['target']}.{module['port']}.{bit}"] = module['type']
    return uses


def _aliases(manifest):
    if manifest.get('schemaVersion') == 3 and manifest.get('nodes'):
        first = manifest['nodes'][0]
        manifest = {'mcu': first, 'vccRail': first['vccRail']}
    if not is_arm(manifest):
        return SUPPLY_ALIASES
    if manifest.get('vccRail') == '3V3':
        return {**ARM_ALIASES, '3V3': ARM_ALIASES['3V3'] + ['VCC'],
                '5V': [name for name in ARM_ALIASES['5V'] if name != 'VCC']}
    return ARM_ALIASES


def electrical(manifest, sch, origins):
    """Include unused physical pins and explicit terminals, even when unrouted."""
    model = resolved(manifest, sch, origins)
    components = model['components']
    uses = _pin_use(manifest)
    unassigned = {}
    arm = is_arm(manifest)
    aliases = _aliases(manifest)
    rails = {k: [] for k in aliases}
    for ref, part in sorted(sch.components.items()):
        comp = components[ref]
        for key in ('at', 'rotation', 'layerHint'):
            del comp[key]
        comp['pins'] = pins = {}
        fp = part.footprint
        for p in fp.pins:
            if p.name in getattr(fp, 'unavailable_pins', ()):
                continue
            if not p.name or p.name in pins:
                raise ValueError(f'{ref} 引脚名为空或重复 {p.name!r}')
            number = fp.subpart_pins.get(part.part, {}).get(p.name, p.number)
            pins[p.name] = dict(number=str(number), type=p.pin_type_name, hidden=p.hidden)
            numbers = getattr(fp, 'package_pins', {}).get(p.name, ())
            if len(numbers) > 1:
                pins[p.name]['numbers'] = list(numbers)
        for name, number in fp.hidden_power_pins.items():
            pins.setdefault(name, dict(number=str(number), type='POWER', hidden=True))
        for name, pin in pins.items():
            endpoint = f'{ref}.{name}'
            pin['use'] = uses.get(endpoint.split('/')[0])
            rail = next((key for key, names in aliases.items() if name.upper() in names), None)
            if pin['hidden'] and rail:
                rails[rail].append(endpoint)
            else:
                unassigned[endpoint] = pin

    groups = []
    names = {}
    for n in sch.nets:
        if n.is_power and n.is_ground:
            raise ValueError(f'电源与地短接 {n.name}')
        ends = sorted(map(str, n.pins))
        for ep in ends:
            if unassigned.pop(ep, None) is None:
                raise ValueError(f'重复或未知端点 {ep}')
        if n.is_power or n.is_ground:
            rails[sch.rail(n) if arm else ('VCC' if n.is_power else 'GND')].extend(ends)
        else:
            groups.append((None, ends))
            if manifest['schemaVersion'] == 2:
                names[tuple(ends)] = n.name
    groups.extend((None, [ep]) for ep in unassigned)
    groups.extend((key, sorted(ends)) for key, ends in rails.items() if ends)
    nets = []
    for supply, ends in groups:
        net_id = supply or 'net-' + fingerprint(ends)[:20]
        nets.append(dict(id=net_id, supply=supply, pins=ends))
        if tuple(ends) in names:
            nets[-1]['name'] = names[tuple(ends)]
        if supply:
            nets[-1]['aliases'] = aliases[supply].copy()
            if arm:
                nets[-1]['voltage'] = VOLTAGE[supply]
        for ep in ends:
            ref, name = ep.split('.', 1)
            components[ref]['pins'][name]['net'] = net_id
    libs = _library(sch)
    inputs = dict(manifest=fingerprint(manifest), library=fingerprint(libs))
    data = dict(name=sch.name, manifest=manifest, inputs=inputs, libraries=libs,
                components=components, nets=sorted(nets, key=lambda n: n['id']))
    if manifest['schemaVersion'] == 2:
        from .signals import CircuitMap
        CircuitMap(manifest).verify(data)
    return seal('electrical', designId=fingerprint(data), **data)


def scene(elec, sch):
    """Keep physically separate supply branches distinct on the printed sheet."""
    if sch.routing is None:
        raise ValueError('场景需要最终布线')
    components = deepcopy(elec['components'])
    for ref, part in sch.components.items():
        comp = components[ref]
        comp.update(at=part.pos, rotation=part.rotation, bbox=part.world_bbox())
        for name, pin in comp['pins'].items():
            if not pin['hidden']:
                _, root, tip, direction = part.pin_world_info(name)
                pin.update(root=root, tip=tip, direction=direction)
    routes = []
    for n in sch.nets:
        routed = sch.routing.routed_nets[n.name]
        first = n.pins[0]
        net = components[first.ref]['pins'][first.pin]['net']
        routes.append(dict(net=net, pins=sorted(map(str, n.pins)),
                           polylines=routed.polylines, junctions=sorted(routed.junctions)))
    header = {k: elec[k] for k in ('name', 'designId', 'inputs', 'libraries', 'manifest', 'nets')}
    return seal('scene', **header, components=components, units='grid', yAxis='up', electricalDigest=elec['digest'],
                routes=sorted(routes, key=lambda r: r['pins']))


def _geometry(doc, pins, routed):
    def point(coords, size=2):
        if (len(coords) != size or any(type(v) not in (int, float) or not math.isfinite(v)
                                      for v in coords)):
            raise ValueError(f'无效场景坐标 {coords}')
        return tuple(coords)

    if doc['units'] != 'grid' or doc['yAxis'] != 'up':
        raise ValueError('场景单位或坐标方向不符')
    for comp in doc['components'].values():
        point(comp['at'])
        x0, y0, x1, y1 = point(comp['bbox'], 4)
        if x0 > x1 or y0 > y1 or comp['rotation'] not in (0, 90, 180, 270):
            raise ValueError('器件边界或旋转角度不符')
        for pin in comp['pins'].values():
            if not pin['hidden']:
                point(pin['tip'])
                point(pin['root'])
                if pin['direction'] not in ('L', 'R', 'U', 'D'):
                    raise ValueError('场景引脚方向无效')
    seen = set()
    for route in doc['routes']:
        ends = route['pins']
        if len(ends) < 2 or seen.intersection(ends) or len(set(ends)) != len(ends):
            raise ValueError(f'布线端点缺失或重复 {ends}')
        seen.update(ends)
        vertices = set()
        for line in route['polylines']:
            if len(line) < 2:
                raise ValueError('折线缺少端点')
            vertices.update(point(p) for p in line)
            for a, b in zip(line, line[1:]):
                if a[0] != b[0] and a[1] != b[1]:
                    raise ValueError(f'存在非正交导线 {a} → {b}')
        for joint in route['junctions']:
            point(joint)
        for ep in ends:
            if pins[ep]['net'] != route['net'] or tuple(pins[ep]['tip']) not in vertices:
                raise ValueError(f'导线与端口错位或网络不符 {ep}')
    if seen != routed:
        raise ValueError(f'场景布线端点不完整 {sorted(seen ^ routed)}')


def _validate_model(doc):
    if doc['inputs'] != dict(manifest=fingerprint(doc['manifest']), library=fingerprint(doc['libraries'])):
        raise ValueError('清单或库摘要过期')
    parts = deepcopy(doc['components'])
    pins = {}
    for ref, comp in parts.items():
        if doc['kind'] == 'scene':
            for key in ('at', 'rotation', 'bbox'):
                del comp[key]
        if (not all(comp[k] for k in ('part', 'pins', 'origin', 'device', 'module', 'kind'))
                or not isinstance(comp['properties'], dict)):
            raise ValueError(f'器件数据不完整 {ref}')
        for name, pin in comp['pins'].items():
            if (not pin['type'] or not isinstance(pin['number'], str) or type(pin['hidden']) is not bool
                    or pin['use'] not in (None, 'keys', 'led_bar')):
                raise ValueError(f'引脚数据不完整 {ref}.{name}')
            pins[f'{ref}.{name}'] = doc['components'][ref]['pins'][name]
            if doc['kind'] == 'scene' and not pin['hidden']:
                for key in ('tip', 'root', 'direction'):
                    del pin[key]
    endpoints, routed, ids = set(), set(), set()
    arm = is_arm(doc['manifest'])
    aliases = _aliases(doc['manifest'])
    for net in doc['nets']:
        ends = net['pins']
        if not ends or net['id'] in ids or net['supply'] not in (None, *aliases):
            raise ValueError(f'网络缺失、重复或电源类型不符 {net["id"]}')
        if net['supply'] and (net['id'] != net['supply'] or net['aliases'] != aliases[net['supply']]
                              or arm and net.get('voltage') != VOLTAGE[net['supply']]):
            raise ValueError(f'供电别名不符 {net["id"]}')
        ids.add(net['id'])
        for ep in ends:
            if ep in endpoints or pins[ep]['net'] != net['id']:
                raise ValueError(f'端点重复或归属有误 {ep}')
            endpoints.add(ep)
            if not pins[ep]['hidden'] and len(ends) > 1:
                routed.add(ep)
    if not pins or endpoints != pins.keys():
        raise ValueError('网络表未覆盖全部引脚')
    base = {k: doc[k] for k in ('name', 'manifest', 'inputs', 'libraries', 'nets')}
    if fingerprint(dict(base, components=parts)) != doc['designId']:
        raise ValueError('电气设计摘要不一致')
    if doc['kind'] == 'scene':
        original = seal('electrical', **base, components=parts, designId=doc['designId'])
        if original['digest'] != doc['electricalDigest']:
            raise ValueError('场景与电气快照摘要不符')
        _geometry(doc, pins, routed)


def load(path, kind, manifest=None):
    doc = read_json(path)
    try:
        if (doc['kind'] != kind or type(doc['schemaVersion']) is not int or doc['schemaVersion'] != 1
                or doc['generatorVersion'] != __version__):
            raise ValueError(f'{path.name} 需要 {kind} v1，生成器 {__version__}，请重新导出')
        if doc['digest'] != fingerprint({k: v for k, v in doc.items() if k != 'digest'}):
            raise ValueError(f'{path.name} 内容摘要不符，请重新导出')
        if kind == 'erc':
            if (not doc['designId'] or not doc['electricalDigest'] or not isinstance(doc['issues'], list)
                    or doc['status'] not in ('pass', 'fail', 'untested')):
                raise ValueError('离线 ERC 报告不完整')
            for issue in doc['issues']:
                if (not issue['rule'] or not isinstance(issue['pins'], list) or type(issue['waived']) is not bool
                        or issue['severity'] not in ('warning', 'error', 'untested', 'info')):
                    raise ValueError('离线 ERC 诊断不完整')
        else:
            _validate_model(doc)
            if manifest is not None and doc['inputs']['manifest'] != fingerprint(manifest):
                raise ValueError('快照与指定清单不同版，请重新导出')
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError(f'{path.name} 字段缺失或无效 {exc}') from exc
    return doc


def write_pair(project, elec, sch, *, electrical_only=False):
    paths = [project.with_suffix('.electrical.json')]
    dump(paths[0], elec)
    load(paths[0], 'electrical')
    if not electrical_only:
        paths.append(project.with_suffix('.scene.json'))
        dump(paths[1], scene(elec, sch))
        load(paths[1], 'scene')
    return paths
