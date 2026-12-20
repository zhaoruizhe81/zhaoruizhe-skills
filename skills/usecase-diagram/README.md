# UML 用例图渲染器

从 JSON 生成 SVG 和高清 PNG。两种格式共用节点位置、连线路径、标签、标题和画布。建议使用 Python 3.10 及以上版本，在本目录执行命令。SVG 和布局检查仅用标准库。导出 PNG 需安装 `python3 -m pip install 'Pillow>=10.1'`，中文图还需要系统安装中文字体。

## 快速开始

```sh
python3 -m usecase_diagram examples/simple.json -o output/simple.svg
python3 -m usecase_diagram examples/library_complex.json --check-layout
python3 -m usecase_diagram examples/library_complex.json --theme thesis --auto-optimize -o output/library.svg --report output/report.json
python3 -m usecase_diagram examples/library_complex.json --theme thesis --auto-optimize -o output/library.png --png-width 2400
```

`-` 从标准输入读取 JSON。`-o` 按扩展名推断格式，也可用 `--format svg` 或 `--format png` 指定。输出目录自动创建。输入、图片和报告请使用不同路径。`--check-layout` 将评分 JSON 打印到标准输出，`--report` 写入文件，两者均可单独使用。发现布局问题时仍会生成报告并正常退出，输入或渲染错误会返回非零状态。

`--theme thesis` 保留黑白线稿，优先使用宋体或 Noto Serif CJK SC。SVG 由查看器选字体，PNG 从本机字体加载并缓存。未安装目标字体时会回退，跨机器交付前请检查中文显示。

PNG 默认 `--scale 3`，按条带扫描并裁去多余白边。仅指定 `--png-width` 或 `--png-height` 可保持比例并在裁剪后恢复目标尺寸，同时指定两者可能拉伸图形。指定尺寸优先于倍数。渲染和裁后缩放均要求每边 1 至 32,768 像素，总计不超过 64,000,000 像素。

## 输入示例

```json
{
  "title": "跨校图书借阅",
  "layout": {"mode": "complex", "associationArrow": "none"},
  "actors": [{"id": "reader", "label": "读者", "side": "left"}],
  "boundaries": [{"id": "library", "label": "借阅系统"}],
  "usecases": [
    {"id": "apply", "label": "提交跨校图书借阅申请", "boundary": "library"},
    {"id": "verify", "label": "核验读者资格", "boundary": "library"}
  ],
  "edges": [
    {"source": "reader", "target": "apply"},
    {"source": "apply", "target": "verify", "type": "include", "label": "<<包含>>"}
  ]
}
```

- 节点 `id` 是非空字符串，`label` 默认取 `id`。边的 `id` 默认为 `edge_1`、`edge_2` 等。所有 ID 全局唯一，`source`、`target` 必须引用已有节点，`boundary` 必须引用系统框。
- 节点 `x`、`y` 为左上角坐标，可为负数。省略坐标可自动排布。节点 `width`、`height` 可单独指定，必须为有限正数。参与者和用例的长名称自动折行，支持 `\n` 手动换行。固定过小的尺寸可能产生溢出。
- 顶层 `width`、`height` 是画布最小尺寸。标题、负坐标、箭头或标签需要空间时会平移整图或扩容。PNG 默认裁白，最终像素尺寸用命令行控制。
- 参与者默认画火柴人，`icon` 相对 JSON 文件目录解析，从标准输入读取时相对当前目录。两种格式均支持本地 PNG、JPEG、WebP、GIF 和相应的 Base64 数据 URI。SVG 还可嵌入本地 SVG 图标或引用 HTTP(S) 图片。参见 `examples/admin_icon_actor.json`。

## 布局与连线

默认 `layout.mode` 为 `simple`，优先直线，关联线默认无箭头。`complex` 适合多角色密集图，按 `side` 的 `left`、`right`、`auto` 分配参与者，关联线默认开放箭头，可用 `layout.associationArrow` 统一覆盖。系统框 `shape` 可选 `box` 或 `frame`，复杂模式默认带页签。多系统图按用例的 `boundary` 分组并排，未分组用例单独排放。

| 边 `type` | 语义与方向 | 默认样式 |
| --- | --- | --- |
| `association` | 参与者与用例关联，默认类型 | 实线 |
| `include` | 基础用例指向必需的被包含用例 | 虚线、开放箭头、`<<include>>` |
| `extend` | 扩展用例指向被扩展的基础用例 | 虚线、开放箭头、`<<extend>>` |
| `generalization` | 特化指向一般化 | 实线、空心三角 |

每条边可覆盖 `label`、`style`（`solid`、`dashed`）、`arrow`（`none`、`open`、`filled`、`triangle`）。复杂模式在直线受阻时尝试直角绕行。需要固定走线时，在边上指定 `route` 为 `straight` 或 `orthogonal`。前者可能穿过节点，后者允许水平或竖直直连。

## 如何读报告

`--auto-optimize` 比较原始布局、按关联重排、扩大间距和两者组合。复杂模式还会尝试第五套布局，按相邻节点的平均纵坐标对同一系统同列的等高用例重新排序。每套布局从原始数据独立计算。累计扣分相同时，优先选择自动绕行的边更少、拐点更少的方案。满分且没有自动绕行时提前结束。

若仍有自动折线，优化器会尝试上下微调挡路的用例，最多重新布线 6 次。只有目标边变直、整体排名提高且下表各项冲突都未增加时才接受调整。已指定 `y` 的用例保留原位。显式 `orthogonal` 和自环不参与拉直。若空间不足，仍会保留避障折线。

| 字段 | 计数依据 | 每次扣分 |
| --- | --- | ---: |
| `node_overlaps` | 节点外接框重叠、系统框相撞、成员越界或压住标题 | 20 |
| `text_overflows` | 估算文字框超出节点或页签、覆盖火柴人 | 12 |
| `edge_node_collisions` | 连线碰到非端点用例、参与者或系统标题 | 15 |
| `label_overlaps` | 边标签与节点、标题区、其他标签或其他连线冲突 | 8 |
| `edge_crossings` | 相交或压线的边对，共用端点本身不计 | 3 |
| `clipped_elements` | 超出最终画布的几何包围框 | 25 |

`layout_score` 为 100 减去总扣分，最低 0。报告基于栅格化前的几何估算，旋转标签的外接框可能偏宽。满分仍需检查实际字体、关系方向和图片可读性。若存在冲突，优先检查手动坐标、固定宽高和强制直线，再调整参与者侧别或分组。

## Python 接口和回归验证

```python
import json
from pathlib import Path
from usecase_diagram import load_diagram, prepare_scene, render_svg, write_png

source = Path("examples/library_complex.json")
diagram = load_diagram(json.loads(source.read_text(encoding="utf-8")))
scene = prepare_scene(diagram, theme="thesis", auto_optimize=True)
svg = render_svg(diagram, scene=scene, base_dir=source.parent)
write_png(diagram, Path("output/library.png"), scene=scene, base_dir=source.parent, output_width=2400)
print(scene.report)
```

运行 `python3 -B -m unittest discover -s tests -v`。完整测试需 Pillow。测试覆盖输入、布局、路由、评分、双格式渲染及命令行，包含关闭第三方包后导出 SVG 的独立进程检查。
