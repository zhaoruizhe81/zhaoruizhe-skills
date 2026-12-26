import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from ensp_forge import artifacts, cli
from ensp_forge.compiler import efz
from ensp_forge.compiler.project import build
from ensp_forge.compiler.startup import pack_startup
from ensp_forge.driver import acceptance as acc
from ensp_forge.driver.selection import identity
from ensp_forge.simulation import Simulator, matrix
from ensp_forge.spec.lint import check_plan
from ensp_forge.spec.loader import load
from ensp_forge.spec.model import AclApplySpec, AclSpec, RouteSpec
from ensp_forge.spec.validate import errors


EX = Path(__file__).resolve().parents[1] / 'examples'
AR = EX / 'smoke.json'
SW = EX / 'switch_smoke.json'
A1 = EX / 'a1_chain_restaurant.json'
MIX = EX / 'compose_smoke.json'
GE = 'GigabitEthernet0/0/0'


def command(*args):
    with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()):
        code = cli.main([*map(str, args), '--json'])
    return code, json.loads(stdout.getvalue())


class Regression(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_routes_preflight_and_null(self):
        p = load(AR)
        d = p.devices[0]
        for interface, pref, hop in [('GigabitEthernet9/9/9', 10, None), (GE, 0, None),
                                     (GE, True, None), (GE, 99999, None), (GE, 10, '10.77.1.10'),
                                     ('NULL0', 60, '10.77.0.2'), ('LoopBack0', 60, None)]:
            with self.subTest(interface=interface, pref=pref, hop=hop):
                d.routes = [RouteSpec('203.0.113.0/24', hop, interface, pref)]
                self.assertTrue(errors(check_plan(p)[0]))
                with self.assertRaises(ValueError):
                    build(p, self.root / 'bad', offline=True)
                self.assertFalse((self.root / 'bad').exists())
        d.routes = [RouteSpec('10.77.1.10/32', interface='NULL0', preference=255)]
        self.assertFalse(errors(check_plan(p)[0]))
        self.assertIn('黑洞', Simulator(p).trace('LabR1', 'LabPC')['failure']['reason'])

    def test_reject_duplicate_port_alias(self):
        p = load(AR)
        p.links[1].a_port = GE + '0'
        self.assertTrue(errors(check_plan(p)[0]))
        with self.assertRaises(ValueError):
            build(p, self.root / 'alias', offline=True)

    def test_ipv4_both_states_required(self):
        check = next(c for c in acc.derive_checks(load(AR)) if c.kind == 'ipv4')
        for suffix in (' up up', ' UP UP(s)', ' up up(l)'):
            self.assertTrue(acc._matches(check, check.expect + suffix))
        for suffix in (' down down', ' up down', ' *down up', '', ' up', ' up up\n' + check.expect + ' up up'):
            self.assertFalse(acc._matches(check, check.expect + suffix))

    def test_ospf_automatic_id_and_exact_set(self):
        p = load(AR)
        for d in p.devices[:2]:
            d.ospf.router_id = ''
        check = next(c for c in acc.derive_checks(p) if c.kind == 'ospf')
        header = 'OSPF Process 1 with Router ID 10.77.1.1\n'
        peer = '0.0.0.0 GE0/0/0 10.77.0.2 Full\n'
        self.assertTrue(acc._matches(check, header + peer))
        for bad in [peer, header + header + peer, header + peer + peer.replace('.2 ', '.3 '),
                    header + peer.replace('10.77.0.2', '10.77.1.1'), header + peer.replace('Full', '2-Way'),
                    header + peer.replace('GE0/0/0', 'GE0/0/1'), header.replace('1 with', '2 with') + peer]:
            self.assertFalse(acc._matches(check, bad), bad)

    def test_report_no_clobber_or_partial_write(self):
        src = self.root / 'plan.json'
        src.write_bytes(AR.read_bytes())
        topo = build(load(src), self.root / 'out', offline=True).topo
        target = self.root / 'result.json'
        link = self.root / 'link'
        link.symlink_to(target)
        with patch.object(acc, 'run_checks', return_value=acc.AcceptanceReport()) as run, \
                redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            for dest in (topo, src, link):
                data = dest.read_bytes() if dest.exists() else None
                self.assertEqual(cli.main(['accept', str(src), '--topo', str(topo), '--json', str(dest)]), 2)
                self.assertEqual(dest.read_bytes() if dest.exists() else None, data)
            run.assert_not_called()
            args = ['accept', str(src), '--topo', str(topo), '--json', str(target)]
            with patch('os.link', side_effect=OSError('publish failed')):
                self.assertEqual(cli.main(args), 2)
            self.assertFalse(target.exists())
            self.assertEqual(cli.main(args), 6)
            self.assertFalse(json.loads(target.read_text())['all_ok'])
            self.assertEqual(cli.main(args), 2)
            self.assertEqual(run.call_count, 2)

    def test_dhcp_request_and_reply_filtered(self):
        for direction, port in [('inbound', 67), ('outbound', 68)]:
            p = load(SW)
            sw = p.devices[0]
            sw.acl_applies[0].direction = direction
            sw.acls[0].rules = [f'rule 5 deny udp destination-port eq {port}', 'rule 100 permit ip']
            engine = Simulator(p)
            self.assertEqual(engine.fabric.leases['LabA']['status'], 'unknown')
            flow = engine.evaluate('LabA', 'LabB')
            self.assertEqual(flow['status'], 'pending')
            self.assertIn('ACL 3000', flow['reason'])
            sw.acls[0].rules[0] = 'rule 5 deny tcp destination-port eq 67'
            self.assertEqual(Simulator(p).fabric.leases['LabA']['status'], 'allocated')

    def test_ospf_control_path_filtered(self):
        for direction, proto in [('inbound', 'ip'), ('outbound', '89'), ('inbound', 'ospf')]:
            p = load(AR)
            d = p.devices[1]
            d.acls = [AclSpec(3000, [f'rule 5 deny {proto} destination 224.0.0.5 0', 'rule 100 permit ip'])]
            d.acl_applies = [AclApplySpec(3000, GE, direction)]
            engine = Simulator(p)
            self.assertFalse(engine.routing.adjacencies)
            self.assertIn('224.0.0.5', engine.routing.notes[0]['reason'])
            self.assertEqual(engine.evaluate('LabR2', 'LabPC')['status'], 'pending')
            self.assertEqual(engine.evaluate('LabR2', '10.77.0.1')['status'], 'pass')


class Native(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def build(self, file):
        return build(load(file), self.root / file.stem, offline=True).topo

    def test_six_plans_recovered_without_source(self):
        for path in [AR, SW, MIX, A1, EX / 'offline_smoke.json', EX / 'models_smoke.json']:
            with self.subTest(plan=path):
                topo = self.build(path)
                code, report = command('verify', path, '--topo', topo, '--strict')
                self.assertEqual(code, 0, report)
                _, disk = command('matrix', '--topo', topo, '--family', 4)
                self.assertEqual(disk['matrix'], matrix(load(path), 4)['matrix'])

    def test_native_efz_and_settings_drive_results(self):
        topo = self.build(SW)
        args = ('simulate', '--topo', topo, '--from', 'LabA', '--to', 'LabB', '--protocol', 'icmp')
        self.assertEqual(command(*args)[1]['flows'][0]['outcome'], 'deny')
        image = next(topo.parent.glob('*/flash.efz'))
        lines = artifacts._read(topo)['devices']['LabSW']['startup']
        cfg = ('\r\n'.join(lines) + '\r\n').replace('rule 5 deny', 'rule 5 permit')
        image.write_bytes(efz.from_config(cfg.encode()))
        self.assertEqual(command(*args)[0], 0)
        topo.write_text(topo.read_text().replace('10.77.20.10 ', '10.77.20.11 '))
        self.assertEqual(command(*args)[1]['flows'][0]['destination_ip'], '10.77.20.11')
        image.unlink()
        self.assertEqual(command(*args)[0], 2)

    def test_native_server_overrides_plan(self):
        topo = self.build(MIX)
        self.assertEqual(command('simulate', MIX, '--topo', topo)[0], 0)
        card = next(topo.parent.glob('*/PC.xml'))
        card.write_text(card.read_text(encoding='utf-16').replace('10.81.10.21', '10.81.10.22'), encoding='utf-16')
        code, report = command('simulate', MIX, '--topo', topo)
        self.assertEqual(code, 9)
        self.assertTrue(any(c['status'] != 'pass' for c in report['flows']))
        self.assertEqual(command('simulate', '--topo', topo, '--from', 'LabAC', '--to', 'LabServer')[1]
                         ['flows'][0]['destination_ip'], '10.81.10.22')

    def test_strict_independent_semantics_and_no_secrets(self):
        topo = self.build(AR)
        dev = artifacts._read(topo)['devices']['LabR1']
        image = topo.parent / dev['file']
        original = '\r\n'.join(dev['startup']) + '\r\n'
        for command_line in ('interface GigabitEthernet9/9/9', 'interface GigabitEthernet0/0/0.',
                             'ip route-static 10.99.0.0 0.0.0.255 10.77.0.2',
                             'vlan batch 10', 'unknown secret never-print'):
            cfg = original.replace('return', command_line + '\r\n#\r\nreturn')
            image.write_bytes(pack_startup(cfg.encode()))
            code, report = command('verify', AR, '--topo', topo, '--strict')
            self.assertEqual(code, 8)
            self.assertIn('semantic', [c['source'] for c in report['differences']])
            self.assertIn('LabR1', report['differences'][0]['actual'])
            self.assertNotIn('never-print', str(report))
            self.assertEqual(command('simulate', '--topo', topo, '--from', 'LabR1', '--to', 'LabPC')[0], 2)

    def test_matrix_four_statuses_and_counts(self):
        code, result = command('matrix', SW)
        self.assertEqual(code, 0)
        self.assertEqual(result['summary'], dict(allow=2, deny=2, abnormal=0, pending=0))
        code, result = command('matrix', A1, '--family', 4)
        self.assertEqual(code, 9)
        self.assertEqual(result['summary'], dict(allow=106, deny=4, abnormal=0, pending=22))
        self.assertEqual(len({(r['source'], r['destination']) for r in result['matrix']}), 132)
        self.assertEqual(command('matrix', MIX, '--family', 4)[1]['summary']['abnormal'], 2)
        self.assertEqual(command('matrix', AR)[0], 9)

    def test_require_runtime_complete_partial_and_absent(self):
        topo = self.build(AR)
        args = ['diff', AR, '--topo', topo]
        self.assertEqual(command(*args)[0], 0)
        self.assertEqual(command(*args, '--require-runtime')[0], 8)
        path = self.root / 'report.json'
        args.extend(['--require-runtime', '--runtime', path])
        plan = load(AR)
        project_id = identity(plan, topo)
        cases = []
        checks = acc.derive_checks(plan)
        for check in checks:
            if check.manual:
                cases.append(acc.CheckResult(check, False, '手工待验'))
                continue
            output = check.expect + {'ospf': ' Full', 'ipv4': ' up up', 'sysname': ''}[check.kind]
            if check.kind == 'ipv4':
                output = '\n'.join(c.expect + ' up up' for c in checks if c.kind == 'ipv4' and c.device == check.device)
            output = f'{check.command}\n{output}\n<{check.device}>'
            cases.append(acc.CheckResult(check, True, output))
        complete = dict(acc.AcceptanceReport(cases).to_dict(), project_id=project_id, endpoints=False,
                        scope='full', planned=len(checks))
        cases = complete['cases']
        for rows, expected in (([], 8), (cases[:-1], 8), (cases, 0)):
            path.write_text(json.dumps(dict(complete, cases=rows)))
            code, result = command(*args)
            self.assertEqual(code, expected, result)
        for metadata in ({}, {'project_id': 'unrelated'}):
            path.write_text(json.dumps(dict(cases=cases, **metadata)))
            code, result = command(*args)
            self.assertEqual(code, 8)
            self.assertTrue(any(d['field'] == 'project_id' for d in result['differences']))
            self.assertTrue(artifacts.compare(plan, topo, runtime={'cases': cases}, diff=True)['ok'])
        first, second = [r for r in cases if r['device']=='LabR1' and r['command']=='display ip interface brief']
        report = dict(complete, cases=[c for c in cases if c is not second])
        self.assertTrue(artifacts.compare(plan,topo,runtime=report,diff=True)['ok'])
        self.assertFalse(artifacts.compare(plan,topo,runtime=report,require_runtime=True)['ok'])
        blank = dict(complete, cases=[dict(c, output='') if c is second else c for c in cases])
        self.assertTrue(artifacts.compare(plan,topo,runtime=blank,diff=True)['ok'])
        self.assertFalse(artifacts.compare(plan,topo,runtime=blank,require_runtime=True)['ok'])
        for field, bad in [('endpoints', 0), ('endpoints','true'), ('endpoints',None), ('endpoints',True),
                           ('scope','changed'), ('total',0), ('auto_total',True), ('manual',False),
                           ('all_ok',1), ('passed',0), ('planned',0), ('cases',cases[:-1]+cases[:1])]:
            invalid = dict(complete, **{field:bad})
            self.assertFalse(artifacts.compare(plan,topo,runtime=invalid,require_runtime=True)['ok'],field)
        self.assertNotEqual(identity(plan,topo,endpoints=True),project_id)
        rows = first['output'].splitlines()
        first['output'] = '\n'.join([rows[0],rows[1],rows[2].replace('up up','down down'),rows[3]])
        second['output'] = '\n'.join([rows[0],rows[1].replace('up up','down down'),rows[2],rows[3]])
        for strict in (True, False):
            result = artifacts.compare(plan,topo,runtime=dict(cases=cases,project_id=project_id),
                                       diff=True,require_runtime=strict)
            self.assertFalse(result['ok'])
            self.assertTrue(any(d['status']=='conflict' for d in result['differences']))
