"""单轮验收回显的离线回归。直接运行 python3 -B scripts/test_acceptance.py。"""
from __future__ import annotations

import json
from pathlib import Path

from pkt_compose.acceptance import cases, evaluate
from pkt_compose.plan import expand, read_json


def _plan(name, *ids):
    raw = read_json(Path(__file__).resolve().parents[1] / 'examples' / name / 'plan.json')
    if ids:
        raw['flows'] = [f for f in raw['flows'] if f['id'] in ids]
    return expand(raw)


# 按 8.2.0 的 first-both、reopen-lease、mobile-ok、wan-v6 和 ppp-probe 截图转录格式。
def _pc(target, received=4):
    reply = f'Reply from {target.upper()}: bytes=32 time<1ms TTL=128\r\n'
    lines = 'Request timed out.\r\n' * (4 - received) + reply * received
    stats = (f'Ping statistics for {target.upper()}:\r\n'
             f'    Packets: Sent = 4, Received = {received}, Lost = {4 - received} ({100 - received * 25}% loss),\r\n')
    if received:
        stats += ('Approximate round trip times in milli-seconds:\r\n'
                  '    Minimum = 0ms, Maximum = 1ms, Average = 0ms\r\n')
    return f'C:\\>ping {target}\r\n\r\nPinging {target} with 32 bytes of data:\r\n\r\n{lines}\r\n{stats}\r\nC:\\>'


def _ios(target, received=5, host='Router5'):
    marks = '.' * (5 - received) + '!' * received
    rtt = ', round-trip min/avg/max = 11/14/21 ms' if received else ''
    return (f'{host}#ping {target}\n\nType escape sequence to abort.\n'
            f'Sending 5, 100-byte ICMP Echos to {target}, timeout is 2 seconds:\n{marks}\n'
            f'Success rate is {received * 20} percent ({received}/5){rtt}\n\n{host}#')


def _config(address='192.168.47.100', gateway='192.168.47.1', mask='255.255.255.0', port='FastEthernet0'):
    return (f'C:\\>ipconfig\nBluetooth Connection:(default port)\n'
            f'  IPv4 Address....................: 0.0.0.0\n  Subnet Mask.....................: 0.0.0.0\n'
            f'  Default Gateway.................: ::\n                                    0.0.0.0\n\n'
            f'{port} Connection:\n  Link-local IPv6 Address..........: ::\n  IPv6 Address....................: ::\n'
            f'  IPv4 Address....................: {address}\n  Subnet Mask.....................: {mask}\n'
            f'  Default Gateway.................: ::\n                                    {gateway}\n\nC:\\>')


def _obs(case, **fields):
    obs = dict(id=case['id'], source=case['source_name'], target=case['target'], command=case['command'],
               output=(_ios if case['source_kind'] == 'Router' else _pc)(case['target']))
    if case['dhcp']:
        obs['ipconfig'] = _config()
    return {**obs, **fields}


def _check(plan, observations, status):
    before = json.dumps([plan, observations])
    report = evaluate(plan, observations)
    assert json.dumps([plan, observations]) == before
    assert report['status'] == status and report['ok'] is (status == 'PASS'), report
    assert [row['id'] for row in report['rows']] == [f['id'] for f in plan['flows']]
    assert all(row['reason'] and {'src', 'dst', 'protocol', 'expect', 'status', 'sent', 'received'} <= row.keys()
               for row in report['rows'])
    assert 'private-value' not in json.dumps(report)
    return report['rows']


