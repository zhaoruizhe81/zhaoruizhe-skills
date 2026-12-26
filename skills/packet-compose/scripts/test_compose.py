"""从命令行、磁盘上的原生文件和独立需求三处检查工程边界。"""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pkt_surgery
from pkt_compose import build, catalog, cli, layout, native, plan, verify

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
BASIC = EXAMPLES / 'basic-lan' / 'plan.json'


def _run(code, *args):
    output = StringIO()
    with redirect_stdout(output):
        rc = cli.main(list(map(str, args)))
    data = json.loads(output.getvalue())
    assert rc == code, (args, rc, str(data)[:450])
    assert data['schema'] == 1 and data['ok'] == (rc == 0)
    assert data['status'] == ('PASS', 'FAIL', 'ERROR', 'UNKNOWN')[code]
    return data


def _reject(data, marker):
    try:
        plan.expand(data)
    except ValueError as exc:
        assert marker in str(exc), (marker, exc)
    else:
        raise AssertionError(marker)


def test_compose_json_validation(tmp):
    base = plan.read_json(BASIC)
    for section, i, key, value, reason in [
        ('devices', 0, 'modle', '2811', 'modle'), ('devices', 2, 'id', 'peer', '重复 ID'),
        ('devices', 0, 'id', 'nul', '无效 ID'), ('devices', 1, 'y', -1, '坐标'),
        ('devices', 2, 'ip', '192.168.47.12/24', '地址冲突'),
        ('links', 2, 'a', 'SW1:FastEthernet0/2', '端口复用'),
        ('links', 2, 'b', 'Missing:FastEthernet0', 'links.peer.b'),
        ('links', 0, 'a', 'R1:Serial0/0/0', '无可接线端口'),
        ('flows', 0, 'src', 'Nobody', 'flows.gateway-ping.src'),
        ('flows', 1, 'dst', 'None', 'flows.peer-ping.dst'),
        ('flows', 1, 'family', 4.0, 'flows.peer-ping.family'),
        ('flows', 1, 'port', 80, 'flows.peer-ping.port'),
        ('flows', 1, 'expect', 'auto', 'flows.peer-ping.expect')]:
        data = deepcopy(base)
        data[section][i][key] = value
        _reject(data, reason)
    _reject(dict(base, schema=True), 'schema')
    _reject(dict(base, target='7.0.0'), 'target')
    _reject(dict(base, id='../test'), '无效 ID')
    duplicate = Path(tmp) / 'duplicate.json'
    duplicate.write_text('{"schema":1,"schema":1}', encoding='utf-8')
    assert '重复字段' in _run(2, 'lint', duplicate)['error']
    serial = plan.read_json(EXAMPLES / 'serial/plan.json')
    link = next(link for link in serial['links'] if link['id'] == 'serial')
    link['dce'] = 'PC4'
    _reject(serial, 'dce')


def test_compose_wrt_addresses_and_router_ids(tmp):
    raw = plan.read_json(EXAMPLES / 'wireless/plan.json')
    ap, host = raw['devices'][:2]
    rows = list(plan.address_rows(plan.expand(raw)))
    assert [(r['port'], r['ip']) for r in rows if r['device'] == 'AP'] == [
        ('LAN', '192.168.71.1/24'), ('Internet', 'dhcp')]
    del host['gateway']
    host['ip'] = ap['wireless']['lan']
    _reject(raw, 'AP:LAN')
    ap['wireless'].update(wan='198.51.100.7/24', gateway='198.51.100.1')
    host['ip'] = ap['wireless']['wan']
    _reject(raw, 'AP:Internet')
    wan = plan.read_json(EXAMPLES / 'wan/plan.json')
    expanded = plan.expand(wan)
    wan['devices'][1]['ospf'].update(process=42, router_id='1.1.1.1')
    _reject(wan, 'OSPF router-id 1.1.1.1')
    for key in ('ios', 'startup'):
        bad = deepcopy(expanded)
        cmds = bad['devices'][1][key]
        cmds[cmds.index(' router-id 2.2.2.2')] = ' router-id 1.1.1.1'
        _reject(bad, f'devices.R2.{key}.router ospf 1.router_id')


