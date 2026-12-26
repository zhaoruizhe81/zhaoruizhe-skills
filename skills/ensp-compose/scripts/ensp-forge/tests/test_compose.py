import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from ensp_forge import artifacts, cli
from ensp_forge.compiler import efz, project, topo
from ensp_forge.driver import acceptance as ac, provision as pr
from ensp_forge.spec.loader import load
from vrp_samples import display, ping_output

EX = Path(__file__).resolve().parents[1] / 'examples'
SMOKE = EX / 'smoke.json'
MODELS = EX / 'models_smoke.json'
MIX = EX / 'compose_smoke.json'
A1 = EX / 'a1_chain_restaurant.json'


class ComposeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / 'lab'
        self.src = self.root / 'plan.json'

    def cli(self, *args):
        with redirect_stdout(io.StringIO()) as text, redirect_stderr(io.StringIO()) as err:
            status = cli.main(list(map(str, args)))
        return status, text.getvalue(), err.getvalue()

    def test_acl_earlier_permit(self):
        rules = [c for c in ac.derive_checks(load(EX / 'switch_smoke.json')) if c.kind == 'acl_rule']
        table = display(rules[0], 'Advanced ACL 3000\n' + '\n'.join(c.expect for c in rules))
        self.assertTrue(all(ac._eval(c, table)[0] for c in rules))
        ok, evidence = ac._eval(rules[0], table.replace('rule 5', 'rule 1 permit ip\nrule 5'))
        self.assertFalse(ok)
        self.assertIn('第 1 条冲突', evidence)
        self.assertTrue(evidence.endswith('rule 1 permit ip'))

    def test_patch_target_and_noop(self):
        p = load(SMOKE)
        file = project.build(p, self.out).topo
        with patch.object(topo.os, 'replace') as write:
            self.assertEqual(topo.patch_topo_file(file, p), (0, None))
            write.assert_not_called()
        empty = self.root / 'noop.topo'
        self.assertEqual(self.cli('patch', SMOKE, file, '-o', empty)[0], 0)
        self.assertFalse(empty.exists())
        self.assertNotEqual(self.cli('patch', SMOKE, file, '-o', file)[0], 0)
        other = self.root / 'exists.topo'
        other.write_bytes(b'original')
        link = self.root / 'link.topo'
        link.symlink_to(other)
        for dst in (other, link):
            self.assertNotEqual(self.cli('patch', SMOKE, file, '-o', dst)[0], 0)
        self.assertEqual(other.read_bytes(), b'original')
        status, _, error = self.cli('patch', MODELS, file)
        self.assertNotEqual(status, 0)
        self.assertIn('LabServer', error)

    def test_server_rollback_and_update(self):
        p = load(MODELS)
        file = project.build(p, self.out, offline=True).topo
        card = next(self.out.glob('*/PC.xml'))
        original = file.read_bytes(), card.read_bytes()
        p.device('LabServer').terminal.ip = '10.81.10.21/24'
        replace = os.replace
        def fail(src, dst):
            if dst == card:
                raise OSError('PC.xml')
            replace(src, dst)
        with patch.object(topo.os, 'replace', side_effect=fail):
            with self.assertRaisesRegex(OSError, 'PC.xml'):
                topo.patch_topo_file(file, p)
        self.assertEqual(original, (file.read_bytes(), card.read_bytes()))
        self.assertEqual(topo.patch_topo_file(file, p)[0], 1)
        for path, enc in [(file, 'utf8'), (card, 'utf-16')]:
            self.assertIn('10.81.10.21', path.read_text(encoding=enc))
        self.assertEqual(topo.patch_topo_file(file, p), (0, None))
        self.assertTrue(artifacts.compare(p, file)['ok'])

    def test_preflight_prevents_all_writes(self):
        file = project.build(load(SMOKE), self.out).topo
        cfg = self.out / 'configs'
        r2 = cfg / 'LabR2.cfg'
        r2.unlink()
        with patch.object(pr, 'provision_device') as send:
            for bad in (None, '', 'sysname LabR1'):
                if bad is not None:
                    r2.write_text(bad)
                results = pr.provision_all(file, cfg)
                self.assertEqual({r.device for r in results if r.not_run}, {'LabR1'})
            file.write_bytes(file.read_bytes().replace(b'com_port="2001"', b'com_port="2000"'))
            with self.assertRaises(ValueError):
                pr.provision_all(file, cfg)
            send.assert_not_called()

    def test_interrupted_batch(self):
        file = project.build(load(MIX), self.out).topo
        good = pr.DeviceResult('LabR1', 'AR2220', 2000, ok=True, steps=[pr.StepResult(1,'x',True)])
        with patch.object(pr, 'provision_device', side_effect=[good, OSError('stop')]) as send:
            report = pr.report(pr.provision_all(file, self.out / 'configs', jobs=1))
        self.assertEqual(send.call_count, 2)
        for phrase in ['已修改 LabR1', '失败（可能部分生效） LabR2', '未执行 EdgeSW']:
            self.assertIn(phrase, report)

    def test_build_and_lint_agree(self):
        raw = json.loads(A1.read_text(encoding='utf8'))
        next(d for d in raw['devices'] if d['name']=='HQ-Acc1')['routes'][0]['next_hop'] = '192.168.99.11'
        self.src.write_text(json.dumps(raw))
        self.assertEqual(self.cli('lint', self.src)[0], 3)
        self.assertEqual(self.cli('build', self.src, '-o', self.out)[0], 3)
        with self.assertRaises(ValueError):
            project.build(load(self.src), self.out)
        self.assertEqual(self.cli('build', SMOKE, '--strict', '-o', self.out)[0], 3)
        with self.assertRaises(ValueError):
            project.build(load(SMOKE), self.out, strict=True)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.cli('build', SMOKE, '-o', self.out)[0], 0)

    def test_invalid_area_json_path(self):
        raw = json.loads(SMOKE.read_text(encoding='utf8'))
        for item, field in [({'netwroks': []}, 'netwroks'), ('oops', ''), ({'networks':'oops'}, 'networks')]:
            raw['devices'][0]['ospf']['areas'] = [item]
            self.src.write_text(json.dumps(raw))
            status, text, _ = self.cli('lint', self.src, '--json')
            self.assertNotEqual(status, 0)
            message = json.loads(text)['issues'][0]['message']
            self.assertIn('devices[0].ospf.areas[0]', message)
            self.assertIn(field, message)

    def test_ipv4_and_uncovered(self):
        checks = [c for c in ac.derive_checks(load(MODELS)) if c.kind == 'ipv4']
        self.assertEqual(len(checks), 6)
        for c in checks:
            port, planned = c.expect.split()
            self.assertTrue(ac._eval(c, display(c, c.expect + ' up up'))[0])
            for wrong in [planned.split('/')[0] + '/29', '10.0.0.20/32']:
                ok, detail = ac._eval(c, display(c, port+' '+wrong))
                self.assertFalse(ok)
                for token in (port, c.device, wrong, planned):
                    self.assertIn(token, detail.splitlines()[-1])
        for token in ('静态路由', '二层端口'):
            self.assertIn(token, str(ac.uncovered_items(load(A1))))

    def test_failed_build_never_published(self):
        p = load(SMOKE)
        with patch.object(project.drawio_mod, 'write', side_effect=OSError):
            with self.assertRaises(OSError):
                project.build(p, self.out)
        self.assertFalse(self.out.exists())
        project.build(p, self.out)
        def files():
            return {f: f.read_bytes() for f in self.out.rglob('*') if f.is_file()}
        original = files()
        with patch.object(project.drawio_mod, 'write', side_effect=OSError):
            with self.assertRaises(OSError):
                project.build(load(MODELS), self.out)
        self.assertEqual(original, files())
        target = self.root / 'offline'
        with patch.object(project, '_images', side_effect=OSError):
            with self.assertRaises(OSError):
                project.build(p, target, offline=True)
        self.assertFalse(target.exists())

    def test_native_files_and_damage(self):
        p = load(MIX)
        file = project.build(p, self.out, offline=True).topo
        snap = artifacts.inspect(file)['devices']
        self.assertTrue(artifacts.compare(p, file)['ok'])
        for name, dev in snap.items():
            if not dev['file']:
                continue
            image = self.out / dev['file']
            data = image.read_bytes()
            image.unlink()
            code, text, _ = self.cli('verify', MIX, '--topo', file, '--json')
            self.assertEqual(code, 8)
            first = json.loads(text)['differences'][0]
            self.assertEqual((first['device'], first['file'], first['status']), (name, dev['file'], 'missing'))
            image.write_bytes(data)
        a, b = (self.out / snap[n]['file'] for n in ['LabR1', 'LabR2'])
        a.write_bytes(b.read_bytes())
        self.assertEqual(artifacts.compare(p, file)['differences'][0]['device'], 'LabR1')
        card = self.out / snap['LabServer']['file']
        card.write_text(card.read_text(encoding='utf-16').replace('10.81.10.21','10.81.10.22'),encoding='utf-16')
        self.assertTrue(any(c['field']=='ipaddr' and c['actual']=='10.81.10.22' for c in artifacts.compare(p,file)['differences']))

    def test_deny_requires_complete_probe_and_control(self):
        p = load(MIX)
        p.flows[0].expect = 'deny'
        p.flows[0].control = 'EdgeSW'
        p.flows[1].protocol = 'tcp'
        flow = [c for c in ac.derive_checks(p) if c.kind in ('flow','control')]
        self.assertEqual([(c.device,c.manual) for c in flow],[('EdgeSW',False),('LabAC',False),('LabR2',True)])
        target = p.flows[0].destination
        loss = ping_output('LabAC', target, 0)
        self.assertEqual(ac.deny_result(flow[1], loss, True)[:2], (True, False))
        self.assertEqual(ac.deny_result(flow[1], loss, False)[:2], (False, True))
        for bad in ('Timeout',loss.replace(target,'192.0.2.1'),loss+'\nReply from 1.1.1.1'):
            self.assertEqual(ac.deny_result(flow[1], bad, True)[:2], (False, True))
        self.assertEqual(ac.deny_result(flow[1],ping_output('LabAC',target,1),True)[:2], (False, False))
        file = project.build(p,self.out,offline=True).topo
        records = [{'device': c.device, 'command': c.command, 'title':c.name,
                    'output': loss if c.kind=='flow' else ping_output('EdgeSW', target)} for c in flow[:2]]
        def statuses(rows):
            result = artifacts.compare(p,file,runtime={'cases': rows},diff=True)
            return [r['status'] for r in result['differences'] if r['field']==flow[1].name]
        self.assertEqual(statuses(records), [])
        self.assertEqual(statuses(records[1:]), ['uncollected'])
        records[0]['output'] = ping_output('EdgeSW', '192.0.2.1')
        self.assertEqual(statuses(records), ['uncollected'])

    def test_flow_validation(self):
        data = json.loads(MIX.read_text(encoding='utf8'))
        for key, wrong in [('source','missing'),('family',6),('protocol','http'),('expect','timeout'),
                           ('destination','bad'),('control','LabAC')]:
            data['flows'][0][key] = wrong
            self.src.write_text(json.dumps(data))
            code, text, _ = self.cli('lint',self.src,'--json')
            self.assertNotEqual(code,0)
            self.assertFalse(json.loads(text)['ok'])
            data = json.loads(MIX.read_text(encoding='utf8'))

    def test_diff_replays_observation_not_status(self):
        file = project.build(load(MIX),self.out,offline=True).topo
        code, text, _ = self.cli('inspect',file,'--json')
        self.assertEqual(code,0)
        snap = json.loads(text)
        self.assertEqual(len(snap['links']),4)
        self.assertIn('sysname Generic', snap['devices']['Generic']['startup'])
        self.assertTrue(snap['devices']['EdgeSW']['ports'])
        self.src.write_text(json.dumps({'cases':[
            {'status':'PASS','device':'EdgeSW','command':'display ip interface brief','output':'Vlanif10 10.81.10.2/28 up up'},
            {'device':'Extra','command':'display version'}]}))
        code, text, _ = self.cli('diff', MIX, '--topo',file,'--runtime',self.src,'--json')
        self.assertEqual(code,8)
        items = json.loads(text)['differences']
        self.assertEqual({r['status'] for r in items},{'extra','uncollected','different'})
        self.assertEqual(next(r['actual'] for r in items if r['status']=='different'),['10.81.10.2/28 up up'])

    def test_native_package_extracts_without_sidecars(self):
        p = load(MIX)
        result = project.build(p,self.out,offline=True)
        out = self.root / 'delivery.zip'
        for name in ['temp/unused', 'raw.pcap', 'passwords.txt','PC.xml.bak']:
            junk = result.startup_files[0].parent / name
            junk.parent.mkdir(exist_ok=True)
            junk.write_bytes(b'not for delivery')
        self.assertEqual(self.cli('package',MIX,'--topo',result.topo,'-o',out)[0],0)
        self.assertNotEqual(self.cli('package',MIX,'--topo',result.topo,'-o',out)[0],0)
        with ZipFile(out) as bundle:
            self.assertEqual({n for n in bundle.namelist() if not n.endswith('/')},
                             {f.relative_to(self.out).as_posix() for f in (*result.startup_files,result.topo)})
            bundle.extractall(self.root / 'unpacked')
        self.assertTrue(artifacts.compare(p,self.root/'unpacked'/result.topo.name)['ok'])

    def test_router_efz_multiblock_and_format_guard(self):
        from ensp_forge.compiler.startup import pack_startup
        data = ('#\nsysname R1\n#\n' + ''.join(f'description {i:05}\n' for i in range(1300)) + 'return\n').encode()
        archive = pack_startup(data)
        self.assertGreater(len(archive),1024)
        image = efz.encode_router(archive)
        self.assertEqual(efz.block_size(image),1024)
        self.assertEqual(efz.startup_archive(image)[0], archive)
        with self.assertRaises(ValueError):
            efz.update_efz(image,data)

    def test_replay_windows_project_before_and_after_convergence(self):
        evidence = EX.parents[2] / 'evidence' / 'compose'
        if not evidence.is_dir():
            self.skipTest('分发版不含 Windows 现场记录')
        with ZipFile(evidence / 'ComposeQA.zip') as bundle:
            bundle.extractall(self.out)
        file = self.out / 'ComposeQA.topo'
        self.assertEqual(self.cli('verify', MIX, '--topo', file, '--json')[0], 0)
        for record, failed in [('reopened', {'LabR1', 'LabAC'}), ('ready', set())]:
            code, text, _ = self.cli('diff', MIX, '--topo', file, '--runtime',
                                     evidence / (record + '.json'), '--json')
            self.assertEqual(code, 8 if failed else 0)
            report = json.loads(text)
            self.assertEqual((report['devices'], report['links']), (8, 4))
            differences = report['differences']
            self.assertEqual(sum(d['status'] == 'uncollected' for d in differences), 4)
            self.assertEqual({d['device'] for d in differences if d['status'] == 'different'}, failed)
            self.assertEqual(len(differences), 4 + len(failed))