def test_accept_cases_coverage_and_empty(tmp):
    total = commands = 0
    for name in ('basic-lan', 'campus', 'ios-routing', 'services', 'serial', 'wan', 'wireless'):
        p = _plan(name)
        tasks = cases(p)
        assert len(tasks) == len(p['flows'])
        assert all(f.items() <= c.items() for f, c in zip(p['flows'], tasks))
        assert all(isinstance(c['dhcp'], bool) for c in tasks)
        rows = _check(p, [], 'UNKNOWN')
        assert all(r['status'] == 'UNKNOWN' for r in rows)
        commands += sum(bool(c['command']) for c in tasks)
        total += len(tasks)
    assert (commands, total) == (20, 32)
    p = _plan('wan', 'published-web')
    assert not cases(p)[0]['command']
    _check(p, [_obs(cases(p)[0], status='PASS')], 'UNKNOWN')
    p['flows'] = []
    try:
        cases(p)
    except ValueError as exc:
        assert 'flows' in str(exc)
    else:
        raise AssertionError('空用例没有被拦截')
    _check(p, [], 'FAIL')


def test_accept_target_family_device_and_name(tmp):
    p = _plan('wan', 'ipv6-ping', 'overload')
    next(d for d in p['devices'] if d['id'] == 'EastPC')['name'] = 'East Host'
    ipv6, server = cases(p)
    assert (ipv6['source_name'], ipv6['command']) == ('East Host', 'ping 2001:db8:1::10')
    assert (server['source_kind'], server['target']) == ('Server', '10.2.0.10')
    _check(p, [_obs(server), _obs(ipv6)], 'PASS')
    p['flows'][0].update(protocol='icmp', family=6, dst='R1')
    assert not cases(p)[0]['target'] and not cases(p)[0]['command']
    p = _plan('basic-lan')
    p['flows'][0]['dst'] = 'R1'
    p['flows'][1].update(src='Peer', dst='Client')
    assert [c['target'] for c in cases(p)] == ['192.168.47.1', '']
    _check(p, [_obs(cases(p)[0])], 'UNKNOWN')


def test_accept_basic_round_identity_and_redaction(tmp):
    p = _plan('basic-lan')
    gateway, peer = map(_obs, cases(p))
    peer.update(output=gateway['output'] + peer['output'][4:], password='private-value')
    rows = _check(p, [peer, gateway], 'PASS')
    assert all((r['sent'], r['received'], r['lease'], r['gateway']) == (4, 4, '192.168.47.100/24', '192.168.47.1')
               for r in rows)
    _check(p, [gateway], 'UNKNOWN')
    _check(p, [gateway, peer, peer], 'FAIL')
    _check(p, [gateway, peer, {'id': 'private-value'}], 'FAIL')
    _check(p, [gateway, peer, {'id': []}], 'FAIL')
    for field in ('source', 'target', 'command'):
        _check(p, [gateway, {**peer, field: 'private-value'}], 'FAIL')
    _check(p, [dict(gateway, output='enable secret private-value\n' + gateway['output']), peer], 'PASS')


def test_accept_pc_fresh_complete_and_consistent(tmp):
    p = _plan('serial', 'pc-gw')
    case, = cases(p)
    addr = case['target']
    good = _pc(addr)
    for count in (0, 1, 2, 3):
        row, = _check(p, [_obs(case, output=good + _pc(addr, count)[4:], status='PASS', received=4)], 'FAIL')
        assert (row['sent'], row['received']) == (4, count)
    for text in ('', good[:-4], good + 'ping ' + addr + '\nRequest timed out.', good + '\nC:\\>',
                 good.replace('Pinging', '--More--\nPinging'), good[4:], 'C:\\>ping ' + addr + '\nC:\\>'):
        _check(p, [_obs(case, output=text)], 'UNKNOWN')
    for text in (good + _pc('192.168.80.10')[4:], good.replace('Reply from ' + addr, 'Reply from 192.168.80.10', 1),
                 good.replace('Pinging ' + addr, 'Pinging 192.168.80.10'), good.replace('for ' + addr, 'for 192.168.80.10'),
                 good.replace('Sent = 4', 'Sent = 5'), good.replace('Received = 4', 'Received = 3'),
                 good.replace('0% loss', '25% loss'), good.replace('Lost = 0', 'Lost = 1'),
                 good.replace('C:\\>ping', 'C:\\>old-ping'), _pc(addr, 0).replace('Received = 0', 'Received = 4')):
        _check(p, [_obs(case, output=text)], 'FAIL')
    partial = _pc(addr, 3)
    _check(p, [_obs(case, output=partial + good[4:])], 'PASS')


