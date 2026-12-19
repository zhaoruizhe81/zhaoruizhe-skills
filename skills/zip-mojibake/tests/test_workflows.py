import contextlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import cli
import extract_fixed
import repack_utf8
import verify
import zip_core


def archive(*entries):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as zf:
        for name, content in entries:
            zf.writestr(name, content)
    return data.getvalue()


class Workflows(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / 'input.zip'
        self.out = self.root / 'input_utf8.zip'
        self.files = self.root / 'input_recovered'

    def command(self, script, *args, success=True):
        result = subprocess.run([sys.executable, '-B', SCRIPTS / (script + '.py'), *args, '--json'],
                                cwd=self.root, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['ok'], success, report)
        return report

    def test_preview_matches_extraction_for_raw_names(self):
        self.src.write_bytes(archive(('abc.txt', b'1'), ('xxxx.txt', b'2'), ('x.bin', b'3'))
                             .replace(b'abc.txt', '中.txt'.encode())
                             .replace(b'xxxx.txt', '资料.txt'.encode('gbk'))
                             .replace(b'x.bin', b'\xff.bin'))
        preview = self.command('diagnose', self.src, '--raw-hex')
        self.assertEqual([e['path'] for e in preview['entries']],
                         ['中.txt', '资料.txt', '_RECOVERFAILED_�.bin'])
        self.assertTrue(preview['warnings'])
        self.command('extract_fixed', self.src, '--dry-run')
        self.assertEqual(list(self.root.iterdir()), [self.src])
        report = self.command('extract_fixed', self.src, '--report', 'report.json')
        self.assertEqual(report, json.loads((self.root / 'report.json').read_text(encoding='utf-8')))
        for item in preview['entries']:
            self.assertTrue((self.files / item['path']).is_file())

    def test_unicode_path_and_ambiguous_names(self):
        info = zipfile.ZipInfo('legacy.txt')
        name = '报告.txt'.encode()
        info.extra = struct.pack('<HHBI', 0x7075, len(name) + 5, 1, zlib.crc32(b'legacy.txt')) + name
        self.src.write_bytes(archive((info, b'1'), ('über.txt', b'2'), ('½ªÉºÉº.txt', b'3')))
        self.command('repack_utf8', self.src, '--verify')
        with zipfile.ZipFile(self.out) as zf:
            self.assertEqual(zf.namelist(), ['报告.txt', 'über.txt', '姜珊珊.txt'])
            self.assertTrue(all(i.flag_bits & 0x800 for i in zf.infolist()))
            self.assertIsNone(zf.testzip())
        forced = self.command('diagnose', self.src, '--encoding', 'utf-8')
        self.assertEqual(forced['entries'][-1]['name'], '½ªÉºÉº.txt')

    def test_collisions_and_strict_mode(self):
        self.src.write_bytes(archive(('NUL.txt', b'a'), ('_NUL.txt', b'b'),
                                     ('a/b.txt', b'c'), (r'a\b.txt', b'd')))
        self.command('extract_fixed', self.src, '--on-conflict', 'error', success=False)
        self.assertFalse(self.files.exists())
        self.command('extract_fixed', self.src)
        self.assertEqual(sorted(p.read_bytes() for p in self.files.rglob('*') if p.is_file()),
                         [b'a', b'b', b'c', b'd'])
        self.command('repack_utf8', self.src)
        with zipfile.ZipFile(self.out) as zf:
            self.assertEqual([zf.read(i) for i in zf.infolist()], [b'a', b'b', b'c', b'd'])

    def test_unsafe_paths_abort_without_publishing(self):
        self.src.write_bytes(archive(('a.txt', b'ok'), ('../a.txt', b'bad')))
        self.command('extract_fixed', self.src, success=False)
        self.command('repack_utf8', self.src, success=False)
        self.assertEqual(list(self.root.iterdir()), [self.src])

    def test_recursive_structure_depth_and_limits(self):
        inner = archive(('ÖÐÎÄ.txt', b'content'))
        self.src.write_bytes(archive(('inner.zip', inner), ('inner_extracted/中文.txt', b'outer'),
                                     ('empty/', b''), ('data.jar', inner), ('test.docx', inner)))
        self.command('extract_fixed', self.src, '--max-entries', '5', success=False)
        self.command('extract_fixed', self.src, '--max-total-size', str(3 * len(inner) + 5), success=False)
        self.assertFalse(self.files.exists())
        self.command('extract_fixed', self.src, '--max-depth', '0', '--out', 'flat')
        self.assertEqual(len(list((self.root / 'flat').iterdir())), 5)
        self.command('extract_fixed', self.src)
        self.assertEqual((self.files / 'inner_extracted/中文.txt').read_bytes(), b'outer')
        self.assertEqual((self.files / 'inner_extracted (2)/中文.txt').read_bytes(), b'content')
        self.assertEqual(len(list(self.files.iterdir())), 6)
        self.command('repack_utf8', self.src)
        with zipfile.ZipFile(self.out) as zf:
            self.assertEqual(zf.read('inner.zip'), inner)
            self.assertIn('empty/', zf.namelist())
            self.assertEqual(len(zf.infolist()), 5)
        self.command('repack_utf8', self.src, '--recursive', '--overwrite')
        with zipfile.ZipFile(self.out) as zf:
            self.assertEqual(zf.read('data.jar'), inner)
            self.assertEqual(len(zf.infolist()), 5)
            with zipfile.ZipFile(io.BytesIO(zf.read('inner.zip'))) as nested:
                self.assertEqual(nested.read('中文.txt'), b'content')

    def test_directory_input_and_destination_guards(self):
        tree = self.root / 'tree.v1'
        tree.mkdir()
        (tree / 'empty').mkdir()
        for name in ['.DS_Store', 'Thumbs.db', '._a', '报告']:
            (tree / name).write_bytes(b'content')
        self.command('repack_utf8', tree, '--out', tree / 'sub/out.zip', success=False)
        self.command('repack_utf8', tree, '--report', tree / 'report.json', success=False)
        self.command('repack_utf8', tree, '--dry-run')
        self.assertEqual(list(self.root.iterdir()), [tree])
        result = self.command('repack_utf8', tree)
        self.assertEqual(result['skipped'], 3)
        with zipfile.ZipFile(result['output']) as zf:
            self.assertEqual(set(zf.namelist()), {'empty/', '报告'})
        self.command('repack_utf8', tree, success=False)
        self.src.write_bytes(archive(('keep.txt', b'ok')))
        self.out.hardlink_to(self.src)
        self.command('repack_utf8', self.src, '--overwrite', success=False)
        self.assertTrue(self.out.samefile(self.src))

    def test_dot_source_metadata_and_verifier(self):
        tree = self.root / 'work'
        tree.mkdir()
        (tree / '._local').write_bytes(b'keep')
        (tree / 'cache').mkdir()
        destination = self.root / 'work_utf8.zip'
        result = subprocess.run([sys.executable, '-B', SCRIPTS / 'repack_utf8.py', '.',
                                 '--keep-metadata', '--verify'], capture_output=True, cwd=tree)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'._local', result.stdout)
        with zipfile.ZipFile(destination) as zf:
            self.assertEqual(zf.read('._local'), b'keep')
        self.assertTrue(repack_utf8.verify(destination))
        result = subprocess.run([sys.executable, '-B', SCRIPTS / 'verify.py', destination],
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_report_is_independent_and_output_is_new(self):
        self.src.write_bytes(archive(('x', b'content')))
        self.command('repack_utf8', self.src, '--report', self.src, success=False)
        self.command('repack_utf8', self.src, '--report', self.out, success=False)
        self.command('extract_fixed', self.src, '--report', self.files / 'report', success=False)
        self.command('extract_fixed', self.src, '--out', self.root, success=False)
        self.assertEqual(list(self.root.iterdir()), [self.src])
        self.command('extract_fixed', self.src)
        self.command('extract_fixed', self.src, success=False)
        self.assertEqual((self.files / 'x').read_bytes(), b'content')

    def test_no_space_and_rate_limit(self):
        with patch('zip_core.shutil.disk_usage') as usage:
            usage.return_value.free = 1
            with self.assertRaises(OSError):
                zip_core.check_space(self.root, 2)
        with patch('zip_core.time.monotonic', return_value=0), patch('zip_core.time.sleep') as wait:
            job = zip_core.Job(None)
            job.throttle(zip_core.CHUNK)
            wait.assert_called_once_with(zip_core.CHUNK / 20_000_000)

    def test_original_scenarios(self):
        students = ['姜珊珊', '石东君', '李曜辰']
        entries = []
        for i, student in enumerate(students, 1):
            garbled = student.encode('gbk').decode('latin-1')
            bundle = archive(('Final_Project_src/main.cpp', b'code'),
                             (garbled + '.docx', b'document'), (garbled + '.pdf', b'pdf'),
                             (garbled + '-compile.jpg', b'image'))
            entries.append((f'{i}_{garbled}_code_and_report.zip', bundle))
        original = archive(*entries)
        self.src.write_bytes(original)
        preview = self.command('diagnose', self.src)
        self.assertEqual([row['method'] for row in preview['entries']], ['double'] * 3)
        self.assertEqual(list(self.root.iterdir()), [self.src])
        self.command('extract_fixed', self.src)
        for i, student in enumerate(students, 1):
            path = self.files / f'{i}_{student}_code_and_report_extracted'
            self.assertEqual((path / (student + '-compile.jpg')).read_bytes(), b'image')
            self.assertEqual((path / 'Final_Project_src/main.cpp').read_bytes(), b'code')
        self.command('repack_utf8', self.files, '--out', self.out)
        with zipfile.ZipFile(self.out) as zf:
            self.assertIsNone(zf.testzip())
            self.assertTrue(all(i.flag_bits & 0x800 for i in zf.infolist()))
            for student in students:
                self.assertTrue(any(name.endswith(student + '.docx') for name in zf.namelist()))
        self.assertEqual(self.src.read_bytes(), original)

    def test_links(self):
        tree = self.root / 'tree'
        tree.mkdir()
        self.src.write_bytes(archive(('x', b'content')))
        try:
            (tree / 'link').symlink_to(self.src)
        except OSError:
            self.skipTest('symlinks unavailable')
        self.command('repack_utf8', tree, success=False)
        self.out.symlink_to(self.src)
        self.command('repack_utf8', self.src, '--overwrite', success=False)
        self.assertTrue(self.out.is_symlink())

    def test_corruption_does_not_replace_destination(self):
        self.src.write_bytes(archive(('data', b'payload')).replace(b'payload', b'PAYLOAD'))
        self.assertFalse(verify.verify(self.src))
        self.out.write_bytes(b'previous')
        self.files.mkdir()
        self.command('extract_fixed', self.src, success=False)
        self.command('repack_utf8', self.src, '--overwrite', success=False)
        self.assertEqual(self.out.read_bytes(), b'previous')
        self.assertEqual(list(self.files.iterdir()), [])
        self.assertEqual(set(self.root.iterdir()), {self.files, self.out, self.src})

    def test_write_or_verification_failure_cleans_staging(self):
        self.src.write_bytes(archive(('data', b'important')))
        self.out.write_bytes(b'previous')
        for module, method, action in [(extract_fixed, 'digest_stream', extract_fixed.extract),
                                       (repack_utf8, 'verify_archive', repack_utf8.repack)]:
            with patch.object(module, method, side_effect=OSError('simulated failure')), \
                    patch.object(sys, 'argv', ['test', str(self.src), '--json'] +
                                 (['--overwrite'] if action is repack_utf8.repack else [])), \
                    contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(cli.run(action.__name__, action), 1)
                self.assertIn('simulated failure', json.loads(stdout.getvalue())['error'])
            self.assertEqual(set(self.root.iterdir()), {self.src, self.out})
            self.assertEqual(self.out.read_bytes(), b'previous')

    def test_streams_are_bounded_and_short_writes_fail(self):
        class Bounded(io.BytesIO):
            def read(self, n=-1):
                if n < 0 or n > zip_core.CHUNK:
                    raise AssertionError(n)
                return super().read(n)

        size = zip_core.CHUNK * 2 + 11
        src = Bounded(bytes(size))
        job = zip_core.Job(None)
        self.assertEqual(zip_core.digest_stream(src, size, io.BytesIO(), job),
                         zip_core.digest_stream(io.BytesIO(bytes(size)), size))
        dst = io.BytesIO()
        with patch.object(dst, 'write', return_value=0):
            with self.assertRaises(OSError):
                zip_core.digest_stream(Bounded(b'abc'), 3, dst, job)