def test_compose_denial_needs_evidence(tmp):
    src = EXAMPLES / 'campus/plan.json'
    args = ('simulate', src, '--flow', 'probe-web-deny')
    match = _run(0, *args)['rows'][0]
    assert match['match'] and match['expect_code'] == match['code'] == 'acl'
    failed = _run(1, *args, '--down', 'trunk-SW1')['rows'][0]
    assert failed['code'] == 'link-down' and not failed['match'] and failed['mismatch']
    case = plan.read_json(src)['flows'][-1]
    flows = Path(tmp) / 'checks.json'
    del case['expect_code']
    build.write_json(flows, [case])
    _run(1, 'simulate', src, '--flows', flows, '--down', 'trunk-SW1')
    build.write_json(flows, [dict(case, expect_code='service')])
    _run(1, 'simulate', src, '--flows', flows)
    for reason in ('link-down', 'invalid'):
        build.write_json(flows, [dict(case, expect_code=reason)])
        _run(2, 'simulate', src, '--flows', flows)


def test_compose_catalog_probes(tmp):
    assert _run(0, 'selfcheck')['models'] >= len(catalog.SUPPORTED)
    for target in catalog.TARGETS:
        models = _run(0, 'models', '--target', target)['models']
        built = {m['model'] for m in models if m['build'] and m['roundtrip']}
        assert built == catalog.SUPPORTED
        assert all(m['template'] and 'sample' in m for m in models)
        assert {m['model'] for m in models if m['tested_in_pt']} == (
            set(catalog.HARDWARE) if target == '8.2.0' else set())
    slots = _run(0, 'modules', '2811', '--slot', 0)['slots']
    assert len(slots) == 1 and 'WIC-2T' in slots[0]['options']
    probe = _run(0, 'ports', '2811', '--module', '0:WIC-2T', '--slot', 0)
    assert probe['roundtrip'] and probe['ports'] == ['Serial0/0/0', 'Serial0/0/1']
    _run(2, 'ports', '2811', '--module', '0:WIC-1ENET', '--module', '0:WIC-2T')
    _run(2, 'ports', '2811', '--slot', '-1')
    _run(2, 'models', 'DoesNotExist')


def test_compose_examples_repeatable(tmp):
    paths = sorted(EXAMPLES.glob('*/plan.json'))
    assert {'basic-lan', 'campus', 'ios-routing', 'serial', 'services', 'wan', 'wireless'} <= {
        p.parent.name for p in paths}
    for path in paths:
        raw = plan.read_json(path)
        p = plan.expand(raw)
        assert raw == plan.read_json(path) and plan.expand(p) == p, path
        assert not layout.check(p), path
        previous = None
        for run in ('a', 'b'):
            folder = Path(tmp) / run / p['id']
            result = build.build(p, folder)
            assert result['ok'] and result['strict_gate']['warnings'] == 0, (path, result)
            assert plan.read_json(folder / 'expanded.json') == p
            assert plan.read_json(folder / 'verification.json')['sha256'] == result['sha256']
            assert (folder / 'addresses.csv').read_text(encoding='utf-8-sig').startswith('device,port,ip')
            packet = Path(result['packet'])
            imported = native.read_packet(packet)
            assert not imported['flows']
            assert not native.diff(p, imported) and not native.diff(imported, p), path
            if previous:
                assert not native.diff(previous, imported), path
                assert verify.verify(p, packet)['ok']
            previous = imported


def test_compose_cli_and_nonoverwrite(tmp):
    folder = Path(tmp) / 'lab'
    folder.mkdir()
    assert _run(0, 'lint', BASIC)['devices'] == 4
    info = _run(0, 'build', BASIC, '-o', folder, '--json')
    packet = Path(info['packet'])
    original = packet.read_bytes()
    for name in ('R1.cfg', 'R1.startup.cfg', 'SW1.cfg', 'SW1.startup.cfg', 'Client.json', 'Peer.json'):
        assert (folder / 'configs' / name).stat().st_size
    _run(2, 'build', BASIC, '-o', folder)
    _run(0, 'verify', BASIC, packet)
    imp = Path(tmp) / 'imported.json'
    _run(0, 'import', packet, '-o', imp)
    _run(2, 'import', packet, '-o', imp)
    _run(0, 'patch', packet, imp, '--dry-run')
    copy = Path(tmp) / 'copy.pkt'
    _run(0, 'patch', packet, imp, '-o', copy)
    assert packet.read_bytes() == original == copy.read_bytes()
    assert _run(0, 'diff', BASIC, packet)['identical']
    assert _run(3, 'simulate', packet, '--flows', BASIC)['unknown'] == 2
    lease = ('--lease', 'Client=192.168.47.100/24,192.168.47.1')
    for src in (BASIC, packet):
        rows = _run(0, 'simulate', src, '--flows', BASIC, *lease)['rows']
        assert [r['status'] for r in rows] == ['ALLOW', 'ALLOW']
    rows = _run(1, 'diagnose', BASIC, '--down', 'peer', *lease)['rows']
    assert rows[0]['match'] and rows[1]['status'] == 'DENY' and rows[1]['fix']
    _run(2, 'simulate', packet)
    _run(2, 'simulate', BASIC, '--down', 'absent')
    _run(2, 'simulate', BASIC, *lease, *lease)
    assert len(_run(0, 'matrix', BASIC, *lease)['rows']) == 2
    for ext in ('svg', 'png'):
        out = Path(tmp) / ('preview.' + ext)
        _run(0, 'render', packet, '-o', out)
        assert out.stat().st_size > 500


