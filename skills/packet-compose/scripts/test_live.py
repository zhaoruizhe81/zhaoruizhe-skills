"""Offline replay fixtures for the real desktop capture format. No PT installation needed."""
from pathlib import Path
import shutil
from zipfile import ZipFile

from PIL import Image, ImageDraw, PngImagePlugin
from pkt_compose import desktop, live, delivery
from pkt_compose.build import build, digest, write_json
from pkt_compose.plan import read_json
from test_acceptance import _obs, _plan


def _ts(second):
    return f'2026-01-01T00:00:{second:02d}.0000000Z'


def _image(root, job, name, key='canvas'):
    im = Image.new('RGB', (400, 180), 'white')
    draw = ImageDraw.Draw(im)
    if key == 'canvas':
        for i in range(job['endpoints']):
            x = 20 + 50*i
            draw.polygon([(x, 55), (x+12, 55), (x+6, 66)], fill=(0, 255, 0))
    else:
        draw.text((10, 10), 'OFFLINE TEST / ' + name, fill='black')
        for x in range(128):
            draw.line((x, 60, x, 100), fill=(x, x, x))
    info = PngImagePlugin.PngInfo()
    info.add_text('pt-compose', '|'.join([job['run_id'], job['plan_sha256'], job['packet_sha256'], name, key]))
    im.save(root/name, pnginfo=info)
    return dict(file=name, sha256=digest(root/name))


def _fixture(tmp, *, resaved=False):
    root = Path(tmp)/'capture'
    plan = _plan('basic-lan')
    build(plan, Path(tmp)/'build')
    packet = Path(tmp)/'build/basic-lan.pkt'
    if resaved:
        # A one-pixel drift is tolerated only for explicitly declared PT saves.
        plan['devices'][0]['x'] += 1
        try:
            desktop.run(plan, packet, root, prepare=True)
        except ValueError as exc:
            assert 'verify' in str(exc) and not root.exists()
        else:
            raise AssertionError('exact mode accepted drift')
    staged = desktop.run(plan, packet, root, prepare=True, cycle=True, resaved=resaved)
    assert staged['status'] == 'UNKNOWN' and not staged['delivery_ready']
    job = read_json(root/'job.json')
    rid, sha = job['run_id'], job['packet_sha256']
    with ZipFile(staged['archive']) as z:
        assert {'job.json', 'input.pkt', 'pt_accept.ps1', 'pt_doctor.ps1', 'pt_capture.ps1'} <= set(z.namelist())
    raw = Path(tmp)/'raw'
    raw.mkdir()
    shutil.copyfile(packet, raw/'saved.pkt')
    version = '8.2.0.0162'
    write_json(raw/'doctor.json', dict(schema=1, target=plan['target'], checked_at=_ts(1), session=1,
        installations=[dict(version=version)], interactive=True, processes=[], windows=[], issues=[]))
    session = dict(schema=1, run_id=rid, job_sha256=digest(root/'job.json'), started_at=_ts(0),
        finished_at=_ts(59), save=dict(source=sha, sha256=sha, changed=True, at=_ts(17)), rounds=[])
    for index, phase in enumerate(('first', 'reopen', 'cycle')):
        begin = 2 + 18*index
        copy = 'first' if not index else 'reopen'
        record = dict(phase=phase, pid=3000, hwnd=555, project=f'C:/pt/{copy}-{rid}.pkt',
            version=version, packet_sha256=sha, plan_sha256=job['plan_sha256'], protocols=[],
            topology=_image(raw, job, phase+'-topology.png'), captured_at=_ts(begin),
            completed_at=_ts(begin+12), observations=[])
        if phase == 'cycle':
            record['reset_confirmed'] = _ts(begin+1)
        for i, case in enumerate(job['cases'], 1):
            name = f'{phase}-case-{i:03d}'
            obs = _obs(case, hwnd=678, captured_at=_ts(begin+3*i), completed_at=_ts(begin+3*i+2))
            obs.update(attempts=[obs['output']], leases=[obs['ipconfig']])
            write_json(raw/(name+'.json'), obs)
            sha_obs = digest(raw/(name+'.json'))
            record['observations'].append(dict(id=case['id'], record=name+'.json', sha256=sha_obs,
                                               screenshot=_image(raw, job, name+'.png', sha_obs)))
        session['rounds'].append(record)
    write_json(raw/'session.json', session)
    archive = Path(tmp)/'windows.zip'
    with ZipFile(archive, 'x') as z:
        for path in raw.iterdir():
            z.write(path, path.name)
    for cycle, mode in ((False, resaved), (True, not resaved)):
        try:
            desktop.run(plan, packet, root, cycle=cycle, resaved=mode, collect=archive)
        except ValueError as exc:
            assert '采集参数' in str(exc) and not (root/'session.json').exists()
        else:
            raise AssertionError('collect accepted changed settings')
    result = desktop.run(plan, packet, root, cycle=True, resaved=resaved, collect=archive)
    assert result['input_resaved'] is resaved
    assert result['delivery_ready'] and len(result['rounds']) == 3, result
    assert digest(packet) == sha and result['seconds'] == 59
    return plan, root, session


