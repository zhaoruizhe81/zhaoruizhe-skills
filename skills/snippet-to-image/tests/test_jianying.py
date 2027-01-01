import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.output import Output, Page
from scripts.core.plan import make_plans


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def config(request):
    plan = next(make_plans(request))
    return plan.spec.template.configure(plan)


class JianyingScenes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = make_parser()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def scene(self, *argv):
        return config(next(read_requests(['--app', 'jy', *argv, '-o', 'unused.png'], self.parser)))

    def test_examples_and_cli_alias(self):
        jobs = manifest_requests(EXAMPLES / 'jianying.json', self.parser)
        home, editor, captions, timeline, export, audio, srt, draft = map(config, jobs)
        self.assertEqual(editor, self.scene())
        self.assertEqual(len(home['drafts']), 4)
        self.assertEqual(editor['preview'], home['drafts'][0]['image'])
        self.assertEqual(captions['selected'], 'caption3')
        self.assertEqual(timeline['selected'], 'clip3')
        self.assertEqual(export['preview'], home['drafts'][3]['image'])
        self.assertEqual(audio['panel'], 'audio')
        self.assertEqual((srt['position'], srt['subtitle']), (0, '天刚亮，我们就到了港口'))
        self.assertEqual((draft['fps'], draft['duration'], draft['selected']), (25, 12, 'title'))
        self.assertFalse(draft['preview'])

    def test_empty_and_plain_text(self):
        scene = self.scene('--text', '{}')
        self.assertEqual((scene['tracks'], scene['media'], scene['duration'], scene['preview']), ([], [], 0, ''))
        scene = self.scene('--text', r'第一句\n第二句', '--decode-escapes', '--playhead', '3', '--project', '短片')
        self.assertEqual((scene['subtitle'], scene['project'], scene['duration']), ('第二句', '短片', 6))
        self.assertEqual(scene['export']['name'], '短片')

    def test_subrip_multiline_gaps_and_exact_cut(self):
        source = self.root / '字幕.srt'
        source.write_text('1\r\n00:00:00,100 --> 00:00:00,300\r\nA\r\n字幕\r\n\r\n'
                          '2\r\n00:00:00.300 --> 00:00:01.050\r\nB\r\n', encoding='utf-8-sig')
        for t, expected in [('0', ''), ('0.2', 'A\n字幕'), ('0.3', 'B'), ('1.05', '')]:
            with self.subTest(t=t):
                self.assertEqual(self.scene(str(source), '--playhead', t)['subtitle'], expected)
        source.write_text('1\n00:00:10,000 --> 00:00:01,000\n倒序', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'SRT'):
            self.scene(str(source))

    def test_node_selection_and_position_override(self):
        chosen = self.scene('--node', 'clip2')
        self.assertEqual((chosen['position'], chosen['preview']), (7, chosen['media'][1]['image']))
        chosen = self.scene('--node', 'clip2', '--playhead', '0')
        self.assertEqual((chosen['selected'], chosen['position']), ('clip2', 0))
        self.assertEqual(chosen['preview'], chosen['media'][0]['image'])

    def test_images_come_from_explicit_local_sources(self):
        src = self.root / '帧.png'
        Image.new('RGB', (18, 32), 'blue').save(src)
        single = self.scene(str(src))
        self.assertEqual(single['ratio'], '9:16')
        still = single['preview']
        self.assertTrue(still.startswith('data:image/png;base64,'))
        scene = self.root / 'scene.json'
        scene.write_text(json.dumps(dict(media=[dict(id='sea', image=src.name)],
                                         tracks=[dict(clips=[dict(media='sea')])])), encoding='utf-8')
        self.assertEqual(self.scene(str(scene))['preview'], still)
        with self.assertRaisesRegex(ValueError, '本地'):
            self.scene('--text', json.dumps(dict(preview=str(src))))
        scene.write_text('{"preview":"https://example.org/remote.jpg"}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'local PNG'):
            self.scene(str(scene))

    def test_single_jpeg_uses_display_orientation(self):
        src = self.root / 'portrait.jpg'
        exif = Image.Exif()
        exif[274] = 6
        Image.new('RGB', (32, 18), 'red').save(src, exif=exif)
        self.assertEqual(self.scene(str(src))['ratio'], '9:16')

    def test_all_nested_assets_are_reserved_before_render(self):
        scene = self.root / 'scene.json'
        scene.write_text(json.dumps(dict(media=[dict(image='source.png')], preview='preview.png',
                                         captions=[dict(text='对白', image='caption.png')],
                                         drafts=[dict(image='cover.png')], tracks=[dict(clips=[dict(image='clip.png')])])),
                         encoding='utf-8')
        batch = self.root / 'batch.json'
        for name in ('source.png', 'preview.png', 'cover.png', 'clip.png', 'caption.png'):
            with self.subTest(name=name):
                batch.write_text(json.dumps(dict(version=2, items=[dict(text='first', output=name),
                                                                     dict(app='jy', input='scene.json', output='other.png')])),
                                 encoding='utf-8')
                out = Output()
                req = next(manifest_requests(batch, self.parser, protect=out.protect_paths))
                out.protect(req)
                with self.assertRaisesRegex(ValueError, 'overwrite'):
                    out.save(next(make_plans(req)), Page(None, lambda: self.fail('drew an unsafe output')))

    def test_invalid_scene_or_option(self):
        for args in [('--node', 'missing'), ('--panel', 'missing'), ('--view', 'home', '--playhead', '0'),
                     ('--playhead', 'nan'), ('--playhead', '-1'), ('--playhead', '31'), ('demo.mp4',),
                     ('--text', '{"tracks":[{"clips":[{"media":"missing"}]}]}'), ('--text', '{"fps":false}'),
                     ('--text', '{"media":[{"id":"test"},{"id":"test"}]}'), ('--text', '{"ratio":"9:0"}'),
                     ('--text', '{"duration":1,"captions":[{"start":0,"duration":2,"text":"abc"}]}')]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.scene(*args)
