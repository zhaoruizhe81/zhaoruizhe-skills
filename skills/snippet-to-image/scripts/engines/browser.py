"""Offline Chromium session. Isolate software windows and reuse the document surface."""
import base64
import io
import json
import sys
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlsplit

from PIL import Image

from ..core.limits import MAX_GUI_SIDE, MAX_PIXELS, check_canvas
from ..fonts import application_font
from ..plugins.lifecycle import plugin_timeout, scoped

if TYPE_CHECKING:
    from ..apps.registry import Template
    from ..core.request import Request

GUI_ROOT = Path(__file__).resolve().parents[2] / 'gui'


@dataclass(frozen=True)
class RenderPage:
    number: int | None
    template: 'Template | None'
    config: dict
    request: 'Request'


def _document_data(value):
    # Avoid a separate Playwright protocol wrapper around every run and cell.
    return json.dumps(value, separators=(',', ':'), allow_nan=False)


@scoped
def _capture_script():
    return (GUI_ROOT / 'components' / 'capture.js').read_text(encoding='utf-8')


def _evaluate(page, function, arg, external):
    if not external:
        return page.evaluate(function, arg)
    # evaluate has no timeout. A truthy wrapper makes even a void renderer run once.
    expression = f'async arg => [await (\n{function}\n)(arg)]'
    return page.wait_for_function(expression, arg=arg).json_value()[0]


def _capture_area(page, template, request, targets=None, *, external=False):
    if request and (request.region or request.annotations):
        if template:
            from ..apps.surfaces import SURFACES
            targets = SURFACES[template.folder].targets
        params = dict(targets=targets, region=request.region or 'workspace', scale=1 if template else request.scale,
                      marks=[asdict(mark) for mark in request.annotations])
        _evaluate(page, _capture_script(), params, external)
        return page.locator('#snippet-capture')
    return page.locator(template.selector if template else '#workspace')


def _open_template(page, template):
    from ..plugins.assets import page_assets
    from ..plugins.discovery import by_id
    owner = template.folder.partition('/')[0]
    assets = page_assets(owner)
    entry = f'{template.folder}/index.html'
    if entry not in assets.pages:
        raise ValueError(f'{template.name}: missing local template {entry}')
    external = not by_id()[owner].builtin
    if external:
        page.set_default_timeout(1000 * min(5, plugin_timeout()))

    def serve(route):
        url = urlsplit(route.request.url)
        if url.scheme != 'https' or url.netloc != 'snippet.invalid':
            return route.abort()
        try:
            name = unquote(url.path[1:], errors='strict')
            resource = assets.resource(name)
            if name in assets.pages:
                return route.fulfill(body=assets.pages[name], content_type='text/html; charset=utf-8')
            return route.fulfill(path=resource)
        except (OSError, ValueError):
            return route.abort()

    page.route('**/*', serve)
    page.goto(f'https://snippet.invalid/{entry}')
    return external


