# packet-tracer-labs

这里是独立的 Python 技能开发副本。改当前目录里的脚本和 `SKILL.md`，不会自动更新 OpenCode 已安装的同名技能。

开发前先读 [GOAL.md](GOAL.md)，在 [TODO.md](TODO.md) 中定位本次任务和通过条件。完成后按实际证据更新对应条目，区分离线检查、实机验收与保存重开复验。

## 本地回归

- 从仓库根目录运行。Python ≥ 3.10，激活虚拟环境后 `python3 -m pip install -e .` 安装 CLI 和依赖。`pkt-compose selfcheck` 自检，选装 `python3 -m pip install -e '.[test]'` 后也能用 pytest。
- 改 `scripts/` 后跑 `python3 scripts/test_guard.py`。自动收集 `scripts/test_*.py` 定义的 `test_*(tmp)`，每项使用独立临时目录，现场生成夹具，无需启动 Packet Tracer（PT）。禁止用 `-O` 跳过断言。
- `python3 scripts/test_guard.py --samples DIR` 追加检查 `DIR` 顶层的 `.pkt`。空目录、缺失路径退出 2，样本损坏或有错误退出 1。样本警告只报告，交付的 `gate` 要求零警告。
- 单测可直接调用函数，例如只测截图判定。

```bash
PYTHONPATH=scripts python3 -c 'import tempfile, test_guard as t
with tempfile.TemporaryDirectory() as tmp: t.test_lines_reads_triangles_not_cables(tmp)'
```

## 修改规则与文件

- 新建用 `scripts/pkt_compose/`，从 `plan.expand` 到 `build.build`，`verify.verify` 独立解码。`native` 仅按原稿身份另存，`simulation` 不读取用例预期作推演依据。字段和版本记录见 [工程入口](references/compose.md)。
- 修改生成或导入后用 `scripts/test_compose.py` 的双次构建、反向差异和故障注入核对。无实机租约或关联状态保留 `UNKNOWN`，`--resaved` 仅用于 PT 另存件。
- `pkt_topology.py` 解析结构与端口，`pkt_lint.py` 判定。`pkt_surgery.py` 复用同一判据，参照 `find_mdix_straight()`。回归要覆盖故障命中、修复后消失和正常样本不误报。
- 修改原稿时保留 `load()` 返回的容器，按 `bytes` 处理 `cont.xml`，用 `save(xml, dst, cont)` 沿用原格式。
- `set_running_config()` 默认同步已有的 `STARTUPCONFIG` 标签，缺标签时需另调 `sync_startup()`。`autofix` 只补缺失或空的启动配置，覆盖已有内容用 `python3 scripts/pkt_surgery.py sync-startup src.pkt dst.pkt --overwrite`。
- `pkt_edit.py` 按字节定位 XML，重排链路保留 `_index`。写命令支持 `--dry-run`。DHCP 默认只处理 PC 和 Laptop，Server 须 `--only`。`autofix` 保留整机电源，遇到 `no-such-port` 用 `python3 scripts/pkt_guard.py ports src.pkt` 核对接口名。

## 实机验收

- 新流程见 [实机流程](references/live.md)。`run` 只在空闲交互桌面操作新建的测试副本。`--host` 传输，Windows MCP 执行 `windows` 命令，`--collect` 回收。`UNKNOWN` 或缺项不得交付。`diff` 与 `package --check` 按外部规划重算，不能信任目录中的旧结论。
- 采集和复判变更用 `scripts/test_live.py`、`test_acceptance.py`、`test_delivery.py` 检查。回归夹具只验证判据。宣称新版 PT 可用前，在目标版本实测首次、回存重开和需要的断电轮次，保留时间、命令原文和截图。
- `python3 scripts/pkt_guard.py gate lab.pkt --target 9.0.1` 按目标 PT 版本前三段比对，警告也会失败。通过后仍需在 PT 打开、检查端口三角并实测 ping，详见 `references/verification.md`。
- 改 `scripts/win/*.ps1` 后用 `scripts/xfer.sh sync-ps1` 同步。`push --versioned` 使用带哈希的 ASCII 名，GUI 脚本经 Windows MCP 交互桌面执行。`run` 仅允许 `pt_hash.ps1` 和显式指定测试 PID 的 `pt_kill.ps1`。禁止默认弃稿或清空实例，见 `references/pt-gui-automation.md`。
- 拓扑截图用 `python3 scripts/pkt_guard.py lines shot.png --require`，已知端点数用 `--min-triangles N`。`evidence` 必须有可识别拓扑，可重复 `--topology FILE`。失败返回 1，只有等待收敛时返回 3。串口红色折线不代表端口故障。
