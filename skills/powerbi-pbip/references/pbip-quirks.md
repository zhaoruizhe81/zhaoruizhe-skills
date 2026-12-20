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
它要求参数是**标记为日期表**的表的日期列。给表加：
```json
{ "name": "财务报表", "dataCategory": "Time", "columns": [{ "name": "年份", "type": "date" }] }
```
生成器输出 `dataCategory: Time`。标记后同比/环比类 DAX 才可用。

### A6. 刷新很久、最后存出来的 pbix 里数据是空的
计算列逐行求值太慢。实测 1.2 万行 + 2 个 DAX 计算列，240 秒都没算完，
导出时模型仍是空表（`DataModel` 只有 12KB，正常应 130KB+）。
把逻辑预计算进 CSV，spec 里用普通列；或用 M 里 `Table.AddColumn` 提前算好。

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

### C2. 导出后标题全部消失
Desktop 导出（另存为 .pbix）会丢弃 pbig 直接写进 PBIR 的 title。
流程必须是：**生成 → 导出 → `pbipgen.py title in.pbix spec.json out.pbix` 补回**。
补丁走 zip 文本替换，1.5 分钟一轮，不用重开 Desktop。

### C3. 切片器字段显示成「Sum of 数量」
`slicer` 的投影被套了聚合。切片器必须是纯 `Column`：
```jsonc
{ "name": "s1", "type": "slicer", "values": "表[数量]" }
```
`gen` 为数值切片器直接输出 `Column`。已有 PBIX 需要在 Desktop 中调整字段绑定，`patch` 只处理格式和排序。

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
`position` 的 `x/y/w/h` 是画布坐标（默认 1280×720）。同 `z` 会重叠，
生成器按数组顺序写 `z` 与 `tabOrder`。

### D4. 表顺序影响评分
部分验收会按视觉在页面中的顺序（`tabOrder`）逐项比对。
把 spec 里 visuals 的顺序按验收清单排好，比事后调坐标省事。

---

## E. Desktop 行为

### E1. 第一次打开是空图 + 黄条
属正常。点一次「立即刷新」（或 `Home → 刷新`）等 45~240 秒。
大数据集刷新时状态栏的 loading 计数可能一直不归零，只要没有错误提示就可以继续。

### E2. 冷启动卡在启动画面
约 40% 概率停在 `nodes=5` 的启动画面，105 秒后进程自己退出。
自动化脚本应带一次「杀进程 → 等 15 秒 → 重启」。

### E3. 另存为对话框的类型下拉点不开
焦点默认在文件名框，`alt+down` 展开的是**文件名历史**，不是类型列表。
可靠的纯键盘序列：
```
tab            # 焦点移到「保存类型」
alt+down       # 展开类型列表（可能要点两次）
↑ / ↓          # 选到 Power BI 文件 (*.pbix)
enter          # 确认，文件名自动同步扩展名
alt+s          # 保存
```
鼠标点保存按钮在部分环境不生效；键盘助记符更稳。

### E4. 保存后对话框关了但没文件
三种可能：页面内部名非 ASCII、关系歧义、文件名框为空。
先看有没有「你的报表存在无法解决的问题」浮窗，`esc` 取消对话框后读完整错误文本。

### E5. 计划任务重复运行沿用旧产物
用 `schtasks` 驱动脚本时，实例没结束就 `/run` 不会起新实例，
会继续用旧的输入包。换输入包前先 `/end` 再 `/run`。

---

## F. 反解与补丁

### F1. 想知道一个 pbix 里到底有什么
`pbipgen.py inspect x.pbix` 直接列 DataModel 大小、每页每个视觉的
类型 / 标题 / 各角色 queryRef。比开 Desktop 快 100 倍。

### F2. 只想改一处格式
pbix 是 zip：解出 `Report/definition/pages/<p>/visuals/<v>/visual.json`，
改完重新打包即可。`pbipgen.py patch in.pbix out.pbix patch.json` 封装了这件事：
```json
{ "d1": { "vco": { "border": [{ "properties": { "show": true, "radius": "10D" } }] } } }
```
裸值会被自动包成 Literal：`true` → `true`、`"10D"` → 不加引号、`"Minimal"` → 加单引号。

补丁键支持 `objects`、`vco` 和 `sort`。`sort` 整体替换 `query.sortDefinition`。
跨页同名视觉用 `p1/d1` 指定。`title` 按页面和视觉内部名匹配，页名变化时仅在两边视觉名都全局唯一时回退。
输入与输出须分开。两条命令先校验目标，再写临时 ZIP，验证通过后替换输出。目标有歧义或未命中时保留原文件。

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

1. `pbipgen.py gen spec.json --validate-only --strict` 零 error。
2. 页面 `name` 全 ASCII；`display` 中文。
3. 关系无菱形；必要的 `inactive` 已加。
4. 日期表已标 `dataCategory: Time`（用了时间智能函数时）。
5. 每个视觉的 `title` 与要求逐字一致。
6. 切片器字段无聚合。
7. 多级日期绑定真实字段，日期键覆盖所有事实日期。
8. 导出后立刻 `pbipgen.py inspect` 抽查：title 是否还在（不在就 `title` 子命令补）。
9. `DataModel` 大小与数据量匹配（几万行应在 100KB 量级）。
10. 视觉顺序 / `tabOrder` 与验收清单顺序一致。
