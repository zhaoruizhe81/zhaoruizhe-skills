"""交换机物理口与 AR2240 终结子接口的高级 IPv6 ACL。"""

import ipaddress
import re

from ..lib.models import check_port
from ..spec.model import DeviceSpec, SpecError


_PREFIX = r'([a-f0-9:]+) ([0-9]{1,3})'
_RULE = re.compile(r'rule ([0-9]{1,5}) (permit|deny) ipv6'
                   rf'(?: source {_PREFIX})?(?: destination {_PREFIX})?', re.I)


def _parse_rule(rule):
    match = _RULE.fullmatch(rule)
    if not match or int(match[1]) > 65534:
        raise ValueError(rule)
    src, dst = (ipaddress.IPv6Network(f'{match[i]}/{match[i+1]}') if match[i] else None
                for i in (3, 5))
    return int(match[1]), match[2].lower(), src, dst


def validate_ipv6_acls(d: DeviceSpec) -> None:
    if not (d.ipv6_acls or d.ipv6_acl_applies):
        return
    if d.model not in ('S5700', 'AR2240') or not d.ipv6:
        raise SpecError(f'{d.name} IPv6 ACL 需要启用 IPv6 的 S5700 或 AR2240')
    numbers = set()
    for acl in d.ipv6_acls:
        if not 3000 <= acl.number <= 3999 or acl.number in numbers or not acl.rules:
            raise SpecError(f'{d.name} IPv6 ACL {acl.number} 需要唯一高级编号及非空规则')
        numbers.add(acl.number)
        seen = set()
        for rule in acl.rules:
            try:
                index = _parse_rule(rule)[0]
            except ValueError as exc:
                raise SpecError(f'{d.name} IPv6 ACL {acl.number} 不支持规则 {rule!r}') from exc
            if index in seen:
                raise SpecError(f'{d.name} IPv6 ACL {acl.number} 规则编号 {index} 重复')
            seen.add(index)
    bound = set()
    for ap in d.ipv6_acl_applies:
        if ap.acl not in numbers:
            raise SpecError(f'{d.name} 未定义 IPv6 ACL {ap.acl}')
        try:
            if d.model == 'AR2240':
                if ap.interface not in {f'{s.port}.{s.vlan}' for s in d.subinterfaces}:
                    raise SpecError(f'{d.name} IPv6 ACL 需要已定义的子接口')
            else:
                check_port(d.model, ap.interface)
        except ValueError as exc:
            raise SpecError(f'{d.name} IPv6 ACL 需绑定物理端口，{exc}') from exc
        key = ap.interface, ap.direction
        if ap.direction not in ('inbound', 'outbound') or key in bound:
            raise SpecError(f'{d.name} IPv6 ACL 方向非法或绑定重复 {ap.interface} {ap.direction}')
        bound.add(key)


def _binding(d, ap):
    selector = 'ipv6 acl' if d.model == 'AR2240' else 'acl ipv6'
    return f'traffic-filter {ap.direction} {selector} {ap.acl}'


def compile_ipv6_acls(d: DeviceSpec, interfaces: dict[str, list[str]], online: bool):
    """在线与启动配置共用规则，绑定追加到已有物理接口段。"""
    validate_ipv6_acls(d)
    for ap in d.ipv6_acl_applies:
        interfaces.setdefault(ap.interface, []).append(_binding(d, ap))
    return [(f'acl ipv6 number {acl.number}', list(acl.rules)) for acl in d.ipv6_acls]


def ipv6_acl_checks(d: DeviceSpec, Check):
    for acl in d.ipv6_acls:
        for rule in acl.rules:
            yield Check(f'{d.name} IPv6 ACL {acl.number} 含「{rule}」', d.name,
                        f'display acl ipv6 {acl.number}', 'ipv6_acl_rule', rule)
    for ap in d.ipv6_acl_applies:
        label = f'{d.name} IPv6 ACL {ap.acl} {ap.interface} {ap.direction}'
        yield Check(f'{label} 已应用', d.name,
                    f'display current-configuration interface {ap.interface}',
                    'acl_apply', _binding(d, ap))
        yield Check(f'{label} 拦截与放行', d.name,
                    '从源终端分别 ping 应拦截和应放行的 IPv6 地址并截图', manual=True)


def ipv6_acl_rule_ok(command: str, expect: str, lines: list[str], required=()) -> bool:
    """比较完整规则表，统一前缀写法，忽略命中次数。"""
    number = command.split()[-1]
    headers = [line for line in lines if re.match(r'(basic|advanced) (?:ipv6 )?acl', line)]
    if len(headers) != 1 or not (header := re.fullmatch(rf'advanced ipv6 acl {number}, (\d+) rules?', headers[0])):
        return False
    try:
        wanted = _parse_rule(expect)
        found = []
        for line in lines[lines.index(headers[0]) + 1:]:
            plain = ' '.join(re.sub(r'\x1b\[\d*d', ' ', line).split())
            if plain.startswith('rule '):
                text = re.sub(r' \(\d+ match(?:es)?\)$', '', plain)
                rule = _parse_rule(text.replace('/', ' '))
                found.append(rule)
        if len(found) != int(header[1]) or [r[0] for r in found] != sorted({r[0] for r in found}):
            return False
        return wanted in found and (not required or found == sorted(map(_parse_rule, required)))
    except ValueError:
        return False
