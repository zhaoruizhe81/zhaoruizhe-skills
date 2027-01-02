"""Overlapping registry commands must leave the embedding process's streams alone."""
import io
import json
import os
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from threading import Event
from unittest.mock import call, patch

from PIL import Image

from scripts import diagnostics, fonts
from scripts.engines.browser import Browser
from scripts.fonts import FontSet
from scripts.plugins import PluginRegistry, worker
from test_plugin_manager import ENTRY, PluginHome


class CommandStreams(PluginHome):
    def setUp(self):
        super().setUp()
        self.registry = PluginRegistry(self.home)
        self.out, self.err = io.StringIO(), io.StringIO()
        for capture in (patch.object(sys, 'stdout', self.out), patch.object(sys, 'stderr', self.err),
                        patch.dict(os.environ, XDG_CACHE_HOME=str(self.root / 'cache'))):
            capture.start()
            self.addCleanup(capture.stop)
        self.entered = [Event(), Event()]
        self.resume = [Event(), Event()]

    def pause(self, index):
        self.entered[index].set()
        if not self.resume[index].wait(10):
            raise TimeoutError(f'command {index} was not released')

    def overlap(self, first, second):
        # A enters, B enters, A returns, B returns. Nested calls would hide a bad restore.
        with ThreadPoolExecutor(max_workers=2) as pool:
            try:
                a = pool.submit(self.registry.run, first)
                self.assertTrue(self.entered[0].wait(10), first)
                b = pool.submit(self.registry.run, second)
                self.assertTrue(self.entered[1].wait(10), second)
                during = sys.stdout
                print('host')
                self.resume[0].set()
                self.assertEqual(a.result(10), 0, self.err.getvalue())
                first_output = self.out.getvalue()
                self.resume[1].set()
                self.assertEqual(b.result(10), 0, self.err.getvalue())
            finally:
                for event in self.resume:
                    event.set()
        self.assertIs(during, self.out)
        self.assertIs(sys.stdout, self.out)
        self.assertIs(sys.stderr, self.err)
        self.assertTrue(first_output.startswith('host\n'))
        second_output = self.out.getvalue()[len(first_output):]
        start = self.out.tell()
        self.assertEqual(self.registry.run(['version', '--json']), 0)
        self.assertEqual(json.loads(self.out.getvalue()[start:])['command'], 'version')
        self.assertIs(sys.stdout, self.out)
        return json.loads(first_output.removeprefix('host\n')), json.loads(second_output)

    def test_overlapping_plugin_checks_keep_both_worker_replies(self):
        names = ('previewa', 'previewb')
        for name in names:
            self.place(name, entry="print('plugin startup')\n" + ENTRY)
        exchange = worker._exchange

        def check(payload, timeout):
            self.pause(names.index(json.loads(payload)['data']['id']))
            return exchange(payload, timeout)

        with patch.object(worker, '_exchange', check):
            replies = self.overlap(['plugin', 'check', names[0], '--json'], ['plugin', '--json', 'check', names[1]])
        for name, reply in zip(names, replies):
            self.assertEqual((reply['command'], reply['id'], reply['views'], reply['ok']), ('check', name, 1, True))
        self.assertEqual(self.err.getvalue(), '')

    def test_overlapping_doctors_leave_host_glyph_warnings_alone(self):
        original = FontSet.for_char
        observed = []
        family = FontSet('M', None, 16).primary.getname()[0]

        def probe(fonts, char):
            if char == 'M':
                observed.append(warnings.filters)
                self.pause(len(observed) - 1)
            return original(fonts, char)

        with warnings.catch_warnings(record=True) as caught, patch.object(fonts, '_LATIN', (family,)):
            warm = FontSet('M', None, 16).primary.getname()
            warnings.simplefilter('always', UserWarning)
            filters = warnings.filters
            with (patch.object(FontSet, 'for_char', probe),
                  patch.object(fonts, '_fontconfig', wraps=fonts._fontconfig) as lookup):
                first, second = self.overlap(['doctor', '--json'], ['doctor', '--json'])
                # Both doctors must query the installed family, while the host retains its hit.
                self.assertEqual(lookup.call_args_list.count(call('fc-match', family)), 2)
                lookup.reset_mock()
                self.assertEqual(FontSet('M', None, 16).primary.getname(), warm)
                lookup.assert_not_called()
            self.assertEqual(first['fonts'], second['fonts'])
            self.assertIs(warnings.filters, filters)
            for current in observed:
                self.assertIs(current, filters)
            sample = FontSet('A', None, 16)
            self.assertIs(sample.for_char('\u0378'), sample.primary)
            self.assertTrue(any('Missing glyph for U+0378' in str(w.message) for w in caught))

    def test_render_retries_empty_font_queries_and_reuses_matches(self):
        face = FontSet('M', None, 16).primary
        family = face.getname()[0]
        row = f'{face.path}\t{face.index}\t'
        target = self.root / 'font.png'
        broken = self.root / 'broken.ttf'
        broken.write_bytes(b'invalid font data')
        collection = self.root / 'broken.ttc'
        collection.write_bytes(b'ttcf' + bytes(12))
        cases = [([], ''), (['--font', family], row + 'Other\n')]
        for path in (self.root / 'absent.ttf', broken, collection):
            cases.extend((args, f'{path}\t0\t{family}\n') for args in ([], ['--font', family]))
        for args, missing in cases:
            command = ['render', '--text', 'M', '--theme', 'light', '-o', str(target), '--json', *args]
            with (self.subTest(args=args, missing=missing), fonts.fresh_font_cache(),
                  patch.object(fonts, '_LATIN', (family,)),
                  patch.object(fonts, '_fontconfig', return_value=missing) as lookup,
                  patch.object(Browser, 'render', side_effect=lambda page: Image.new('RGB', (4, 2)))):
                self.assertEqual(self.registry.run(command), 2)
                self.assertFalse(target.exists())
                lookup.return_value = row + family + '\n'
                lookup.reset_mock()
                for _ in range(2):
                    self.assertEqual(self.registry.run(command), 0, self.out.getvalue())
                    self.assertTrue(target.is_file())
                    target.unlink()
                lookup.assert_called_once_with('fc-match', family)

    def test_mismatched_family_does_not_pin_metrics_at_the_same_path(self):
        with (patch.object(fonts, '_fontconfig', return_value='same.ttf\t0\tSample\n') as query,
              patch.object(fonts, '_read_metrics') as read, fonts.fresh_font_cache()):
            read.return_value = ('Other', 'Regular'), 10, 8, 2, {ord('A'): 5}
            with self.assertRaisesRegex(ValueError, 'Requested font'):
                FontSet('A', 'Sample', 16)
            read.return_value = ('Sample', 'Regular'), 10, 8, 2, {ord('A'): 5}
            for _ in range(2):
                self.assertEqual(FontSet('A', 'Sample', 16).primary.getname()[0], 'Sample')
            self.assertEqual((query.call_count, read.call_count), (2, 2))

    def test_broken_fallback_is_local_to_one_font_set(self):
        def lookup(command, pattern):
            if pattern == 'Primary':
                return 'primary.ttf\t0\tPrimary\n'
            return f'{fallback}.ttf\t0\tFallback\n'

        def metrics(path, index):
            if path == 'broken.ttf':
                raise PermissionError(path)
            if path == 'primary.ttf':
                return ('Primary', 'Regular'), 10, 8, 2, {ord('A'): 5}
            return ('Fallback', 'Regular'), 10, 8, 2, {ord(c): 10 for c in '中文'}

        with (patch.object(fonts, '_fontconfig', side_effect=lookup) as query,
              patch.object(fonts, '_read_metrics', side_effect=metrics) as read,
              patch.object(fonts, '_CJK', ('Fallback',)), fonts.fresh_font_cache()):
            fallback = 'broken'
            sample = FontSet('A中', 'Primary', 16, strict_glyphs=True)
            for char in ('中', '文', '中\ufe0e'):
                with self.assertRaisesRegex(ValueError, 'Missing glyph'):
                    sample.for_cluster(char)
            fallback = 'working'
            for _ in range(2):
                sample = FontSet('A中', 'Primary', 16, strict_glyphs=True)
                self.assertEqual(sample.for_char('中').path, 'working.ttf')
            self.assertEqual(query.call_args_list.count(call('fc-match', 'Primary')), 1)
            self.assertEqual(query.call_args_list.count(call('fc-match', 'Fallback')), 2)
            self.assertEqual(query.call_args_list.count(call('fc-list', ':charset=4e2d')), 2)
            self.assertEqual(read.call_args_list.count(call('broken.ttf', 0)), 1)

    def test_late_empty_font_query_keeps_a_concurrent_match(self):
        self.check_late_font_failure(empty=True)

    def test_late_unreadable_face_keeps_a_concurrent_match(self):
        self.check_late_font_failure(empty=False)

    def check_late_font_failure(self, *, empty):
        face = FontSet('M', None, 16).primary
        family = face.getname()[0]
        broken = str(self.root / 'missing.ttf')

        def lookup(command, pattern):
            if not self.entered[0].is_set():
                if not empty:
                    return f'{broken}\t0\t{family}\n'
                self.pause(0)
                return ''
            return f'{face.path}\t{face.index}\t{family}\n'

        read = fonts._read_metrics

        def metrics(path, index):
            if path == broken:
                self.pause(0)
            return read(path, index)

        with (patch.object(fonts, '_fontconfig', side_effect=lookup) as query,
              patch.object(fonts, '_read_metrics', metrics), fonts.fresh_font_cache(),
              ThreadPoolExecutor(1) as pool):
            pending = pool.submit(copy_context().run, FontSet, 'M', family, 16)
            try:
                self.assertTrue(self.entered[0].wait(10))
                self.assertEqual(FontSet('M', family, 16).primary, face)
            finally:
                self.resume[0].set()
            with self.assertRaisesRegex(ValueError, 'Requested font'):
                pending.result(10)
            self.assertEqual(FontSet('M', family, 16).primary, face)
            self.assertEqual(query.call_count, 2)

    def test_render_progress_while_doctor_is_running(self):
        target = self.root / 'render.png'

        def draw(page):
            self.pause(0)
            return Image.new('RGB', (4, 2))

        def fonts():
            self.pause(1)
            return {'M': 'sample'}

        with (patch.object(Browser, 'render', side_effect=draw), patch.object(diagnostics, '_fonts', fonts),
              patch.object(diagnostics.shutil, 'which', return_value='fc')):
            rendered, doctor = self.overlap(['render', '--text', 'OK', '-o', str(target), '--json'],
                                            ['doctor', '--json'])
        self.assertEqual(rendered, dict(command='render', ok=True, count=1, outputs=[str(target)]))
        self.assertTrue(target.is_file())
        self.assertTrue(doctor['ok'])
        self.assertEqual(doctor['fonts'], {'M': 'sample'})
        self.assertEqual(self.err.getvalue(), f'Rendered {target}\n')

    def test_missing_stderr_does_not_send_progress_to_json(self):
        target = self.root / 'quiet.png'
        with patch.object(sys, 'stderr', None), patch.object(Browser, 'render', return_value=Image.new('RGB', (4, 2))):
            self.assertEqual(self.registry.run(['render', '--text', 'OK', '-o', str(target), '--json']), 0)
        self.assertEqual(json.loads(self.out.getvalue())['outputs'], [str(target)])

    def test_batch_error_after_progress_and_plain_render(self):
        manifest = self.root / 'jobs.json'
        item = dict(text='OK', output='batch.png')
        manifest.write_text(json.dumps(dict(version=2, items=[item, item])), encoding='utf-8')
        with patch.object(Browser, 'render', side_effect=lambda page: Image.new('RGB', (4, 2))):
            self.assertEqual(self.registry.run(['batch', str(manifest), '--json']), 2)
            result = json.loads(self.out.getvalue())
            self.assertFalse(result['ok'])
            self.assertIn('duplicate batch output', result['error'])
            start = self.out.tell()
            target = self.root / 'plain.png'
            self.assertEqual(self.registry.run(['render', '--text', 'OK', '-o', str(target)]), 0)
        self.assertEqual(self.out.getvalue()[start:], f'Rendered {target}\n')
        self.assertEqual(self.err.getvalue(), f'Rendered {self.root / "batch.png"}\n')
        self.assertIs(sys.stdout, self.out)
