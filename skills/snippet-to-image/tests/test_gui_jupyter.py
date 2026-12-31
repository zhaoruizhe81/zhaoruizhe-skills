import json
import tempfile
from pathlib import Path


class JupyterGuiMixin:
    def test_jupyter_saved_markdown_table_stream_and_plot(self):
        path = Path(__file__).resolve().parents[1] / 'examples/scores.ipynb'
        with self.page('--input', str(path), '--active-cell', '2') as page:
            self.assertEqual(page.locator('.cell').count(), 4)
            self.assertEqual(page.locator('.cell.active').get_attribute('data-index'), '2')
            self.assertIn('scores', page.locator('.notebook-title').inner_text())
            self.assertIn('Python 3', page.locator('.kernel').inner_text())
            self.assertTrue(page.locator('.menubar').is_visible())
            self.assertTrue(page.locator('.toolbar').is_visible())
            self.assertEqual(page.locator('.cell h2').inner_text(), '班级成绩分析')
            self.assertEqual(page.locator('.output table tbody tr').count(), 4)
            self.assertIn('7.5', page.locator('.cell.active td').all_inner_texts())
            self.assertIn('进步最大的是 A 班', page.locator('.cell[data-index="3"]').inner_text())
            self.assertGreater(page.locator('.cell img').bounding_box()['width'], 400)

    def test_jupyter_inert_text_and_selected_output(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'case.ipynb'
            url = 'https://example.invalid/no.png'
            payload = f'<img src="{url}" onerror="alert(1)">'
            file.write_text(json.dumps(dict(nbformat=4, cells=[
                dict(cell_type='markdown', source=f'![alt]({url})\n{payload}'),
                dict(cell_type='code', source='pass', execution_count=3),
                dict(cell_type='code', source='print(' + repr(payload) + ')', execution_count=15, outputs=[
                    dict(output_type='execute_result', execution_count=15, data={
                        'text/html': '<script>alert(1)</script><table><tr><td>' + payload + 'ok</td></tr></table>'}),
                    dict(output_type='error', traceback=['\u001b[31mValueError\u001b[0m: 参数错误'])])
            ])), encoding='utf-8')
            with self.page('--input', str(file), '--frame', 'none', '--cells', '1,3', '--width', '360') as page:
                self.assertEqual(page.locator('.cell').count(), 2)
                self.assertEqual(page.locator('#workspace img, #workspace script, #workspace [onerror]').count(), 0)
                self.assertIn(payload, page.locator('.cell[data-index="3"] .input').inner_text())
                self.assertIn('[15]', page.locator('.cell[data-index="3"]').inner_text())
                self.assertEqual(page.locator('td').inner_text(), 'ok')
                self.assertIn('ValueError: 参数错误', page.locator('.cell[data-index="3"]').inner_text())
                self.assertFalse(page.locator('.toolbar').is_visible())

    def test_jupyter_session_and_snippet(self):
        with self.page('--preset', 'jupyter', '--frame', 'session', '--width', '480', '--text', 'print(123)',
                       '--cell-output', '123', '--execution-count', '9') as page:
            self.assertFalse(page.locator('.menubar').is_visible())
            self.assertTrue(page.locator('.toolbar').is_visible())
            self.assertIn('[9]', page.locator('.cell').inner_text())
            self.assertIn('123', page.locator('.output').inner_text())
