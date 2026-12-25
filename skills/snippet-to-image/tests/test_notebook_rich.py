import base64
import unittest
from io import BytesIO
from unittest.mock import patch
from zlib import crc32

from PIL import Image

from scripts.content.notebook_rich import html_table_nodes, image_output, markdown_nodes


class NotebookNodes(unittest.TestCase):
    def test_markdown_structure_and_inert_links(self):
        nodes = markdown_nodes(
            '# 标题\n\n3. **粗体** ~~旧~~\n4. `x`\n\n'
            '> [链接](https://example.org)  \n> ![示意图](https://example.org/img)\n\n'
            '<script>alert(1)</script>\n\n```python\nprint("<b>")\n```')
        self.assertEqual(nodes, [
            {'tag': 'h1', 'children': ['标题']},
            {'tag': 'ol', 'attrs': {'start': 3}, 'children': [
                {'tag': 'li', 'children': [{'tag': 'strong', 'children': ['粗体']}, ' ',
                                           {'tag': 's', 'children': ['旧']}]},
                {'tag': 'li', 'children': [{'tag': 'code', 'children': ['x']}]},
            ]},
            {'tag': 'blockquote', 'children': [{'tag': 'p', 'children': [
                {'tag': 'a', 'children': ['链接']}, {'tag': 'br', 'children': []}, '示意图',
            ]}]},
            {'tag': 'p', 'children': ['<script>alert(1)</script>']},
            {'tag': 'pre', 'children': [{'tag': 'code', 'children': ['print("<b>")\n']}]},
        ])

    def test_markdown_and_html_tables_share_nodes(self):
        table = markdown_nodes('| 单价 |\n| ---: |\n| 10 |')
        self.assertEqual(table[0]['tag'], 'table')
        self.assertEqual(table, html_table_nodes('''
            <table class="dataframe">
              <thead><tr><th>单价</th></tr></thead>
              <tbody><tr><td>10</td></tr></tbody>
            </table>'''))

    def test_dataframe_keeps_only_text_and_numeric_spans(self):
        nodes = html_table_nodes('''<div>before<style>.dataframe {color:red}</style>
            <table onclick="evil()"><tr><th colspan="2" style="color:red">A &amp; B</th>
            <td rowspan="3" colspan="1 onclick=evil()"><script>evil()</script><img src="bad"><a
            href="javascript:evil()" id="bad">&lt;img&gt;</a><span hidden>secret</span></td></tr></table>
            <iframe>bad</iframe><p>10 rows &times; 2 columns</p></div>''')
        self.assertEqual(nodes, [
            {'tag': 'table', 'children': [{'tag': 'tr', 'children': [
                {'tag': 'th', 'attrs': {'colspan': 2}, 'children': ['A & B']},
                {'tag': 'td', 'attrs': {'rowspan': 3}, 'children': [
                    {'tag': 'a', 'children': ['<img>']},
                ]},
            ]}]},
            {'tag': 'p', 'children': ['10 rows × 2 columns']},
        ])

    def test_non_table_outputs_fall_back(self):
        for text in ('<p>hello</p>', '<script>"<table>"</script>', '<template><table/></template>',
                     '<!-- <table> --> &lt;table&gt;', '<svg><table></table></svg>'):
            with self.subTest(text=text):
                self.assertEqual(html_table_nodes(text), [])


def _image(fmt='PNG'):
    stream = BytesIO()
    Image.new('RGB', (2, 3)).save(stream, format=fmt)
    return stream.getvalue()


def _encode(raw):
    return base64.b64encode(raw).decode('ascii')


def _resize_header(png, width, height):
    header = png[12:16] + width.to_bytes(4, 'big') + height.to_bytes(4, 'big') + png[24:29]
    return png[:12] + header + crc32(header).to_bytes(4, 'big') + png[33:]


class NotebookImages(unittest.TestCase):
    def test_data_url_and_per_mime_dimensions(self):
        for mime, fmt in [('image/png', 'PNG'), ('image/jpeg', 'JPEG')]:
            encoded = _encode(_image(fmt))
            src = f'data:{mime};base64,{encoded}'
            self.assertEqual(image_output(mime, encoded, {'width': 7}), {'kind': 'image', 'src': src})
            wrapped = encoded[:12] + '\r\n' + encoded[12:]
            metadata = {mime: {'width': 120, 'height': 42.5, 'src': 'bad'}}
            self.assertEqual(image_output(mime, wrapped, metadata),
                             {'kind': 'image', 'src': src, 'width': 120, 'height': 42.5})

    def test_invalid_payloads(self):
        png, jpeg = _image(), _image('JPEG')
        for mime, value in [('image/png', '!' + _encode(png)), ('image/png', '☃'), ('image/png', ''),
                            ('image/svg+xml', _encode(png)), ('image/jpeg', _encode(png)),
                            ('image/png', _encode(jpeg)), ('image/png', _encode(png[:-1])),
                            ('image/jpeg', _encode(jpeg[:-2])), ('image/jpeg', _encode(b'fake\xff\xd9')),
                            ('image/png', _encode(png[:42] + bytes([png[42] ^ 1]) + png[43:]))]:
            with self.subTest(mime=mime, prefix=value[:10]), self.assertRaises(ValueError):
                image_output(mime, value, {})

    def test_valid_chunk_checksum_does_not_replace_pixel_decoding(self):
        png = _image()
        start = png.index(b'IDAT')
        end = start + 4 + int.from_bytes(png[start - 4:start], 'big')
        chunk = b'IDAT\x00' + png[start + 5:end]
        data = png[:start] + chunk + crc32(chunk).to_bytes(4, 'big') + png[end + 4:]
        with Image.open(BytesIO(data)) as image:
            image.verify()
        with self.assertRaises(ValueError):
            image_output('image/png', _encode(data), {})

    def test_png_row_count_must_match_the_header(self):
        png = _image()
        for rows in (1, 20):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                image_output('image/png', _encode(_resize_header(png, 2, rows)), {})

    def test_rejects_invalid_display_size(self):
        value = _encode(_image())
        for size in (None, {'width': 0}, {'height': -1}, {'width': True}, {'height': '60px'},
                     {'width': float('nan')}, {'width': 16385}, {'height': 8001, 'width': 8000}):
            with self.subTest(size=size), self.assertRaises(ValueError):
                image_output('image/png', value, {'image/png': size})

    def test_oversize_headers_fail_before_decoding(self):
        png = _image()
        for width, height in [(16385, 1), (1, 16385), (8000, 8001), (10000, 10000), (16000, 16000)]:
            data = _resize_header(png, width, height)
            with self.subTest(size=(width, height)), patch('PIL.PngImagePlugin.PngImageFile.load') as load:
                with self.assertRaises(ValueError):
                    image_output('image/png', _encode(data), {})
                load.assert_not_called()
