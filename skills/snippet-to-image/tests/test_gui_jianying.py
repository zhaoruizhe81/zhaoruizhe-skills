import json
import unittest
from pathlib import Path

from workspace_case import WorkspaceCase


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples' / 'jianying'


class JianyingWindows(WorkspaceCase, unittest.TestCase):
    def test_editor_selection_preview_and_playhead_share_the_cut(self):
        with self.page('--app', 'jy', '--playhead', '7', '--width', '960') as page:
            for name in ('topbar', 'library', 'player', 'preview', 'inspector', 'timeline',
                         'toolbar', 'ruler', 'tracks'):
                self.assertTrue(page.locator('#' + name).is_visible(), name)
            self.assertEqual(page.locator('.jy-media-item').count(), 5)
            self.assertEqual(page.locator('.jy-track').count(), 4)
            self.assertEqual(page.locator('.jy-clip').count(), 12)
            selected = page.locator('.selected-clip')
            self.assertIn('潮汐与沙滩.mp4', selected.inner_text())
            self.assertAlmostEqual(selected.bounding_box()['x'], page.locator('.jy-playhead').bounding_box()['x'], delta=1)
            self.assertTrue(page.evaluate('''() => document.querySelector('#preview img').src ===
                document.querySelector('.jy-media-item.current img').src'''))
            self.assertIn('00:00:07:00', page.locator('.jy-timecode').inner_text())
            self.assertEqual(page.locator('.jy-subtitle').inner_text(), '我们赶上了退潮')

    def test_captions_are_text_and_follow_playhead(self):
        label = '<img src="https://example.invalid/"> & 海岸'
        with self.page('--app', 'jianying', '--view', 'captions', '--playhead', '3',
                       '--text', '第一句\n' + label, '--frame', 'session') as page:
            self.assertEqual(page.locator('#topbar,img').count(), 0)
            self.assertEqual(page.locator('.jy-caption-row').count(), 2)
            for selector in ('.jy-caption-row.current', '.selected-clip', '#preview', '#inspector'):
                self.assertIn(label, page.locator(selector).text_content())
        with self.page('--app', 'jy', '--view', 'captions', '--frame', 'none',
                       str(EXAMPLES / 'coast.srt'), '--playhead', '2.8') as page:
            self.assertEqual(page.locator('#captions .jy-caption-row').count(), 4)
            self.assertEqual(page.locator('.jy-caption-row.current,#timeline,#player').count(), 0)

    def test_draft_has_timed_tracks_without_loading_media(self):
        with self.page('--app', 'jy', '--view', 'timeline', '--frame', 'none',
                       str(EXAMPLES / 'draft_content.json'), '--node', 'title') as page:
            self.assertEqual(page.locator('img,video,audio,#toolbar,#player').count(), 0)
            self.assertEqual(page.locator('#tracks .jy-track').count(), 3)
            self.assertIn('港口的清晨', page.locator('.selected-clip').inner_text())
            self.assertIn('清晨的港口.mp4', page.locator('#tracks').inner_text())

    def test_home_and_empty_project(self):
        with self.page('--app', 'jy', '--view', 'home', '--width', '960') as page:
            self.assertTrue(page.locator('#home #create').is_visible())
            self.assertEqual(page.locator('#drafts img').count(), 4)
            self.assertIn('沿着海岸线', page.locator('#drafts').inner_text())
        with self.page('--app', 'jy', '--text', '{}') as page:
            self.assertEqual(page.locator('.jy-clip,img,.jy-subtitle').count(), 0)
            self.assertTrue(page.locator('.jy-drop').is_visible())

    def test_standalone_export_and_portrait_aspect(self):
        scene = json.dumps({'project': '手记', 'ratio': '9:16', 'subtitle': '清晨',
                            'export': {'resolution': '4K', 'codec': 'H.265', 'fps': 60, 'audio': False}})
        with self.page('--app', 'jy', '--view', 'export', '--frame', 'session', '--text', scene) as page:
            self.assertFalse(page.locator('#timeline').count())
            settings = page.locator('#export #export-settings').inner_text()
            for value in ('手记', '4K', 'H.265', '60fps'):
                self.assertIn(value, settings)
            cover = page.locator('#cover')
            self.assertEqual(cover.inner_text(), '清晨')
            rect = cover.bounding_box()
            self.assertAlmostEqual(rect['width'] / rect['height'], 9 / 16, places=2)

    def test_region_capture_and_scale(self):
        plan = self.plan('--app', 'jy', '--view', 'editor', '--frame', 'none',
                         '--width', '960', '--scale', '2', '--region', 'preview')
        template = plan.spec.template
        image = self.gui.image(template, template.configure(plan), 2, request=plan.request)
        self.assertEqual(image.size, (1920, 1080))
