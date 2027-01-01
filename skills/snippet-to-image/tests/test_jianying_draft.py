import json
import unittest
from unittest.mock import patch

from gui.jianying.draft import from_draft


def segment(material, start=0, duration=1_000_000, **fields):
    return dict(material_id=material, target_timerange=dict(start=start, duration=duration), **fields)


class JianyingDraft(unittest.TestCase):
    def test_timeline_preserves_placement_names_and_subtitles(self):
        content = json.dumps(dict(text='清晨\n七点', styles=[dict(font={'path': '/private/font.ttf'})]))
        draft = dict(name='晨光', fps=29.97, canvas_config=dict(width=1080, height=1920, ratio='original'),
                     materials=dict(videos=[dict(id='v', material_name='日出.mp4', duration=8_000_000)],
                                    audios=[dict(id='a', name='风声')], texts=[dict(id='t', content=content)],
                                    effects=[dict(id='e', name='柔光')]),
                     tracks=[dict(type='video', name='主轨', locked=True, segments=[
                         segment('v', 1_250_000, 2_000_001, id='cut', name='开场',
                                 source_timerange=dict(start=500_000, duration=4_000_000),
                                 clip=dict(scale=dict(x=1.25, y=1.25), alpha=0.7))]),
                         dict(type='audio', muted=True, segments=[segment('a', volume=0, clip=None)]),
                         dict(type='text', segments=[segment('t')]),
                         dict(type='effect', segments=[segment('e')])])
        scene = from_draft(draft)
        self.assertEqual((scene['project'], scene['fps'], scene['ratio'], scene['duration']),
                         ('晨光', 29.97, '9:16', 3.250001))
        self.assertEqual(scene['media'], [dict(id='v', kind='video', name='日出.mp4', duration=8),
                                          dict(id='a', kind='audio', name='风声')])
        video, audio, text, effect = scene['tracks']
        self.assertEqual([t['kind'] for t in scene['tracks']], ['video', 'audio', 'text', 'effect'])
        self.assertEqual((video['name'], video['locked'], audio['muted']), ('主轨', True, True))
        self.assertEqual(video['clips'], [dict(id='cut', name='开场', start=1.25, duration=2.000001,
                                                media='v', scale=125, opacity=70)])
        self.assertEqual(audio['clips'][0]['volume'], 0)
        self.assertEqual(text['clips'][0]['text'], '清晨\n七点')
        self.assertEqual(effect['clips'][0]['name'], '柔光')
        self.assertNotIn('media', effect['clips'][0])
        self.assertNotIn('private', json.dumps(scene))

    def test_paths_only_supply_filenames_and_input_is_unchanged(self):
        draft = dict(materials=dict(videos=[dict(id=0, type='photo', path=r'C:\private\云.jpg',
                                                 thumbnail='/private/cover.jpg'),
                                            dict(path='https://private/c/movie.mp4?key=private'),
                                            dict(id='/private/card.png', material_name=r'C:\private\标题.PNG')],
                                    audios=[dict(path='/private/rain.wav')]),
                     tracks=[dict(type='video', segments=[segment(0), segment('/private/card.png', 1_000_000)])])
        before = json.dumps(draft)
        with patch('builtins.open', side_effect=AssertionError), patch('io.open', side_effect=AssertionError), \
                patch('socket.socket', side_effect=AssertionError):
            scene = from_draft(draft)
        self.assertEqual(json.dumps(draft), before)
        self.assertNotIn('private', json.dumps(scene))
        self.assertEqual([m['name'] for m in scene['media']], ['云.jpg', 'movie.mp4', '标题.PNG', 'rain.wav'])
        self.assertEqual([m['kind'] for m in scene['media']], ['image', 'video', 'image', 'audio'])
        self.assertEqual([c['media'] for c in scene['tracks'][0]['clips']], ['0', scene['media'][2]['id']])

    def test_missing_media_and_colliding_clip_ids(self):
        draft = dict(duration=10_000_000, canvas_config=dict(ratio='4:3'),
                     materials=dict(audios=[dict(id='a')]), tracks=[dict(type='audio', segments=[
                         segment('a', id='a', volume=3), segment('gone', 1_000_000, id='a', name='录音'),
                         segment('gone', 2_000_000)])])
        scene = from_draft(draft)
        self.assertEqual(scene, from_draft(draft))
        self.assertEqual((scene['duration'], scene['ratio']), (10, '4:3'))
        clips = scene['tracks'][0]['clips']
        self.assertEqual(clips[0]['volume'], 200)
        self.assertEqual(clips[1]['name'], '录音')
        self.assertNotIn('media', clips[1])
        self.assertTrue(clips[2]['name'])
        ids = [row['id'] for row in scene['media'] + clips]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(isinstance(key, str) and key for key in ids))

    def test_empty_draft(self):
        scene = from_draft(dict(materials={}, tracks=[], duration=0))
        self.assertEqual(scene, from_draft({}))
        self.assertEqual((scene['media'], scene['tracks']), ([], []))

    def test_invalid_shapes_and_extremes_have_field_errors(self):
        for draft, field in [([], 'draft_content'), (dict(materials=[]), 'materials'),
                             (dict(materials=dict(videos=[None])), 'videos'),
                             (dict(materials=dict(texts=[dict(content=dict(text=[]))])), 'content'),
                             (dict(tracks={}), 'tracks'), (dict(tracks=[dict(segments={})]), 'segments'),
                             (dict(tracks=[{}] * 1000), 'tracks'), (dict(fps=float('nan')), 'fps'),
                             (dict(duration=10**500), 'duration'), (dict(canvas_config=dict(width=-1)), 'width')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                from_draft(draft)
        for clip, field in [(dict(target_timerange=[]), 'target_timerange'), (segment('v', -1), 'start'),
                            (segment('v', duration=0), 'duration'), (segment('v', volume=True), 'volume'),
                            (segment('v', clip=dict(alpha=float('inf'))), 'alpha')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                from_draft(dict(tracks=[dict(segments=[clip])]))
