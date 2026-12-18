"""离屏导出 Orange 原生组件 PNG，在标准输出打印 JSON 清单。"""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from AnyQt.QtCore import Qt
from AnyQt.QtGui import QImage
from AnyQt.QtWidgets import QApplication
from orangewidget.utils.overlay import MessageOverlayWidget

if __package__:
    from scripts.render_workflow import open_workflow
else:
    from render_workflow import open_workflow

SCORES = 'Orange.widgets.evaluate.owtestandscore.OWTestAndScore'
MATRIX = 'Orange.widgets.evaluate.owconfusionmatrix.OWConfusionMatrix'
TREE = 'Orange.widgets.visualize.owtreeviewer.OWTreeGraph'

# 空组件的工具栏也能通过像素检查，另核对每种组件的实际内容。
HAS_CONTENT = {
    'Orange.widgets.data.owtable.OWTable': lambda w: w.input and len(w.input.table),
    SCORES: lambda w: w.learners and all(s.results and s.results.success for s in w.learners.values()),
    MATRIX: lambda w: w.results is not None and w.selected_learner,
    TREE: lambda w: w.root_node is not None,
    'Orange.widgets.visualize.owscatterplot.OWScatterPlot':
        lambda w: w.valid_data is not None and w.valid_data.any(),
    'Orange.widgets.visualize.owboxplot.OWBoxPlot': lambda w: w.box_scene.items(),
    'Orange.widgets.visualize.owdistributions.OWDistributions': lambda w: w.var is not None and len(w.data),
    'Orange.widgets.evaluate.owrocanalysis.OWROCAnalysis':
        lambda w: w.results is not None and w.selected_classifiers,
}


def select_nodes(nodes, titles):
    if not titles:
        selected = [n for n in nodes if n.description.qualified_name in HAS_CONTENT]
        if not selected:
            raise ValueError('工作流中没有可导出的组件')
        return selected
    selected = []
    for title in titles:
        matches = [n for n in nodes if n.title == title]
        if not matches and title == 'Test & Score':
            matches = [n for n in nodes if n.title == 'Test and Score' and n.description.qualified_name == SCORES]
        if not matches:
            raise ValueError(f'找不到组件 {title!r}')
        if len(matches) > 1:
            raise ValueError(f'多个组件同名 {title!r}')
        node = matches[0]
        if node.description.qualified_name not in HAS_CONTENT:
            raise ValueError(f'不支持导出组件 {title!r}')
        if node not in selected:
            selected.append(node)
    return selected


def save_png(image, path, expected_size):
    if image.isNull() or image.size() != expected_size or image.width() < 640 or image.height() < 400:
        raise ValueError(f'{path.name} 截图尺寸异常 {image.width()}x{image.height()}')
    if not image.save(str(path), 'PNG'):
        raise OSError(f'PNG 写入失败 {path}')
    saved = QImage(str(path))
    if saved.size() != expected_size:
        raise OSError(f'PNG 回读尺寸异常 {path}')
    thumb = saved.scaled(128, 80, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    levels = [color.lightness() for y in range(thumb.height()) for x in range(thumb.width())
              if (color := thumb.pixelColor(x, y)).alpha() > 0]
    # 去掉极少量孤立像素，避免单个噪点把空白截图判为有效。
    levels.sort()
    if len(levels) < 40 or levels[-20] - levels[19] < 20:
        raise ValueError(f'{path.name} 图片空白')
    return dict(file=path.name, width=saved.width(), height=saved.height())


def capture(widget, node, path):
    app = QApplication.instance()
    kind = node.description.qualified_name
    widget.showNormal()
    try:
        # Orange 首次 show 时会恢复用户保存的窗口尺寸。
        size = {MATRIX: (960, 560), SCORES: (1120, 620)}.get(kind, (1280, 800))
        widget.resize(*size)
        app.processEvents()
        for tip in widget.findChildren(MessageOverlayWidget):
            tip.hide()
        if not HAS_CONTENT[kind](widget):
            raise ValueError(f'{node.title} 缺少可展示的数据或结果')
        if kind == TREE:
            bounds = widget.scene.itemsBoundingRect().adjusted(-12, -12, 12, 12)
            widget.scene_view.setSceneRect(bounds)
            widget.scene_view.fitInView(bounds, Qt.KeepAspectRatio)
        elif kind == SCORES:
            view = widget.score_table.view
            view.horizontalHeader().setMinimumSectionSize(80)
            view.resizeColumnsToContents()
            view.resizeRowsToContents()
        app.processEvents()
        image = widget.grab().toImage()
        size = widget.size() * widget.devicePixelRatioF()
        return dict(title=node.title, **save_png(image, path, size))
    finally:
        widget.hide()


def export(ows, out, titles=None, deadline_ms=60000):
    if deadline_ms <= 0:
        raise ValueError('--deadline-ms 须为正数')
    out = out.absolute()
    if out.exists() or out.is_symlink():
        raise FileExistsError(f'输出目录已存在 {out}')
    out.parent.mkdir(parents=True, exist_ok=True)
    manifest = []
    with TemporaryDirectory(dir=out.parent, prefix='.orange-widgets-') as tmp:
        stage = Path(tmp) / 'widgets'
        stage.mkdir()
        with open_workflow(ows.resolve(), deadline_ms=deadline_ms, strict=False) as (model, _, _):
            for node in select_nodes(model.nodes, titles):
                # 非严格模式允许等待交互选择的空分支。显式指定空组件仍须报错。
                links = model.find_links(sink_node=node)
                if not titles and links and all(link.runtime_state() == link.Empty for link in links):
                    print(f'WARN: 跳过等待选择的组件 {node.title}', file=sys.stderr)
                    continue
                stem = re.sub(r'[^\w-]+', '-', node.title).strip('-')[:60] or 'widget'
                path = stage / f'{len(manifest) + 1:02d}-{stem}.png'
                manifest.append(capture(model.widget_for_node(node), node, path))
        if not manifest:
            raise ValueError('工作流中没有可导出的组件')
        if out.exists() or out.is_symlink():
            raise FileExistsError(f'输出目录已存在 {out}')
        stage.rename(out)
    return {'widgets': manifest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ows', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path, metavar='NEWDIR')
    parser.add_argument('--widget', action='append', metavar='TITLE', help='按节点标题选择，可重复，默认全部')
    parser.add_argument('--deadline-ms', type=int, default=60000)
    args = parser.parse_args()
    try:
        with redirect_stdout(sys.stderr):
            result = export(args.ows, args.out, args.widget, args.deadline_ms)
    except Exception as exc:
        parser.exit(1, f'FAIL: {type(exc).__name__}: {exc}\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
