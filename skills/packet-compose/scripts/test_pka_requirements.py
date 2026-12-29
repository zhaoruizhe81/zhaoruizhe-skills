"""用合成活动检验题面来源、跨步骤归并、保存边界和 CLI 保护。"""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path

import pkt_core

from pkt_compose import cli, pka
from pkt_compose.pka_requirements import analyze, markdown


def _activity(*pages, hidden='not-a-requirement', fmt='pkt'):
    root = 'PACKETTRACER5' if fmt == 'pkt' else 'PACKETTRACER'
    body = ''.join('<PAGE><![CDATA[' + page + ']]></PAGE>' for page in pages)
    xml = f'''<{root}_ACTIVITY><VERSION>8.2.0</VERSION>
        <{root}><NETWORK><DEVICES><DEVICE><ENGINE><NAME>{hidden}</NAME></ENGINE></DEVICE></DEVICES>
        <LINKS/></NETWORK></{root}>
        <COMPARISONS><NODE>{hidden}</NODE><INSTRUCTIONS><PAGE>Task 8: IGNORE</PAGE></INSTRUCTIONS></COMPARISONS>
        <VARIABLE_MANAGER><PRIVATE>{hidden}</PRIVATE></VARIABLE_MANAGER>
        <ACTIVITY><INSTRUCTIONS>{body}</INSTRUCTIONS></ACTIVITY></{root}_ACTIVITY>'''
    return pka.Activity(pkt_core.encode_bytes(xml.encode() + b'\0', fmt))


def _table(ip='192.0.2.12'):
    return f'''<table><tr><th>Device</th><th>Interface</th><th>IP Address</th>
        <th>Subnet Mask</th><th>Default Gateway</th></tr>
        <tr><td>SW9</td><td>VLAN 73</td><td>192.0.2.1/25</td><td>25</td><td>192.0.2.126</td></tr>
        <tr><td>PC7</td><td>NIC</td><td>{ip}</td><td>255.255.255.128</td><td>192.0.2.1</td></tr></table>'''


def _values(report, section='configuration'):
    return {(r['device'], r['scope'], r['field']): r['value'] for r in report['final'][section]}


def _events(report):
    return {e['id']: e for e in report['events']}


def _cli(rc, *args):
    stream = StringIO()
    with redirect_stdout(stream):
        code = cli.main(['pka', 'requirements', *map(str, args)])
    result = json.loads(stream.getvalue())
    assert code == rc, (code, result.get('error'), result.get('review'))
    return result


def test_pka_model_addresses_membership_and_provenance(tmp):
    model = analyze(_activity(_table(), '''<h3>任务 3：基本设置</h3>
        <h4>步骤 2. 接口设置</h4><p>将 GigabitEthernet 1/1、1/2 和 1/8 端口分配给 VLAN 73。</p>
        <pre>SW9(config)#int gi1/1\nSW9(config-if)#switchport access vlan 73</pre>
        <h4>步骤 6. 设置主机</h4><p>将 PC7 的 IP 地址设置为 192.0.2.12，子网掩码为 255.255.255.128。
        默认网关为 192.0.2.1。</p>'''))
    assert model['ok'] and model['summary']['steps'] == 2
    values = _values(model)
    assert values['PC7', 'interface:NIC', 'ipv4'] == '192.0.2.12/25'
    assert values['SW9', 'interface:Vlan73', 'ipv4'] == '192.0.2.1/25'
    assert values['SW9', 'global', 'default_gateway'] == '192.0.2.126'
    assert {s for (_, s, f), v in values.items() if f == 'access_vlan' and v == 73} == {
        'interface:GigabitEthernet1/' + n for n in ('1', '2', '8')}
    events, blocks = _events(model), {b['id']: b for b in model['blocks']}
    for row in model['final']['configuration']:
        event = events[row['event']]
        assert event['page'] == blocks[event['block']]['page']
        if event['device'] == 'PC7':
            assert event['step'] == 't1-s2' and events[row['declarations'][0]]['page'] == 1
    assert '任务 3 · 步骤 6' in markdown(model)