class Browser(ExitStack):
    browser = None
    _document = None
    _query = None

    def _launch(self):
        try:
            from playwright.sync_api import Error, TimeoutError, sync_playwright
        except ImportError:
            raise ValueError('Rendering needs python3 -m pip install -r requirements.txt '
                             'and python3 -m playwright install chromium') from None
        self.error = Error
        self.timeout_error = TimeoutError
        try:
            engine = self.enter_context(sync_playwright())
            self.browser = engine.chromium.launch()
            self.callback(self.browser.close)
        except Error as exc:
            raise ValueError(f'Rendering needs Chromium (python3 -m playwright install chromium): {exc}') from None

    def render(self, page):
        if page.template:
            return self.image(page.template, page.config, page.request.scale, request=page.request)
        return self.block_image(page.config, crop=True, request=page.request)

    def _document_page(self):
        if self._document is None:
            page = self.browser.new_page(offline=True, service_workers='block', device_scale_factor=1)
            self.callback(page.close)
            page.goto((GUI_ROOT / 'components' / 'document.html').as_uri())
            # Inline the local stylesheet once so detached grid images can share it.
            page.evaluate("css => document.getElementById('grid-style').textContent = css",
                          (GUI_ROOT / 'components' / 'datagrid.css').read_text(encoding='utf-8'))
            self._cdp = page.context.new_cdp_session(page)
            self._fonts = set()
            self._document = page
        return self._document

    def _prepare_document(self, block):
        page = self._document_page()
        parts = (block['query'], block['result']) if block['kind'] == 'query-result' else (block,)
        for part in parts:
            family = part['font']
            if family in self._fonts:
                continue
            font = application_font(family)
            if font:
                data = base64.b64encode(font.read_bytes()).decode('ascii')
                page.evaluate('''async ([family, data]) => {
                    const face = new FontFace(family, `url(data:font/ttf;base64,${data})`);
                    document.fonts.add(await face.load());
                }''', [family, data])
            self._fonts.add(family)
        return page

    def measure_grid(self, block):
        if not self.browser:
            self._launch()
        try:
            return self._prepare_document(block).evaluate('s => window.measureDataGrid(JSON.parse(s))',
                                                          _document_data(block))
        except self.error as exc:
            raise ValueError(f'grid: {str(exc).splitlines()[0]}') from None

    def _tiles(self, x, y, width, height):
        # CDP captures beyond the viewport without scrolling or rounding a CSS scale.
        image = None
        # Keep each uncompressed tile at or below 64 MiB, including alpha.
        side = min(MAX_GUI_SIDE, 4096)
        for top in range(0, height, side):
            for left in range(0, width, side):
                w, h = min(side, width - left), min(side, height - top)
                clip = dict(x=x + left, y=y + top, width=w, height=h, scale=1)
                png = self._cdp.send('Page.captureScreenshot', dict(clip=clip, captureBeyondViewport=True,
                                                                    optimizeForSpeed=True))
                with Image.open(io.BytesIO(base64.b64decode(png['data']))) as tile:
                    if tile.size != (w, h):
                        raise ValueError('Chromium returned an incomplete screenshot')
                    if tile.size == (width, height):
                        return tile.convert('RGB')
                    if image is None:
                        image = Image.new('RGB', (width, height))
                    image.paste(tile, (left, top))
        return image

    def block_image(self, block, *, crop=False, request=None):
        if not self.browser:
            self._launch()
        try:
            page = self._prepare_document(block)
            names = set()
            if request:
                names.update(mark.target for mark in request.annotations)
                if request.region:
                    names.add(request.region)
            query = block.get('query')
            reuse = query is not None and query is self._query and self._query_crop == crop
            self._query = None
            data = dict(block=dict(block, query=None) if reuse else block, crop=crop, names=sorted(names),
                        reuse=reuse, maxPixels=MAX_PIXELS, maxSide=MAX_GUI_SIDE)
            result = page.evaluate('s => window.buildDocument(JSON.parse(s))', _document_data(data))
            self._query = query
            self._query_crop = crop
            if 'png' in result:
                with Image.open(io.BytesIO(base64.b64decode(result['png']))) as image:
                    check_canvas(*image.size)
                    return image.convert('RGB')
            if names:
                bounds = _capture_area(page, None, request, result['targets']).bounding_box()
            else:
                bounds = result['bounds']
            if not bounds:
                raise ValueError('document has no visible workspace')
            check_canvas(bounds['width'], bounds['height'])
            return self._tiles(**{key: round(value) for key, value in bounds.items()})
        except self.error as exc:
            raise ValueError(f'document: {str(exc).splitlines()[0]}') from None

    def screenshot(self, template, config, scale, *, request=None):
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
                external = _open_template(page, template)
                warnings = _evaluate(page, template.function, config, external)
                if external and warnings is not None and not (
                        isinstance(warnings, list) and all(isinstance(w, str) for w in warnings)):
                    raise ValueError(f'插件 {template.folder} 的 {template.function} 应返回空值或警告字符串数组')
                for warning in warnings or ():
                    print(f'{template.name}: {warning}', file=sys.stderr)
                area = _capture_area(page, template, request, external=external)
                bounds = area.bounding_box()
                if not bounds:
                    raise ValueError(f'{template.name} has no visible workspace')
                check_canvas(bounds['width'] * scale, bounds['height'] * scale, gui=True)
                return area.screenshot(animations='disabled')
            finally:
                page.close()
        except self.error as exc:
            reason = '页面渲染超时 ' if isinstance(exc, self.timeout_error) else ''
            raise ValueError(f'{template.name}: {reason}{str(exc).splitlines()[0]}') from None

    def image(self, template, config, scale, *, request=None):
        return Image.open(io.BytesIO(self.screenshot(template, config, scale, request=request)))
