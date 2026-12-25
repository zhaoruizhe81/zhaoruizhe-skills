"""One lazy Chromium process per render session, a fresh offline page per screenshot."""
import io
import sys
from contextlib import ExitStack
from pathlib import Path

from PIL import Image

GUI_ROOT = Path(__file__).resolve().parents[2] / 'gui'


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

    def screenshot(self, template, config, scale):
        path = GUI_ROOT / template.folder / 'index.html'
        if not path.is_file():
            raise ValueError(f'{template.name}: missing local template {path}')
        if config['width'] * scale > 16384:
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
                area = page.locator(template.selector)
                bounds = area.bounding_box()
                if (not bounds or max(bounds['height'], bounds['width']) * scale > 16384 or
                        bounds['width'] * bounds['height'] * scale ** 2 > 64_000_000):
                    raise ValueError(f'{template.name} image too large. Shorten the input or reduce --width or --scale')
                return area.screenshot(animations='disabled')
            finally:
                page.close()
        except self.error as exc:
            raise ValueError(f'{template.name}: {str(exc).splitlines()[0]}') from None

    def image(self, template, config, scale):
        return Image.open(io.BytesIO(self.screenshot(template, config, scale)))
