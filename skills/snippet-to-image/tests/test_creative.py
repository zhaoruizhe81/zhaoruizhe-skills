import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans


class Creative(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.parser = make_parser()

    def plan(self, *args):
        req = next(read_requests([*args, '--output', 'unused.png'], self.parser))
        return next(make_plans(req))

    def config(self, preset, data=None, *args):
        if data is not None:
            path = self.dir / '场景.json'
            path.write_text(json.dumps(data), encoding='utf-8')
            args = (*args, '--input', str(path))
        plan = self.plan('--app', preset, *args)
        return plan.spec.template.configure(plan)

    def test_defaults_and_text(self):
        for preset, view, size in [('doubao', 'chat', 16), ('jimeng', 'image', 14), ('haimian', 'custom', 14)]:
            c = self.config(preset)
            self.assertEqual((c['view'], c['frame'], c['width'], c['fontSize']), (view, 'workspace', 1440, size))
        self.assertEqual(self.config('doubao', None, '--text', r'C:\temp')['messages'][0]['text'], r'C:\temp')
        self.assertEqual(self.config('jimeng', None, '--text', '海面')['prompt'], '海面')
        self.assertEqual(self.config('haimian', None, '--text', r'风\n月', '--decode-escapes')['lyrics'], '风\n月')
        self.assertEqual(self.config('haimian', None, '--view', 'agent', '--text', '旅行')['prompt'], '旅行')

    def test_markdown_and_attachments(self):
        data = {'messages': [{'role':'user', 'files':['成绩单.xlsx'], 'text':'**A**'},
                             {'role':'assistant', 'text':'**B**\n\n<script>1</script>'}]}
        user, assistant = self.config('doubao', data)['messages']
        self.assertEqual(user['nodes'], [])
        self.assertEqual(assistant['nodes'][0]['children'][0]['tag'], 'strong')
        self.assertEqual(assistant['nodes'][1]['children'], ['<script>1</script>'])
        self.assertEqual(user['files'], ['成绩单.xlsx'])

    def test_assistant_modes(self):
        for app in ('deepseek', 'kimi', 'coze'):
            c = self.config(app, None, '--text', '看展路线')
            self.assertEqual((c['view'], c['messages'][0]['text'], c['fontSize']), ('chat', '看展路线', 16))
        for app in ('deepseek', 'kimi'):
            self.assertEqual(self.config(app)['appearance'], 'dark')
            self.assertEqual(self.config(app, {'appearance':'light'})['appearance'], 'light')
        self.assertTrue(self.config('deepseek')['search'])
        self.assertEqual(self.config('coze', None, '--view','agent','--text','导览员')['persona'], '导览员')
        for app, bad in [('deepseek', {'deep_think': 1}), ('kimi', {'appearance':'auto'}),
                         ('kimi', {'search':True}), ('coze', {'appearance':'dark'})]:
            with self.subTest(app=app, bad=bad), self.assertRaises(ValueError):
                self.config(app, bad)

    def test_coze_app_switch_in_batch(self):
        manifest = self.dir / 'manifest.json'
        manifest.write_text(json.dumps({'version':2,'defaults':{'preset':'haimian','view':'agent'},
            'items':[{'preset':'coze','text':'讲解员','output':'chat.png'},
                     {'preset':'coze','view':'workflow','text':'讲解','output':'flow.png'}]}))
        configs = [p.spec.template.configure(p) for req in manifest_requests(manifest, self.parser)
                   for p in make_plans(req)]
        self.assertEqual([c['view'] for c in configs], ['chat', 'workflow'])
        self.assertEqual(configs[1]['title'], '讲解')
        self.assertEqual(configs[1]['edges'], [['start', 'end']])

    def test_coze_flow_order_and_explicit_empty_edges(self):
        nodes = [{'id':i} for i in 'cabd']
        def flow(**fields):
            return self.config('coze', dict(nodes=nodes, **fields), '--view', 'workflow')
        self.assertEqual(flow()['edges'], [['c','a'],['a','b'],['b','d']])
        self.assertEqual([n['column'] for n in flow(edges=[])['nodes']], [0]*4)
        c = flow(edges=[['a','b','左'],['a','c','右'],['c','d'],['b','d']], trial={'error':'缺少参数'})
        self.assertEqual([n['column'] for n in c['nodes']], [1,0,1,2])
        self.assertEqual(c['trial']['error'], '缺少参数')
        self.assertIsNone(flow()['trial'])

    def test_coze_invalid_fields_and_connections(self):
        for data in [{'nodes':[]}, {'nodes':[{'id':'a'},{'id':'a'}]}, {'selected':'missing'},
                     {'edges':[['start','missing']]}, {'edges':[['start','end',1]]},
                     {'edges':[['start','end'],['end','start']]}, {'nodes':[{'id':'a','type':'fake'}]},
                     {'trial':{'inputs':{'name':1}}}, {'trial':{'output':'1','error':'2'}}]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.config('coze', data, '--view','workflow')
        for data in [{'plugins':[{}]}, {'avatar':'https://example.invalid/photo.png'}, {'skills':[]}]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.config('coze', data, '--view','agent')

    def test_mixed_media_and_relative_images_in_batch(self):
        sub = self.dir / 'assets'
        sub.mkdir()
        for name in ['a.png', 'b.JPG']:
            Image.new('RGB', (2, 4), 'teal').save(sub / name)
        data = {'records':[{'images':['a.png']}, {'kind':'video', 'images':['b.JPG'], 'references':['a.png']}]}
        (sub / 'data.json').write_text(json.dumps(data), encoding='utf-8')
        manifest = self.dir / 'manifest.json'
        manifest.write_text(json.dumps({'version':2,'defaults':{'preset':'jupyter','cells':'1','lexer':'java'},
                                        'items':[{'preset':'jimeng','input':'assets/data.json','output':'out.png'}]}))
        req = next(manifest_requests(manifest, self.parser))
        self.assertIsNone(req.lexer)
        self.assertIsNone(req.cells)
        plan = next(make_plans(req))
        first, second = plan.spec.template.configure(plan)['records']
        self.assertEqual(first['images'], second['references'])
        self.assertTrue(second['images'][0].startswith('data:image/jpeg;base64,'))
        self.assertEqual((first['ratio'], second['ratio']), ('1:1', '16:9'))

    def test_platform_chats_and_citations(self):
        for app, appearance in [('qwen', 'light'), ('yuanbao', 'dark')]:
            c = self.config(app, {'deep_think':True, 'messages':[{'role':'user','files':['附件.pdf']}]})
            self.assertEqual(c['appearance'], appearance)
            self.assertTrue(c['deep_think'])
            self.assertEqual(c['messages'][0]['files'], ['附件.pdf'])
        message = {'role':'assistant', 'text':'来源', 'sources':[{'title':'手册','url':'https://example.invalid'}]}
        c = self.config('yuanbao', {'messages':[message], 'search':False})
        self.assertFalse(c['search'])
        self.assertEqual(c['messages'][0]['sources'][0]['title'], '手册')
        with self.assertRaisesRegex(ValueError, 'sources'):
            self.config('qwen', {'messages':[message]})
        for change in [{'role':'user'}, {'sources':[{}]}, {'sources':['a']}, {'sources':[{'title':2}]}]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'sources'):
                self.config('yuanbao', {'messages':[message | change]})

    def test_agents_and_knowledge_file_labels(self):
        for app in ('wenxin', 'xinghuo'):
            c = self.config(app, None, '--view','agent','--text','欢迎咨询')
            self.assertEqual(c['opening'], '欢迎咨询')
            with self.assertRaisesRegex(ValueError, 'knowledge'):
                self.config(app, {'knowledge':[{}]}, '--view', 'agent')
        c = self.config('xinghuo', {'documents':[{'name':'项目.docx'}]}, '--view', 'knowledge')
        self.assertEqual(c['documents'][0]['type'], 'DOCX')
        for doc in [{'name':' '}, {'name':'x', 'size':42}, 'x']:
            with self.subTest(doc=doc), self.assertRaisesRegex(ValueError, 'documents'):
                self.config('xinghuo', {'documents':[doc]}, '--view','knowledge')

    def test_bailian_has_its_own_node_types_and_config(self):
        node = {'id':'parse','type':'document','config':{'文件':'input.docx'}}
        c = self.config('bailian', {'nodes':[node], 'selected':'parse'})
        self.assertEqual((c['view'], c['nodes'][0]['title']), ('workflow', '文档解析'))
        self.assertEqual(c['nodes'][0]['config'], node['config'])
        for values in [{'数量':1}, {'':'选项'}, []]:
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, 'config'):
                self.config('bailian', {'nodes':[node | {'config':values}]})
        with self.assertRaisesRegex(ValueError, 'config'):
            self.config('coze', {'nodes':[node]}, '--view', 'workflow')

    def test_studio_modes_are_per_record(self):
        Image.new('RGB', (10, 6), 'teal').save(self.dir / 'first.png')
        for app, default in [('kling', 'video'), ('wanxiang', 'image')]:
            c = self.config(app, {'images':['first.png'], 'records':[
                {'kind':'video','prompt':'海风'}, {'kind':'video','references':['first.png'],'status':'排队中'},
                {'kind':'image','images':['first.png']}]})
            self.assertEqual(c['view'], default)
            self.assertEqual(c['mode'], '图生视频' if default == 'video' else '图生图')
            self.assertEqual([r['mode'] for r in c['records']], ['文生视频','图生视频','文生图'])
        with self.assertRaisesRegex(ValueError, 'kind'):
            self.config('wenxin', {'records':[{'kind':'video','prompt':'灯塔'}]}, '--view','image')

    def test_music_state(self):
        c = self.config('haimian', {'songs':[{'title':'山海','liked':True}], 'active':1, 'voice':'女声'})
        self.assertEqual((c['active'], c['songs'][0]['duration'], c['songs'][0]['cover']), (1, '', ''))
        self.assertTrue(c['songs'][0]['liked'])
        self.assertTrue(self.config('haimian', {'instrumental':True}, '--view', 'agent')['instrumental'])

    def test_bad_data_and_unavailable_views(self):
        for preset, data in [('haimian', {'songs':['A']}), ('haimian', {'active':1}),
                             ('haimian', {'active':False}), ('haimian', {'tags':[10]}),
                             ('doubao', {'messages':[{'role':'system','text':'A'}]}),
                             ('doubao', {'messages':[{'role':'user'}]}), ('doubao', {'history':'A'}),
                             ('jimeng', {'records':[None]}), ('jimeng', {'ratio':'1:0'}),
                             ('jimeng', {'records':[{'kind':'video','images':['a.jpg','b.jpg']}]}),
                             ('jimeng', {'count':-1}), ('jimeng', {'typo':True})]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.config(preset, data)
        for args in [('--ansi',), ('--os','windows'), ('--ui-os','linux'), ('--width','479'),
                     ('--sql-file','no.sql'), ('--view','agent'), ('--lexer','json'), ('--command','date')]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.config('doubao', None, *args)

    def test_invalid_media(self):
        (self.dir / 'fake.png').write_bytes(b'<svg/>')
        for ref in ['https://example.invalid/a.jpg', '//network/a.png', 'file:///a.jpg', 'a.svg',
                    'a.png', 'fake.png', 'data:image/png;base64,AA==']:
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, 'songs.*cover'):
                self.config('haimian', {'songs':[{'title':'A','cover':ref}]})
