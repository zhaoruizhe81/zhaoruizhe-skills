# robotstudio-compose

## 从仓库根目录验证

使用 Python 3.10+，规划和测试需要 `jsonschema>=4.18`。`SKILL.md` 中的 `rsq` 指 `python3 -B scripts/rsq.py`。

- 离线测试用 `python3 -B scripts/rsq.py selfcheck`。未设置历史包或实测证据路径时对应测试跳过。
- 单测用 `python3 -B -m unittest discover -s tests -k Plans.test_blocked -v`。直接执行 `tests/test_rsq.py` 会成功退出却不跑测试。
- 有历史证据时用 `python3 -B scripts/rsq.py selfcheck --native ../robotstudio-compose-workspace/native`。它复判 `single`、`dual`、`variant` 的包和两轮记录，不启动 RobotStudio。
- 在该命令前加 `RSQ_TEST_INTEGRATION=../robotstudio-compose-workspace/integration` 可追加新版原生包回读、独立重开、中转反例和返修验证。目录结构见 `TEST-RECORDS.md`。
- `RSQ_TEST_LIBRARY` 指向含 `Robots/`、`Tools/`、`Equipment/` 的库件副本，`RSQ_TEST_BRIDGE` 指向 `InspectionMove.rspag` 和 `first/`、`reopened/` 的共同父目录。两者均为只读实测输入。
- `python3 -B scripts/rsq.py simulate examples/dual.json --block SprayDone` 是反例，预期 `Panel_1` 等待 `SprayDone` 并退出 1。退出 2 才表示输入或执行错误。

## 闭环动力学与独立验收

- `version=4` 走 `scripts/robotics/coupled.py`。用装有 NumPy 和 MuJoCo 的 Python，设置 `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`。按 `references/coupled.md` 在新目录运行 `coupled` 和 `audit-coupled`。控制参考帧与实测物理步分别保存在 `scans.json` 和 `steps.jsonl`。
- 修改控制提交时跑 `test_scan_commit.py` 和 `test_feedback.py`。物理联调用 `test_coupled*.py`、`test_rigid*.py`、`test_grasp.py`、`test_perception.py` 及 `test_servo.py`。机构搜索和能力发现分别用 `test_morphology.py`、`test_mining.py`。
- `test_strict*.py` 复验批次工程门槛、反事实与传动。历史输入 `RSQ_TEST_STRICT_BLIND` 指向 `adaptive/blind`，`RSQ_TEST_STRICT_REVIEW` 指向 `closed-loop/review`。`test_trials.py` 检查跨域试题、隐藏条件和错误工程。独立测评按 `references/trials.md` 提前保存外部指纹，只把公开目录交给答题者。
- `test_line.py` 以 `RSQ_TEST_LINE` 和 `RSQ_TEST_LINE_COLLISION` 分别指向 `closed-loop/native/line3` 和 `line2`。整套复验可用 `closed-loop/native/integration` 的完整附件副本。`--historical` 只供 `accept` 和 `diff` 回看，不能据此交付。原生站全对象对检查只覆盖实际采样时刻。

## 实测动作、工程检查与开放题

- 修改 `executed_motion.py`、`process_window.py` 或伺服修正时复跑 `test_motion_contract.py`、`test_online.py`、`test_grasp.py` 和 `test_coupled*.py`。实测到访用控制帧，跟踪、保压和工艺窗口用物理步，失败也要保留已执行记录并复算。
- 多驱动闭链用 `test_morphology*.py`、`test_topology_search.py` 和原拓扑测试。分别复算搜索结果、导出的机构和同需求的 v4 实测。传动校核、柔性接触、工艺复核和策略迁移分别用 `test_fabrication.py`、`test_compliance.py`、`test_quality.py`、`test_invent.py`。对使用实测轨迹的工程，同步重建上游档案到新目录。
- `test_openexam.py` 与 `test_trials.py` 覆盖自然语言题面和既有跨域试卷。`exam-lock` 后在外部记录指纹，按 `references/openexam.md` 发放公开正文。用 `audit-exam` 独立复算，保留首稿、缺交与未量化项。历史试卷随封卷版重放。
- `test_factory.py` 需要 `RSQ_TEST_FACTORY` 指向含 `ManifoldLine.rspag`、`first/` 和 `reopened/` 的实测目录。`RSQ_TEST_FACTORY_COLLISION` 与 `RSQ_TEST_FACTORY_FAST` 分别指向采样间穿越挡板和快速进位间隙证据不足的反例目录，均须保留各自的 `plan.json`。`audit-factory` 核对排程或原生记录，原生交付还需 `run --evidence`。

## 通用仿真版

