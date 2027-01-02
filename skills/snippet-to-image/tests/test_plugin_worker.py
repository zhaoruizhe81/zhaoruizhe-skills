"""Run real external hooks in private homes, without a browser or an installed sample."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest import skipUnless
from unittest.mock import patch

from scripts.apps import catalog
from scripts.core.plan import make_plans
from scripts.core.presentation import Annotation
from scripts.core.session import RenderSession
from scripts.plugins import discovery, runtime
from scripts.plugins.lifecycle import PluginRegistry
from test_plugin_manager import ENTRY, PluginHome


LEGACY = '''
import os
from pathlib import Path
from scripts.core.plan import RenderPlan
from scripts.core.request import Request
from .helper import TITLE
os.write(1, b"noise\\xff")
print('another line')

def configure(plan, clock=None):
    assert isinstance(plan, RenderPlan) and isinstance(plan.request, Request)
    req = plan.request
    assert isinstance(req.source_dir, Path) and isinstance(req.tags, tuple)
    assert req.base / 'data' == req.source_dir and req.output == plan.output
    assert req.supplied()['source_dir'] == req.source_dir
    os.environ['SNIPPET_WORKER_PID'] = str(os.getpid())
    return dict(title=TITLE, raw=plan.raw, pid=os.getpid(), width=1, stamp=clock().isoformat(),
                item=req.index, origin=req.origin('source_dir'), label=req.annotations[0].label,
                view=plan.spec.view, boundary=plan.boundary, home=os.environ['SNIPPET_PLUGIN_HOME'])
'''


REGISTRY = '''
import os
from pathlib import Path
from scripts.apps.registry import Template, ViewSpec, QueryInput

def record(name):
    with Path(__file__).with_name('hooks.log').open('a') as f:
        print(name, os.getpid(), file=f)

def rules(view, values):
    record('rules')
    if 'tabs' in values:
        yield {'tabs'}, 'tabs blocked'

def validate(req, view):
    record('validate')
    if req.text == 'invalid':
        raise ValueError('--text rejected')

def binary(path):
    record('binary')
    return path and path.suffix == '.bin'

def grid(values):
    record('grid')
    return bool(values.get('input'))

def split(text):
    record('splitter')
    yield from text.split('|')

def inherit(inherited, defaults, item):
    record('inherit')
    if 'text' in item:
        inherited.pop('tabs', None)
    else:
        inherited['output'] = 'changed'

def defaults(req):
    record('defaults')
    return 640, 15

def configure(plan, clock=None):
    record('configure')
    return dict(text=plan.raw, name=plan.request.input.name, data={'path': 'literal'})

def pages(plan, config):
    record('paginate')
    assert config['width'] == plan.width and config['data'] == {'path': 'literal'}
    yield 1, config
    yield 2, dict(config, width=0, text='second')

def register(registry):
    record('register')
    template = Template('Matlab', 'matlab', 'renderWorkspace', configure, defaults, paginate=pages)
    registry.add(ViewSpec('matlab', 'main', template, ('workspace',), ('width', 'tabs'),
                          rules=rules, validate=validate, binary=binary, grid=grid, query=QueryInput(split)))
    registry.application('matlab', default='main', inherit=inherit)
'''


class PluginWorker(PluginHome):
    def setUp(self):
        super().setUp()
        self.registry = PluginRegistry(self.home)

    def plan(self, **options):
        from scripts.core.request import Request
        values = dict(preset='matlab', output=self.root / 'test.png', **options)
        origins = dict.fromkeys(values, 'item')
        if 'source_dir' in options:
            origins['source_dir'] = 'defaults'
        req = Request.from_values(values, base=self.root, index=3, origins=origins)
        return next(make_plans(req))

    def registry_source(self, entry=REGISTRY):
        source = self.package(entry=entry, provider='registry')
        (source / 'surface.py').write_text("from scripts.apps.surface import surface\nSURFACES = {'matlab': surface({})}\n")
        data = discovery.read_plugin(source).data
        for key in ('views', 'default'):
            del data[key]
        data.update(runtime.describe_external(discovery.Plugin('matlab', source, data)))
        (source / 'plugin.json').write_text(json.dumps(data))
        return source

    def test_cli_finds_worker_outside_package_and_keeps_plugin_working_directory(self):
        (self.root / 'scripts.py').write_text("raise AssertionError('wrong package')\n")
        (self.root / 'marker').write_text('caller')
        self.place('matlab', entry='''import sys
from pathlib import Path
assert Path('marker').read_text() == 'caller'
assert sys.flags.ignore_environment and sys.flags.no_user_site
assert str(Path.cwd()) not in sys.path
''' + ENTRY)
        with patch.dict(os.environ, PYTHONPATH=str(self.root)):
            self.assertEqual(self.cli('check', 'matlab')['views'], 1)

    def test_legacy_request_clock_relative_imports_and_private_stdout(self):
        from datetime import datetime, timezone
        fields = [dict(name='source_dir', type='path'), dict(name='tags', type='strings')]
        view = dict(view='main', options=['width', 'source_dir', 'tags'])
        self.place('matlab', entry=LEGACY, views=[view], option_groups=[dict(name='CustomFields', fields=fields)])
        (self.target / 'helper.py').write_text("TITLE = '已加载'\n", encoding='utf-8')
        now = datetime(2025, 10, 1, 13, tzinfo=timezone.utc)
        with self.registry.use(), patch.dict(os.environ, SNIPPET_PLUGIN_HOME=str(self.root / 'other')):
            self.assertEqual(runtime.check_plugin('matlab')['views'], 1)
            plan = self.plan(text='数据', source_dir=self.root / 'data', tags=('a', 'b'), width=431,
                             annotations=(Annotation('workspace', label='第一条'),))
            config = plan.spec.template.configure(plan, clock=lambda: now)
            pid = config.pop('pid')
            self.assertNotEqual(pid, os.getpid())
            self.assertNotEqual(str(pid), os.environ.get('SNIPPET_WORKER_PID'))
            self.assertEqual(config, dict(title='已加载', raw='数据', width=431, stamp=now.isoformat(), item=3,
                                          origin='defaults', label='第一条', view='main', boundary='viewport',
                                          home=str(self.home)))
        self.assertNotIn('_snippet_provider_matlab.plugin', sys.modules)

    def test_registry_hooks_share_the_view_contract_and_run_out_of_process(self):
        self.target.parent.mkdir(parents=True)
        self.registry_source().rename(self.target)
        data = self.root / 'input.bin'
        data.write_bytes(b'\x00\xff')
        with self.registry.use():
            runtime.check_plugin('matlab')
            plan = self.plan(input=data)
            self.assertEqual((plan.raw, plan.width, plan.font_size), ('', 640, 15))
            self.assertEqual(plan.spec.query.splitter('one|two'), ['one', 'two'])
            with RenderSession() as session:
                pages = list(session._pages(plan))
            self.assertEqual([(p.number, p.config['text'], p.config['width']) for p in pages],
                             [(1, '', 640), (2, 'second', 640)])
            inherit = catalog.REGISTRY.inheritance['matlab']
            inherited = dict(tabs='A', input=data)
            inherit(inherited, inherited.copy(), dict(text='replace'))
            self.assertEqual(inherited, dict(input=data))
            with self.assertRaisesRegex(ValueError, 'inherit may only remove'):
                inherit(inherited, {}, {})
            self.assertEqual(inherited, dict(input=data))
            with self.assertRaisesRegex(ValueError, 'tabs blocked'):
                self.plan(text='OK', tabs='A')
            with self.assertRaisesRegex(ValueError, '--text rejected'):
                self.plan(text='invalid')
        calls = [line.split() for line in (self.target / 'hooks.log').read_text().splitlines()]
        self.assertEqual({key for key, _ in calls}, {'register', 'defaults', 'rules', 'grid', 'splitter', 'inherit',
                                                     'binary', 'validate', 'configure', 'paginate'})
        self.assertNotIn(str(os.getpid()), {pid for _, pid in calls})
        self.assertNotIn('_snippet_provider_matlab.plugin', sys.modules)

    def test_describe_compiles_candidate_without_installed_copy_or_complete_metadata(self):
        self.place('matlab', entry="raise RuntimeError('wrong package')")
        package = self.registry_source()
        self.assertTrue(discovery.read_plugin(package).data['views'][0]['template']['paginate'])
        self.assertFalse((self.target / 'hooks.log').exists())
        with self.assertRaisesRegex(ValueError, 'TypeError'):
            self.registry_source(REGISTRY.replace('def validate(req, view)', 'def validate(req)'))

    def test_worker_keeps_the_request_generation_during_refresh(self):
        self.place('matlab', entry="def configure(plan, clock=None):\n"
                                   "    return {'old': hasattr(plan.request, 'sibling_flag')}\n")
        self.place('sibling', views=[dict(view='main', options=['sibling_flag'])],
                   option_groups=[dict(name='Sibling', fields=[dict(name='sibling_flag', type='bool')])])
        with self.registry.use():
            pinned = self.plan(text='before')
            self.state.write_text('["sibling"]')
            self.registry.refresh()
            with self.registry.use():
                current = self.plan(text='after')
                self.assertFalse(current.spec.template.configure(current)['old'])
            self.assertTrue(pinned.spec.template.configure(pinned)['old'])

    def test_failed_pagination_discards_partial_results_and_rechecks_registration(self):
        self.target.parent.mkdir(parents=True)
        self.registry_source().rename(self.target)
        source = self.target / 'plugin.py'
        with self.registry.use():
            plan = self.plan(input=self.target / 'index.html')
            config = plan.spec.template.configure(plan)
            paginate = plan.spec.template.paginate
            source.write_text(REGISTRY.replace('yield 2, dict', "raise RuntimeError('page failed')\n    yield 2, dict"))
            with self.assertRaisesRegex(ValueError, 'paginate.*page failed'):
                paginate(plan, config)
            source.write_text(REGISTRY.replace('yield 2, dict', 'yield 1, dict'))
            with self.assertRaisesRegex(ValueError, 'page numbers'):
                paginate(plan, config)
            source.write_text(REGISTRY.replace('paginate=pages', 'paginate=None'))
            with self.assertRaisesRegex(ValueError, 'views differs from plugin.json'):
                paginate(plan, config)
            source.write_text(REGISTRY)
            self.assertEqual([number for number, _ in paginate(plan, config)], [1, 2])

    def test_import_crash_and_invalid_configuration_recover_in_same_registry(self):
        entry = self.place('matlab').with_name('plugin.py')
        with self.registry.use():
            plan = self.plan(text='ok')
            for code, message in [('import os\nos._exit(23)', '23'), ('import os\nos._exit(0)', '异常退出'),
                                  ("raise SystemExit('stopped')", 'stopped'), ('configure = None', 'configure')]:
                with self.subTest(code=code), self.assertRaisesRegex(ValueError, message):
                    entry.write_text(code)
                    runtime.check_plugin('matlab')
            for result, message in [('[]', 'dictionary'), ("{'x': float('nan')}", 'JSON'),
                                    ("{'x': object()}", 'JSON'), ("os._exit(29)", '29')]:
                with self.subTest(result=result), self.assertRaisesRegex(ValueError, message):
                    entry.write_text('import os\ndef configure(plan, clock=None):\n    return ' + result)
                    plan.spec.template.configure(plan)
            entry.write_text(ENTRY)
            self.assertEqual(runtime.check_plugin('matlab')['views'], 1)
            self.assertEqual(plan.spec.template.configure(plan)['text'], 'ok')
            self.assertFalse(self.state.exists())

    def test_timeout_kills_stuck_hook_and_next_request_starts_clean(self):
        entry = self.place('matlab').with_name('plugin.py')
        with self.registry.use():
            plan = self.plan(text='recovered')
            with patch.dict(os.environ, SNIPPET_PLUGIN_TIMEOUT='1.5'):
                entry.write_text('import time\ntime.sleep(60)\n' + ENTRY)
                started = time.monotonic()
                with self.assertRaisesRegex(ValueError, '超时'):
                    runtime.check_plugin('matlab')
                entry.write_text('import time\ndef configure(plan, clock=None):\n    time.sleep(60)\n')
                with self.assertRaisesRegex(ValueError, 'configure.*超时'):
                    plan.spec.template.configure(plan)
                self.assertLess(time.monotonic() - started, 15)
            entry.write_text(ENTRY)
            self.assertEqual(plan.spec.template.configure(plan)['text'], 'recovered')
            self.assertFalse(self.state.exists())

    @skipUnless(os.name == 'posix', 'POSIX process groups')
    def test_crashed_worker_does_not_leave_its_helper_running(self):
        lock = self.root / 'helper.lock'
        self.place('matlab', entry=f'''
import fcntl, os, subprocess, sys
with open({str(lock)!r}, 'w') as stream:
    fcntl.flock(stream, fcntl.LOCK_EX)
    subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(10)'], pass_fds=(stream.fileno(),))
    os._exit(32)
''')
        with self.registry.use(), self.assertRaisesRegex(ValueError, '32'):
            runtime.check_plugin('matlab')
        # An inherited file description keeps the lock until the last helper exits.
        check = 'import fcntl, sys\nf = open(sys.argv[1])\nfcntl.flock(f, fcntl.LOCK_EX)'
        subprocess.run([sys.executable, '-B', '-c', check, lock], check=True, timeout=3)

    def test_invalid_timeout_stops_before_launching_external_code(self):
        self.place('matlab')
        with self.registry.use(), patch.object(subprocess, 'Popen') as launch:
            for timeout in ('0', '-2', 'nan', 'inf', 'bad'):
                with self.subTest(timeout=timeout), patch.dict(os.environ, SNIPPET_PLUGIN_TIMEOUT=timeout):
                    with self.assertRaisesRegex(ValueError, 'SNIPPET_PLUGIN_TIMEOUT'):
                        runtime.check_plugin('matlab')
            launch.assert_not_called()
