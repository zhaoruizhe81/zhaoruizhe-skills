# Orange 工作流排障

以下行为以 Orange 3.41.0 及 `requirements.txt` 中的依赖版本为基准。更换环境后先跑 `pipeline.py --doctor` 和真实样本。

---

## 1. properties 缺 `__version__` → 数据永不加载（最高优先级）

**现象**：ows 打开后 CSV Import 节点空转，下游全部连线虚线（LinkItem.Empty），"看不到数据"。

**机制**：
- widget 实例化时 `widgetsscheme.py:397 create_widget_instance` 把 `node.properties` deepcopy 成
  `stored_settings` 传给 `widget.py:331 settingsHandler.initialize(widget, stored_settings)`。
- `settings.py:593 _migrate_settings` 取 `settings.pop('__version__', 0)` 调
  `widget_class.migrate_settings(settings, version)`；**异常时 `settings.clear()` 整体清空**。
- `owcsvimport.py:1367 migrate_settings`：`version < 3` 时用旧键 `_session_items` 重建
  `_session_items_v2`。手工拼的 props 若缺 `__version__` → version=0 → 空列表**覆盖**真实 `_session_items_v2`
  → `current_item()` 返回 None → `_invalidate()` 永不触发 → data 输出永不发出。

**修复**　从组件类读取 `settings_version` 写入 literal 的 `__version__`。部分组件的合法值为 0，不能用真假值判断字段是否存在。
CSV Import=3（`OWCSVFileImport.settings_version`）、Tree=1、Random Forest=1、Test&Score=4、
Logistic Regression=2。Select Columns 的 Context 由真实 `pack_data` 生成，自带版本键。
同时**删掉旧键 `_session_items`**——防御性双写正是覆盖源。

**验证**：load 后断言 `len(w._session_items_v2) > 0` 且 `currentIndex == 0`。

## 2. Test&Score `n_folds` 是索引不是折数

**现象**：上游数据正常，唯独"模型评价→混淆矩阵"一条线虚线；traceback `IndexError`。

**机制**：`owtestandscore.py:934` `k = self.NFolds[self.n_folds]`；`NFolds=[2,3,5,10,20]`（索引语义），
`n_folds = settings.Setting(2)` 默认即索引 2 = 5 折。写折数值 5 → 越界 → `__update` 崩溃 →
`Evaluation Results` 从未发出。上游 CSV 断掉时此错被掩盖（先断在上游）。

**修复**：`"n_folds": 2`（= 5 折）。`resampling: 0` = Cross validation（250 行 radio 语义）。

## 3. ows 的 properties 位置（排查时别找错地方）

ows 是**纯 XML 非 zip**。properties 不在 `<node>` 元素内（node 自闭合），在顶层
`<node_properties>` 块下，以 `<properties node_id="N" format="literal|pickle">` 与节点关联。
grep `'&lt;properties&gt;'` 匹配不上带属性的标签——用 `.//properties`（ElementTree）或
`<properties`（grep）。使用 `inspect_ows.py` 查看 literal 字典。静态工具不反序列化 pickle，`SKIP` 表示该部分设置仍需通过可信运行核实。

## 4. 传播"完成"的判定：不能信 sigprop.finished

`signalmanager.finished` 只代表当前队列空。widget 的 deferred 处理会链式产生新信号。
`wait_ready()` 用单调时钟轮询模型和场景。必需连线处于 Active、节点空闲且没有运行错误，连续稳定 250ms 才出图。独立渲染默认等待 60 秒，可用 `--deadline-ms` 修改。流水线另设子进程超时，覆盖导入模块、启动 Qt、运行和写文件。

## 5. 连线状态的正确 API