- 四类工程共用 `scripts/robotics/workcell.py`、`object_graph.py` 和 `execution.py`。改接口先跑 `test_workcell.py`、`test_execution.py`、`test_abb_graph.py`，用 `discover --unified` 核对支持的组合。保留样例原始字节，模型目录和证据目录外另写报告。
- `version=2` 使用米、秒、弧度。`scripts/robotics/catalog.py` 同时驱动 `discover --schema` 和规划校验。扩展动作需核对 `model.py`、`engine.py`、`audit.py` 及相关后端，增加正反例。按 `references/platform.md` 准备依赖。
- 快测 `python3 -B -m unittest discover -s tests -p test_platform.py -v`。`run examples/platform/crossing.json` 未开 `--retry` 应失败，开启后保留失败轮再通过。`audit PLAN DIR` 和 `audit PLAN DIR/project.zip` 都应通过，`--report` 放在目录外。
- 验证题面时先用 `requirements` 冻结，外部留存 `fingerprint`，再用 `judge --fingerprint` 重放。`tests/test_requirements.py` 包含规划自检通过但违反题意的反例。修改映射时同时跑 `test_bridge.py`，注意 `staged` 与 `delivered` 的区别。

## 自建机构与控制模块

- `version=3` 的入口见 `references/control.md`。`design` 消费独立需求，`audit-design` 重算整批搜索。装配、调度、MuJoCo、原生采集分别见 `scripts/robotics/assembly.py`、`controller.py`、`assembly_mj.py` 与 `scripts/assembly608/`。规划及引用模块按原始字节绑定。
- 用 `python3 -B -m unittest discover -s tests -p 'test_assembly*.py'` 检查装配。另有 `test_controller.py`、`test_machine.py` 和 `test_synthesis.py`。`RSQ_TEST_ASSEMBLY` 指向 `gauge/`、`strip/`、`sector/` 共同父目录，实测复验用装有 MuJoCo 的 Python。
- 首跑编译 `AssemblyProcess.dll`，复开只编译观察器。新原生站验证时把 `RSQ_Hold` 保持为低，额外的暂停及信号偏离试验单独留档。
- v3 `run` 默认做 MuJoCo 接触检查，显式 `kinematic` 的归档只供预览。改认证时关注 `test_machine.py` 的跨任务代发、重复调用和阻断分支。改接触判定需同时重放父子连杆和外部挡块反例。
- 反馈控制按 `controller.cycles` 推进，`feedback.Session` 收样送命令。按 `references/feedback.md` 验证失效停机与 `audit-control`。`test_batch.py` 覆盖原题冻结、缺交、修订与人工待核，`test_challenge.py` 检查规划自验通过但原题拒收。
- 动力学、拓扑和能力库分别跑 `test_dynamics.py`、`test_topology.py`、`test_skillshelf.py`。用 `RSQ_TEST_ADAPTIVE` 指向 `sort/` 的父目录，`RSQ_TEST_VC` 指向含 `LayerTransfer.rspag` 的 `stack/`，分别复验 `test_native_choice.py` 和 `test_vc.py`。

## 修改规划与原生实现

- 首跑前用 `python3 -B scripts/rsq.py preflight examples/single.json --out 新目录`。修改预检时跑 `python3 -B -m unittest discover -s tests -p test_preflight.py -v`，设置 `RSQ_TEST_INTEGRATION` 可复核实包。`scripts/preflight.py` 与 `motion_clock.py` 使用展开后的任务，`prechecked` 只允许继续建站，保留原生两轮验收。
- 改字段时同步核对 `plan.schema.json` 与 `scripts/planning.py::validate`。动作在 `actions.py` 展开，在 `scheduler.py` 推演。`compile_plan.py::stage` 按原生接口换算单位，生成 `actions.json`、`Recipe.cs` 和绑定本轮的 `stage.json`。修改后用新目录重新生成。
- `scripts/checks.py::verify` 比对包内嵌的规划文件 SHA-256。仅重排 `examples/*.json` 的空白也会使历史样例包失配。
- 原生运行需 Windows 交互桌面及 RobotStudio 和 RobotWare 6.08。在生成目录中用 `./run.ps1 -Install $root -CompileOnly` 检查编译，`$root` 指向 RobotStudio 安装根目录。复开时 `build.ps1` 只编译观察加载项，须使用包内的 `CellProcess.dll`。
- `staged` 仅表示目录已生成，`launched` 仅表示进程已启动。按 `references/pipeline.md` 保留每轮轨迹、清单与 `build.log`，仅 `delivered` 表示全流程归档通过。改采样字段时同步核对 `Runtime.cs`、`Session.cs`、`evidence.py`、`physical.py` 和 `checks.py`。
