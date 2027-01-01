import contextlib
import unittest
from pathlib import Path

from scripts.apps.creative import VIEWS as CREATIVE_VIEWS
from scripts.cli import make_parser
from scripts.commands.render import read_requests
from scripts.core.plan import make_plans
from scripts.engines.browser import Browser, GUI_ROOT


class WorkspaceCase:
    @classmethod
    def setUpClass(cls):
        cls.gui = Browser()
        cls.addClassCleanup(cls.gui.close)
        try:
            cls.gui._launch()
        except ValueError as exc:
            if 'requirements.txt' in str(exc) or "Executable doesn't exist" in str(exc):
                raise unittest.SkipTest(str(exc).splitlines()[0]) from exc
            raise

    def plan(self, *args):
        req = next(read_requests([*args, '--output', 'unused.png'], make_parser()))
        return next(make_plans(req))

    @contextlib.contextmanager
    def page(self, *args):
        plan = self.plan(*args)
        template = plan.spec.template
        page = self.gui.browser.new_page(viewport={'width': plan.width, 'height': 720},
                                         offline=True, service_workers='block')
        urls = []
        page.on('request', lambda req: urls.append(req.url))
        try:
            page.goto((GUI_ROOT / template.folder / 'index.html').as_uri())
            page.evaluate(template.function, template.configure(plan))
            root = page.locator(template.selector)
            self.assertEqual(root.bounding_box()['width'], plan.width)
            self.assertEqual(root.evaluate('node => node.scrollWidth'), plan.width)
            yield page
            self.assertTrue(urls and all(url.startswith('file:') for url in urls))
            self.assertFalse(page.locator('iframe').count())
            allow_screen = plan.spec.app == 'windows-client' and plan.spec.view == 'browser'
            if not allow_screen and plan.spec.app not in ('jupyter', 'vmware', 'jianying') and plan.spec.app not in CREATIVE_VIEWS:
                self.assertFalse(page.locator('img').count())
            else:
                self.assertTrue(page.locator('img').evaluate_all(
                    r"imgs => imgs.every(i => /^data:image\/(png|jpeg);base64,/.test(i.src) && i.naturalWidth > 0)"))
        finally:
            page.close()

    def scene(self, preset, name, *args):
        folder = Path(__file__).resolve().parents[1] / 'examples' / 'creative'
        return self.page('--app', preset, '--input', str(folder / (name + '.json')), *args)

    def access(self, view, *args):
        catalog = Path(__file__).resolve().parents[1] / 'examples' / 'access' / 'school.json'
        return self.page('--app', 'access', '--catalog-file', str(catalog), '--view', view, *args)

    def ssms(self, view, *args, preset='ssms', source=None, results=()):
        folder = Path(__file__).resolve().parents[1] / 'examples' / 'ssms'
        files = ['--input', str(folder / source)] if source else []
        for name in results:
            files.extend(['--result', str(folder / name)])
        return self.page('--app', preset, '--catalog-file', str(folder / 'gradebook.json'),
                         '--view', view, *files, *args)

    def client(self, view, *args, preset='win11'):
        return self.scene(preset, '../windows-client/school', '--view', view, *args)

    def server(self, view, *args):
        return self.scene('winserver', '../windows-server/school', '--view', view, *args)
