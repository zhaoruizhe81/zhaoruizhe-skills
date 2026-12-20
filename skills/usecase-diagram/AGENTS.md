# 用例图渲染器

- 从本目录运行 `python3 -m usecase_diagram`。SVG 和布局检查只用标准库，PNG 与完整测试需 `python3 -m pip install 'Pillow>=10.1'`。保持 Pillow 延迟导入，`python3 -S` 下也应能导出带本地图标的 SVG。
- 两个后端共用 `scene.py` 的 `prepare_scene()`。它复制输入并返回坐标、路径、标签和评分。底层 `layout_diagram()` 会原地写坐标，比较候选时不要复用已排版的对象。修改几何后同时核对 `metrics.py` 和两个绘制后端。
- `simple` 默认直线。`complex` 和自动优化的新增候选会尝试绕障，保留显式 `straight` 与 `orthogonal`。相对图标路径以 JSON 所在目录为准，标准输入 `-` 则以当前目录为准。

## 验证

```sh
python3 -B -m unittest discover -s tests -v
python3 -S -m usecase_diagram examples/admin_icon_actor.json -o output/icon.svg
python3 -m usecase_diagram examples/library_complex.json --theme thesis --auto-optimize -o output/library.png --png-width 2400 --check-layout
```

检查 PNG 实际宽度和中文字形，确认「会员 → 登录」连线未被包含标签擦断，「会员 → 信息查询」为单段直线。评分是几何估算，满分仍可能有折线，`--check-layout` 发现冲突仍会正常退出。
