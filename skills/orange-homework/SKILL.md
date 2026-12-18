---
name: orange-homework
description: 生成、检查、编辑和比较 Orange Data Mining（橙现）.ows 工作流，排查 CSV 加载、参数、虚线和信号传播问题。支持分类、回归、聚类、预处理、可视化，离屏导出画布、原生组件 PNG 和 Test & Score 真实指标。涉及 Orange 工程或运行结果时使用。
---

# Orange 工作流

只处理 Orange 工程、数据和运行产物。新建前读 `references/pitfalls.md`。修改或比较已有工程先读 `references/editing.md`。外来 `.ows` 可能含脚本和 pickle，先静态检查，确认来源可信再运行。静态检查跳过 pickle 内容，检查通过不代表文件可信。

## 新建工作流

在技能根目录执行。基准环境是 Python 3.11，依赖版本见 `requirements.txt`。`--doctor` 实际启动 Qt 离屏平台并检查 Orange 注册表、关键通道和折数接口。

```sh
PY=${ORANGE_PYTHON:-$HOME/miniconda3/envs/orange/bin/python}
if [ ! -x "$PY" ]; then PY=python3; fi
"$PY" scripts/pipeline.py --doctor
"$PY" scripts/pipeline.py --config examples/classification.yaml --out ./stage --export-widgets --json
```

已有环境可设置 `ORANGE_PYTHON` 指向安装了 Orange 的 Python 可执行文件。首次安装可在技能目录外创建独立环境，再执行上面的命令。

```sh
python3.11 -m venv "$HOME/.venvs/orange-homework"
export ORANGE_PYTHON="$HOME/.venvs/orange-homework/bin/python"
"$ORANGE_PYTHON" -m pip install -r requirements.txt
```

`--out` 指向新目录。流水线在临时目录准备 CSV、生成工程、核验结构和数据、执行 Orange，全部成功后发布。每个子进程默认限时 120 秒，大数据用 `--timeout 秒数` 调整。需要组件图时选 `--export-widgets`，或重复传 `--widget '节点标题'` 精确选择。

| 配置文件 | 用途 |
| --- | --- |
| `examples/iris.yaml` | 经典八节点分类，二叉树和随机森林，沿用旧配置 |
| `examples/classification.yaml` | 五种学习器交叉验证、混淆矩阵、ROC 和树图 |
| `examples/regression.yaml` | 线性回归和随机森林交叉验证、预测表 |
| `examples/clustering.yaml` | K-Means、聚类散点图和中心点表 |
| `examples/visualization.yaml` | 散点图、箱线图和分布图并联 |
| `examples/preprocessing.yaml` | 填补缺失值、标准化、特征排序和 PCA |

按最接近的示例调整 YAML 或 JSON。顶层 `dataset` 接受相对于配置文件的 CSV 路径、`builtin:iris` 或 `builtin:housing`。CSV 使用 UTF-8、逗号分隔，至少两列，表头唯一且无首尾空格。特征为有限数值，有空字段时在数据路径上加入 `Impute`。目标值须完整。

- 分类和回归指定 `target`，列位置不限。将 CSV 接到 `SelectColumns`，再接到一个 `TestAndScore`。所有参与比较的模型标题须唯一，每个模型的 `learner` 都接到评价器。分类至少两类且每类行数不少于折数，回归目标为数值。其他任务可省略 `target`，此时内置数据只取特征列。
- `folds` 用真实折数 2、3、5、10、20，默认 5。顶层 `max_depth` 和 `n_estimators` 分别控制决策树深度和森林树数，默认 3 和 10。节点 `params` 优先，支持的数值范围见 `scripts/gen_workflow.py` 的 `RANGES`，另支持组件公开的布尔设置。
- `nodes` 每项需要唯一 `id` 和注册组件 `type`，可加 `title`、`params`、`position: [x, y]`。`links` 每项为一对 `节点ID.通道`，如 `[input.data, select.data]`。`layout: auto` 保留指定坐标，其余节点自动分层。`manual` 要求每个节点有坐标。节点 ID 用于配置内引用，编辑成品时重新读取 Orange 分配的 ID。

## 检查或修复已有工作流

检查、编辑、比较默认只需标准库。`--registry` 需要 Orange，额外核对组件和通道兼容性。补丁写到新文件，八种编辑操作和差异格式见 `references/editing.md`。

```sh
PY=${ORANGE_PYTHON:-$HOME/miniconda3/envs/orange/bin/python}
if [ ! -x "$PY" ]; then PY=python3; fi
python3 scripts/inspect_ows.py stage/main.ows
python3 scripts/gate_ows.py stage/main.ows --json
"$PY" scripts/patch_ows.py stage/main.ows --ops edits.json --out stage/revised.ows --registry
python3 scripts/diff_ows.py stage/main.ows stage/revised.ows
"$PY" scripts/gate_ows.py stage/revised.ows --registry --task classification --target species --folds 5
"$PY" scripts/render_workflow.py --ows stage/revised.ows --out stage/revised.png --json
```

检查参数按实际任务填写。通用检查覆盖引用、有向环、已知必需输入、重复连线、单输入冲突、参数和 CSV 数据行。`--expect-model` 可按标题重复指定必须接入的学习器。仅经典预设加 `--strict-classification --max-depth 3 --n-estimators 10`。只需生成时预先准备 `stage/data.csv`，执行 `"$PY" scripts/gen_workflow.py --config examples/workflow.json --out stage/main.ows`，随后单独检查和运行。

每步退出码为 0 才继续。修改工作流或数据后重跑检查和渲染。核对 `SKIP` 背后的未验证内容。默认允许等待交互选择的空分支并给出警告，要求全部实线时加 `--strict`。普通空连线、持续 Pending、运行错误或超时均失败。旧图可能仍在，按本次退出码判断结果。

## 输出与交接

- `main.ows` 与 `data.csv` 使用相对路径关联，移动时保持同目录。
- `workflow.png` 是信号稳定后的 Orange 画布全图。
- `widgets/` 可选，支持 Data Table、Test and Score、Confusion Matrix、Tree Viewer、Scatter Plot、Box Plot、Distributions、ROC Analysis。已有工程用 `"$PY" scripts/export_widgets.py --ows stage/main.ows --out ./figures`。自动导出跳过等待选择的空组件，显式指定空组件会失败。
- `metrics.json` 仅在分类和回归流水线中生成。`model_scores`、`model_params`、`fold_scores` 以学习器节点标题为键。`evaluation`、`dataset`、`target`、`rows`、`orange_version`、`csv_sha256` 提供复核依据。无定义的分数写为 `null`，原因见 `undefined`。
- 分类记录 AUC、CA、MCC、加权 Precision、Recall、F1 和兼容字段 `weighted_F1`。`per_class` 和 `confusion_matrices` 按模型保存。矩阵行是实际类别，列是预测类别，顺序见 `classes`。旧字段 `confusion_matrix` 对应 `confusion_model`。回归记录 R2、MAE、MSE、RMSE 和百分数 MAPE。

单独渲染带一个评价器的工程可加 `--metrics stage/revised.json --expect-target species --expect-rows 150 --expect-csv stage/data.csv`。按标题重复 `--expect-model` 时，运行结果必须与给定模型集合完全一致。`--expect-csv` 针对上述标准 CSV 和单一上游 CSV Import，核对导入值、类型和评价目标。只需全图时省略这些参数。
