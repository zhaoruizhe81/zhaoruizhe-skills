"""Frozen-executor challenges and optional replays of new RobotStudio captures."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import checks
from planning import load, read_plan, simulate


class Composed(unittest.TestCase):
    def test_repeated_transfer_counts_once(self):
        result = simulate(read_plan(ROOT/'examples/relay.json'))
        self.assertTrue(result['ok'])
        self.assertEqual(result['completed'], 1)
        self.assertEqual(result['events'].count([1,'Vacuum']), 2)
        waits = [e for e in result['timeline'] if e['step'].startswith('dwell.')]
        self.assertEqual([e['step'] for e in waits], ['dwell.1.pause','dwell.2.pause'])
        self.assertEqual(waits[1]['ms']-waits[0]['ms'], 500)

    def test_mixed_and_blocked(self):
        p = read_plan(ROOT/'examples/mixed.json')
        result = simulate(p)
        self.assertTrue(result['ok'])
        self.assertEqual(result['completed'], 2)
        self.assertEqual([e for e in result['events'] if e[1]=='SprayOn'], [[2,'SprayOn']])
        self.assertEqual([e[2:] for e in result['events'] if e[1]=='placed'],
                         [['left',1,'#D3D3D3'],['right',1,'#518917']])
        blocked = simulate(p, 'SprayDone')
        self.assertFalse(blocked['ok'])
        self.assertEqual(blocked['first_unmet']['piece'], 'Panel_2')


@unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'), '需要新版独立采集目录')
class NativeComposed(unittest.TestCase):
    def bundle(self, name, folder):
        plan = ROOT/'examples'/(name+'.json')
        folder = Path(os.environ['RSQ_TEST_INTEGRATION'])/folder
        p = read_plan(plan)
        candidate = folder/(p['name']+'.rspag')
        meta = checks.verify(plan, p, candidate)
        self.assertFalse(meta['legacy'])
        return p, meta, candidate, folder/'first/first.json', folder/'reopened/reopened.json'

    def test_replay_and_readback(self):
        for name, key in [('single','one'), ('variant','two'), ('dual','eight'), ('relay','relay'), ('mixed','mix')]:
            with self.subTest(name=name):
                p, meta, package, first, reopened = self.bundle(name, key)
                result = simulate(p, candidate=package)
                self.assertEqual((result['ok'], result['kind'], result['completed']), (True,'candidate',meta['parts']))
                audit = checks.diff(p,meta,first,reopened)
                self.assertTrue(audit['ok'], audit['first_unmet'])
                for mode in ('first','reopened'):
                    rows = audit[mode]['checks']
                    if name=='relay':
                        obs = rows[0]['measured']
                        self.assertEqual((obs['release_count'],obs['completed_count']), (2,1))
                        a,b = obs['transfers']
                        self.assertEqual((a['to'],b['to']), ('buffer','tray'))
                        self.assertLess(a['release_ms'], a['clear_ms'])
                        self.assertGreater(b['grip_ms']-a['clear_ms'], 900)
                    if name=='mixed':
                        self.assertEqual([r['measured']['sprayed'] for r in rows if r['expect']['expect']=='spray'], [False,True])

    def test_relay_counterexamples(self):
        p,meta,candidate,first,reopened = self.bundle('relay','relay')
        frames = load(reopened)['history']
        edges = [i for i in range(1,len(frames)) if frames[i]['signals']['Vacuum']!=frames[i-1]['signals']['Vacuum']]
        _,drop,grip,_ = edges
        for fault,reason in [('skip','取放次数'),('held','取放次数'),('swap','工件'),('early','计数')]:
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                data = load(reopened)
                h = data['history']
                if fault=='skip':
                    for f in h[:grip]:
                        f['signals']['Vacuum'] = 0
                elif fault=='held':
                    for f in h[drop:grip]:
                        f['signals']['Vacuum'] = 1
                elif fault=='swap':
                    h[grip]['id'] = 'Panel_2'
                else:
                    h[drop]['signals']['CompletedCount'] = 1
                edited = Path(tmp)/'reopened.json'
                edited.write_text(json.dumps(data),encoding='utf-8')
                audit = checks.diff(p,meta,first,edited)
                self.assertFalse(audit['ok'])
                self.assertIn(reason,audit['first_unmet']['reason'])
                output = Path(tmp)/'delivery.zip'
                self.assertFalse(checks.package(p,meta,audit,candidate,output)['ok'])
                self.assertFalse(output.exists())