def _damage(src, dst, edit):
    cont = pkt_surgery.load(src)
    root = ET.fromstring(cont.xml)
    engines = {n.findtext('NAME'): n for n in root.findall('NETWORK/DEVICES/DEVICE/ENGINE')}
    edit(root, engines)
    pkt_surgery.save(ET.tostring(root, encoding='utf-8'), dst, cont)


def test_compose_verify_detects_drift(tmp):
    p = plan.expand(plan.read_json(BASIC))
    src, dst = Path(tmp) / 'src.pkt', Path(tmp) / 'broken.pkt'
    build.generate(p, src)
    for marker, edit in [
        ('devices.Peer.ip', lambda r, e: setattr(e['Peer'].find('.//PORT/IP'), 'text', '192.168.47.13')),
        ('devices.Client.dhcp', lambda r, e: setattr(e['Client'].find('.//PORT/PORT_DHCP_ENABLE'), 'text', 'false')),
        ('links.peer.ends', lambda r, e: setattr(r.findall('NETWORK/LINKS/LINK')[2].find('CABLE/PORT'), 'text', 'FastEthernet0/4')),
        ('devices.R1.startup[0]', lambda r, e: setattr(e['R1'].find('STARTUPCONFIG/LINE'), 'text', 'hostname Broken')),
        ('devices.R1.ports.fastethernet0/0.power', lambda r, e: setattr(e['R1'].find('.//PORT/POWER'), 'text', 'false')),
        ('devices.Peer.nic_power', lambda r, e: setattr(e['Peer'].find('.//PORT/POWER'), 'text', 'false')),
        ('devices.R1.ports.', lambda r, e: setattr(e['R1'].find('.//PORT/IP'), 'text', '192.168.47.2'))]:
        _damage(src, dst, edit)
        for mode in (False, True):
            report = verify.verify(p, dst, mode)
            assert not report['ok'] and any(d['path'].startswith(marker) and d['expected'] != d['actual']
                                            for d in report['differences']), (marker, report)
    _run(1, 'verify', BASIC, dst)
    assert verify.verify(p, src)['ok']


def test_compose_resaved_acl_and_ftp(tmp):
    src, dst = Path(tmp) / 'src.pkt', Path(tmp) / 'changed.pkt'
    p = plan.expand(plan.read_json(EXAMPLES / 'campus/plan.json'))
    build.generate(p, src)

    def reorder(root, engines):
        acl = [line for line in engines['R1'].findall('RUNNINGCONFIG/LINE')
               if line.text and line.text.strip().startswith(('permit ', 'deny '))]
        acl[0].text, acl[1].text = acl[1].text, acl[0].text

    _damage(src, dst, reorder)
    assert not verify.verify(p, dst, resaved=True)['ok']

    def override_vlan(root, engines):
        config = engines['SW1'].find('RUNNINGCONFIG')
        index = next(i for i, line in enumerate(config) if (line.text or '').strip() == 'switchport access vlan 10')
        command = ET.Element('LINE')
        command.text = ' switchport access vlan 1'
        config.insert(index + 1, command)

    _damage(src, dst, override_vlan)
    report = verify.verify(p, dst, resaved=True)
    assert not report['ok'] and any('devices.SW1.ios.interface' in r['path'] for r in report['differences'])
    p = plan.expand(dict(plan.read_json(EXAMPLES / 'services/plan.json'), target='8.2.0'))
    build.generate(p, src)
    accounts = p['devices'][2]['services']['ftp']['accounts']
    accounts.reverse()
    assert not verify.verify(p, src)['ok']
    assert verify.verify(p, src, resaved=True)['ok']
    accounts.pop()
    report = verify.verify(p, src, resaved=True)
    assert not report['ok'] and 'lab61-' not in json.dumps(report)
    assert any('cisco' in row for row in plan.expand(p)['decisions'])