def test_pka_model_order_and_last_save(tmp):
    model = analyze(_activity('''<h3>Part 1: Ports</h3><p>Step 1: Try settings</p>
        <pre>SW9(config)#int fa0/7\nSW9(config-if)#speed 10\nSW9(config-if)#duplex half</pre>
        <p>Remove speed 10 and duplex half.</p><pre>SW9(config-if)#switchport mode access
        SW9#copy run start</pre>
        <p>Step 2: Set a maximum</p><pre>SW9(config-if)#switchport port-security maximum 7
        SW9(config-if)#switchport port-security maximum 3</pre>
        <p>Step 3: Temporary mapping</p>
        <pre>SW9(config)#mac-address-table static 00aa.11bb.22cc vlan 73 interface Fa0/7
        SW9(config)#no mac-address-table static 00aa.11bb.22cc vlan 73 interface Fa0/7</pre>'''))
    assert model['ok'] and len(model['temporary']) == 4
    assert {k[-1] for k in _values(model, 'absent')} == {'speed', 'duplex', 'static_mac.00aa.11bb.22cc'}
    assert _values(model) == {('SW9', 'interface:FastEthernet0/7', 'mode'): 'access',
                              ('SW9', 'interface:FastEthernet0/7', 'port_security.maximum'): 3}
    events = _events(model)
    assert [events[e]['field'] for e in model['saves'][0]['includes']] == ['mode']
    assert [events[e]['value'] for e in model['persistence'][0]['not_confirmed_saved']] == [3]
    assert all(int(t['event'][1:]) < int(t['until'][1:]) for t in model['temporary'])


def test_pka_model_temporary_host_and_ping_stages(tmp):
    model = analyze(_activity(_table(), '''<p>任务 1：换线</p><p>步骤 1. 检查</p>
        <p>将 PC8 连接到端口 FastEthernet 0/7。从新主机 ping VLAN 73 地址 192.0.2.1。</p>
        <p>步骤 2. 恢复</p><p>此时不会有流量通过。重新连接 PC7 与 Fa0/7。</p>
        <p>步骤 3. 检验</p><p>PC7 应能再次 ping 通 SW9。</p>'''))
    assert model['ok'] and _values(model, 'connections') == {('SW9', 'interface:FastEthernet0/7', 'peer'): 'PC7'}
    checks = [_events(model)[key] for key in model['checks']]
    assert [(e['device'], e['value']['ip'], e['value']['expect']) for e in checks] == [
        ('PC8', '192.0.2.1', 'deny'), ('PC7', '192.0.2.1', 'allow')]
    assert checks[0]['support'] != checks[0]['block']
    assert len(model['temporary']) == 1
    assert _events(model)[model['temporary'][0]['event']]['value'] == 'PC8'


def test_pka_model_reload_and_device_independence(tmp):
    model = analyze(_activity('''<pre>A(config)#int gi0/1
    A(config-if)#switchport access vlan 12
    B(config)#int gi0/1
    B(config-if)#switchport access vlan 90
    A#write memory
    A(config-if)#switchport access vlan 13
    A#reload
    B#write memory
    B#erase startup-config</pre>'''))
    values = _values(model)
    assert values['A', 'interface:GigabitEthernet0/1', 'access_vlan'] == 12
    assert values['B', 'interface:GigabitEthernet0/1', 'access_vlan'] == 90
    saved = {r['device']: r for r in model['persistence']}
    assert saved['A']['last_save'] and not saved['A']['not_confirmed_saved']
    assert not saved['B']['last_save'] and len(saved['B']['not_confirmed_saved']) == 1
    assert [_events(model)[i]['op'] for i in model['operations']] == ['reload', 'reset']


def test_pka_model_conditional_rechecks_and_task_local_hosts(tmp):
    body = '''<h3>任务 3. 记录地址</h3><h4>步骤 7. 记录主机物理地址</h4><p>键入 ipconfig /all</p>
        <h4>步骤 8. 观察</h4><p>使用本任务步骤 7 中为 PC7 记录的地址。</p>
        <p>检查 MAC 地址表。如果没有显示 MAC 地址，请从 PC7 ping SW9，然后再次检查。</p>
        <h4>步骤 9. 再检查</h4><p>查看 MAC 地址表。如果地址表没有变化，请从 PC7 ping SW9，然后再次检查。</p>
        <h4>步骤 10. 其他测试</h4><p>如果交换机已经启动，请从 PC7 ping SW9。</p>'''
    model = analyze(_activity(_table(), body))
    assert model['ok'] and not model['temporary']
    query, first, second, other = [_events(model)[i] for i in model['checks']]
    assert query['device'] == 'PC7' and query['mentions'] == ['p2-b5']
    assert [e['value']['condition'] for e in (first, second)] == ['mac_table_empty', 'mac_table_unchanged']
    assert all(e['value']['recheck'] == 'mac_table' for e in (first, second))
    assert other['value']['conditional'] and 'condition' not in other['value'] and 'recheck' not in other['value']
    assert markdown(model).count('随后复查 MAC 地址表') == 2
    for altered in (body.replace('步骤 8.', '任务 4. 第二台</h4><h4>步骤 8.'),
                    body.replace('步骤 8.', '步骤 7.'),
                    body.replace('使用本任务', '使用本任务步骤 7 中为 PC8 记录的地址和本任务')):
        changed = analyze(_activity(_table(), altered))
        assert not changed['ok'] and 'missing-context' in {i['code'] for i in changed['review']}
        assert _events(changed)[changed['checks'][0]]['device'] is None


