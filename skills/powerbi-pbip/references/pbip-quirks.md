# PBIP 实测坑位表

全部来自「生成 → Desktop 打开 → 导出 → 结构比对」的实测，按出错层次分组。
每条格式：**现象** → 原因 → 解法。

---

## A. 模型层（TMDL）

### A1. 导出报「TMDL 格式错误 / definition 内容有问题」
列名含特殊字符却没加引号。最隐蔽的是 **NBSP（U+00A0）**——肉眼看是空格，
`isalnum()` 为 False，必须加引号。生成器的 `qid()` 已按
`[A-Za-z0-9_]` 判定，中文裸名合法（`isalnum()` 为 True），NBSP 会被引号包裹。
如果自己拼 TMDL，别用 `ord(ch) > 127` 当「免引号」条件。

### A2. 列名带点号 → 同上错误
`column 总指数.指数值` 会被解析成路径引用。必须 `column '总指数.指数值'`。
凡名字里可能出现 `.` `(` `)` `%` 的，一律引号。

### A3. `duplicate member '净利润'`
M 参数与表同名。参数名、表名、列名在同一个 TMDL 命名空间里不能撞。
改参数名或改表名。

### A4. 度量值 `SELECTEDVALUE` 报「循环引用」
参数表只有一列、列名又与表名同名时，`SELECTEDVALUE('X'[X])` 会自我引用。
改用 `MIN('X'[X])` 或 `MAX('X'[X])`（单行表等价）。

### A5. `SAMEPERIODLASTYEAR` 报错
使用专用日期表时标记表和日期键，示例如下。
```json
{ "name": "日期表", "dataCategory": "Time", "columns": [{ "name": "日期", "type": "date", "isKey": true }] }
```
日期列应连续、唯一、无空值并覆盖事实日期。涉及同比时还要检查上一年的数据覆盖。

### A6. 刷新很久、最后存出来的 pbix 里数据是空的
先检查数据源路径、错误对话框和刷新进度。等待刷新完成，再用 `COUNTROWS` 和具体指标验证。若瓶颈确实在计算列，可将计算移到 CSV 或 Power Query。压缩后的模型大小不能用于判断行数。

### A7. 表没有数据源
`csv` / `m` / `rows` 一个都没给，生成器会写一张 `#table({"占位"},{{1}})`。
能打开，但视觉全空。校验器会给 warning。

---

## B. 关系层

### B1. 报表打不开：「'A' 和 'B' 之间存在不明确的路径」
图里有菱形：`A→B` 与 `A→C→B` 同时存在。Power BI 不允许。
给其中一条关系加 `"inactive": true`（TMDL `isActive: false`）。
生成器按活动关系从一端到多端追踪筛选路径。多个事实表共享维表时，允许没有重复筛选路径的无向环。

### B2. 关系方向搞反
固定 `from = many 端`（事实表），`to = one 端`（维度表）。
反了会出现「该关系无效」或聚合结果翻倍。

### B3. 关系建在度量值上
不允许。关系只能引用物理列或计算列。

### B4. 多对多
PBIR/TMDL 支持 `fromCardinality: many` + `toCardinality: many`，但需要桥接表，
本生成器只输出 many→one。遇到多对多请先建桥接表。

---

## C. 视觉层（PBIR）

### C1. 标题设置了却不显示
写进了 `visual.objects.title`。正确位置是
`visual.visualContainerObjects.title`。`objects` 是「数据格式」区，
schema 里是 `additionalProperties: {}`，写什么都不报错，但渲染器不认。

### C2. 导出后标题或数值显示异常
Desktop 2.155.756.0 的三份示例共 18 个标题都保留了。用 `inspect` 对照文本，标题存在但显示不全时先检查宽高、字号和背景对比度。经典卡片有标题时默认隐藏重复分类标签。确实要同步标题才运行 `title`。