def test_live_resaved_is_explicit(tmp):
    plan, root, session = _fixture(tmp, resaved=True)
    job = read_json(root/'job.json')
    assert job.pop('input_resaved') is True
    write_json(root/'job.json', dict(job, input_resaved=1))
    assert '回存件选项' in live.review(plan, root)['reason']
    write_json(root/'job.json', job)
    session['job_sha256'] = digest(root/'job.json')
    write_json(root/'session.json', session)
    assert 'input.pkt 回读不符' in live.review(plan, root)['reason']


def test_live_missing_swapped_empty_evidence(tmp):
    plan, root, session = _fixture(tmp)
    zipfile = Path(tmp)/'output.zip'
    built = delivery.package(plan, root, zipfile)
    assert built['delivery_ready'], built
    assert delivery.check_package(zipfile, plan, root)['delivery_ready']
    assert not live.review(dict(plan, flows=[]), root)['delivery_ready']
    original = root/'first-case-001.png'
    original.unlink()
    assert 'first-case-001.png' in live.review(plan, root)['reason']
    blocked = delivery.check_package(zipfile, plan, root)
    assert not blocked['delivery_ready'] and 'first-case-001.png' in blocked['reason']
    shutil.copyfile(root/'reopen-case-001.png', original)
    session['rounds'][0]['observations'][0]['screenshot']['sha256'] = digest(original)
    write_json(root/'session.json', session)
    assert '非本次' in live.review(plan, root)['reason']


def test_live_mismatched_rounds_and_provenance(tmp):
    plan, root, session = _fixture(tmp)
    for field, bad in [('pid', 888), ('version', '8.2.0.99'), ('captured_at', _ts(1)),
                       ('project', 'C:/another/unrelated.pkt'), ('reset_confirmed', _ts(10)),
                       ('packet_sha256', '0'*64), ('observations', [])]:
        last = session['rounds'][-1]
        write_json(root/'session.json', dict(session, rounds=session['rounds'][:2]+[{**last, field:bad}]))
        result = live.review(plan, root)
        assert not result['delivery_ready'] and result['reason'], field
    write_json(root/'session.json', session)
    (root/'cycle-case-002.json').write_text('{}', encoding='utf-8')
    assert 'cycle-case-002.json' in live.review(plan, root)['reason']


def test_live_preflight_and_unexpected_archive(tmp):
    report = live.doctor_report(dict(schema=1, target='8.2.0', checked_at=_ts(1), session=0,
        installations=[], interactive=False, processes=[], windows=[dict(dialog=True)], issues=[]), '8.2.0')
    assert set(report['issues']) == {'ALREADY-RUNNING','INSTALLATION','NO-INTERACTIVE-DESKTOP','DIALOG'}
    root = Path(tmp)
    with ZipFile(root/'bad.zip', 'x') as z:
        z.writestr('../job.json', '{}')
    try:
        desktop._unpack(root/'bad.zip', root, dict(cycle=False, cases=[]))
    except ValueError as exc:
        assert '采集包' in str(exc)
    else:
        raise AssertionError('unexpected capture entry accepted')