def test_pka_model_conflicts_and_unclassified(tmp):
    model = analyze(_activity(_table(), '<h4>步骤 1. 地址</h4><p>将 PC7 的 IP 地址设置为 192.0.2.30/25。</p>'
                             '<h4>步骤 2. 下一步</h4><p>请按附件图示自定义动作。</p>'))
    assert model['status'] == 'UNKNOWN' and not model['ok']
    assert {r['code'] for r in model['review']} == {'unparsed-step', 'conflicting-requirements'}
    assert ('PC7', 'interface:NIC', 'ipv4') not in _values(model)
    assert _values(model)['PC7', 'global', 'default_gateway'] == '192.0.2.1'
    for page in ('', '<!-- 没有可见内容 -->', '待老师补充', _table('192.0.2.300'),
                 '<pre>S1(config)#int fa0/3\nS1(config-if)#speed 10</pre><p>删除 speed 100 命令。</p>',
                 '<pre>S1(config-if)#switchport access vlan 2</pre>'):
        value = analyze(_activity(page))
        assert value['status'] == 'UNKNOWN' and value['review']
        assert '待确认' in markdown(value)


def test_pka_model_hidden_content_and_credentials(tmp):
    body = '''<h3>Task 2: Access</h3><h4>Step 1: Password Unpublished1</h4>
        <p>口令设置为 Unpublished2。</p><div hidden>Unpublished3</div>
        <pre>SW9(config)#line vty 0 5\nSW9(config-line)#password Unpublished4
        SW9(config-line)#login\nSW9(config)#enable secret Unpublished5
        SW9#show run\ninterface Fa0/19\nshutdown\nSW9#</pre>'''
    first = analyze(_activity(body, hidden='Unpublished6'))
    second = analyze(_activity(body, hidden='Another hidden value'))
    assert first['ok'] and not first['temporary']
    assert first['final'] == second['final'] and first['events'] == second['events']
    assert first['source'] != second['source']
    assert 'Unpublished' not in json.dumps(first) + markdown(first)
    assert 'Fa0/19' not in json.dumps(first)
    assert [v['source_block'] for v in _values(first).values() if isinstance(v, dict)] == ['p1-b5', 'p1-b7']


def test_pka_prose_hosts_and_negative_instructions(tmp):
    model = analyze(_activity('''<p>将 PC1 的 IP 地址设置为 192.0.2.21/24，默认网关为 192.0.2.1。
        将 PC2 的 IP 地址设置为 198.51.100.22，子网掩码为 255.255.255.128，网关为 198.51.100.1。</p>
        <p>PC2 不应 ping 通 192.0.2.21。</p>'''))
    assert model['ok'] and _values(model) == {
        ('PC1', 'interface:NIC', 'ipv4'): '192.0.2.21/24', ('PC1', 'global', 'default_gateway'): '192.0.2.1',
        ('PC2', 'interface:NIC', 'ipv4'): '198.51.100.22/25', ('PC2', 'global', 'default_gateway'): '198.51.100.1'}
    assert _events(model)[model['checks'][0]]['value']['expect'] == 'deny'
    negative = analyze(_activity('<p>请勿将 PC1 的 IP 地址设置为 192.0.2.21/24。</p>'))
    assert not _values(negative) and negative['status'] == 'UNKNOWN'
    assert negative['review'][0]['code'] == 'negated-instruction'


