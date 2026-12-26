"""替换实机复判入口。原生编解码、截图、归档、解压与回读均使用实际文件。"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

from PIL import Image

from pkt_compose import build, delivery, plan, verify


BASIC = Path(__file__).resolve().parents[1] / 'examples/basic-lan/plan.json'


def _fixture(tmp):
    run, output = Path(tmp) / 'run', Path(tmp) / 'basic-lan.zip'
    run.mkdir()
    raw = plan.read_json(BASIC)
    raw['devices'][0]['extra_ios'] = [
        'enable secret 5 personal-1', 'username alice privilege 15 password personal-2',
        ' snmp-server community personal-3 RO', 'ip ftp password personal-4',
        'crypto isakmp key personal-5 address 192.0.2.1', ' key-string personal-6',
        'ip ospf message-digest-key 1 md5 personal-7', ' description https://lab.invalid/personal-8',
        '! personal-9', 'passive-interface FastEthernet0/1']
    expanded = plan.expand(raw)
    expanded['devices'][0]['startup'].insert(-1, 'enable password personal-10')
    expanded['devices'][0]['startup'].insert(-1, 'ip route 10.10.0.0 255.255.0.0 192.168.47.42')
    build.generate(expanded, run / 'saved.pkt')
    digest = build.digest(run / 'saved.pkt')
    rounds = []
    for n, phase in enumerate(('first', 'reopen', 'cycle')):
        folder = run / phase
        folder.mkdir()
        Image.new('RGB', (60, 40), (30, n, 0)).save(folder / 'view.png')
        rows = []
        for i, flow in enumerate(expanded['flows']):
            Image.new('RGB', (60, 40), (60, n, i)).save(folder / f'{i}.png')
            rows.append(dict(flow, sent=4, received=4, status='PASS', screenshot=f'{phase}/{i}.png',
                             reason='password personal-11', output='personal-12'))
        rounds.append(dict(phase=phase, version='8.2.0.0162', captured_at=f'2026-12-26T08:0{n}:00+08:00',
                           packet_sha256=digest if n else 'b' * 64, topology=f'{phase}/view.png', rows=rows))
    review = dict(ok=True, status='PASS', delivery_ready=True, target='8.2.0',
                  packet='saved.pkt', sha256=digest, rounds=rounds, debug='personal-13')
    return expanded, run, output, review


def _reject(call, *args):
    try:
        call(*args)
    except ValueError:
        return
    raise AssertionError(f'{call.__name__} 应报告输入错误')


def test_delivery_replays_extracts_and_redacts(tmp):
    expanded, run, output, review = _fixture(tmp)
    for name in ('expanded.json', 'acceptance.json', 'debug.log', 'R1.cfg', 'addresses.csv'):
        (run / name).write_text('personal-14', encoding='utf-8')
    with (patch.object(delivery, '_review', return_value=review) as replay,
          patch.object(verify, 'verify', wraps=verify.verify) as check):
        result = delivery.package(expanded, run, output)
        assert result['ok'] and result['delivery_ready'] and result['sha256'] == build.digest(output)
        replay.reset_mock()
        check.reset_mock()
        checked = delivery.check_package(output, expanded, run)
        assert checked['ok'] and checked['packet_sha256'] == review['sha256']
        replay.assert_called_once_with(expanded, run)
        assert check.call_count == 1 and check.call_args.kwargs == {'resaved': True}
        packet = check.call_args.args[1]
        assert packet.name == 'saved.pkt' and packet.parent != run and not packet.exists()
        again = output.with_name('copy.zip')
        assert delivery.package(expanded, run, again)['ok'] and again.read_bytes() == output.read_bytes()
    with zipfile.ZipFile(output) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    assert files['saved.pkt'] == (run / 'saved.pkt').read_bytes()
    manifest = json.loads(files.pop('manifest.json'))
    assert manifest['files'] == {name: sha256(data).hexdigest() for name, data in files.items()}
    assert set(name for name in files if not name.startswith('screenshots/')) == {
        'README.txt', 'addresses.csv', 'saved.pkt', 'report.json', 'configs/R1.cfg', 'configs/R1.startup.cfg',
        'configs/SW1.cfg', 'configs/SW1.startup.cfg'}
    assert all(name.isascii() for name in files)
    text = b'\n'.join(data for key, data in files.items() if key != 'saved.pkt')
    assert b'personal-' not in text and b'https://' not in text and b'192.168.47.12/24' in files['addresses.csv']
    assert b'8.2.0.0162' in files['README.txt'] and b'saved.pkt' in files['README.txt']
    assert b'passive-interface' in files['configs/R1.cfg'] and b'[redacted]' in files['configs/R1.cfg']
    assert b'ip route' in files['configs/R1.startup.cfg'] and b'ip route' not in files['configs/R1.cfg']
    report = json.loads(files['report.json'])
    assert [r['phase'] for r in report['rounds']] == ['first', 'reopen', 'cycle']
    for actual, record in zip(report['rounds'], review['rounds']):
        assert files[actual['topology']] == (run / record['topology']).read_bytes()
        for row, expected in zip(actual['rows'], record['rows']):
            assert row['id'] == expected['id'] and row['received'] == row['sent'] == 4
            assert files[row['screenshot']] == (run / expected['screenshot']).read_bytes()


def test_delivery_requires_fresh_complete_review(tmp):
    expanded, run, output, good = _fixture(tmp)
    for changes, status in [({'status': 'FAIL'}, 'FAIL'), ({'status': 'UNKNOWN'}, 'UNKNOWN'),
                            ({'delivery_ready': False}, 'UNKNOWN'), ({'ok': False}, 'UNKNOWN')]:
        with patch.object(delivery, '_review', return_value=dict(good, **changes)):
            result = delivery.package(expanded, run, output)
            assert result['status'] == status and not result['ok'] and not result['delivery_ready']
    for field, bad in [('rounds', []), ('rounds', good['rounds'][:1]), ('packet', 'original.pkt'),
                       ('target', '9.0.1'), ('sha256', '0' * 64)]:
        with patch.object(delivery, '_review', return_value=dict(good, **{field: bad})):
            _reject(delivery.package, expanded, run, output)
    for change in ({'version': '9.0.1.0858'}, {'packet_sha256': 'a' * 64}, {'rows': []},
                   {'captured_at': 'invalid'}, {'topology': 'debug/view.png'}):
        review = deepcopy(good)
        review['rounds'][1].update(change)
        with patch.object(delivery, '_review', return_value=review):
            _reject(delivery.package, expanded, run, output)
    for change in ({'id': 'peer-ping'}, {'status': 'UNKNOWN'}, {'received': 2}, {'src': 'Peer'},
                   {'screenshot': 'missing.png'}, {'screenshot': 'saved.pkt'}):
        review = deepcopy(good)
        review['rounds'][1]['rows'][0].update(change)
        with patch.object(delivery, '_review', return_value=review):
            _reject(delivery.package, expanded, run, output)
    stale = dict(good, status='FAIL', delivery_ready=False)
    with patch.object(delivery, '_review', side_effect=[good, stale]):
        assert not delivery.package(expanded, run, output)['ok']
    assert not output.exists()


def test_delivery_rejects_external_sources_and_overwrite(tmp):
    expanded, run, output, good = _fixture(tmp)
    outside = Path(tmp) / 'external.png'
    outside.write_bytes((run / 'first/view.png').read_bytes())
    (run / 'linked.png').symlink_to(outside)
    (run / 'alias.png').hardlink_to(outside)
    (run / 'linked').symlink_to(Path(tmp), target_is_directory=True)
    (run / 'bad.png').write_bytes(b'not an image')
    for name in ('../external.png', '\\server\\share.png', 'C:/temp/1.png', 'file:///a.png', 'https://host/a.png',
                 str(outside), 'first/../first/view.png', 'linked.png', 'alias.png', 'linked/external.png', 'bad.png'):
        review = deepcopy(good)
        review['rounds'][0]['topology'] = name
        with patch.object(delivery, '_review', return_value=review):
            _reject(delivery.package, expanded, run, output)
    with patch.object(delivery, '_review', return_value=good):
        for filename in ('CON.zip', 'NUL.more.zip', '样本.zip', 'project.pkt', '.zip'):
            _reject(delivery.package, expanded, run, output.with_name(filename))
        alias = output.with_name('alias.zip')
        alias.symlink_to(output)
        _reject(delivery.package, expanded, run, alias)

        original = delivery.os.link

        def concurrent(src, dst):
            output.write_bytes(b'keep')
            original(src, dst)

        with patch.object(delivery.os, 'link', side_effect=concurrent):
            _reject(delivery.package, expanded, run, output)
        _reject(delivery.package, expanded, run, output)
        assert output.read_bytes() == b'keep'
    assert not list(Path(tmp).glob('.delivery-*'))


def test_delivery_rejects_swapped_files_even_with_new_manifest(tmp):
    expanded, run, output, good = _fixture(tmp)
    with patch.object(delivery, '_review', return_value=good):
        assert delivery.package(expanded, run, output)['ok']
        with zipfile.ZipFile(output) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        manifest = json.loads(entries.pop('manifest.json'))
        forged = output.with_name('forged.zip')
        other = plan.expand(plan.read_json(BASIC))
        build.generate(other, run / 'other.pkt')
        for name, payload in [('saved.pkt', (run / 'other.pkt').read_bytes()), ('README.txt', None),
                              ('screenshots/reopen/case-001.png', entries['screenshots/first/case-001.png']),
                              ('configs/R1.cfg', b'password fake'), ('report.json', b'{}'),
                              ('addresses.csv', b'fake'), ('debug.log', b'payload'), ('SAVED.pkt', b'alias')]:
            contents = entries.copy()
            if payload is None:
                del contents[name]
            else:
                contents[name] = payload
            hashes = {k: sha256(v).hexdigest() for k, v in contents.items()}
            contents['manifest.json'] = delivery._json(dict(manifest, files=hashes))
            forged.write_bytes(delivery._archive(contents))
            assert not delivery.check_package(forged, expanded, run)['ok'], name
        assert not delivery.check_package(output, other, run)['ok']
        first = run / 'first/view.png'
        first.write_bytes((run / 'reopen/view.png').read_bytes())
        assert not delivery.check_package(output, expanded, run)['ok']
        (run / 'saved.pkt').write_bytes((run / 'other.pkt').read_bytes())
        _reject(delivery.check_package, output, expanded, run)
        good['sha256'] = build.digest(run / 'saved.pkt')
        for record in good['rounds'][1:]:
            record['packet_sha256'] = good['sha256']
        fresh = output.with_name('fresh.zip')
        result = delivery.package(expanded, run, fresh)
        assert not result['ok'] and '原生回读' in result['reason'] and not fresh.exists()
        (run / 'saved.pkt').write_bytes(b'invalid')
        good['sha256'] = build.digest(run / 'saved.pkt')
        for record in good['rounds'][1:]:
            record['packet_sha256'] = good['sha256']
        _reject(delivery.package, expanded, run, fresh)
        assert not fresh.exists()


def test_delivery_rejects_zip_traversal_links_and_bombs_before_extraction(tmp):
    expanded, run, output, good = _fixture(tmp)
    outside = Path(tmp) / 'escaped'
    bad = Path(tmp) / 'bad.zip'
    with patch.object(delivery, '_review', return_value=good):
        assert delivery.package(expanded, run, output)['ok']
        for name in ('../escaped', str(outside), 'C:/bad', 'screenshots/../../evil', 'saved.pkt'):
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o120777 << 16
            with zipfile.ZipFile(bad, 'w') as archive:
                archive.writestr(info, str(outside))
            assert not delivery.check_package(bad, expanded, run)['ok']
        with zipfile.ZipFile(bad, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('saved.pkt', b'\0' * (2 * 1024 * 1024))
        with patch.object(zipfile.ZipFile, 'read', side_effect=AssertionError('解压了不可信内容')):
            assert not delivery.check_package(bad, expanded, run)['ok']
            bad.write_bytes(output.read_bytes() + b'trailing-data')
            assert not delivery.check_package(bad, expanded, run)['ok']
            bad.write_bytes(b'broken')
            assert not delivery.check_package(bad, expanded, run)['ok']
        assert not outside.exists()
