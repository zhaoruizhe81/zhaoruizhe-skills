import copy
import json
import tempfile
import unittest
from pathlib import Path

from scripts.pbip.extend import extend
from scripts.pbip.inspection import inspect_structure
from scripts.pbip.project import build, w
from scripts.pbip.validation import validate


ROOT = Path(__file__).resolve().parents[1] / 'references/retail'


class Advanced(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.spec = json.loads((ROOT / 'advanced.json').read_bytes())
        self.visuals = {v['name']:v for v in self.spec['pages'][0]['visuals']}

    def test_reject_forecast(self):
        spec = json.loads((ROOT / 'forecast.json').read_bytes())
        self.assertEqual(validate(spec), ([], []))
        for patch in [{'xAxis':{'type':'categorical'}}, {'y2_field':'History[Net]'},
                      *[{'forecast':{'length':6, **opts}} for opts in (
                          {'length':0}, {'ignoreLast':-1}, {'confidence':95}, {'unit':'month'}, {'series':'bad'})]]:
            with self.subTest(patch=patch):
                bad = copy.deepcopy(spec)
                bad['pages'][0]['visuals'][0].update(patch)
                self.assertTrue(validate(bad)[0])

    def test_neighbor_mismatch(self):
        build(self.spec, self.root)
        project = self.root/'RetailAdvanced.pbip'
        self.assertFalse(inspect_structure(project, ROOT/'advanced.json')['errors'])
        path = self.root/'RetailAdvanced.Report/definition/pages/thresholds/visuals/course/visual.json'
        node = json.loads(path.read_bytes())
        rule = node['visual']['objects']['values'][0]
        self.assertEqual(rule['selector']['metadata'], 'Rates.Ratio')
        self.assertEqual(set(rule['properties']), {'backColor', 'fontColor'})
        rule['selector']['metadata'] = 'Rates.Actual'
        w(path, node)
        self.assertIn('metadata', str(inspect_structure(project, ROOT/'advanced.json')['errors']))

    def test_invalid_roles(self):
        for name, patch in [('lab',{'conditionalFormats':[{'target':'Rates.Ratio','background':'Rates[id]'}]}),
                            ('levels',{'expandRows':2}), ('dual',{'secondaryAxis':{'start':0}}),
                            ('dual',{'lineStyles':{'wrong':'dashed'}}), ('dual',{'sortBy':{'field':'unknown','direction':'Ascending'}})]:
            with self.subTest(patch=patch):
                vis = self.visuals[name]
                before = vis.copy()
                vis.update(patch)
                self.assertTrue(validate(self.spec)[0])
                vis.clear()
                vis.update(before)
        self.spec['tables'][0]['measures'][-1]['rank']['measure'] = 'Rates[absent]'
        self.assertIn('rank.measure', str(validate(self.spec)[0]))

    def test_append_and_cancellation(self):
        build(self.spec, self.root)
        base = self.root/'RetailAdvanced.pbip'
        folder = self.root/'RetailAdvanced.SemanticModel/definition'
        manual = folder/'expressions.tmdl'
        w(manual, 'expression Path = "hidden"')
        model = folder/'model.tmdl'
        table = folder/'tables/Rates.tmdl'
        table.write_bytes(table.read_bytes().replace(b'column id', b'column id\n\t\tisHidden'))
        spec = {'tables':[{'name':'Rates','measures':[{'name':'New','dax':'1'}]},
                          {'name':'Groups','columns':[{'name':'id','isKey':True}],'rows':[{'id':'East'},{'id':'West'}]}],
                'relationships':[{'name':'group_key','from':{'table':'Rates','column':'group'},
                                  'to':{'table':'Groups','column':'id'},'inactive':True}],
                'requireRelationships':['group_key']}
        file = self.root/'delta.json'
        dest = self.root/'copy'
        for error in ['同名冲突','重复','缺少必需关系']:
            bad = copy.deepcopy(spec)
            if error == '同名冲突': bad['tables'][0]['measures'][0]['name'] = 'Actual'
            if error == '重复': bad['tables'][1]['rows'][1]['id'] = 'East'
            if error == '缺少必需关系': bad['relationships'] = []
            w(file, bad)
            with self.assertRaisesRegex(ValueError, error):
                extend(base,file,dest)
            self.assertFalse(dest.exists())
        w(file,spec)
        planned = extend(base,file)
        self.assertEqual(extend(base,file,dest)['changed'], planned['changed'])
        self.assertEqual(extend(dest/base.name,file)['changed'], [])
        self.assertEqual((dest/manual.relative_to(self.root)).read_bytes(), manual.read_bytes())
        self.assertTrue((dest/table.relative_to(self.root)).read_bytes().startswith(table.read_bytes()))
        self.assertNotIn('group_key',model.read_text())
        self.assertIn('isActive: false',(dest/model.relative_to(self.root)).read_text())
        w(dest/manual.relative_to(self.root), 'changed')
        with self.assertRaisesRegex(ValueError,'手工修改'):
            extend(dest/base.name,file)
