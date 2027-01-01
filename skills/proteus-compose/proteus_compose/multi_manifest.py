"""Static v3 checks. Endpoint ownership is local to each node's package."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import re

from .validation import child as _child, fields as _fields
from . import manifest_v2 as v2
from .manifest import _filename, _layout, load_manifest as _load_any
from .profiles import canonical_pin, is_f401
from .stm32 import arm_device


_MCU = ('ref', 'device', 'profile', 'clockSource', 'clockHz', 'firmware')
_ARRAYS = ('components', 'nets', 'power_pins', 'ground_pins')


def is_v3(path):
    try:
        doc = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, RecursionError):
        return False  # Preserve legacy diagnostics on unreadable manifests.
    return isinstance(doc, dict) and type(doc.get('schemaVersion')) is int and doc['schemaVersion'] == 3


def load_manifest(path):
    data = _load_any(path)
    if data['schemaVersion'] != 3:
        raise ValueError('/schemaVersion: 需要多节点 v3 清单')
    return data


def _alias(node, label, path):
    v2._text(label, path)
    ref = node['ref']
    try:
        return canonical_pin({'mcu': node}, f'{ref}.{label}', strict=True)
    except ValueError as exc:
        raise ValueError(f'{path} ({ref}): {exc}') from exc


def _node(node, path, directory, refs, used, prefixes, positions, images):
    _fields(node, path, (*_MCU, 'package', 'prefix', 'at', 'vccRail', 'firmwareSha256'), ('pinAliases',))
    ref = node['ref']
    v2._component({key: node[key] for key in ('ref', 'device', 'at')}, path, refs)
    v2._claim(positions, tuple(node['at']), path + '/at', '节点坐标')
    if node['device'] != 'STM32F103C8' and not is_f401(node['device']):
        raise ValueError(f'{path}/device ({ref}): 仅支持已登记的 STM32F103C8 和 STM32F401 裸片')
    mcu = {key: node[key] for key in _MCU}
    reserved = {}
    try:
        profile = v2._stm32_system({'mcu': dict(mcu, minimalSystem=True)}, directory, {}, reserved)
    except ValueError as exc:
        raise ValueError(f'{ref}: {str(exc).replace("/mcu", path)}') from exc
    if node['package'] != profile['package']:
        raise ValueError(f"{path}/package ({ref}): 预期 {profile['package']}，实际 {node['package']!r}")
    used.update({pin: f'{path} ({ref} 最小系统)' for pin in reserved})
    prefix = node['prefix']
    if not isinstance(prefix, str) or not v2._REF.fullmatch(prefix) or len(prefix) > 242:
        raise ValueError(f'{path}/prefix ({ref}): 需要大写字母开头的位号前缀，最长 242 字符')
    v2._claim(prefixes, prefix, path + '/prefix', '最小系统前缀')
    aliases = node.get('pinAliases', {})
    if not isinstance(aliases, dict):
        raise ValueError(f'{path}/pinAliases ({ref}): 需要别名与端口名的字典')
    for key, value in aliases.items():
        field = _child(path + '/pinAliases', key)
        if not v2._REF.fullmatch(key):
            raise ValueError(f'{field} ({ref}): 别名须以大写字母开头，仅含大写字母、数字和下划线')
        if re.fullmatch(r'P[A-Z]\d+', key):
            raise ValueError(f'{field} ({ref}): 别名不可占用 GPIO 名称，包括未引出引脚')
        try:
            canonical_pin({'mcu': node}, f'{ref}.{key}', strict=True)
        except ValueError:
            pass
        else:
            raise ValueError(f'{field} ({ref}): 别名与已登记引脚重名')
        target = _alias(node, value, field)
        if target in reserved or not re.fullmatch(r'P[A-Z]\.\d+', target.partition('.')[2]):
            raise ValueError(f'{field} ({ref}): {value} 已由最小系统占用或不是 GPIO')
    sha = node['firmwareSha256']
    if not isinstance(sha, str) or not re.fullmatch('[a-f0-9]{64}', sha):
        raise ValueError(f'{path}/firmwareSha256 ({ref}): 需要 64 位小写十六进制摘要')
    name = Path(node['firmware']).name
    v2._dsn_text(name, path + '/firmware', label=True)
    previous = images.setdefault(name.casefold(), (name, sha, path, ref))
    if previous[:2] != (name, sha):
        raise ValueError(f'{path}/firmware ({ref}) 与 {previous[2]}/firmware ({previous[3]}) '
                         f'发布文件名 {name} 冲突，须使用完全相同的文件名和摘要或分别命名')


def connections(data, *, numbers=False):
    """Return a wiring copy in canonical GPIO syntax or physical pad numbers."""
    from .profiles import profile_for
    nodes = {n['ref']: n for n in data['nodes']}
    profiles = {r: profile_for({'mcu': n}) for r, n in nodes.items()} if numbers else {}
    wiring = {key: deepcopy(data.get(key, [])) for key in _ARRAYS if key != 'components'}

    def resolve(pins, path):
        if not isinstance(pins, list):
            return  # _networks reports the structural error at its original path.
        for j, ep in enumerate(pins):
            if not isinstance(ep, str):
                continue
            ref, _, label = ep.partition('.')
            if ref not in nodes:
                continue
            node = nodes[ref]
            label = node.get('pinAliases', {}).get(label.upper(), label)
            target = _alias(node, label, f'{path}/{j}')
            if numbers:
                port, bit = target.partition('.')[2].split('.')
                target = f"{ref}.{profiles[ref]['ports'][port]['pins'][int(bit)]}"
            pins[j] = target

    for i, net in enumerate(wiring['nets']):
        if isinstance(net, dict):
            resolve(net.get('pins'), f'/nets/{i}/pins')
        else:
            resolve(net, f'/nets/{i}')
    for key in ('power_pins', 'ground_pins'):
        resolve(wiring[key], '/' + key)
    return wiring


def validate_v3(data, directory):
    _fields(data, '', ('schemaVersion', 'name', 'nodes', 'vccRail'), ('layout', *_ARRAYS))
    if type(data['schemaVersion']) is not int or data['schemaVersion'] != 3:
        raise ValueError('/schemaVersion: 需要整数版本 3')
    _filename(data['name'], '/name')
    _layout(data)
    for key in (*_ARRAYS, 'nodes'):
        if not isinstance(data.get(key, []), list):
            raise ValueError(f'/{key}: 必须是数组')
    nodes = data['nodes']
    if len(nodes) < 2:
        raise ValueError('/nodes: v3 至少需要两个节点')
    refs, used, prefixes, positions, images = {}, {}, {}, {}, {}
    for i, node in enumerate(nodes):
        _node(node, f'/nodes/{i}', directory, refs, used, prefixes, positions, images)
        if node['vccRail'] != nodes[0]['vccRail']:
            raise ValueError(f"/nodes/{i}/vccRail ({node['ref']}, {node['vccRail']!r}) 与 "
                             f"/nodes/0/vccRail ({nodes[0]['ref']}, {nodes[0]['vccRail']!r}) 冲突")
    if data['vccRail'] != '3V3' or nodes[0]['vccRail'] != data['vccRail']:
        raise ValueError('/vccRail 和 /nodes/0/vccRail 须一致，当前仅支持共用 3V3 供电')
    for i, spec in enumerate(data.get('components', [])):
        path = f'/components/{i}'
        if isinstance(spec, dict) and 'package' in spec:
            v2._dsn_text(spec['package'], path + '/package', label=True)
            spec = {k: v for k, v in spec.items() if k != 'package'}
        v2._component(spec, path, refs)
        device = spec['device'].upper()
        if arm_device(device) or device == 'AT89C51':
            raise ValueError(f'{path}/device: 请在 /nodes 声明 MCU')
    for ref, field in refs.items():
        for prefix, owner in prefixes.items():
            if ref.startswith(prefix + 'SYS'):
                raise ValueError(f'{field}: {ref} 为 {owner} 的最小系统保留位号')
    # All nodes have already been resolved. Use v2 for net naming and global ownership.
    v2._networks(dict(connections(data), mcu=nodes[0], vccRail=data['vccRail']), refs, used, None)
