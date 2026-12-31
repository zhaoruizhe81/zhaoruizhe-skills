# Proteus Compose 开发说明

## 开发入口

- 从仓库根目录运行命令。用 Python 3.10+ 执行 `python -m pip install -e ./vendor/proteus-auto`。`vendor/proteus-auto/package.json` 仅用于插件接入，父目录的 npm 自测命令不适用。
- 四键八灯从 `examples/e1_key/manifest.json` 开始，流程见同目录 README。`prq.py` 使用仓库内引擎，运行 `python -m unittest discover -s tests` 做回归。旧示例 `scripts/build_examples.py` 优先加载 `PROTEUS_AUTO_HOME`，复用接线见 `scripts/circuit_kit.py`。
- 执行工具见 `references/execution-tools.md`。维护 `diagnostics.py` 时核对 CLI 与落盘报告一致。改工程回读或仪表写入时，按 `build/execution-tools/README.md` 复核原件摘要、完整网表和原始树记录，区分采集成功与应答成功。
- 修改 `instrument inject` 后运行 `python -S scripts/audit_injection.py -o out/injection-audit.json`，使用新路径。`wave` 的原生模型见 `scripts/vsm/README.md`。按 `build/wave/README.md` 分别复核接线、原始回调与 VCD，改动原生写入或采集逻辑后在 Windows 重测受影响的工程副本。
- v2 见 `references/manifest-v2.md`。修改端口映射先看 `profiles/at89c51.json` 和 `proteus_compose/signals.py`，仿真采集通过 `proteus_compose/engine.py` 接口。保留 v1 场景及历史轨迹复判。
- 数字外设见 `references/digital-peripherals.md`。从 `examples/digital/` 取清单和场景，用 `scripts/accept_digital.py` 跑真实 HEX 与反例。矩阵输入须同时核对行扫描、列反馈和锁存值。
- STM32 原生工程见 `examples/stm32/README.md`。改封装、供电或时钟时核对 `profiles/`、`proteus_compose/stm32.py`、严格回读与原生 SDF。在 Windows 复测成品副本。`scripts/review_stm32.py` 仅复核现有帧和摘要。
- F401 从 `examples/stm32f401/README.md` 开始。改封装时在真库上跑 `python scripts/accept_f401.py --build -o out/variants`。改 Cortex-M4 模型时跑 `python scripts/accept_f401.py -o out/f401`，仅复判可加 `--review build/stm32f401/windows`。`scripts/review_f401.py` 使用留存的 8.17 原图坐标。
- 关节示例见 `examples/stm32f401/joint/README.md`。`python -BS scripts/review_joint.py` 从原始回调复判，安装 Pillow 后加 `--pixels` 并去掉 `-S`。保留 `build/stm32f401/joint-servo` 交接原件，重采使用新目录。按 `build/joint/README.md` 区分同窗口重启、关闭重开和物理掉电。
- 闭环场景见 `examples/run/README.md`。用 `python -BS -m unittest discover -s tests -p 'test_scenario_run.py'` 重建八组原生记录，模型修改后在 Windows 对相应场景重新采集。`python -BS scripts/review_power_loss.py` 复核原版保持预算。加固版单独使用 `examples/stm32f401/joint/reliable/`，断线负例使用其 `disconnected/` 子目录。
- 双节点工程见 `examples/dual/README.md`。`scripts/build_dual.py` 为两套最小系统分配坐标和位号。用 `python -BS scripts/review_dual.py` 核对编译输入、两份 HEX、24 组原生回调和控制判据。更换控制器后同时重编两端，重采时用新目录并保留单变量对照。
- 独立演示见 `examples/demo/README.md`。运行 `python -BS scripts/review_demo.py` 复判两套布局及测量副本，安装 Pillow 后用 `python -B scripts/review_demo.py --pixels` 比对原图。修改交付包后按 `build/demo/README.md` 在新目录解压复验。
- STM32 离线执行见 `references/stm32-offline.md`。使用 `unicorn==2.1.4`，场景声明虚拟外设。改后端或判据后用 `python scripts/accept_arm.py -o out/arm` 重新采集。只复判留存记录用 `python -S scripts/accept_arm.py --review build/stm32-offline/windows -o out/arm-review`。始终使用新目录。
- `prq.py snapshot` 需要器件库。`check` 与 `render` 使用同版快照，保持标准库可运行。复核样例用 `python -S scripts/accept_offline.py build/offline -o out/review`，指定新目录。
- 报告可独立运行。安装 `python-docx` 后执行 `python scripts/make_docx.py spec.json`。图片、源码及输出路径均相对 JSON 所在目录解析，须预建输出目录。格式见 `SKILL.md` 第 6 节。

## 生成与验证

- 在 Windows 上启动 Python **之前**设置 `$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'`（按实际安装路径调整）。模块导入时就会确定 `DATA/LIBRARY` 和 `BIN/PDS.EXE` 的默认路径。生成工程还需 `DATA/TEMPLATES/DEFAULT.DTF` 或 `PROTEUS_TEMPLATE_PDSPRJ` 指向的有效模板。
- `python scripts/build_examples.py --only e1_key --out proj/gen` 只生成工程。用 `add_minimal_system(sch, program="e1_key.hex")` 保留晶振、复位和 EA 接线，另行编译固件并把 `.hex` 放在 `.pdsprj` 旁。改固件路径时重新生成工程，直接替换 `ROOT.DSN` 内的字符串会破坏偏移表。
- 布线后再增改器件或连接，须重跑 `sch.layout_and_route()` 或用 `kit.save(sch, path, auto_route=True)`。`add()` 和 `connect()` 不会清除已有的 `sch.routing`，默认保存会复用它。
- `vendor/proteus-auto/tests/` 下三个脚本都依赖真实器件库，断言写在 `main()` 中。直接运行单项，如 `python vendor/proteus-auto/tests/test_autorouter.py`，pytest 不会收集这些断言。
- 在 Windows 桌面用 `python prq.py verify out/e1_key.pdsprj --manifest examples/e1_key/manifest.json --frames` 验收副本。按时间与引脚变化判读执行，按键另测。旧 `sch.build_and_verify()` 会重建同名工程，ERC 零值需复核原图。
