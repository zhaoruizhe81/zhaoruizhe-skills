"""增量、收敛、离线故障与任务编排的回归检查。"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from ensp_forge.cli import main
from ensp_forge.artifacts import compare
from ensp_forge.compiler.config import compile_device
from ensp_forge.compiler.startup import compile_startup
from ensp_forge.compiler.project import build
from ensp_forge.driver.acceptance import AcceptanceReport, Check, CheckResult, _eval, derive_checks, run_checks
from ensp_forge.driver.converge import converge
from ensp_forge.driver.selection import changed, identity, resume
from ensp_forge.simulation import simulate
from ensp_forge.spec.loader import load
from ensp_forge.spec.model import RouteSpec, PortSpec, LinkSpec
from ensp_forge.workflow import benchmark
from vrp_samples import ping_output


SMOKE = 'examples/smoke.json'


def cli(*args):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        code = main(list(map(str, args)))
    return code, out.getvalue()


class Operations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = load(SMOKE)

    def test_local_change_excludes_other_components(self):
        old = load('examples/compose_smoke.json')
        p = deepcopy(old)
        p.device('LabR2').telnet = True
        selected = changed(old, p, derive_checks(p))
        self.assertEqual({(c.device,c.kind) for c in selected}, {('LabR2','telnet'),('LabR2','sysname')})
        p.device('LabR1').ospf.router_id = '10.1.2.3'
        selected = changed(old, p, derive_checks(p))
        self.assertEqual({c.device for c in selected}, {'LabR1','LabR2'})
        self.assertIn('flow', {c.kind for c in selected})
        self.assertFalse({'ipv4', 'ipv6', 'dhcp'} & {c.kind for c in selected})

    def test_no_diff_and_resume_missing(self):
        project = build(self.plan, self.root/'new', offline=True)
        report = self.root/'result.json'
        args = ['accept', SMOKE, '--topo', project.topo]
        with patch('ensp_forge.driver.acceptance.ConsoleSession') as session:
            self.assertEqual(cli(*args,'--changed',SMOKE,'--json',report)[0], 6)
            session.assert_not_called()
        old = json.loads(report.read_text())
        self.assertEqual((old['scope'],old['planned'],old['total']), ('changed',8,0))
        with patch('ensp_forge.driver.acceptance.run_checks',return_value=AcceptanceReport()) as run:
            cli(*args,'--resume',report)
            self.assertEqual(len(run.call_args.args[1]),8)
            project.startup_files[0].write_bytes(b'changed')
            self.assertEqual(cli(*args,'--resume',report)[0],2)
            run.assert_called_once()

    def test_resume_rechecks_evidence_and_pairs(self):
        cmd = 'ping -c 5 192.0.2.1'
        checks = [Check('a','a',cmd), Check('b','b',cmd,'flow','deny',control='c'),
                  Check('b 对照可达','c',cmd,'control'), Check('d','d',cmd)]
        old = AcceptanceReport([CheckResult(c,True,ping_output(c.device,'192.0.2.1',n))
                                for c,n in zip(checks,[5,0,5,0])]).to_dict()
        old['project_id'] = 'id'
        todo, kept = resume(checks,old,'id')
        self.assertEqual(todo, checks[3:])
        self.assertTrue(all(r.reused for r in kept))
        old['cases'][2]['status'] = 'FAIL'
        self.assertEqual(resume(checks,old,'id')[0], checks[1:])
        old['cases'].append(old['cases'][0])
        self.assertEqual(resume(checks,old,'id')[0], checks)
        with self.assertRaises(ValueError):
            resume(checks,old,'other')

    def test_fingerprint_host_plan_and_topology(self):
        path = build(self.plan,self.root/'lab',offline=True).topo
        key = identity(self.plan,path,'localhost')
        self.assertNotEqual(key,identity(self.plan,path,'127.0.0.1'))
        self.plan.description='changed'
        self.assertNotEqual(key,identity(self.plan,path,'localhost'))
        self.plan.description=''
        path.write_bytes(path.read_bytes()+b'\n')
        self.assertNotEqual(key,identity(self.plan,path,'localhost'))

    def test_report_portable_between_directories_but_not_projects(self):
        topo = build(self.plan, self.root/'source', offline=True).topo
        report = self.root/'accepted.json'
        args = ['accept', SMOKE, '--topo', topo, '--host', 'localhost']
        with patch('ensp_forge.driver.acceptance.run_checks', return_value=AcceptanceReport()):
            cli(*args, '--json', report)
        data = json.loads(report.read_text())
        self.assertEqual(data['resume_id'], identity(self.plan, topo, 'localhost'))
        self.assertNotEqual(data['project_id'], data['resume_id'])
        moved = topo.parent.rename(self.root/'delivered') / topo.name
        self.assertEqual(data['project_id'], identity(self.plan, moved))
        moved.write_bytes(moved.read_bytes()+b'\n')
        self.assertNotEqual(data['project_id'], identity(self.plan, moved))

    def test_resume_distinguishes_vrp_headers_from_prompts(self):
        check = Check('ipv6', 'R1', 'display ipv6 interface brief', 'contains', '2001:DB8::1')
        raw = check.command+'\r\n[V200R003C00]\r\n[IPv6 Address] 2001:DB8::1\r\n<R1>\r\n<R1>'
        old = dict(AcceptanceReport([CheckResult(check, True, raw)]).to_dict(), project_id='id')
        self.assertEqual(resume([check], old, 'id')[0], [])
        old['cases'][0]['output'] = raw.replace('<R1>', '[Other]', 1)
        self.assertEqual(resume([check], old, 'id'), ([check], []))

    def test_resume_refreshes_entire_display_table(self):
        for example, device, kind in [('smoke', 'LabR1', 'ipv4'), ('switch_smoke', 'LabSW', 'acl_rule')]:
            plan = load(f'examples/{example}.json')
            topo = build(plan, self.root/example, offline=True).topo
            checks = [c for c in derive_checks(plan) if c.device == device and c.kind == kind]
            self.assertEqual(len(checks), 2)
            if kind == 'acl_rule':
                good = 'Advanced ACL 3000, 2 rules\n' + '\n'.join(checks[0].required)
                bad = good.replace('2 rules', '3 rules\nrule 1 permit ip')
            else:
                good = '\n'.join(c.expect+' up up' for c in checks)
                bad = good.replace('up up', 'down down', 1)
            good = f'{checks[0].command}\n{good}\n<{device}>'
            bad = f'{checks[0].command}\n{bad}\n<{device}>'
            base = AcceptanceReport([CheckResult(c, True, good) for c in checks]).to_dict()
            base['project_id'] = 'id'
            self.assertEqual(resume(checks, base, 'id')[0], [])
            for tail in ('', '<Wrong>', f'<Wrong>\n<{device}>', f'[Other]\n<{device}>'):
                previous = deepcopy(base)
                for row in previous['cases']:
                    row['output'] = good.replace(f'<{device}>', tail)
                self.assertEqual(resume(checks, previous, 'id'), (checks, []))
            for cause in ('missing', 'failed', 'conflict'):
                with self.subTest(kind=kind, cause=cause):
                    previous = deepcopy(base)
                    rows = previous['cases']
                    if cause == 'missing':
                        rows.pop()
                    elif cause == 'failed':
                        rows[1]['status'] = 'FAIL'
                    else:
                        rows[1]['output'] = bad
                    todo, kept = resume(checks, previous, 'id')
                    self.assertEqual((todo, kept), (checks, []))
                    with patch('ensp_forge.driver.acceptance.ConsoleSession') as session:
                        conn = session.return_value.__enter__.return_value
                        conn.read_until.return_value = bad
                        result = run_checks(topo, todo)
                        conn.send_line.assert_called_once_with(checks[0].command)
                    self.assertFalse(result.all_ok)
                    self.assertEqual(result.passed, 1)

    def test_explicit_switch_telnet_off_is_compiled_verified_and_reusable(self):
        for example, name in (('models_smoke', 'EdgeSW'), ('switch_smoke', 'LabSW')):
            plan = load(f'examples/{example}.json')
            sw = plan.device(name)
            sw.telnet = None
            self.assertNotIn('telnet', compile_device(plan, sw).text.lower())
            self.assertFalse(any(c.device == sw.name and c.kind.startswith('telnet') for c in derive_checks(plan)))
            sw.telnet = False
            for content in (compile_device(plan, sw).text, compile_startup(plan, sw).decode()):
                self.assertIn('undo telnet server enable', content)
                self.assertIn('undo telnet ipv6 server enable', content)
                self.assertNotIn('user-interface vty', content)
            topo = build(plan, self.root/sw.model, offline=True).topo
            self.assertTrue(compare(plan, topo, strict=True)['ok'])
            check, = [c for c in derive_checks(plan) if c.device == sw.name and c.kind == 'telnet_off']
            output = f'{check.command}\nTELNET IPv4 server :Disable\nTELNET IPv6 server :Disable\n<{name}>'
            report = AcceptanceReport()
            report.results.append(CheckResult(check, True, output))
            todo, kept = resume([check], dict(report.to_dict(), scope='full', project_id='test'), 'test')
            self.assertEqual((todo, len(kept)), ([], 1))

    def test_changed_proves_services_and_bindings_removed(self):
        old = load('examples/switch_smoke.json')
        plan = deepcopy(old)
        sw = plan.device('LabSW')
        sw.telnet = False
        sw.acl_applies.clear()
        sw.dhcp_enable = sw.svis[0].dhcp = False
        for global_change in (False, True):
            if global_change:
                plan.name += 'New'
            selected = changed(old, plan, derive_checks(plan))
            telnet, = [c for c in selected if c.kind == 'telnet_off']
            off = 'TELNET IPV4 server :Disable\nTELNET IPV6 server :Disable'
            self.assertTrue(_eval(telnet, f'{telnet.command}\n{off}\n<LabSW>')[0])
            for error in ('', 'TELNET IPV4 server :Disable', 'TELNET IPV6 server :Disable',
                          off.replace('6 server :Disable', '6 server :Enable')):
                self.assertFalse(_eval(telnet, f'{telnet.command}\n{error}\n<LabSW>')[0])
            removed = [c for c in selected if c.kind == 'removed']
            self.assertEqual({c.expect for c in removed}, {
                '全局 dhcp enable', 'Vlanif10 dhcp select interface',
                'GigabitEthernet0/0/1 traffic-filter inbound acl 3000'})
        template = 'display current-configuration\n#\nsysname LabSW\n#\nuser-interface vty 0 4\n set authentication password cipher SECRET\n#\n{}#\nreturn\n<LabSW>'
        clean = template.format('interface Vlanif20\n dhcp select interface\n')
        for c in removed:
            port, cmd = c.expect.split(' ', 1)
            view = '' if port == '全局' else f'interface {port}\n'
            stale = template.format(view + cmd + '\n')
            self.assertFalse(_eval(c, stale)[0])
            for invalid in (clean.split('return')[0], clean.replace('LabSW', 'Other'),
                            template.format('---- More ----\n'), template.format('traffic-filter unknown\n')):
                self.assertFalse(_eval(c, invalid)[0])
        topo = build(old, self.root/'lab', offline=True).topo
        with patch('ensp_forge.driver.acceptance.ConsoleSession') as session:
            conn = session.return_value.__enter__.return_value
            conn.read_until.return_value = clean
            result = run_checks(topo, removed)
            conn.send_line.assert_called_once_with('display current-configuration')
        self.assertTrue(result.all_ok)
        self.assertNotIn('SECRET', json.dumps(result.to_dict()))
        previous = dict(result.to_dict(), project_id='id', scope='changed', removal_total=3)
        for cases in (previous['cases'], []):
            with self.assertRaisesRegex(ValueError, '--changed'):
                resume(derive_checks(plan), dict(previous, cases=cases), 'id')

    def test_removed_router_bindings_are_scoped_and_normalized(self):
        old = load('examples/a1_chain_restaurant.json')
        plan = deepcopy(old)
        router = plan.device('HQ-AR1')
        router.nat.clear()
        router.ospf = None
        router.ipv6_acl_applies.clear()
        router.ipv6_acls.clear()
        checks = [c for c in changed(old, plan, derive_checks(plan)) if c.kind == 'removed']
        self.assertEqual(len(checks), 5)
        for c in checks:
            port, cmd = c.expect.split(' ', 1)
            header = '' if port == '全局' else 'interface ' + port.replace('GigabitEthernet', 'GE') + '\n'
            if cmd == 'ospf 1':
                cmd += ' router-id 1.1.1.1'
            cmd = cmd.replace('ipv6 acl ', 'acl ipv6 ')
            config = 'display current-configuration\n#\nsysname HQ-AR1\n#\n{}#\nreturn\n<HQ-AR1>'
            self.assertTrue(_eval(c, config.format(''))[0], c.expect)
            self.assertFalse(_eval(c, config.format(header + cmd + '\n'))[0], c.expect)

    def test_accept_detects_plan_edits_before_publish(self):
        topo = build(self.plan, self.root/'lab', offline=True).topo
        current, old, report = (self.root/n for n in ('new.json','old.json','report.json'))
        original = Path(SMOKE).read_text()
        for source in (current, old):
            for missing in (True, False):
                current.write_text(original)
                old.write_text(original)
                def edit(*args, **kwargs):
                    if missing:
                        source.unlink()
                    else:
                        data = json.loads(original)
                        data['devices'][0]['telnet'] = True
                        source.write_text(json.dumps(data))
                    return AcceptanceReport()
                extra = ['--changed', old] if source == old else []
                with patch('ensp_forge.driver.acceptance.run_checks', side_effect=edit) as run:
                    code, text = cli('accept',current,'--topo',topo,'--json',report,*extra)
                    run.assert_called_once()
                self.assertEqual(code, 2, text)
                self.assertFalse(report.exists())

    def test_converge_rejects_other_vrp_device(self):
        plan = load('examples/models_smoke.json')
        topo = build(plan, self.root/'models', offline=True).topo
        with patch('ensp_forge.driver.converge.ConsoleSession') as sessions:
            conn = sessions.return_value.__enter__.return_value
            conn.prompt.return_value = '<WrongDevice>'
            conn.read_until.return_value = 'VRP (R) software, Version 5.130\n<WrongDevice>'
            report = converge(plan, topo, wait=0)
            conn.send_line.assert_not_called()
        self.assertFalse(report['ok'])
        self.assertEqual(len(report['pending']), 6)
        self.assertTrue(all('WrongDevice' in d['reason'] for d in report['devices']))

    def test_converge_requires_same_round(self):
        path = build(self.plan,self.root/'lab',offline=True).topo
        clock = [0]
        def sleep(seconds):
            clock[0] += seconds
        class Session:
            def __init__(self,cfg):
                self.n = cfg.port-1999
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def prompt(self): return f'<LabR{self.n}>'
            def send_line(self,cmd): self.cmd = cmd
            def read_until(self,*args,**kwargs):
                if self.cmd == 'display version':
                    return 'display version\nVRP (R) software, Version 5.130\n'+self.prompt()
                me = '.'.join([str(self.n)]*4)
                peer = '.'.join([str(3-self.n)]*4)
                state = '2-Way' if clock[0]+1 == self.n else 'Full'
                return f'{self.cmd}\nOSPF Process 1 with Router ID {me}\n0.0.0.0 GigabitEthernet0/0/0 {peer} {state}\n'+self.prompt()
        with patch('ensp_forge.driver.converge.ConsoleSession', Session), patch('time.monotonic',lambda:clock[0]), patch('time.sleep',sleep):
            report = converge(self.plan,path,wait=0)
            self.assertEqual(report['pending'],['LabR1/ospf'])
            self.assertEqual(report['rounds'],1)
            report = converge(self.plan,path,wait=10,interval=1)
            self.assertEqual((report['ok'],report['seconds'],report['rounds']),(True,2,3))
            self.assertEqual(len(benchmark(report)['commands']),12)
            clock[0] = 0
            self.assertFalse(converge(self.plan,path,wait=1,interval=1)['ok'])

    def test_run_preflight_and_dry_benchmark(self):
        ok, bad = self.root/'ok', self.root/'bad'
        self.assertEqual(cli('run',SMOKE,'-o',ok,'--dry-run')[0],0)
        self.assertTrue((ok/'project.zip').is_file())
        self.assertEqual(cli('run',SMOKE,'-o',ok,'--dry-run')[0],2)
        data = json.loads(cli('benchmark','--report',ok/'run.json')[1])
        self.assertEqual([s['stage'] for s in data['stages']],['preflight','build','verify','package'])
        self.assertEqual(data['commands'],[])
        self.assertEqual(cli('run',SMOKE,'-o',bad)[0],2)
        log = json.loads((bad/'run.json').read_text())
        self.assertFalse(log['ok'])
        self.assertIn('error',log['stages'][-1])
        self.assertEqual(cli('benchmark',SMOKE)[0],0)
        self.assertEqual(benchmark({'timings':[], 'seconds':0.005})['commands'], [])
        self.assertEqual(cli('run',SMOKE,'-o',self.root/'early','--wait','nan','--dry-run')[0],2)

    def test_evidence_preflights_whole_batch(self):
        path = self.root/'tasks.json'
        task = dict(name='PC1',x=1,y=2,target='10.1.1.1')
        path.write_text(json.dumps([task,dict(task,target='1.2.3.4{ENTER}')]))
        out = self.root/'shots'
        with patch('ensp_forge.workflow._powershell') as start:
            self.assertEqual(cli('evidence',path,'-o',out)[0],2)
            self.assertFalse(out.exists())
            path.write_text(json.dumps([task]))
            self.assertEqual(cli('evidence',path,'-o',out,'--dry-run')[0],0)
            start.assert_not_called()
            self.assertEqual(json.loads((out/'index.json').read_text())['cases'][0]['status'],'PLANNED')

    def test_failure_uses_backup_and_preserves_input(self):
        p = self.plan
        a,b,_ = p.devices
        port = 'GigabitEthernet0/0/2'
        a.ports.append(PortSpec(port,'routed',ip='10.80.0.1/30'))
        b.ports.append(PortSpec(port,'routed',ip='10.80.0.2/30'))
        p.links.append(LinkSpec(a.name,port,b.name,port))
        b.routes = [RouteSpec('10.77.1.0/24','10.80.0.1',preference=80)]
        original = deepcopy(p)
        for failure in ['link:LabR1:GigabitEthernet0/0/0','route:LabR2:10.77.1.0/24:10.77.0.1']:
            result = simulate(p,source='LabR2',destination='LabPC',failures=[failure])
            self.assertTrue(result['ok'],result['flows'])
            self.assertTrue(result['flows'][0]['rerouted'])
            self.assertEqual(result['flows'][0]['forward'][0]['next_hop'],'10.80.0.1')
        self.assertEqual(p,original)
        for dev in ('LabR2','LabPC','LabR1'):
            self.assertFalse(simulate(p,source='LabR2',destination='LabPC',failures=['device:'+dev])['ok'])
        self.assertEqual(cli('simulate',SMOKE,'--from','LabR2','--to','LabPC','--failure','device:LabR2')[0],9)
        self.assertEqual(cli('simulate',SMOKE,'--failure','device:unknown')[0],2)
