import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

from scripts import snip
from scripts.core.output import Output, Page, numbered, output_path, save_png
from scripts.core.request import Request
from scripts.engines.browser import Browser


class OutputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache = self.root / 'cache'
        self.target = self.root / 'out' / 'book.png'
        self.target.parent.mkdir()
        self.log = io.StringIO()
        capture = patch('sys.stdout', self.log)
        capture.start()
        self.addCleanup(capture.stop)

    def draw(self):
        return Image.new('RGB', (4, 2), 'green')

    def render(self, *numbers, output=None, request=None, statement=None):
        batch = output or Output(cache_dir=self.cache)
        request = request or Request(output=self.target, text='example')
        batch.protect(request)
        plan = SimpleNamespace(request=request, output=output_path(request), statement=statement)
        for page in numbers:
            batch.save(plan, Page(page, self.draw))
        batch.finish_request(request)
        if output is None:
            batch.finish()
        return batch

    def test_vmware_input_and_aliases_rejected_before_drawing(self):
        with self.draw() as image:
            save_png(image, self.target, 300)
        original = self.target.read_bytes()
        symlink = self.root / 'linked.png'
        symlink.symlink_to(self.target)
        hardlink = self.root / 'copy.png'
        os.link(self.target, hardlink)
        for path in (self.target, self.root / 'empty/../out/book.png', symlink, hardlink):
            with self.subTest(path=path):
                req = Request(input=self.target, preset='vm', output=path)
                batch = Output(cache_dir=self.cache)
                batch.protect(req)
                draw = Mock(side_effect=AssertionError('should reject before draw'))
                with self.assertRaisesRegex(ValueError, 'input'):
                    batch.save(SimpleNamespace(request=req, output=path, statement=None), Page(None, draw))
                self.assertFalse(batch.written)
                self.assertEqual(path.resolve().read_bytes(), original)
        self.assertFalse(self.log.getvalue())

    def test_cli_rejects_vmware_source_and_future_scene_before_browser(self):
        with self.draw() as image:
            save_png(image, self.target, 144)
        original = self.target.read_bytes()
        scene = self.root / 'scene.json'
        scene.write_text('{"screen": "out/book.png"}', encoding='utf-8')
        manifest = self.root / 'batch.json'
        jobs = [{'preset': 'vm', 'output': 'out/book.png'},
                {'preset': 'vmware', 'input': 'scene.json', 'output': 'view.png'}]
        manifest.write_text(json.dumps({'version': 2, 'items': jobs}), encoding='utf-8')
        for args in (['render', '--app', 'vm', '--input', str(self.target), '--output', str(self.target)],
                     ['batch', str(manifest)]):
            with self.subTest(args=args), patch.object(Browser, 'image', side_effect=AssertionError), \
                    patch('sys.stderr', new_callable=io.StringIO) as err:
                self.assertEqual(snip.main(args), 2)
            self.assertIn('overwrite an input file', err.getvalue())
            if args[0] == 'batch':
                self.assertIn('item 1:', err.getvalue())
            self.assertEqual(self.target.read_bytes(), original)
            self.assertFalse(self.log.getvalue())

    def test_batch_protects_later_inputs_and_local_scene_images(self):
        scene = self.root / 'scene.json'
        scene.write_text(json.dumps({'screen': 'out/book.png', 'avatar': 'out/book-001.png',
                                     'songs': [{'cover': 'out/book-002.png'}],
                                     'messages': [{'images': ['out/book-003.png']}],
                                     'records': [{'references': ['out/book-004.png']}]}), encoding='utf-16')
        for page in (None, 1, 2, 3, 4, 5):
            with self.subTest(page=page):
                batch = Output(cache_dir=self.cache)
                batch.protect_paths(iter([scene, numbered(self.target, page=5)]))
                with self.assertRaisesRegex(ValueError, 'input'):
                    self.render(page, output=batch)
        with self.assertRaisesRegex(ValueError, 'input'):
            self.render(None, request=Request(input=scene, preset='vmware', output=self.target))
        self.assertFalse(list(self.target.parent.iterdir()))

    def test_existing_output_link_does_not_replace_unrelated_file(self):
        other = self.root / 'other.txt'
        other.write_bytes(b'keep')
        self.target.symlink_to(other)
        with self.assertRaisesRegex(ValueError, 'regular output'):
            self.render(None)
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(other.read_bytes(), b'keep')

    def test_only_assets_consumed_by_this_view_block_output(self):
        scene = self.root / 'data.json'
        scene.write_text(json.dumps({'songs': [{'cover': 'out/book.png'}], 'screen': 'out/book.png',
                                     'messages': [{'images': ['out/book.png']}]}), encoding='utf-8')
        for preset, view in ((None, None), ('win11', 'desktop'), ('vm', 'settings'), ('coze', 'workflow')):
            with self.subTest(preset=preset, view=view), patch('scripts.core.output.scene_images',
                                                             side_effect=AssertionError):
                self.render(None, request=Request(input=scene, output=self.target, preset=preset, view=view))
        for preset, view in (('haimian', None), ('win11', 'browser'), ('vm', None), ('coze', 'agent')):
            with self.subTest(preset=preset, view=view), self.assertRaisesRegex(ValueError, 'input'):
                self.render(None, request=Request(input=scene, output=self.target, preset=preset, view=view))

    def test_preflight_only_reserves_effective_default_inputs(self):
        manifest = self.root / 'batch.json'
        for version in ({}, {'version': 2}):
            data = dict(version, defaults={'input': 'out/book.png'},
                        items=[{'text': 'replacement', 'output': 'out/book.png'}])
            manifest.write_text(json.dumps(data), encoding='utf-8')
            with self.subTest(version=version):
                self.assertEqual(snip.main(['batch', str(manifest)]), 0)
                with Image.open(self.target) as image:
                    image.verify()

    def test_invalid_later_item_still_protects_input_and_preserves_error_order(self):
        manifest = self.root / 'batch.json'
        self.target.write_bytes(b'original')
        for source in ('out/book.png', 'other.txt'):
            data = dict(version=2, items=[{'text': 'keep', 'output': 'out/book.png'},
                                          {'input': source, 'output': 'other.png', 'rows': -1}])
            manifest.write_text(json.dumps(data), encoding='utf-8')
            with patch('sys.stderr', new_callable=io.StringIO) as err:
                self.assertEqual(snip.main(['batch', str(manifest)]), 2)
            if source == 'out/book.png':
                self.assertIn('item 1: output would overwrite an input file', err.getvalue())
                self.assertEqual(self.target.read_bytes(), b'original')
            else:
                self.assertIn('item 2: item.rows', err.getvalue())
                self.assertNotEqual(self.target.read_bytes(), b'original')

    def test_invalid_app_switch_protects_scene_before_drawing(self):
        manifest = self.root / 'jobs.json'
        scene = self.root / 'scene.json'
        scene.write_text('{"preview":"out/book.png"}', encoding='utf-8')
        with self.draw() as image:
            save_png(image, self.target, 144)
        original = self.target.read_bytes()
        for fields in (dict(app='jy', rows=-1), dict(preset='jy', rows=2),
                       dict(app='jy', view='console'), dict(app='jy', view='missing'),
                       {'app': 'jy', 'jianying.playhead': -1}, {'app': 'jy', 'unknown.field': 1}):
            jobs = [dict(text='new', output='out/book.png'),
                    dict(fields, input=scene.name, output='render.png')]
            data = dict(version=2, defaults=dict(app='cmd', view='console'), items=jobs)
            manifest.write_text(json.dumps(data), encoding='utf-8')
            with self.subTest(fields=fields), patch.object(Browser, 'render', side_effect=AssertionError), \
                    patch('sys.stderr', new_callable=io.StringIO) as err:
                self.assertEqual(snip.main(['batch', str(manifest)]), 2)
                self.assertIn('item 1: output would overwrite an input file', err.getvalue())
                self.assertEqual(self.target.read_bytes(), original)
                self.assertFalse(self.log.getvalue())

    def test_invalid_job_indexes_the_same_inputs_as_its_valid_counterpart(self):
        from scripts.batch import batch_items
        from scripts.cli import make_parser
        from scripts.commands.render import _manifest_inputs
        from scripts.core.resources import dependencies

        parser = make_parser()
        manifest = self.root / 'jobs.json'
        cases = [
            (dict(app='cmd', view='console', input='scene.json'), dict(app='jy')),
            (dict(app='vm', view='console', input='scene.json'), dict(view='settings')),
            (dict(app='vm', input='book.png'), dict(view='summary')),
            (dict(app='idea', view='project', input='book.png'), dict(view='editor')),
            (dict(app='ssms', catalog_file='book.png'), dict(app='access')),
            (dict(app='xshell', right_input='book.png'), {'xshell.right_text': 'new'}),
            (dict(app='xshell', right_input='book.png'), {'xshell.right_input': None}),
            (dict(input='a.sql', layout='query-result', result='book.png'), dict(layout=None, text='new')),
        ]
        for defaults, item in cases:
            with self.subTest(defaults=defaults, item=item):
                data = dict(version=2, defaults=defaults, items=[item])
                _, valid, _ = next(batch_items(manifest, parser, data=data))
                data['items'] = [dict(item, rows=-1, unknown=True)]
                self.assertEqual(list(_manifest_inputs(manifest, data, parser)), list(dependencies(valid)))

        legacy = dict(defaults=dict(preset='xshell', right_input='book.png'),
                      items=[dict(preset='cmd', unknown=True, input='log.txt')])
        self.assertEqual([r.path for r in _manifest_inputs(manifest, legacy, parser)], [self.root / 'log.txt'])

    def test_invalid_view_limits_fallback_to_the_known_application(self):
        from scripts.cli import make_parser
        from scripts.commands.render import _manifest_inputs

        scene = self.root / 'scene.json'
        scene.write_text('{"preview":"out/book.png","screen":"out/book-001.png"}', encoding='utf-8')
        manifest = self.root / 'jobs.json'
        data = dict(version=2, items=[dict(app='vm', view='settings', input=scene.name),
                                      dict(app='jy', view='console', input=scene.name),
                                      dict(result=['out/book-002.png', None, 'bad\0path', 'out/book-003.png'])])
        batch = Output(cache_dir=self.cache)
        batch.protect_paths(_manifest_inputs(manifest, data, make_parser()))
        for page in (None, 2, 3):
            with self.subTest(page=page), self.assertRaisesRegex(ValueError, 'input'):
                self.render(page, output=batch)
        self.render(1, output=batch)
        self.assertEqual(batch.written, {numbered(self.target, page=1).resolve()})

    def test_invalid_item_does_not_revive_replaced_file_defaults(self):
        manifest = self.root / 'invalid.json'
        for version in ({}, {'version': 2}):
            data = dict(version, defaults={'input': 'out/book.png'},
                        items=[{'text': 'one', 'output': 'out/book.png'},
                               {'text': 'two', 'unknown_setting': True, 'output': 'other.png'}])
            manifest.write_text(json.dumps(data), encoding='utf-8')
            self.target.write_bytes(b'old')
            with self.subTest(version=version), patch('sys.stderr', new_callable=io.StringIO) as err:
                self.assertEqual(snip.main(['batch', str(manifest)]), 2)
            self.assertIn('item 2:', err.getvalue())
            with Image.open(self.target) as image:
                image.verify()

    def test_output_redirected_to_input_while_drawing(self):
        source = self.root / 'screen.png'
        source.write_bytes(b'original')
        request = Request(input=source, output=self.target, preset='vmware')
        batch = Output(cache_dir=self.cache)
        batch.protect(request)

        def draw():
            self.target.symlink_to(source)
            return self.draw()

        with self.assertRaisesRegex(ValueError, 'input'):
            batch.save(SimpleNamespace(request=request, output=self.target, statement=None), Page(None, draw))
        self.assertEqual(source.read_bytes(), b'original')
        self.assertFalse(batch.written)

    def test_encoder_and_publish_failures_leave_no_partial_files(self):
        self.target.write_bytes(b'old file')
        batch = Output(cache_dir=self.cache)

        def fail_write(stream, **kwargs):
            stream.write(b'partial PNG')
            raise OSError('disk full')

        def fail_replace(source, target):
            self.assertEqual(Path(source).parent.resolve(), self.target.parent.resolve())
            self.assertEqual(self.target.read_bytes(), b'old file')
            with Image.open(source) as staged:
                staged.verify()
            raise OSError('replace failed')

        for operation, error in ((patch.object(Image.Image, 'save', side_effect=fail_write), 'disk full'),
                                 (patch.object(os, 'replace', side_effect=fail_replace), 'replace failed')):
            with operation, self.assertRaisesRegex(OSError, error):
                self.render(None, output=batch)
            self.assertEqual(self.target.read_bytes(), b'old file')
            self.assertEqual(list(self.target.parent.iterdir()), [self.target])
            self.assertFalse(batch.written)
            self.assertFalse(self.log.getvalue())

    def test_direct_save_preserves_mode_and_png_bytes(self):
        original = self.root / 'original.png'
        self.target.write_bytes(b'old')
        self.target.chmod(0o640)
        mode = stat.S_IMODE(self.target.stat().st_mode)
        with self.draw() as image:
            image.save(original, format='PNG', dpi=(144, 144))
            save_png(image, self.target, 144)
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), mode)
        self.assertEqual(self.target.read_bytes(), original.read_bytes())
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_shrink_is_recoverable_and_never_reuses_an_archive(self):
        first = self.render(1, 2, 3)
        pages = [numbered(self.target, page=n) for n in (1, 2, 3)]
        self.assertEqual(first.written, {p.resolve() for p in pages})
        self.assertEqual(self.log.getvalue().splitlines(), [f'Rendered {p}' for p in pages])
        self.assertEqual(set(self.target.parent.iterdir()), set(pages))
        previous = pages[1].read_bytes()
        self.render(1)
        self.assertEqual(list(self.target.parent.glob('*.png')), pages[:1])
        self.render(1, 2)
        self.render(None)
        self.render(None)
        self.assertEqual(list(self.target.parent.glob('*.png')), [self.target])
        archived = list(self.target.parent.glob('.snippet-to-image-archive/**/book-002.png'))
        self.assertEqual([p.read_bytes() for p in archived], [previous, previous])

    def archived(self, page):
        archive = self.target.parent / '.snippet-to-image-archive'
        return [p.read_bytes() for p in archive.glob(f'pages-*/{page.name}')]

    def test_unavailable_archive_retries_after_switch_to_unnumbered_output(self):
        self.render(1, 2)
        pages = [numbered(self.target, page=n) for n in (1, 2)]
        old = {p: p.read_bytes() for p in pages}
        batch = self.render(None, output=Output(cache_dir=self.cache))
        with patch.object(tempfile, 'mkdtemp', side_effect=PermissionError('read only')):
            batch.finish()
        self.assertTrue(self.target.is_file())
        self.assertEqual({p: p.read_bytes() for p in pages}, old)
        self.render(None)
        for page, original in old.items():
            self.assertFalse(page.exists())
            self.assertEqual(self.archived(page), [original])

    def test_partial_archive_retry_rechecks_edits_and_protected_inputs(self):
        self.render(1, 2, 3, 4, 5)
        retry, edited, protected, moved = (numbered(self.target, page=n) for n in range(2, 6))
        original = retry.read_bytes()
        rename = Path.rename

        def move(path, destination):
            if path.name in (retry.name, edited.name, protected.name):
                raise PermissionError('busy')
            return rename(path, destination)

        with patch.object(Path, 'rename', move):
            self.render(1)
        self.assertFalse(moved.exists())
        self.assertEqual(self.archived(moved), [original])
        for page in (retry, edited, protected):
            self.assertEqual(page.read_bytes(), original)
        edited.write_bytes(b'user edits')
        batch = Output(cache_dir=self.cache)
        batch.protect_paths([protected])
        self.render(1, output=batch)
        batch.finish()
        self.assertFalse(retry.exists())
        self.assertEqual(self.archived(retry), [original])
        self.render(1)
        self.assertEqual(edited.read_bytes(), b'user edits')
        self.assertEqual(protected.read_bytes(), original)

    def test_cross_batch_page_history_follows_filesystem_case(self):
        self.render(1, 2)
        first, second = (numbered(self.target, page=n) for n in (1, 2))
        original = second.read_bytes()
        other = self.target.with_name(self.target.name.upper())
        alternate = numbered(other, page=1)
        shared = alternate.exists()
        self.render(1, request=Request(output=other, text='second', dpi=144))
        self.assertTrue(alternate.is_file())
        self.assertEqual(second.exists(), not shared)
        if not shared:
            self.assertEqual(first.read_bytes(), original)
            self.assertEqual(second.read_bytes(), original)
        self.render(None)
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())
        self.assertEqual(alternate.exists(), not shared)
        self.assertEqual(self.archived(second), [original])

    def test_case_change_on_first_shrink_with_legacy_page_history(self):
        from scripts.core.artifacts import _cache_path

        old = self.target.parent.resolve() / 'Notes.PNG'
        new = old.with_name('notes.png')
        self.render(1, 2, request=Request(output=old, text='before upgrade'))
        second = numbered(old, page=2)
        original = second.read_bytes()
        shared = numbered(new, page=2).exists()

        # 9.8.3 stored only the exact spelling, even on case-insensitive volumes.
        history, = self.cache.glob('*.json')
        pages = json.loads(history.read_text(encoding='utf-8'))['pages']
        history.unlink()
        exact = _cache_path(self.cache, old)
        exact.write_text(json.dumps({'key': exact.stem, 'pages': pages}), encoding='utf-8')

        self.render(1, request=Request(output=new, text='after upgrade'))
        self.assertTrue(numbered(new, page=1).is_file())
        if shared:
            self.assertFalse(second.exists())
            self.assertEqual(self.archived(second), [original])
        else:
            self.assertEqual(second.read_bytes(), original)
            self.assertEqual(self.archived(second), [])

    def test_case_variants_in_one_batch_retain_all_numbered_pages(self):
        self.render(1, 2)
        alternate = self.target.with_name('Book.PNG')
        batch = Output(cache_dir=self.cache)
        self.render(None, output=batch, request=Request(output=alternate, text='cover'))
        self.render(1, 2, output=batch)
        batch.finish()
        self.render(1)
        self.assertTrue(alternate.is_file())
        self.assertFalse(numbered(self.target, page=2).exists())

    def test_default_cache_follows_user_cache_and_resolves_parent_aliases(self):
        alias = self.root / 'link'
        alias.symlink_to(self.target.parent, target_is_directory=True)
        with patch.dict(os.environ, XDG_CACHE_HOME=str(self.cache)):
            self.render(1, 2, output=Output()).finish()
            self.assertEqual(len(list(self.cache.rglob('*.json'))), 1)
            self.assertEqual(len(list(self.target.parent.iterdir())), 2)
            req = Request(output=alias / self.target.name, text='same target')
            self.render(1, request=req, output=Output()).finish()
        self.assertFalse(numbered(self.target, page=2).exists())
        self.assertEqual(len(list(self.cache.rglob('*.json'))), 1)

    def test_skip_user_changes_untracked_files_and_other_tasks(self):
        self.render(1, 2, 3, 4, 5)
        modified, replaced, protected, other, unrelated = (numbered(self.target, page=n) for n in range(2, 7))
        modified.write_bytes(b'user edits')
        unrelated.write_bytes(b'unrelated file')
        # A later independent render may produce exactly the same bytes.
        self.render(None, request=Request(output=replaced, text='other task'))
        batch = Output(cache_dir=self.cache)
        self.render(1, output=batch)
        batch.protect_paths([protected])
        self.render(None, output=batch, request=Request(output=other, text='other item'))
        retained = {p: p.read_bytes() for p in (modified, replaced, protected, other, unrelated)}
        batch.finish()
        self.render(1)
        self.assertEqual({p: p.read_bytes() for p in retained}, retained)
        self.assertFalse((self.target.parent / '.snippet-to-image-archive').exists())

    def test_incomplete_batch_preserves_history_and_old_pages(self):
        self.render(1, 2, 3)
        batch = Output(cache_dir=self.cache)
        self.render(1, output=batch)
        old = numbered(self.target, page=2)
        self.assertTrue(old.exists())
        with self.assertRaisesRegex(ValueError, 'duplicate batch output'):
            self.render(1, output=batch)
        batch.finish()  # Even a caller catching the error must not clean up.
        self.assertTrue(old.exists())
        self.render(1)
        self.assertFalse(old.exists())

    def test_older_batch_cannot_retire_pages_of_a_newer_publication(self):
        pending = Output(cache_dir=self.cache)
        self.render(None, output=pending)
        self.render(1, 2)
        pending.finish()
        old = numbered(self.target, page=2)
        self.assertTrue(old.exists())
        self.render(1)
        self.assertFalse(old.exists())

    def test_cache_digest_and_name_are_both_verified(self):
        self.render(1, 2, 3)
        cache_file, = self.cache.rglob('*.json')
        data = json.loads(cache_file.read_text(encoding='utf-8'))
        data['pages']['book-002.png'][-1] = '0' * 64
        second = numbered(self.target, page=2)
        third = numbered(self.target, page=3)
        unrelated = self.target.parent / 'personal.png'
        # A matching file ID and digest cannot authorize a non-page name.
        data['pages']['personal.png'] = data['pages'].pop(third.name)
        third.rename(unrelated)
        data['pages']['personal.png'][-2] = unrelated.stat().st_ctime_ns
        cache_file.write_text(json.dumps(data), encoding='utf-8')
        self.render(1)
        self.assertTrue(second.exists())
        self.assertTrue(unrelated.exists())

    def test_symlinked_archive_is_never_followed(self):
        self.render(1, 2)
        unrelated = self.root / 'unrelated'
        unrelated.mkdir()
        (self.target.parent / '.snippet-to-image-archive').symlink_to(unrelated, target_is_directory=True)
        self.render(1)
        self.assertTrue(numbered(self.target, page=2).exists())
        self.assertFalse(list(unrelated.iterdir()))

    def test_failed_cache_commit_leaves_history_and_pages_intact(self):
        self.render(1, 2)
        cache_file, = self.cache.iterdir()
        previous = cache_file.read_bytes()
        batch = Output(cache_dir=self.cache)
        self.render(1, output=batch)
        with patch.object(os, 'replace', side_effect=PermissionError('read only')):
            batch.finish()
        self.assertEqual(list(self.cache.iterdir()), [cache_file])
        self.assertEqual(cache_file.read_bytes(), previous)
        self.assertTrue(numbered(self.target, page=2).exists())

    def test_input_and_different_task_claiming_an_old_page_are_preserved(self):
        self.render(1, 2, 3)
        batch = Output(cache_dir=self.cache)
        self.render(1, output=batch)
        protected = numbered(self.target, page=2)
        alias = self.root / 'input.png'
        alias.symlink_to(protected)
        batch.protect_paths([alias])
        other = numbered(self.target, page=3)
        self.render(1, output=batch, request=Request(output=other, text='other task'))
        batch.finish()
        self.assertTrue(protected.exists())
        self.assertTrue(other.exists())

    def test_sql_numbering_tracks_full_target_and_double_suffix(self):
        req = Request(sql_file=self.root / 'query.sql', output_dir=self.target.parent)
        old = self.target.parent / 'query-002-1001.png'
        self.render(1001, request=req, statement=2)
        self.assertTrue(old.exists())
        self.render(None, request=req, statement=1)
        self.assertTrue((self.target.parent / 'query-001.png').exists())
        self.assertFalse(old.exists())

    def test_bad_cache_never_blocks_render_or_claims_files(self):
        self.cache.write_bytes(b'not a directory')
        self.render(1, 2)
        self.render(1)
        old = numbered(self.target, page=2)
        self.assertTrue(old.exists())
        self.cache.unlink()
        self.render(1, 2)
        cache_file, = self.cache.rglob('*.json')
        cache_file.write_bytes(b'broken')
        self.render(None)
        self.assertTrue(old.exists())
        self.assertTrue(self.target.exists())

    def test_batch_output_case_follows_the_filesystem(self):
        batch = self.render(1, output=Output(cache_dir=self.cache))
        first = numbered(self.target, page=1)
        original = first.read_bytes()
        other = first.with_name(first.name.upper())
        req = Request(output=other, text='second', dpi=144)
        if other.exists():
            self.assertTrue(other.samefile(first))
            with self.assertRaisesRegex(ValueError, 'duplicate batch output'):
                self.render(None, output=batch, request=req)
            self.assertEqual(self.log.getvalue().splitlines(), [f'Rendered {first}'])
        else:
            self.render(None, output=batch, request=req)
            batch.finish()
            self.assertFalse(other.samefile(first))
            self.assertNotEqual(other.read_bytes(), original)
        self.assertEqual(first.read_bytes(), original)

    def test_batch_output_rejects_link_to_published_file_before_drawing(self):
        batch = self.render(None, output=Output(cache_dir=self.cache))
        alias = self.root / 'alias.png'
        os.link(self.target, alias)
        with patch.object(self, 'draw', wraps=self.draw) as draw:
            with self.assertRaisesRegex(ValueError, 'duplicate batch output'):
                self.render(None, output=batch, request=Request(output=alias, text='second'))
            draw.assert_not_called()
        self.assertTrue(alias.samefile(self.target))

    def test_batch_output_rechecks_link_created_during_draw(self):
        batch = self.render(None, output=Output(cache_dir=self.cache))
        alias = self.root / 'alias.png'
        req = Request(output=alias, text='second')
        batch.protect(req)

        def draw():
            os.link(self.target, alias)
            return self.draw()

        with self.assertRaisesRegex(ValueError, 'duplicate batch output'):
            batch.save(SimpleNamespace(request=req, output=alias, statement=None), Page(None, draw))
        self.assertTrue(alias.samefile(self.target))

    def test_batch_output_allows_link_to_replaced_old_file(self):
        self.target.write_bytes(b'old')
        other = self.root / 'other.png'
        os.link(self.target, other)
        batch = self.render(None, output=Output(cache_dir=self.cache))
        original = self.target.read_bytes()
        self.assertEqual(other.read_bytes(), b'old')
        self.render(None, output=batch, request=Request(output=other, text='second', dpi=144))
        batch.finish()
        self.assertEqual(self.target.read_bytes(), original)
        self.assertNotEqual(other.read_bytes(), original)
        self.assertEqual(batch.written, {self.target.resolve(), other.resolve()})