def test_accept_ios_prompt_target_and_marks(tmp):
    p = _plan('serial', 'ppp-peer')
    case, = cases(p)
    target = case['target']
    good = _ios(target)
    row, = _check(p, [_obs(case)], 'PASS')
    assert (row['sent'], row['received']) == (5, 5)
    for count in (0, 4):
        row, = _check(p, [_obs(case, output=_ios(target, count))], 'FAIL')
        assert (row['sent'], row['received']) == (5, count)
    for text in (good.replace('Router5', 'Router1'), good.replace('to 10.0.0.2', 'to 10.0.0.20'),
                 good.replace('!!!!!', '.!!!!'), good.replace('100 percent', '80 percent'),
                 good.replace('(5/5)', '(4/5)'), good.replace('Sending 5', 'Sending 6')):
        _check(p, [_obs(case, output=text)], 'FAIL')
    _check(p, [_obs(case, output=good + 'ping 10.0.0.2\nSending 5')], 'UNKNOWN')
    _check(p, [_obs(case, output=good.replace('!!!!!', ''))], 'UNKNOWN')


def test_accept_ipconfig_adapter_and_pool(tmp):
    p = _plan('basic-lan', 'gateway-ping')
    case, = cases(p)
    for text in (None, '', _config()[:-4], _config(port='Wireless0'), _config().replace('Subnet Mask', 'DNS Servers')):
        row, = _check(p, [_obs(case, ipconfig=text)], 'UNKNOWN')
        assert (row['sent'], row['received']) == (4, 4)
    for text in (_config('169.254.1.2'), _config('0.0.0.0'), _config('192.168.47.99'), _config('192.168.47.255'),
                 _config('192.168.47.0'), _config('192.168.48.100'), _config(gateway='192.168.47.2'),
                 _config(mask='255.255.255.128'), _config().replace('ipconfig', 'ipconfig /all')):
        _check(p, [_obs(case, ipconfig=text)], 'FAIL')
    apipa = _config('169.254.32.53', '0.0.0.0', '255.255.0.0').replace(
        'IPv4 Address....................: 169.', 'Autoconfiguration IPv4 Address..: 169.')
    assert 'APIPA' in _check(p, [_obs(case, ipconfig=apipa)], 'FAIL')[0]['reason']
    raw = _config('192.168.47.254').replace('>ipconfig', '>\nipconfig')
    _check(p, [_obs(case, ipconfig=raw)], 'PASS')
    p['devices'][0]['ios'].insert(-1, 'ip dhcp excluded-address 192.168.47.254')
    _check(p, [_obs(case, ipconfig=raw)], 'FAIL')
    p['devices'][0]['ios'] = ['hostname R1', 'end']
    _check(p, [_obs(case)], 'UNKNOWN')


def test_accept_lease_cross_checks(tmp):
    p = _plan('basic-lan')
    a, b = cases(p)
    rows = _check(p, [_obs(a), _obs(b, ipconfig=_config('192.168.47.101'))], 'FAIL')
    assert all(r['status'] == 'FAIL' for r in rows)
    p = _plan('campus', 'guest-gateway')
    c, = cases(p)
    _check(p, [_obs(c, ipconfig=_config('10.47.0.67', '10.47.0.65', '255.255.255.224'))], 'PASS')
    _check(p, [_obs(c, ipconfig=_config('10.47.0.3', '10.47.0.1', '255.255.255.192'))], 'FAIL')
    for name, flow, prefix, port in [('wireless', 'mobile', '192.168.71.', 'Wireless0'),
                                      ('services', 'lease-ping', '192.168.61.', 'FastEthernet0')]:
        p = _plan(name, flow)
        c, = cases(p)
        for last, status in [('100', 'PASS'), ('119', 'PASS'), ('120', 'FAIL')]:
            _check(p, [_obs(c, ipconfig=_config(prefix + last, prefix + '1', port=port))], status)


