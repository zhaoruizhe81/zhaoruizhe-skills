"""D11 只使用临时测试材料。真实工程的原生验收由交付会话单独完成。"""

from importlib.util import find_spec
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from proteus_compose.ihex import encode_hex
from scripts import demo_delivery as delivery


def fixture_read(project):
    # 测试替身仅模拟工程解析，文件名和摘要必须来自此次实际解压的目录。
    rows = []
    for ref, name in delivery.read_json(project).items():
        fw = project.parent / name
        row = dict(ref=ref, program=name, status='missing')
        if fw.is_file():
            row.update(status='present', sha256=delivery.sha(fw))
        rows.append(row)
    return {'firmware': rows}, {}


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / 'out'
        self.spec = self.root / 'spec.json'
        self.project = self.root / 'test.pdsprj'
        self.master = self.root / 'M.hex'
        self.slave = self.root / 'S.hex'
        self.master.write_bytes(encode_hex({0: 1}))
        self.slave.write_bytes(encode_hex({0: 2}))
        self.old = encode_hex({0: 3})
        delivery.dump(self.project, {'U7': 'M.hex', 'U8': 'S.hex'})
        for name in ['test.c', 'top.png', 'frame.png', 'test.mp4']:
            (self.root / name).write_bytes(b'test')
        (self.root / 'notes').mkdir()
        (self.root / 'notes/说明.txt').write_text('仅用于测试', encoding='utf-8')
        self.data = dict(title='版式测试', project=self.project.name, schematic='top.png', video='test.mp4',
                         steps=[dict(title='分页检查', text='测试中文与 ASCII 123。',
                                     caption='测试图注', image='frame.png')],
                         master=dict(ref='U7', file='M.hex', sha256=delivery.sha(self.master)),
                         slave=dict(ref='U8', file='S.hex', sha256=delivery.sha(self.slave)),
                         sources={'master': ['test.c'], 'slave': ['test.c']}, extras={'说明': 'notes'})
        delivery.dump(self.spec, self.data)

    def test_originals_and_declared_sources_only(self):
        (self.root / 'unused.c').write_text('unused')
        job = delivery.plan(self.spec, self.out)
        self.assertIn('说明/说明.txt', job.files)
        self.assertEqual([r[1] for r in job.pages[-1].rows], ['sources/master/test.c', 'sources/slave/test.c'])
        self.assertEqual(job.pages[1].caption, '图 02　测试图注')
        self.assertNotIn('unused.c', [p.name for p in job.files.values()])
        (self.root / 'top.png').unlink()
        with self.assertRaisesRegex(ValueError, '缺文件.*top.png'):
            delivery.deliver(self.spec, self.out)

    def test_clean_build_record_checks_target_source_list_and_content(self):
        record = dict(inputsLF={'App/test.c': delivery.sha(self.root / 'test.c')}, targets={})
        for role in delivery.ROLES:
            node = self.data[role]
            record['targets'][node['ref']] = dict(compiled=['test.c'], program=node['file'], sha256=node['sha256'])
        self.data['build_record'] = 'build.json'
        delivery.dump(self.spec, self.data)
        delivery.dump(self.root / 'build.json', record)
        self.assertIn('sources/build.json', delivery.plan(self.spec, self.out).files)
        (self.root / 'test.c').write_text('changed')
        with self.assertRaisesRegex(ValueError, '源码与构建记录不符'):
            delivery.plan(self.spec, self.out)
        record['targets']['U7']['compiled'].append('missing.s')
        delivery.dump(self.root / 'build.json', record)
        with self.assertRaisesRegex(ValueError, '实际编译单元不符'):
            delivery.plan(self.spec, self.out)

    def test_old_swapped_and_invalid_images_before_packing(self):
        master = self.master.read_bytes()
        self.master.write_bytes(self.old)
        with self.assertRaisesRegex(ValueError, 'U7 M.hex 与构建摘要不符'):
            delivery.deliver(self.spec, self.out)
        self.master.write_bytes(self.slave.read_bytes())
        self.slave.write_bytes(master)
        with self.assertRaisesRegex(ValueError, '主从互换'):
            delivery.deliver(self.spec, self.out)
        self.master.write_bytes(b':010000000101\n:00000001FF\n')
        self.data['master']['sha256'] = delivery.sha(self.master)
        delivery.dump(self.spec, self.data)
        with self.assertRaisesRegex(ValueError, '校验和错误'):
            delivery.deliver(self.spec, self.out)
        self.assertFalse(self.out.exists())

    @patch.object(delivery, '_read', fixture_read)
    def test_project_reference_and_adjacent_hex(self):
        expected = delivery.plan(self.spec, self.out).bindings
        delivery.check_project(self.project, expected, unpacked=True)
        self.slave.write_bytes(self.old)
        with self.assertRaisesRegex(ValueError, '引用固件.*U8'):
            delivery.check_project(self.project, expected, unpacked=True)
        for wrong in ('S.hex', '../M.hex', 'C:\\M.hex'):
            with self.subTest(wrong=wrong):
                delivery.dump(self.project, {'U7': wrong, 'U8': 'M.hex'})
                with self.assertRaisesRegex(ValueError, 'PROGRAM'):
                    delivery.check_project(self.project, expected, unpacked=True)

    def test_zip_missing_old_swapped_and_unlisted_small_members(self):
        manifest = self.root / 'manifest.json'
        files = {'project/M.hex': self.master, 'project/S.hex': self.slave}
        delivery.dump(manifest, {'files': delivery.receipt(files)})
        m, s = (path.read_bytes() for path in files.values())
        for case, a, b, message in [('missing', m, None, '缺文件'), ('old', self.old, s, '摘要不符'),
                                   ('swap', s, m, '摘要不符'), ('extra', m, s, '多文件')]:
            with self.subTest(case=case):
                archive = self.root / f'{case}.zip'
                with ZipFile(archive, 'w') as z:
                    z.write(manifest, 'manifest.json')
                    z.writestr('project/M.hex', a)
                    if b:
                        z.writestr('project/S.hex', b)
                    if case == 'extra':
                        z.writestr('../outside', b'bad')
                with self.assertRaisesRegex(ValueError, message):
                    delivery.unpack(archive, self.root / case, manifest)
        self.assertFalse((self.root / 'outside').exists())

    def test_unsafe_extras_and_collision(self):
        for name in ('../other', '/parent', 'D:\\path', 'folder/CON', 'project/x', 'REPORT.DOCX'):
            self.data['extras'] = {name: 'test.c'}
            delivery.dump(self.spec, self.data)
            with self.subTest(name=name), self.assertRaises(ValueError):
                delivery.plan(self.spec, self.out)
        self.data['extras'] = {'A.c': 'test.c', 'a.c': 'test.c'}
        delivery.dump(self.spec, self.data)
        with self.assertRaisesRegex(ValueError, '冲突'):
            delivery.plan(self.spec, self.out)

    @unittest.skipUnless(shutil.which('ffprobe'), '需要 ffprobe')
    def test_broken_video(self):
        with self.assertRaisesRegex(ValueError, 'ffprobe'):
            delivery.check_video(self.root / 'test.mp4')

    @unittest.skipUnless(all(find_spec(lib) for lib in ('docx', 'pymupdf', 'PIL')) and
                         all(shutil.which(cmd) for cmd in ('soffice', 'ffprobe', 'ffmpeg')),
                         '需要本机报告及视频工具')
    @patch.object(delivery, '_read', side_effect=fixture_read)
    def test_small_roundtrip_with_real_render_and_decode(self, reader):
        from PIL import Image, ImageDraw
        for name, color in [('top.png', '#004560'), ('frame.png', '#207665')]:
            image = Image.new('RGB', (480, 270), 'white')
            ImageDraw.Draw(image).rectangle((20, 30, 460, 250), fill=color)
            image.save(self.root / name)
        delivery.run('ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=120x80:duration=1:rate=6',
                     '-c:v', 'mpeg4', self.root / 'test.mp4')
        result = delivery.deliver(self.spec, self.out)
        self.assertEqual(len(result['pages']), 3)
        self.assertEqual(result['video']['decodedFrames'], 6)
        self.assertEqual(len(list((self.out / 'pages').glob('*.png'))), 3)
        self.assertEqual(reader.call_count, 2)
        extracted = reader.call_args.args[0]
        self.assertNotEqual(self.project, extracted)
        self.assertEqual(extracted.parent.name, 'project')
        self.assertFalse(extracted.exists())
        archive = self.out / 'delivery.zip'
        with ZipFile(archive) as z:
            self.assertIn('说明/说明.txt', z.namelist())
            self.assertIn('figures/02.png', z.namelist())
            self.assertEqual(z.read('manifest.json'), (self.out / 'manifest.json').read_bytes())
        with patch.object(delivery, 'pack', side_effect=AssertionError('复验不应打包')):
            self.assertEqual(delivery.deliver(self.spec, self.root / 'review', archive), result)
        self.data['steps'][0]['caption'] = '另一张图'
        delivery.dump(self.spec, self.data)
        with self.assertRaisesRegex(ValueError, 'Word 第 2 页'):
            delivery.deliver(self.spec, self.root / 'wrong', archive)


if __name__ == '__main__':
    unittest.main()