- Orange 3.41 的画布 `LinkItem` 调 `li.runtimeState()`，模型 `SchemeLink` 调 `link.runtime_state()`。
- 常量继承自 SchemeLink.State：`Empty=0x1`（虚线）、`Active=0x2`（实线）、`Pending=0x4`。
- `gate_ows.py` 的 G2 检查文件侧连线。渲染时另查模型和画布状态。普通空连线或 Pending 持续到截止时间即失败，禁用连线和组件运行错误直接失败。
- 官方 `450-cross-validation.ows` 的混淆矩阵在选择前没有 Selected Data。默认将此类空选择输出标记为警告，仅当下游全部输入都在等待选择时才传递这一判断。`--strict` 将这类警告也视为失败。

## 6. 节点 spinner 定格弧污染截图

`nodeitem.py paint()`（254-282）：`if progress >= 0 or processingState or spinner.state()==Running:
draw_spinner(...)`。headless 渲染时 widget 处理状态定格 → 每个节点四角出现虚线弧。
`clearSelection()` 只清蓝色选中框。渲染前遍历 scene items 对每个 NodeItem 调
`setProcessingState(False)` + `setProgress(-1)`。

## 7. CSV 目标类型与列角色

CSV Import 的 `columntypes` 对分类目标用 `Categorical`，对回归目标用 `Numeric`。Select Columns 将该列设为目标。仅设置导入类型不会自动指定目标角色。无目标任务可直接连接数值特征。会话条目写在 `_session_items_v2`，结构为
`[({type: VarPath, name: basedir, relpath: <相对 ows 所在目录的 csv 路径>}, {encoding/delimiter/...})]`。
相对路径的解析基准是 **ows 文件所在目录**——headless 渲染时必须把工作目录对齐到 ows 旁。

## 8. 评价口径：widget 内 CV 种子硬编码 rstate=42

组件交叉验证使用随机种子 42。直接读取 Test & Score 的实际预测，按学习器对象匹配节点标题。经典预设随机森林使用 `n_estimators=10`、`min_samples_split=5`、`random_state=0`。交叉验证的训练集和整表训练的 Tree Viewer 不同。比较模型时按标题取 `confusion_matrices`，不要默认第一张矩阵属于树。

## 9. 程序化构造 ows 的 API 陷阱

- 用 `orangecanvas.registry`：需 QApplication（offscreen 即可）+ `ocfg.Config()` +
  `cconfig.init()` + `widget_discovery(reg, cached_descriptions=cache.registry_cache()).run(cfg.widgets_entry_points())`。
- `SchemeNode` 的 properties 必须走**构造参数**；`node.setProperty()` 是 Qt 动态属性，不进 ows。
- 保存：`scheme_to_ows_stream(scheme, f, pretty=True, pickle_fallback=True)`；
  Select Columns 的 Context 无法 literal 序列化，警告 "can not be serialized as a python
  literal" 属正常（自动转 pickle 块）。
- channel id = 信号变量名：CSV Import 出 `data`；Select Columns 入 `data` 出 `data`；Tree 入
  `data` 出 `Model`/`Learner`；Tree Viewer 入 `tree`；Test and Score 入
  `train_data`/`learner`（MultiInput，`insert_learner(i, l)` + `set_learner(i, l)`）出
  `evaluations_results`；Confusion Matrix 入 `evaluation_results`（方法 `set_results`）；
  Data Table 入 `data`（`set_dataset`）；Distributions 入 `data`（设 var 后必须 `replot()`）。

## 10. 离屏导出原生组件

- `export_widgets.py` 直接取得运行中的组件。先检查内容，再 `grab()`、回读 PNG 并检查尺寸和明暗变化。树图按场景边界缩放。大型表格导出的是可见区域。
- 流水线的组件图由独立进程重新运行同一个工作流。对带随机性的模型固定种子，复核图中的分数与 `metrics.json`。ROC 采用组件选中的目标类别，不能直接当成多分类加权 AUC。
- 工作流全图用 `render_workflow.py` 调用 `scene.render`，先检查信号状态，再清除选中框与进度标记。
