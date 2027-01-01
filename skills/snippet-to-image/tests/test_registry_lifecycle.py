"""Keep metadata, routing and option classes tied to a single registry generation."""
import contextlib
import gc
import io
import json
import os
import weakref
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from threading import Barrier
from unittest.mock import patch

from scripts import diagnostics
from scripts.apps import catalog, surfaces
from scripts.core.request import request_type
from scripts.core.session import RenderSession
from scripts.plugins import PluginRegistry, discovery, manager
from scripts.plugins.lifecycle import generation
from scripts.presets import PRESETS
from test_plugin_manager import PluginHome


class RegistryLifecycle(PluginHome):
    def test_disable_after_entry_keeps_cold_and_warm_readers_on_their_generation(self):
        for entry, warm in product(('registry', 'session'), (False, True)):
            home = self.root / f'{entry}-{warm}'
            with self.subTest(entry=entry, warm=warm), patch.dict(os.environ, SNIPPET_PLUGIN_HOME=str(home)):
                registry = generation().owner
                scope = registry.use() if entry == 'registry' else RenderSession()
                with ThreadPoolExecutor(max_workers=1) as pool, scope:
                    if warm:
                        self.assertIn('vscode', discovery.by_id())
                    disabled = pool.submit(manager.set_enabled, 'vscode', False).result(10)
                    self.assertFalse(disabled['enabled'])
                    self.assertIn('vscode', catalog.REGISTRY.applications)
                with registry.use():
                    self.assertNotIn('vscode', catalog.REGISTRY.applications)

    def test_command_binding_and_supplied_snapshot_do_not_scan(self):
        supplied = discovery.Snapshot((), (), frozenset(), ())
        with patch.object(discovery, 'snapshot') as scan, contextlib.redirect_stdout(io.StringIO()):
            registry = PluginRegistry(self.home)
            for arg in ('--help', 'version', '--version', '-V'):
                self.assertEqual(registry.run([arg]), 0)
            with PluginRegistry(snapshot=supplied).use(), RenderSession():
                self.assertIs(discovery.report(), supplied)
            scan.assert_not_called()

    def test_simultaneous_first_sessions_share_one_snapshot(self):
        ready = Barrier(4, timeout=10)

        def read():
            ready.wait()
            with RenderSession():
                return discovery.report(), request_type()

        with patch.object(discovery, 'snapshot', wraps=discovery.snapshot) as scan, ThreadPoolExecutor(4) as pool:
            tasks = [pool.submit(read) for _ in range(4)]
            first, *rest = [task.result(10) for task in tasks]
            scan.assert_called_once_with()
            for snapshot, request in rest:
                self.assertIs(snapshot, first[0])
                self.assertIs(request, first[1])

    def test_two_homes_and_simultaneous_first_read(self):
        self.place('charts')
        self.state.write_text('["vscode"]')
        private = PluginRegistry(self.home)
        other = PluginRegistry(self.root / 'other')

        def read(registry):
            with registry.use():
                return (request_type(), catalog.current(), 'charts' in surfaces.SURFACES,
                        'vscode-dark' in PRESETS, discovery.home())

        with ThreadPoolExecutor(max_workers=6) as pool:
            rows = list(pool.map(read, [private, other] * 6))
        self.assertEqual(rows[::2], [rows[0]] * 6)
        self.assertEqual(rows[1::2], [rows[1]] * 6)
        self.assertIsNot(rows[0][0], rows[1][0])
        self.assertEqual(rows[0][2:], (True, False, self.home))
        self.assertEqual(rows[1][2:], (False, True, self.root / 'other'))

    def test_refresh_pins_running_session_and_releases_old_generation(self):
        registry = PluginRegistry(self.home)
        with registry.use(), RenderSession():
            old = weakref.ref(generation())
            before = discovery.report()
            self.assertNotIn('charts', discovery.by_id())
            self.place('charts')
            pending = registry.use()
            registry.refresh()
            with pending:
                self.assertIn('charts', discovery.by_id())
                self.assertIn('charts', catalog.REGISTRY.applications)
                self.assertIsNot(generation(), old())
            self.assertIs(generation(), old())
            discovery.report.cache_clear()
            discovery.by_id.cache_clear()
            self.assertIs(discovery.report(), before)
            self.assertNotIn('charts', discovery.by_id())
            self.assertNotIn('charts', catalog.REGISTRY.applications)
        gc.collect()
        self.assertIsNone(old())

    def test_failed_entry_restores_context_and_allows_retry(self):
        previous = generation()
        registry = PluginRegistry(self.home)
        with patch.object(discovery, 'snapshot', side_effect=OSError('cannot scan')), self.assertRaises(OSError):
            with registry.use():
                self.fail('entered a session without a snapshot')
        self.assertIs(generation(), previous)
        with registry.use():
            self.assertIn('vscode', discovery.by_id())

    def test_failed_refresh_keeps_last_snapshot(self):
        registry = PluginRegistry(self.home)
        before = registry.snapshot
        with patch.object(discovery, 'snapshot', side_effect=OSError('cannot scan')), self.assertRaises(OSError):
            registry.refresh()
        self.assertIs(registry.snapshot, before)

    def test_mutations_publish_to_their_own_instance_only(self):
        registry = PluginRegistry(self.root / 'instance')
        source = self.package('charts')
        self.assertNotIn('charts', {p.id for p in registry.snapshot.active})
        for operation, enabled in ((['install', str(source)], True), (['disable', 'charts'], False),
                                   (['enable', 'charts'], True), (['uninstall', 'charts'], False)):
            with self.subTest(operation=operation), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(registry.run(['plugin', *operation, '--json']), 0, output.getvalue())
                self.assertTrue(json.loads(output.getvalue())['ok'])
                with registry.use():
                    self.assertEqual('charts' in diagnostics.capabilities()['plugins'], enabled)
                    if enabled:
                        self.assertEqual(manager.check('charts')['views'], 1)
                self.assertNotIn('charts', discovery.by_id())
        self.assertFalse(self.home.exists())

    def test_shared_fault_group_is_actionable_and_disappears_on_refresh(self):
        from scripts.plugins import assets
        registry = PluginRegistry(self.home)
        original = assets._file

        def damaged(root, name):
            if name == 'components/ui.js':
                raise ValueError('missing or invalid file')
            return original(root, name)

        with patch.object(assets, '_file', damaged), registry.use():
            health = diagnostics.plugin_health()
            self.assertEqual(len(health['component_issues']), 1)
            issue = health['component_issues'][0]
            self.assertEqual(issue['component'], 'components/ui.js')
            self.assertGreater(len(issue['affected']), 1)
            self.assertCountEqual(issue['affected'], health['quarantined'])
            self.assertTrue(health['healthy'])
        self.assertFalse(registry.refresh().issues)
        with registry.use():
            self.assertFalse(diagnostics.plugin_health()['component_issues'])