表格只有表头时检查 `tableEx` 的 `Values.projections`。每列都显式设置 `active: true`，包括聚合列和度量值。重新生成后运行 `scripts/check.py`。

### C3. 切片器字段显示成「Sum of 数量」
`slicer` 的投影被套了聚合。切片器必须是纯 `Column`：
```jsonc
{ "name": "s1", "type": "slicer", "values": "表[数量]" }
```
`gen` 为数值切片器直接输出 `Column`。已有 PBIX 需要在 Desktop 中调整字段绑定，`patch` 只处理格式、位置、轴和排序。

### C4. 矩阵的多级日期列对不上
`_qrefs` 只改引用名。先在日期表中建立相应的列，并确保日期键覆盖每个订单日，再依次绑定。
```jsonc
"columns": ["时间表[年份]", "时间表[季度]", "时间表[月份]"]
```

### C5. 组合图的折线不出现
组合图第二个 Y 是 `Y2`，不是第二个 `Y`。用 `y2_field`。

### C6. 散点图缺气泡大小/播放轴
角色名是 `Size` / `PlayAxis` / `Details`，对应 spec 的 `size` / `play_axis` / `details`。

### C7. 形状（直线）不显示
`shapeType` 必须是英文 `line`。中文「直线」在 Desktop 里能画出来，
但结构化校验基本不认。

### C8. 文本框内容对不上
文本框是唯一「内容即文案」的视觉。文案必须逐字照抄要求，不要润色。
字号用 `"NNpt"`（带 pt），图表标题字号用 `"NND"`（带 D），两者不通用。

### C9. 视觉筛选器报「意外的属性 'filterConfig'」
`filterConfig` 要写在 visual.json **顶层**，不是 `visual.filterConfig`；
且容器内不要写 `$schema`（`FilterContainer` 是 `additionalProperties: false`）。

### C10. 主题里配了字号/边框，报表没变化
主题层（`themeCollection.customTheme` + `StaticResources/RegisteredResources/*.json`）
只影响渲染，不影响结构化比对。想让某个属性被识别，写进对应视觉的
`objects` / `visualContainerObjects`。

---

## D. 页面与文件层

### D1. 导出报「找不到 ActivePageN / 报表没有页面」
页面**内部名**用了中文或空格。`page.json` 的 `name` 必须是 `[A-Za-z0-9_]`，
`displayName` 才可以中文。`pages.json` 的 `pageOrder` / `activePageName` 必须与内部名一致。

### D2. Desktop 打开是空白页
`pages.json` 缺 `activePageName`，或 `pageOrder` 为空。生成器已强制写入。

