"""按 CDB 实例展开 DSN 页。引脚、导线、模块端口和作用域名字使用不同的键。"""
from collections import Counter, defaultdict
import re

from .pages_binary import device_pins

PIN_TYPES = {0: 'PS', 1: 'IP', 2: 'OP', 3: 'IO', 7: 'PP'}


class Groups:
    def __init__(self):
        self.parent = {}

    def find(self, key):
        while self.parent.setdefault(key, key) != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def join(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _index(rows, field, issue, kind):
    index = {}
    for row in rows:
        key = row[field]
        if not key or key in index:
            issue('AMBIGUOUS', kind, '非零唯一 ID', key)
        else:
            index[key] = row
    return index


def _structure(result, issue):
    for sheet in result['definitions']:
        sheet['pageIds'] = []
        if not sheet['id']:
            sheet['detached'] = True
            if result.get('release') != '814':
                issue('DEFINITION_ID', sheet['name'], '非零定义编号', 0)
    definitions = _index([s for s in result['definitions'] if s['id']], 'id', issue, 'definition')
    pages = _index(result['pages'], 'id', issue, 'page')
    modules = _index(result['modules'], 'id', issue, 'module')
    root = [m for m in modules.values() if not m['parentPage']]
    if len(root) != 1 or root[0]['name'] != 'ROOT':
        issue('ROOT', 'ROOT.CDB', 'ROOT', [m['name'] for m in root])
    paths = set()
    for module in modules.values():
        visited, path = set(), []
        cursor = module
        while cursor:
            if cursor['id'] in visited or len(visited) >= 128:
                issue('CYCLE', module['id'], '无环且深度小于 128', path)
                break
            visited.add(cursor['id'])
            path.append(cursor['name'].replace('~', '~0').replace('/', '~1'))
            if not cursor['parentPage']:
                name = '/' + '/'.join(reversed(path))
                if name.upper() in paths:
                    issue('AMBIGUOUS', name, '唯一实例路径', module['id'])
                paths.add(name.upper())
                module['path'] = name
                break
            parent = pages.get(cursor['parentPage'])
            if not parent or parent['moduleId'] not in modules:
                issue('DANGLING_PARENT', module['id'], '有效父页', cursor['parentPage'])
                break
            cursor = modules[parent['moduleId']]
    active = {}
    for p in pages.values():
        d = definitions.get(p['definitionId'])
        if not d:
            issue('MISSING_DEFINITION', p['id'], '存在图页定义', p['definitionId'])
            continue
        d['pageIds'].append(p['id'])
        p.update(definition=d['name'], recordsComplete=d['complete'])
        if not p['moduleId'] and d['name'] == '__DEFAULT__':
            p['master'] = True
            if any(d[k] for k in ('components', 'modules', 'wires', 'terminals', 'junctions')):
                issue('MASTER', p['id'], '仅图形主图', d['name'])
            continue
        module = modules.get(p['moduleId'])
        if not module or 'path' not in module or d['name'] == '__DEFAULT__':
            issue('MISSING_MODULE', p['id'], '所属实例', p['moduleId'])
            continue
        p['instancePath'] = module['path']
        active[p['id']] = d
    for d in definitions.values():
        d['shared'] = len(d['pageIds']) > 1
        if not d['pageIds']:
            issue('UNUSED_DEFINITION', d['name'], '页实例', None)
    if not any(pages[i]['moduleId'] in {m['id'] for m in root} for i in active):
        issue('ROOT_PAGE', 'ROOT.CDB', '至少一个根页', None)
    for d in result['definitions']:
        for t in d['terminals']:
            if not t['symbol'].startswith('$SCP'):
                continue
            x, y = t['position']
            owners = [m for m in d['modules'] if x in m['bounds'][::2]
                      and min(m['bounds'][1::2]) <= y <= max(m['bounds'][1::2])]
            if len(owners) != 1:
                issue('PORT_OWNER', t['dsnOffset'], 1, len(owners))
            else:
                owners[0]['ports'].append(t)
    return pages, modules, active


class _Connectivity:
    """保留各实例的端点顺序，跨页端口全部合并后再分配网号。"""

    def __init__(self, modules, bindings, issue):
        self.modules, self.bindings, self.issue = modules, bindings, issue
        self.graph = Groups()
        self.endpoints, self.names, self.rails, self.port_links = [], [], [], []
        self.terminal_map = defaultdict(list)

    def connect_name(self, page, name, node, *, supply=False):
        name = name.upper()
        if not name.removeprefix('!') or name.startswith('*') or '[' in name:
            self.issue('NET_SYNTAX', page['id'], '标量网名', name)
            return
        module_id = page['moduleId']
        scope = 0 if not self.modules[module_id]['parentPage'] or name.startswith('!') else module_id
        name = name.removeprefix('!')
        if supply or (not scope and name in self.bindings):
            scope = 0
            rail = self.bindings.get(name, name)
            self.graph.join(node, ('rail', rail))
            self.rails.append((node, rail))
        self.graph.join(node, ('name', scope, name))
        self.names.append((node, scope, name))

    def wire_page(self, page, d):
        pid = page['id']
        counts = Counter(w for x in d['components'] + d['junctions'] for w in x['wireOffsets'] if w)
        counts.update(t['wireOffset'] for t in d['terminals'] if t['wireOffset'])
        known = set(d['wires'])
        for w in sorted(set(counts) | known):
            if counts[w] != 2 or w not in known:
                self.issue('WIRE_LINK', [pid, w], '页内导线、两端引用', counts[w])
        for j in d['junctions']:
            for w in j['wireOffsets']:
                self.graph.join(('junction', pid, j['dsnOffset']), ('wire', pid, w))
        for label in d['wireLabels']:
            if '=' not in label['name']:
                self.connect_name(page, label['name'], ('wire', pid, label['wireOffset']))
        for t in d['terminals']:
            symbol, name = t['symbol'], t['name']
            direction = t['direction']
            if not symbol.startswith(('$TER', '$SCP')) or direction not in ('INPUT','OUTPUT','DEFAULT','BIDIR','GROUND','POWER'):
                self.issue('TERMINAL', t['dsnOffset'], '已知标量端子', symbol)
                continue
            if symbol.startswith('$SCP'):
                continue
            if not t['wireOffset']:
                self.issue('FLOATING_TERMINAL', [pid, t['dsnOffset']], '已接线', name)
                continue
            supply = direction in ('POWER', 'GROUND')
            if supply and not name:
                name = 'VCC' if direction == 'POWER' else 'GND'
            self.connect_name(page, name, ('wire', pid, t['wireOffset']), supply=supply)
            self.terminal_map[page['moduleId'], name.upper()].append((pid, t))

    def connect_pins(self, page, part, obj, row, pins, power):
        pid, ref, ptrs = part['pageId'], part['ref'], obj['wireOffsets']
        pin_names = [v['name'] for v in pins]
        if len(ptrs) != len(pins) or pin_names != [k for k, _ in row['pins']] or len(set(pin_names)) != len(pins):
            self.issue('PIN_ORDER', [pid, ref], pin_names, [k for k, _ in row['pins']])
            return
        props = dict(re.findall(r'(?m)^\{?([^={}\n]+)=([^}\n]+)', obj['properties']))
        for pin, (_, number), ptr in zip(pins, row['pins'], ptrs):
            name = pin['name']
            node = ('pin', row['id'], name)
            pin_type = PIN_TYPES.get(pin['type'])
            if not pin_type:
                self.issue('PIN_TYPE', [pid, ref, name], '已确认的引脚类型', pin['type'])
            self.endpoints.append((node, part, name, pin_type))
            if ptr:
                self.graph.join(node, ('wire', pid, ptr))
            if pin['type'] == 7:
                if row['packageId']:
                    self.graph.join(node, ('package', row['packageId'], name))
                if not ptr and number != '*':
                    target = props.get(name, name)
                    if target.upper() not in self.bindings:
                        self.issue('POWER', [pid, ref, name], '已知电源绑定', target)
                    self.connect_name(page, target, node, supply=True)
        for name in power:
            if name not in pin_names:
                node = ('pin', row['id'], name)
                self.endpoints.append((node, part, name, 'PP'))
                self.connect_name(page, props.get(name, name), node, supply=True)

    def link_ports(self, pages, active, port_map):
        bound = set()
        for m in self.modules.values():
            pid = m['parentPage']
            if not pid or pid not in active:
                continue
            targets = [i for i in active if pages[i]['moduleId'] == m['id']]
            bodies = [o for o in active[pid]['modules'] if o['uid'] == m['uid'] and o['name'] == m['name']]
            path = m.get('path', m['name'])
            if m['mode'] or len(bodies) != 1:
                self.issue('MODULE_BODY', path, '一个子图框', len(bodies))
                continue
            body = bodies[0]
            bound.add((pid, body['dsnOffset']))
            if len(targets) != 1 or active[targets[0]]['name'].upper() != body['circuit'].upper():
                self.issue('CHILD', path, body['circuit'], [active[i]['name'] for i in targets])
                continue
            seen = set()
            for port in body['ports']:
                key = port['name'].upper()
                hits = self.terminal_map[m['id'], key]
                if not key or key in seen or len(hits) != 1:
                    self.issue('PORT_MATCH', [path, key], '一对同名端口', len(hits))
                    continue
                seen.add(key)
                child, term = hits[0]
                a, b = port['direction'], term['direction']
                if {a, b} == {'INPUT', 'OUTPUT'}:
                    self.issue('PORT_DIRECTION', [path, key], a, b)
                node = ('wire', child, term['wireOffset'])
                if port['wireOffset']:
                    self.graph.join(('wire', pid, port['wireOffset']), node)
                link = dict(instancePath=path, name=key, parentPage=pid, parentOffset=port['dsnOffset'],
                            childPage=child, childOffset=term['dsnOffset'], parentType=a, childType=b,
                            parentConnected=bool(port['wireOffset']))
                port_map.append(link)
                self.port_links.append((node, link))
        for pid, d in active.items():
            for body in d['modules']:
                if (pid, body['dsnOffset']) not in bound:
                    self.issue('UNBOUND_MODULE', [pid, body['name']], body['circuit'], None)

    def nets(self, active):
        nets = {}

        def group(node):
            key = self.graph.find(node)
            if key not in nets:
                nets[key] = dict(id=len(nets)+1, rail=None, names=[], pins=[], wires=[])
            return nets[key]

        for node, part, pin, pin_type in self.endpoints:
            group(node)['pins'].append(dict(instancePath=part['instancePath'], pageId=part['pageId'],
                                            eid=part['eid'], ref=part['ref'], pin=pin, type=pin_type))
        for node, scope, name in self.names:
            item = dict(scope=self.modules[scope]['path'] if scope else '/ROOT', name=name)
            names = group(node)['names']
            if item not in names:
                names.append(item)
        for node, rail in self.rails:
            net = group(node)
            if net['rail'] not in (None, rail):
                self.issue('RAIL_SHORT', net['id'], net['rail'], rail)
            net['rail'] = rail
        for node, link in self.port_links:
            link['net'] = group(node)['id']
        for pid, d in active.items():
            for w in d['wires']:
                group(('wire', pid, w))['wires'].append([pid, w])
        return list(nets.values())


def expand(result, data, devices, database, issue):
    pages, modules, active = _structure(result, issue)
    connections = _Connectivity(modules, result['bindings'], issue)
    packages = _index(database['packages'], 'id', issue, 'package')
    _index(database['parts'], 'id', issue, 'part')
    records = {}
    for item in database['parts']:
        key = item['pageId'], item['uid']
        if key in records or item['flags']:
            issue('PART_KEY', item['ref'], '唯一页和器件 ID', list(key))
        records[key] = item
    if sum(sum(len(d[k]) for k in ('components', 'wires', 'terminals', 'modules'))
           for d in active.values()) > 250000:
        issue('SIZE', 'pages', '展开不超过 250000 项', '超限')
        return

    pins_cache = {}
    for pid, d in active.items():
        p = pages[pid]
        scope = p['instancePath']
        connections.wire_page(p, d)
        for obj in d['components']:
            row = records.pop((pid, obj['uid']), None)
            if not row:
                issue('MISSING_PART', [pid, obj['dsnOffset']], 'CDB 实例', obj['ref'])
                continue
            if 'kind' in obj:
                # 探头、信号源在逻辑 SDF 中不列器件。双线接点仍然导通。
                ptrs = obj['wireOffsets']
                if all(ptrs):
                    connections.graph.join(('wire', pid, ptrs[0]), ('wire', pid, ptrs[1]))
                continue
            device, ref = obj['device'], row['ref']
            package = packages.get(row['packageId'])
            part = dict(pageId=pid, instancePath=scope, definition=d['name'], ref=ref, uid=obj['uid'],
                        eid=row['id'], device=device, value=obj['value'], dsnOffset=obj['dsnOffset'],
                        cdbOffset=row['cdbOffset'], packageId=row['packageId'])
            result['parts'].append(part)
            if not ref or obj['flags'][2]:
                issue('PART_FORMAT', [pid, obj['dsnOffset']], '普通器件', ref)
            if database['revision'] == 7 and row['packageId']:
                if not package or package['ref'] != ref.split(':')[0] or package['device'] != device:
                    issue('PACKAGE', [pid, ref], device, package and package['device'])
                elif obj['value'] and package['value'] != obj['value']:
                    issue('VALUE', [pid, ref], obj['value'], package['value'])
            if device not in devices:
                issue('DEVICE', obj['dsnOffset'], '嵌入设备', device)
                continue
            if device not in pins_cache:
                try:
                    pins_cache[device] = device_pins(data, devices, device)
                except ValueError as exc:
                    issue('PIN_TABLE', device, '嵌入引脚定义', str(exc))
                    continue
            connections.connect_pins(p, part, obj, row, *pins_cache[device])
    for r in records.values():
        issue('UNREAD_PART', [r['pageId'], r['ref']], 'DSN 实例', r['cdbOffset'])
    connections.link_ports(pages, active, result['portMap'])
    result['nets'] = connections.nets(active)
