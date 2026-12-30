"""One lazy Chromium process per render session, a fresh offline page per screenshot."""
import io
import sys
from contextlib import ExitStack
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from PIL import Image

from ..core.limits import MAX_GUI_SIDE, check_canvas

GUI_ROOT = Path(__file__).resolve().parents[2] / 'gui'


@lru_cache(maxsize=1)
def _capture_script():
    return (GUI_ROOT / 'components' / 'capture.js').read_text(encoding='utf-8')


def _capture_area(page, template, request):
    if request and (request.region or request.annotations):
        from ..apps.surfaces import SURFACES
        page.evaluate(_capture_script(), dict(targets=SURFACES[template.folder].targets,
                                               region=request.region or 'workspace',
                                               marks=[asdict(mark) for mark in request.annotations]))
        return page.locator('#snippet-capture')
    return page.locator(template.selector)


class Browser(ExitStack):
    browser = None

    def _launch(self):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            raise ValueError('GUI rendering needs python3 -m pip install -r requirements-gui.txt '
                             'and python3 -m playwright install chromium') from None
        self.error = Error
        try:
            engine = self.enter_context(sync_playwright())
            self.browser = engine.chromium.launch()
            self.callback(self.browser.close)
        except Error as exc:
            raise ValueError(f'GUI rendering needs Chromium (python3 -m playwright install chromium): {exc}') from None

    def screenshot(self, template, config, scale, *, request=None):
        path = GUI_ROOT / template.folder / 'index.html'
        if not path.is_file():
            raise ValueError(f'{template.name}: missing local template {path}')
        if request and request.ui_scale != 1:
            # The CSS grid was reflowed to an integer width. Correct rounding here.
            width = request.width or template.defaults(request)[0]
            scale *= width / config['width']
        if config['width'] * scale > MAX_GUI_SIDE + 1e-6:
            raise ValueError(f'{template.name} image too wide. Reduce --width or --scale')
        if not self.browser:
            self._launch()
        try:
            page = self.browser.new_page(viewport={'width': config['width'], 'height': 720},
                                         device_scale_factor=scale, offline=True, service_workers='block')
            try:
                page.goto(path.as_uri())
                warnings = page.evaluate(template.function, config)
                for warning in warnings:
                    print(f'{template.name}: {warning}', file=sys.stderr)
                area = _capture_area(page, template, request)
                bounds = area.bounding_box()
                if not bounds:
                    raise ValueError(f'{template.name} has no visible workspace')
                check_canvas(bounds['width'] * scale, bounds['height'] * scale, gui=True)
                return area.screenshot(animations='disabled')
            finally:
                page.close()
        except self.error as exc:
            raise ValueError(f'{template.name}: {str(exc).splitlines()[0]}') from None

    def image(self, template, config, scale, *, request=None):
        return Image.open(io.BytesIO(self.screenshot(template, config, scale, request=request)))
