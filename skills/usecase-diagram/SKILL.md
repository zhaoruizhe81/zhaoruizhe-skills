---
name: usecase-diagram
description: 根据需求或 JSON 绘制、检查和优化 UML 用例图（use case diagram）。用于参与者与用例关系、系统边界、包含与扩展关系、多系统布局、论文用例图、SVG 和高清 PNG 导出，以及修复文字溢出、连线穿透与标签遮挡。ER 图、流程图、类图和时序图使用相应的其他工具。
allowed-tools: [Bash, Read, Write, Glob, Grep]
metadata:
  keywords: usecase, 用例图, UML, diagram, svg, png, renderer, actor, boundary, 参与者, 系统边界
---

# UML 用例图

从需求中识别外部参与者、系统边界和用户目标。用动宾短语命名用例。保留用户给出的业务关系，避免把操作先后顺序画成包含关系。用随附的 `usecase_diagram/` 渲染，保留 JSON 方便后续修改。

## 建模

```json
{
  "title": "报修系统用例图",
  "layout": {"mode": "complex", "associationArrow": "none"},
  "actors": [{"id": "student", "label": "学生", "side": "left"}],
  "boundaries": [{"id": "system", "label": "报修系统"}],
  "usecases": [
    {"id": "submit", "label": "提交报修单", "boundary": "system"},
    {"id": "verify", "label": "校验报修地址", "boundary": "system"}
  ],
  "edges": [
    {"source": "student", "target": "submit"},
    {"source": "submit", "target": "verify", "type": "include"}
  ]
}
```

- 节点和边的 ID 全局唯一。`association` 为默认关联。`include` 从基础用例指向必需子用例，`extend` 从可选扩展指向基础用例，`generalization` 从具体指向一般。可用 `label` 改为 `<<包含>>` 或 `<<扩展>>`。
- 简图默认 `simple`，直线优先。多角色用 `complex`，自动避障并分配端点，`side` 可选 `auto`、`left`、`right`。多边界时给每个框内用例填写 `boundary`。优先省略坐标和尺寸，让长文本自动折行。需要指定直角线路时对该边设置 `"route": "orthogonal"`。
- 参与者默认火柴人。自定义 `icon` 优先用本地 PNG，路径相对输入 JSON 所在目录。标准输入 `-` 的相对路径以工作目录为准。更多字段与评分权重见 [README.md](README.md)。

## 渲染与交付

在包含本文件的目录执行命令。下面用自带示例演示，实际任务将输入与输出换成用户工作区的绝对路径。SVG 和评分仅需 Python 标准库，PNG 需 `python3 -m pip install 'Pillow>=10.1'` 和合适的字体。

```sh
python3 -m usecase_diagram examples/simple.json -o output/simple.svg
python3 -m usecase_diagram examples/library_complex.json --check-layout
python3 -m usecase_diagram examples/library_complex.json --theme thesis --auto-optimize -o output/library.svg --report output/report.json
python3 -m usecase_diagram examples/library_complex.json --theme thesis --auto-optimize -o output/library.png --png-width 2400
```

1. 用 `--check-layout` 看初始报告。密集图加 `--auto-optimize` 比较布局，论文插图加 `--theme thesis` 优先使用宋体。导出两种格式时保持这些参数一致。PNG 默认 3 倍并裁白，单独指定宽或高可保持比例。
2. 检查 `node_overlaps`、`text_overflows`、`edge_node_collisions`、`label_overlaps`、`clipped_elements`，优先解决非零项。再看 `edge_crossings`。想减少折线时先开 `--auto-optimize`，让挡路的用例自动让位。必须直连的边可设 `"route": "straight"`，随后复查穿线和交叉。保留用户指定的约束，避免为追求分数删边。
3. 打开成图核对中文字体、箭头方向、图标和白底标签是否挡线。`layout_score` 是几何估算，不能替代目视检查。交付源 JSON 与请求的图片，说明仍存在的冲突。
