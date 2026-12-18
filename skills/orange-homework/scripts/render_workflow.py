"""离屏渲染 Orange 工作流，可同时导出 Test & Score 的评估结果。"""
import argparse
import json
import math
import os
import shutil
import sys
import time
from collections import defaultdict
from contextlib import ExitStack, contextmanager, redirect_stdout
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from AnyQt.QtCore import QEvent, QRectF
from AnyQt.QtGui import QImage, QPainter, QColor
from AnyQt.QtWidgets import QApplication
from orangecanvas.scheme.link import SchemeLink
from orangecanvas.canvas.items.linkitem import LinkItem
from orangecanvas.canvas.items.nodeitem import NodeItem


def selection_output(channel):
    return (channel.id in {'selected_data', 'selected-data', 'selected_predictions', 'selection'}
            or channel.name in {'Selected Data', 'Selected Predictions', 'Selection'})


def check_links(model, scene):
    links = model.find_links()
    items = [item for item in scene.items() if isinstance(item, LinkItem)]
    if not links or len(items) != len(links):
        raise ValueError(f'link count: workflow={len(links)}, scene={len(items)}')
    incoming = defaultdict(list)
    pending, empty, waiting = [], {}, {}
    for link in links:
        incoming[link.sink_node].append(link)
        label = f'{link.source_node.title} [{link.source_channel.name}] -> {link.sink_node.title}'
        if not link.enabled:
            raise ValueError(f'disabled link: {label}')
        state = link.runtime_state()
        drawn = scene.item_for_link(link).runtimeState()
        if state == SchemeLink.Empty and drawn == LinkItem.Empty:
            if selection_output(link.source_channel):
                waiting[link] = f'Selection: {label} Empty，等待用户选择'
            else:
                empty[link] = label
        elif state != SchemeLink.Active or drawn != LinkItem.Active:
            reason = 'Pending' if (state | drawn) & SchemeLink.Pending else 'not active'
            pending.append(f'{label} {reason} (state={state:#x}, scene={drawn:#x})')

    # 只有全部输入都在等选择时，才把下游空输出归因于交互。混合输入仍按核心流检查。
    while True:
        downstream = [link for link in empty if incoming[link.source_node]
                      and all(src in waiting for src in incoming[link.source_node])]
        if not downstream:
            break
        for link in downstream:
            waiting[link] = f'Downstream: {empty.pop(link)} Empty，等待上游选择'
    pending.extend(f'{label} Empty' for label in empty.values())
    return pending, list(waiting.values())


def wait_ready(app, model, scene, deadline_ms, errors, strict=False):
    # finished 仅表示当前信号队列为空，延迟任务仍可能继续发信号。
    deadline = time.monotonic() + deadline_ms / 1000
    stable = previous = None
    while True:
        app.processEvents()
        if errors:
            raise RuntimeError(errors[0])
        pending, warnings = check_links(model, scene)
        for node in model.nodes:
            for message in node.state_messages():
                if message.severity == message.Error and message.contents:
                    raise RuntimeError(f'{node.title}: {message.contents}')
            if node.state():
                pending.append(f'{node.title} state={hex(node.state())}')
        now = time.monotonic()
        if now >= deadline:
            raise TimeoutError(f'{deadline_ms}ms deadline: ' + (', '.join(pending) or 'settling'))
        if pending:
            stable = None
        elif stable is None or warnings != previous:
            stable = now
            previous = warnings
        elif now - stable >= 0.25:
            if strict and warnings:
                raise RuntimeError('strict: ' + ', '.join(warnings))
            return warnings
        time.sleep(min(0.015, deadline - now))


def render(scene, scale):
    scene.clearSelection()
    for item in scene.items():
        if isinstance(item, NodeItem):
            item.setProcessingState(False)
            item.setProgress(-1)
    rect = scene.itemsBoundingRect().adjusted(-30, -30, 30, 30)
    img = QImage(int(rect.width() * scale), int(rect.height() * scale), QImage.Format_ARGB32)
    if img.isNull():
        raise ValueError('invalid image size')
    img.fill(QColor('white'))
    painter = QPainter(img)
    try:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)
        scene.render(painter, target=QRectF(0, 0, img.width(), img.height()), source=rect)
    finally:
        painter.end()
    return img


def publish(img, out, metrics_path, metrics):
    with ExitStack() as stack:
        def stage(path):
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_dir():
                raise IsADirectoryError(str(path))
            with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                name = Path(tmp.name)
            stack.callback(name.unlink, missing_ok=True)
            return name

        png = stage(out)
        if not img.save(str(png), 'PNG') or QImage(str(png)).size() != img.size():
            raise OSError(f'PNG save failed: {out}')
        if not metrics_path:
            png.replace(out)
            return
        data = stage(metrics_path)
        data.write_text(json.dumps(metrics, ensure_ascii=False, allow_nan=False, indent=2) + '\n',
                        encoding='utf-8')
        # 两次替换之间只有指标需要回滚，PNG 在最后一步才会被覆盖。
        backup = None
        if metrics_path.exists() or metrics_path.is_symlink():
            folder = stack.enter_context(TemporaryDirectory(dir=metrics_path.parent))
            backup = Path(folder) / 'previous.json'
            shutil.copy2(metrics_path, backup, follow_symlinks=False)
        data.replace(metrics_path)
        try:
            png.replace(out)
        except BaseException:
            if backup is None:
                metrics_path.unlink(missing_ok=True)
            else:
                backup.replace(metrics_path)
            raise


# Qt 会在最后一个 Python 引用释放时销毁应用。连续打开工作流时也复用同一实例。
_app = None