### D3. 视觉位置重叠
先用规格中的 `x/y/w/h` 核对画布内矩形是否相交。`z` 控制前后顺序，改变它仍可能遮挡。刻意叠放时按[布局预检](spec-reference.md#layout)逐对声明例外，回读时带上 `--spec`。

### D4. 表顺序影响评分
部分验收会按视觉在页面中的顺序（`tabOrder`）逐项比对。
把 spec 里 visuals 的顺序按验收清单排好，比事后调坐标省事。

---

## E. Desktop 行为

### E1. 第一次打开是空图 + 黄条
在「某些表包含不完整数据或没有数据」状态栏内点一次「立即刷新」。同名按钮也可能出现在计算对象提示里。加载期间不要重复触发。若首次加载已失败，窗口明确显示「在计算过程中遇到了循环引用。」且可关闭，关掉错误窗口后可再试一次。实测报错可能指向日期表或销售订单表，重试成功也不足以确定根因。错误持续、等待超时或一直显示「正在计算」时停止导出，检查依赖并在独立副本中复测。

### E2. 冷启动卡在启动画面
等待目标文件名和保存按钮都出现。超时后只检查本次启动的进程与错误对话框，不要结束其他 Desktop 会话。

### E3. 另存为显示新类型，实际格式却没变
`CB_SETCURSEL` 只更新组合框。让组合框的直接父窗口收到 `WM_COMMAND/CBN_SELENDOK`，再回读文件名后缀和类型。按扩展名匹配，避免依赖列表顺序。保存前核对完整目录，尤其要区分上次打开的同名文件夹。详见 `export-pipeline.md`。

### E4. 保存后对话框关了但没文件
三种可能：页面内部名非 ASCII、关系歧义、文件名框为空。
先看有没有「你的报表存在无法解决的问题」浮窗，查看具体报错与目标路径。文件对话框消失后仍需检查落盘内容。

### E5. 计划任务重复运行沿用旧产物
先确认上轮任务已退出。每轮用独立目录，检查 `run.json` 的输入路径、指纹和结束时间。仍在运行时不要替换输入包或清理输出。

---

## F. 反解与补丁

### F1. 想知道一个 pbix 里到底有什么
`pbipgen.py inspect x.pbix` 查看 PBIR 格式报表的视觉类型、标题和实际绑定。加 `--json` 获取结构化结果。`DataModel` 大小仅表示文件中字节数，验收数据请重开查询。

### F2. 只想改一处格式
使用 `pbipgen.py patch in.pbix out.pbix patch.json --preview`。下面的补丁给 d1 添加边框。
```json
{ "d1": { "vco": { "border": [{ "properties": { "show": true, "radius": "10D" } }] } } }
```
裸值会被自动包成 Literal：`true` → `true`、`"10D"` → 不加引号、`"Minimal"` → 加单引号。

核对新旧值后，用 `--expect-sha256` 和预览中的原件指纹替换 `--preview`。`objects` 和 `vco` 按数组下标更新属性，`sort` 整体替换 `query.sortDefinition`。常用属性和 `expect` 前提见[局部返修](export-pipeline.md#repair)。
跨页同名视觉用 `p1/d1` 指定。命令行 `title` 严格按页面和视觉内部名匹配。只有兼容 Python 接口 `patch_titles` 在页名变化且两边视觉名全局唯一时允许回退。
成品和变更记录指定新路径。修改原生文件需要 Windows 交互桌面、PowerShell 7 和 Power BI Desktop。通过 PBIP 另存、修改、导出并重开，检查整份报表定义和资源后才发布。ZIP 校验通过的文件仍可能被 Desktop 判为损坏。

### F3. 想拿到完整模型定义
`pbi-tools extract x.pbix -extractFolder out -modelSerialization Raw`
产出 `Model/database.json`（TMSL 全文）。注意 `extract` 的位置参数解析有问题，
必须用 `-extractFolder` 具名参数。

### F4. 想用 pbi-tools 反向编译回 pbix
不可行。1.2.0 是最终版（2025-01-06），`compile` 调用的
`PowerBIPackager.Save` 签名与新版 Desktop 不兼容，直接 `MissingMethodException`；
且官方限制 compile 的 PBIX 输出只支持无模型瘦报表。详见 `opensource.md`。

---

## G. 交付前自检清单

1. `pbipgen.py gen spec.json --validate-only --strict` 退出 0，另核对待验项。
2. 页面 `name` 全 ASCII；`display` 中文。
3. 关系无菱形；必要的 `inactive` 已加。
4. 日期表已标 `dataCategory: Time`（用了时间智能函数时）。
5. 每个视觉的 `title` 与要求逐字一致。
6. 切片器字段无聚合。
7. 多级日期绑定真实字段，日期键覆盖所有事实日期。
8. 对最终 PBIX 用 `inspect --spec` 核对绑定，另读实际标题。确需改标题时先 `title --preview`。
9. 用 `verify` 重开最终 PBIX，刷新前核对模型行数、度量值和分组结果。
10. 核对视觉顺序和 `tabOrder`，逐页检查裁切、滚动、对比度及切片器选中与清除状态。将操作记录交给 `verify --observations`，保留原始报告供 `recheck` [复判](export-pipeline.md#recheck)。
