# 静态检查与编辑已有 .ows

在技能根目录运行。三个命令默认仅用 Python 标准库，支持 Orange scheme 2.0 和 2.1。加 `--registry` 时用安装了 Orange 的 Python，按本机组件注册表检查组件、通道 ID、名称、类型和单输入冲突。三个命令都不会运行工作流，也不会解码其中的 pickle。

```sh
PY=${ORANGE_PYTHON:-$HOME/miniconda3/envs/orange/bin/python}
if [ ! -x "$PY" ]; then PY=python3; fi
python3 scripts/inspect_ows.py stage/main.ows --out stage/before.json
"$PY" scripts/patch_ows.py stage/main.ows --ops edits.json --out stage/revised.ows --registry
python3 scripts/diff_ows.py stage/main.ows stage/revised.ows
```

`inspect` 和 `diff` 默认向标准输出写 JSON，也可用 `--out` 指向新文件。`patch` 必须指定新输出路径，成功后向标准输出打印路径和操作、节点、连线数量。输出目录应已存在。工具在该目录内写临时文件，回读校验后通过硬链接发布。即使写入时目标刚被占用，也会保留已有文件。文件系统需支持硬链接。

## 先看节点与数据源

`inspect` 的 `scheme` 是工作流属性，`nodes` 和 `links` 是按原文件顺序排列的数组。节点和连线的 `id` 分别唯一。`links` 中 `source_node_id` 为上游，`sink_node_id` 为下游，`enabled` 为布尔值。

`data_sources` 记录已识别的数据源。CSV File Import 的 `node_id` 和 `index` 对应 `_session_items_v2` 中的路径条目。`path` 为 `null` 表示没有可静态提取的路径。File、Datasets 等节点可能包含历史路径，须结合组件设置确认实际选择。

`nodes[].params` 来自 literal 字典。元组、集合、字节串和带非字符串键的字典等用 `$literal` 标注，便于区分类型。该标注仅供读取。pickle 和未知格式仅显示 `format` 与存储文本的 `sha256`。

## 编辑操作

`edits.json` 是按顺序执行的非空 JSON 数组。ID 可以是字符串或整数，读取时统一为字符串。示例适用于生成器的八节点分类样本，要求 `stage/替换.csv` 已存在且列结构匹配。示例移除原数据表，添加另一张表，调整树深度和数据源，再自动布局并微调表的位置。

```json
[
  {"op":"set_params", "id":"3", "params":{"max_depth":4}},
  {"op":"replace_csv", "id":"0", "index":0, "path":"替换.csv"},
  {"op":"remove_link", "id":"1"},
  {"op":"remove_node", "id":"2"},
  {"op":"add_node", "id":"8", "qualified_name":"Orange.widgets.data.owtable.OWTable", "name":"Data Table", "title":"数据预览"},
  {"op":"add_link", "id":"9", "source_node_id":"1", "source_channel_id":"data", "sink_node_id":"8", "sink_channel_id":"data"},
  {"op":"auto_layout"},
  {"op":"move_node", "id":"4", "position":[600, 470]},
  {"op":"move_node", "id":"8", "position":[600, 620]}
]
```

| 操作 | 字段和行为 |
| --- | --- |
| `add_node` | 必填 `id`、`qualified_name`。可填 `name`、`title`、`project_name`、`position`、`params`。默认名称为类名，标题为名称，项目为 `Orange3`，坐标为 `[100,100]`。 |
| `remove_node` | `id` 指向已有节点。连带删除相关连线、参数块和窗口组中的 `window_state`。其他节点保留原 ID。 |
| `add_link` | 必填 `id`、`source_node_id`、`sink_node_id`。两端各填通道 ID 或名称，字段为 `source_channel_id`、`source_channel`、`sink_channel_id`、`sink_channel`。Orange 3.41 原生 `Scheme.load_from` 已实测可读回只填两端通道 ID 的连线。同时给出 ID 和名称时应指向同一通道。`enabled` 默认 `true`。新连线追加到末尾。 |
| `remove_link` | `id` 指向已有连线。重接时先删除旧线，再添加新线。 |
| `set_params` | `id` 和非空 `params`。按顶层键合并，嵌套值整体替换。值使用普通 JSON 类型，数组写为 Python 列表。保留未涉及的设置和原 `__version__`。创建参数块或补缺失版本时须显式给出正确的非负整数 `__version__`。 |
| `replace_csv` | `id` 为 literal CSV File Import 节点。`index` 从 0 起，默认 0。`path` 是相对输出 .ows 所在目录的路径，子目录使用 `/`。保留导入选项和列类型。 |
| `move_node` | `id` 和 `position`，坐标是两个有限数值 `[x,y]`。 |
| `auto_layout` | 无其他字段。按当前连线分层排列全部节点。画布上的文字和箭头保留原位置。 |

版本规则与 `gate_ows.py` 的 G3 一致。未指定固定版本的组件可保留整数 `0`，布尔值、负数和字符串均无效。CSV File Import、Tree、Random Forest、Logistic Regression、Test & Score 的版本分别应为 `3`、`1`、`1`、`2`、`4`。编辑已有合法版本的节点时，只传待改的参数即可。`set_params` 接受 Orange 存储值，例如 Test & Score 的 `n_folds` 写 `2` 表示 5 折。

CSV 路径宜用 `replace_csv`，以保留会话元组和解析设置。发布前检查全部 CSV `_session_items_v2` 的 `basedir` 相对路径，需指向输出目录内已有文件，禁止 `..`、绝对路径和指向目录外的符号链接。工具不复制 CSV。

## 差异和失败处理

`diff` 以 ID 匹配节点和连线，比较工作流属性、节点属性、参数、坐标及连线。`changed` 表示是否有差异。`changes` 中每条记录含 `path`，如 `["nodes","3","params","max_depth"]`。修改包含 `before` 和 `after`，新增仅含 `after`，删除仅含 `before`。换行、缩进、字典键顺序、XML 注释、画布批注和窗口状态不参与比较。编辑保留未涉及的 XML 扩展、批注、注释和处理指令，序列化格式可能变化。

仅调整节点顺序或不同输入端口之间的连线顺序时，`changed` 为 `false`。同一接收节点、同一输入通道内，两份文件中都启用的共同连线如果相对次序变化，`diff` 会单独记录一次。通道优先使用 ID，缺失时使用名称，统一转小写并将空格和连字符转为下划线。`before` 和 `after` 是连线 ID 数组。仅增删连线不会额外报告顺序变化。

```json
{"path":["input_order","6","learner"],"before":["6","7"],"after":["7","6"]}
```

上例表示 Test & Score 节点 `6` 的两条 Learner 输入互换。删除再添加连线也可能改变次序。默认混淆矩阵可能因此选中另一个模型，重新渲染后核对 `metrics.json` 中的 `confusion_model`。

命令成功退出 `0`，检测到差异也返回 `0`。操作、输入或文件错误返回 `1`，命令行用法错误返回 `2`。标准错误最后一行是 JSON，例如 `{"error":{"code":"opaque","message":"仅支持修改 literal 参数","id":"1","operation_index":0}}`。`operation_index` 从 0 起，整图校验失败时可能没有该字段。

静态编辑检查 ID、引用、重复连线、环和输出回读。按任务使用 `gate_ows.py` 验收数据与组件设置。示例将树深度调到 4，验收参数也应对应 `--max-depth 4`。对可信文件重新运行 `render_workflow.py`，核对实际数据传播和指标。