@contextmanager
def open_workflow(ows: Path, deadline_ms=60000, strict=False):
    """打开可信工作流并等待信号稳定。模型、信号管理器和场景仅在上下文中使用。"""
    global _app
    if deadline_ms <= 0:
        raise ValueError('deadline must be positive')
    _app = QApplication.instance() or QApplication([])
    from Orange.canvas import config as ocfg
    from orangecanvas import config as cconfig
    from orangecanvas.registry import WidgetRegistry, cache
    from orangecanvas.scheme.signalmanager import SignalManager
    from orangecanvas.document.schemeedit import SchemeEditWidget

    cfg = ocfg.Config()
    cconfig.set_default(cfg)
    cconfig.init()
    registry = WidgetRegistry()
    discovery = cfg.widget_discovery(registry, cached_descriptions=cache.registry_cache())
    discovery.run(cfg.widgets_entry_points())
    model = cfg.workflow_constructor()
    model.set_runtime_env('basedir', str(ows.resolve().parent))
    manager = model.findChild(SignalManager)
    manager.pause()
    errors = []
    previous = sys.excepthook

    def capture(kind, value, traceback):
        errors.append(f'{kind.__name__}: {value}')
        previous(kind, value, traceback)

    sys.excepthook = capture
    try:
        with ows.open('rb') as stream:
            model.load_from(stream, registry=registry)
        for node in model.nodes:
            if model.widget_for_node(node) is None:
                raise RuntimeError(f'{node.title}: widget creation failed')
        editor = SchemeEditWidget()
        editor.setRegistry(registry)
        editor.setScheme(model)
        scene = editor.scene()
        manager.resume()
        for warning in wait_ready(_app, model, scene, deadline_ms, errors, strict):
            print(f'WARN: {warning}', file=sys.stderr)
        yield model, manager, scene
    finally:
        try:
            manager.pause()
            model.clear()
            QApplication.sendEvent(model, QEvent(QEvent.Close))
            _app.processEvents()
        finally:
            sys.excepthook = previous
    if errors:
        raise RuntimeError(errors[0])


def data_sources(model):
    from Orange.widgets.data.owcsvimport import OWCSVFileImport
    from Orange.widgets.data.owfile import OWFile

    for node in model.nodes:
        widget = model.widget_for_node(node)
        if isinstance(widget, OWCSVFileImport):
            item = widget.current_item()
            if item is not None and item.path():
                yield Path(item.path())
        elif isinstance(widget, OWFile) and widget.source == widget.LOCAL_FILE and widget.loaded_file:
            yield Path(widget.loaded_file)


def protect_inputs(outputs, inputs):
    for source in inputs:
        for dest in outputs:
            if (source.resolve() == dest.resolve()
                    or (source.exists() and dest.exists() and source.samefile(dest))):
                raise ValueError(f'input and output paths must differ: {source}, {dest}')


def run(args):
    outputs = [args.out]
    if args.metrics:
        protect_inputs(outputs, [args.metrics])
        png, data = args.out.resolve(), args.metrics.resolve()
        if png in data.parents or data in png.parents:
            raise ValueError('output paths must not contain one another')
        outputs.append(args.metrics)
    protect_inputs(outputs, [p for p in (args.ows, args.expect_csv) if p])
    if args.out.suffix.lower() != '.png':
        raise ValueError('--out must have a .png suffix')
    if args.metrics and args.metrics.suffix.lower() != '.json':
        raise ValueError('--metrics must have a .json suffix')
    if not math.isfinite(args.scale) or args.scale <= 0:
        raise ValueError('scale must be positive')
    with open_workflow(args.ows, args.deadline_ms, args.strict) as (model, manager, scene):
        protect_inputs(outputs, data_sources(model))
        metrics = None
        if (args.metrics or args.expect_target is not None or args.expect_rows is not None
                or args.expect_model or args.expect_csv):
            if __package__:
                from .workflow_metrics import evaluation_metrics
            else:
                from workflow_metrics import evaluation_metrics
            metrics = evaluation_metrics(model, manager, args)
        img = render(scene, args.scale)
        pending, warnings = check_links(model, scene)
        if pending or (args.strict and warnings):
            raise RuntimeError(', '.join(pending + warnings))
        links = len(model.find_links())
    publish(img, args.out, args.metrics, metrics)
    return dict(ok=True, warnings=warnings, links=links, empty=len(warnings), out=str(args.out),
                width=img.width(), height=img.height(), metrics=str(args.metrics) if args.metrics else None)


class RenderParser(argparse.ArgumentParser):
    json_errors = False

    def error(self, message):
        if self.json_errors:
            print(json.dumps(dict(ok=False, warnings=[], error=message), ensure_ascii=False))
            self.exit(2)
        super().error(message)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = RenderParser(description=__doc__)
    parser.json_errors = '--json' in argv
    parser.add_argument('--ows', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--scale', type=float, default=1.5)
    parser.add_argument('--deadline-ms', type=int, default=60000)
    parser.add_argument('--metrics', type=Path)
    parser.add_argument('--expect-target')
    parser.add_argument('--expect-rows', type=int)
    parser.add_argument('--expect-model', action='append', metavar='TITLE')
    parser.add_argument('--expect-csv', type=Path)
    parser.add_argument('--strict', '--strict-links', action='store_true', help='等待交互的空连线也视作失败')
    parser.add_argument('--json', action='store_true', help='标准输出仅打印结构化运行结果')
    args = parser.parse_args(argv)
    try:
        with redirect_stdout(sys.stderr if args.json else sys.stdout):
            result = run(args)
    except Exception as exc:
        result = dict(ok=False, warnings=[], error=f'{type(exc).__name__}: {exc}')
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    elif result['ok']:
        print(f"links={result['links']} empty(dashed)={result['empty']}")
        print('saved', args.out, result['width'], 'x', result['height'])
    else:
        print(f"FAIL: {result['error']}", file=sys.stderr)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