def test_pka_prose_switch_specific_removal(tmp):
    for who in ('S1', 'S2', ''):
        model = analyze(_activity(f'''<pre>S1(config)#int fa0/1
        S1(config-if)#speed 100
        S2(config)#int fa0/2
        S2(config-if)#speed 100</pre>
        <p>删除 {who} 上的 speed 100 命令。</p><pre>S1#wr\nS2#wr</pre>'''))
        if not who:
            assert model['status'] == 'UNKNOWN' and not model['final']['absent']
            assert model['review'][0]['code'] == 'ambiguous-removal'
            continue
        assert model['ok'] and {r['device'] for r in model['final']['absent']} == {who}
        assert {r['device'] for r in model['final']['configuration']} == {'S1', 'S2'} - {who}
        assert all(bool(item['includes']) == (item['device'] != who) for item in model['saves'])


def test_pka_prose_rewire_and_missing_recovery(tmp):
    swap = ('<p>断开 PC1 与 Fa0/18 的连接。临时将 PC2 连接到端口 Fa0/18。'
            '从新主机 ping 192.0.2.1。</p>')
    model = analyze(_activity(_table(), swap + '<p>重新连接 PC1 与 Fa0/18。</p>'))
    assert model['ok'] and model['final']['connections'][0]['value'] == 'PC1'
    assert _events(model)[model['temporary'][0]['event']]['value'] == 'PC2'
    assert _events(model)[model['checks'][0]]['device'] == 'PC2'
    incomplete = analyze(_activity(_table(), swap))
    assert incomplete['status'] == 'UNKNOWN' and not incomplete['final']['connections']
    assert incomplete['review'][0]['code'] == 'temporary-without-restoration'


def test_pka_prose_not_masked_by_ios(tmp):
    for text, command, field in (
            ('将 Fa0/9 分配给 VLAN 73。', 'switchport access vlan 72', 'access_vlan'),
            ('配置交换机端口 Fa0/9 仅接受两台设备。', 'switchport port-security maximum 3', 'port_security.maximum')):
        model = analyze(_activity(f'<p>{text}</p><pre>SW9(config)#int fa0/9\nSW9(config-if)#{command}</pre>'))
        assert not _values(model) and model['status'] == 'UNKNOWN'
        assert model['review'][0]['code'] == 'conflicting-requirements'
        assert model['review'][0]['field'] == field and model['review'][0]['related'] == ['p1-b1']
    for page in ('<p>步骤 1：配置时钟</p><p>请配置 NTP。</p><pre>S1#show version</pre>',
                 '<p>步骤 1：同步时钟</p><pre>SW9#configure terminal</pre>',
                 '<p>步骤 1：配置时钟</p><pre>S1#show version</pre>',
                 '<h4>任务 1：基本检查</h4><pre>SW9#show version</pre><h4>任务 2：未知任务</h4>',
                 '<pre>SW9#configure terminal</pre>'):
        model = analyze(_activity(page))
        assert model['status'] == 'UNKNOWN' and model['review'] and not _values(model)
    extra = analyze(_activity('<p>请将 PC1 的 IP 地址设置为 192.0.2.1/24，同时配置 NTP。</p>'))
    assert extra['status'] == 'UNKNOWN' and extra['review'][0]['code'] == 'unparsed-instruction'
    assert _values(extra)['PC1', 'interface:NIC', 'ipv4'] == '192.0.2.1/24'


def test_pka_model_cli_outputs_and_no_overwrite(tmp):
    root = Path(tmp)
    source, dest, report = root / '题目.PKA', root / '子目录' / 'model.json', root / '阅读版.md'
    original = _activity(_table(), fmt='legacy').container.raw
    source.write_bytes(original)
    summary = _cli(0, source, '-o', dest)
    parsed = json.loads(dest.read_text(encoding='utf-8'))
    assert parsed['source'] == summary['source'] and parsed['summary'] == summary['summary']
    assert 'blocks' not in summary and parsed['source']['trailing_nul']
    assert _cli(0, source)['final'] == parsed['final']
    _cli(0, source, '-o', report)
    assert report.read_text(encoding='utf-8') == markdown(parsed)
    for path in (report, source, dest, root / 'result.pka'):
        _cli(2, source, '-o', path)
    assert source.read_bytes() == original
    missing = root / 'empty.pka'
    missing.write_bytes(_activity().container.raw)
    assert _cli(3, missing, '-o', root / 'no-steps.md')['review'][0]['code'] == 'no-instructions'