def _acl(denied, allowed=10):
    return (f'R1#show access-lists\nExtended IP access list ISO-20\n'
            f'    10 deny ip 10.47.0.64 0.0.0.31 10.47.0.96 0.0.0.15 ({denied} match(es))\n'
            f'    20 permit ip any any ({allowed} match(es))\n\nR1#')


def _isolation():
    p = _plan('campus', 'guest-gateway', 'guest-web', 'staff-web')
    p['flows'].reverse()  # 先放 deny，要求不依赖对照的出现顺序。
    for flow in p['flows']:
        flow['protocol'] = 'icmp'
    blocked, via_staff, via_guest = cases(p)
    guest = _config('10.47.0.67', '10.47.0.65', '255.255.255.224')
    staff = _config('10.47.0.3', '10.47.0.1', '255.255.255.192')
    acl = dict(device='R1', name='ISO-20', before=_acl(12), after=_acl(16))
    return p, _obs(blocked, output=_pc(blocked['target'], 0), ipconfig=guest, acl=acl), [
        _obs(via_staff, ipconfig=staff), _obs(via_guest, ipconfig=guest)]


def test_accept_isolation_needs_both_controls_and_deny_delta(tmp):
    p, blocked, controls = _isolation()
    row = _check(p, [blocked, *controls], 'PASS')[0]
    assert row['controls'] == ['guest-gateway', 'staff-web'] and row['acl']['sequence'] == 10
    for subset in ([], controls[:1], controls[1:]):
        assert _check(p, [blocked, *subset], 'UNKNOWN')[0]['status'] == 'UNKNOWN'
    _check(p, [dict(blocked, acl=None), *controls], 'UNKNOWN')
    for before, after in [(_acl(12), _acl(12, 14)), (_acl(12), _acl(5)), ('', _acl(16)),
                          (_acl(12), _acl(16)[:-3]), (12, 16), (_acl(12), _acl(16).replace('ISO-20', 'OTHER'))]:
        acl = dict(blocked['acl'], before=before, after=after)
        _check(p, [dict(blocked, acl=acl), *controls], 'UNKNOWN')
    for after in (_acl(16).replace('R1#', 'R2#'), _acl(16).replace('10 deny', '10 permit'),
                  _acl(16).replace('10.47.0.64', '10.47.0.32')):
        _check(p, [dict(blocked, acl=dict(blocked['acl'], after=after)), *controls], 'FAIL')
    _check(p, [dict(blocked, output=_pc(blocked['target'], 1)), *controls], 'FAIL')
    p['flows'][0]['expect_code'] = 'null-route'
    _check(p, [blocked, *controls], 'UNKNOWN')


def test_accept_isolation_requires_binding_and_same_target(tmp):
    p, blocked, controls = _isolation()
    r1 = p['devices'][0]
    r1['ios'].remove(' ip access-group ISO-20 in')
    _check(p, [blocked, *controls], 'UNKNOWN')
    p, blocked, controls = _isolation()
    p['flows'][1]['dst'] = '10.47.0.97'
    controls[0] = _obs(cases(p)[1], ipconfig=controls[0]['ipconfig'])
    _check(p, [blocked, *controls], 'UNKNOWN')
    p, blocked, controls = _isolation()
    for target in ('127.0.0.1', '10.47.0.67'):
        p['flows'][2]['dst'] = target
        controls[1] = _obs(cases(p)[2], ipconfig=controls[1]['ipconfig'])
        _check(p, [blocked, *controls], 'UNKNOWN')
    p, blocked, controls = _isolation()
    p['flows'][1]['src'] = 'Web'
    controls[0] = _obs(cases(p)[1])
    _check(p, [blocked, *controls], 'UNKNOWN')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('测试须启用 assert')
    tests = sorted((k, v) for k, v in globals().items() if k.startswith('test_'))
    for name, test in tests:
        test('')
        print('ok', name)
    print(f'{len(tests)} tests passed')
