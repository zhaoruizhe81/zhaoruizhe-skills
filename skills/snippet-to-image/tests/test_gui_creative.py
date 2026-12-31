import json
import tempfile
from pathlib import Path


class CreativeGuiMixin:
    def test_creative_doubao(self):
        with self.scene('doubao', 'chat') as page:
            self.assertEqual(page.locator('.message.user').count(), 2)
            self.assertEqual(page.locator('.assistant .markdown strong').count(), 3)
            self.assertEqual(page.locator('.user img').count(), 2)
            self.assertEqual(page.locator('.action').count(), 14)
            self.assertEqual(page.locator('.bubble').first.evaluate('el=>getComputedStyle(el).borderRadius'), '12px')
        with self.page('--preset', 'doubao', '--frame', 'session') as page:
            self.assertIn('有什么我能帮你的', page.locator('.greeting').inner_text())
            self.assertTrue(page.locator('.composer').is_visible())

    def test_platform_thinking_and_references(self):
        with self.scene('qwen', '../platforms/brief') as page:
            self.assertEqual(page.locator('.think-tool').get_attribute('aria-checked'), 'true')
            self.assertIn('策展手记.pdf', page.locator('.attachment').inner_text())
            self.assertEqual(page.locator('.assistant li').count(), 3)
            self.assertIn('展签', page.locator('.thought-body').inner_text())
        with self.scene('yuanbao','../platforms/research','--width','480') as page:
            self.assertEqual(page.locator('.search-tool').get_attribute('aria-checked'), 'true')
            self.assertEqual(page.locator('.source-card').count(), 2)
            self.assertIn('www.w3.org', page.locator('.source-card').first.inner_text())
            self.assertFalse(page.locator('.sources a').count())

    def test_platform_agents_and_library(self):
        for app, data, name in [('wenxin','copywriter','展览文案编辑'),('xinghuo','librarian','海岸展览小助手')]:
            with self.subTest(app=app), self.scene(app, '../platforms/'+data, '--view','agent') as page:
                self.assertEqual(page.locator('.agent-name').inner_text(), name)
                self.assertTrue(page.locator('.assistant strong').count())
                self.assertTrue(page.locator('img').count())
        with self.scene('xinghuo','../platforms/library','--view','knowledge','--width','480') as page:
            self.assertEqual(page.locator('.file-row .status.success').count(), 5)
            self.assertIn('讲解场次.xlsx', page.locator('.library').inner_text())
        with self.scene('wenxin','posters','--view','image','--frame','none') as page:
            self.assertEqual(page.locator('.gallery img').count(), 4)

    def test_platform_workflow_configuration_and_trial(self):
        with self.scene('bailian','../platforms/config') as page:
            self.assertEqual(page.locator('.node.selected').get_attribute('data-id'), 'guide')
            self.assertIn('通义千问-Max',page.locator('.panel').inner_text())
            self.assertIn('${sys.query}',page.locator('.panel').inner_text())
            self.assertFalse(page.locator('.trial').count())
        for width, frame in [(480,'none'), (1680,'workspace')]:
            with self.scene('bailian','../platforms/trial','--width',str(width),'--frame',frame) as page:
                self.assertEqual(page.locator('.lines circle').count(), 10)
                self.assertEqual(page.locator('.node').count(), 5)
                self.assertTrue(page.locator('.node').evaluate_all('''nodes => {
                    const area = document.querySelector('.canvas').getBoundingClientRect();
                    const boxes = nodes.map(n => n.getBoundingClientRect());
                    return boxes.every((a, i) => a.left >= area.left && a.right <= area.right &&
                        a.top >= area.top && a.bottom <= area.bottom && boxes.every((b, j) => i === j ||
                        a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top));
                }'''))
                if frame == 'none':
                    self.assertFalse(page.locator('.panel').count())
                else:
                    self.assertEqual(page.locator('.trial .step').count(), 4)
                    self.assertIn('14:00',page.locator('.trial .final').inner_text())

    def test_platform_creation_history(self):
        for app in ('wanxiang','kling'):
            with self.subTest(app=app), self.scene(app,'posters','--view','image','--width','480') as page:
                self.assertEqual(page.locator('.image-grid img').count(), 4)
                self.assertIn('文生图',page.locator('.record').inner_text())
            with self.scene(app,'../platforms/motion','--view','video','--frame','none') as page:
                self.assertFalse(page.locator('.composer, video, audio').count())
                self.assertEqual(page.locator('.video-preview img').count(), 2)
                self.assertIn('文生视频',page.locator('.record').first.inner_text())
                self.assertIn('图生视频',page.locator('.record').last.inner_text())
                self.assertEqual(page.locator('.references img').count(), 1)

    def test_assistant_deepseek(self):
        with self.scene('deepseek', '../assistants/analysis') as page:
            self.assertEqual(page.locator('.message.assistant').count(), 2)
            self.assertEqual(page.locator('td').count(), 12)
            self.assertIn('预约人数', page.locator('.thinking').inner_text())
            self.assertTrue(page.locator('.think-tool.active').is_visible())
            self.assertFalse(page.locator('.globe-tool.active').count())
        with self.page('--preset','deepseek','--frame','session') as page:
            self.assertTrue(page.locator('.greeting').is_visible())
            self.assertFalse(page.locator('.sidebar').count())

    def test_assistant_shared_transcript(self):
        for app in ('deepseek','kimi','coze'):
            with self.subTest(app=app), self.scene(app,'chat','--width','480','--frame','none') as page:
                self.assertEqual(page.locator('.user img').count(), 2)
                self.assertEqual(page.locator('.assistant strong').count(), 3)
                self.assertFalse(page.locator('.sidebar, .cz-sidebar, .composer, .cz-composer').count())
        with self.page('--preset','kimi','--text','<iframe>') as page:
            self.assertEqual(page.locator('.bubble').inner_text(), '<iframe>')
            self.assertEqual(page.locator('#workspace').get_attribute('data-appearance'), 'dark')

    def test_assistant_agent_and_preview(self):
        for frame in ('workspace','session'):
            with self.scene('coze','../assistants/guide','--view','agent','--frame',frame) as page:
                self.assertTrue(page.locator('.cz-preview').is_visible())
                self.assertEqual(page.locator('.cz-message').count(), 2)
                self.assertEqual(page.locator('.cz-settings').count(), int(frame == 'workspace'))
                if frame == 'workspace':
                    self.assertIn('visit_route',page.locator('.cz-persona').inner_text())

    def test_assistant_workflow_branches(self):
        for width in (480, 1440):
            with self.scene('coze','../assistants/route','--view','workflow','--width',str(width)) as page:
                self.assertEqual(page.locator('.wf-node').count(), 6)
                self.assertEqual(page.locator('.wf-links circle').count(), 12)
                self.assertEqual(page.locator('.wf-selected').get_attribute('data-id'), 'router')
                self.assertEqual(page.locator('.wf-edge-label').all_text_contents(), ['路线','作品'])
                self.assertTrue(page.locator('.wf-node').evaluate_all('''nodes => {
                    const c = document.querySelector('.wf-canvas').getBoundingClientRect();
                    return nodes.every(n => {const r = n.getBoundingClientRect();
                        return r.left >= c.left && r.right <= c.right && r.top >= c.top && r.bottom <= c.bottom});
                }'''))
                axis = 'y' if width < 650 else 'x'
                self.assertEqual(page.locator('[data-id=plan]').bounding_box()[axis],
                                 page.locator('[data-id=search]').bounding_box()[axis])

    def test_assistant_workflow_trial(self):
        with self.scene('coze','../assistants/trial','--view','workflow') as page:
            self.assertEqual(page.locator('.wf-node[data-status=success]').count(), 4)
            self.assertIn('4 号展墙', page.locator('.wf-trial').inner_text())
        with self.scene('coze','../assistants/trial','--view','workflow','--frame','none') as page:
            self.assertFalse(page.locator('.wf-trial, .wf-tools, .wf-header').count())
            self.assertEqual(page.locator('.wf-node').count(), 4)

    def test_creative_narrow_markdown(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'chat.json'
            text = '| 城市 | 描述 |\n|---|---|\n|港口|' + 'x' * 200 + '|\n\n```py\nprint(3)\n```\n<script>1</script>'
            path.write_text(json.dumps({'messages':[{'role':'assistant','text':text}]}))
            with self.page('--preset','doubao','--input',str(path),'--width','480','--frame','none') as page:
                self.assertEqual(page.locator('td').count(), 2)
                self.assertIn('print(3)',page.locator('pre').inner_text())
                self.assertFalse(page.locator('.composer, .markdown script').count())
                self.assertIn('<script>',page.locator('.markdown').inner_text())

    def test_creative_jimeng(self):
        with self.scene('jimeng', 'posters', '--width', '480') as page:
            self.assertEqual(page.locator('.image-grid img').count(), 4)
            self.assertIn('4张', page.locator('.controls').inner_text())
        with self.scene('jimeng', 'film', '--view', 'video') as page:
            self.assertEqual(page.locator('.references img').count(), 1)
            self.assertEqual(page.locator('.video-preview .duration').inner_text(), '5s')
            self.assertTrue(page.locator('.play-button').is_visible())
            self.assertFalse(page.locator('video, audio').count())
            self.assertIn('全能参考', page.locator('.controls').inner_text())

    def test_creative_haimian(self):
        with self.scene('haimian', 'music') as page:
            self.assertIn('[副歌]', page.locator('.lyrics').inner_text())
            self.assertEqual(page.locator('.song').count(), 4)
            self.assertEqual(page.locator('.cover img').first.bounding_box()['width'], 56)
            self.assertEqual(page.locator('.song').first.bounding_box()['height'], 72)
            self.assertEqual(page.locator('.liked').count(), 1)
        with self.scene('haimian', 'agent', '--view','agent', '--width','480') as page:
            self.assertEqual(page.locator('.message').count(), 2)
            self.assertEqual(page.locator('.song').count(), 2)
            self.assertIn('前奏', page.locator('.composer').inner_text())
        with self.scene('haimian', 'music', '--frame','none') as page:
            self.assertFalse(page.locator('.custom-form, audio').count())
            self.assertEqual(page.locator('.duration').first.inner_text(), '03:26')
