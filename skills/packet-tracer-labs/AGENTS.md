# packet-tracer-labs

这里是独立的 Python 技能开发副本。改当前目录里的脚本和 `SKILL.md`，不会自动更新 OpenCode 已安装的同名技能。

## 本地回归

- 从仓库根目录运行。Python ≥ 3.10，激活虚拟环境后 `python3 -m pip install .` 安装 `pkt_core` 和 `PIL` 的依赖包。选装 `python3 -m pip install '.[test]'` 后也能用 pytest。
- 改 `scripts/` 后跑 `python3 scripts/test_guard.py`。自动收集 `scripts/test_*.py` 定义的 `test_*(tmp)`，每项使用独立临时目录，现场生成夹具，无需启动 Packet Tracer（PT）。禁止用 `-O` 跳过断言。
- `python3 scripts/test_guard.py --samples DIR` 追加检查 `DIR` 顶层的 `.pkt`。空目录、缺失路径退出 2，样本损坏或有错误退出 1。样本警告只报告，交付的 `gate` 要求零警告。
- 单测可直接调用函数，例如只测截图判定。

```bash
PYTHONPATH=scripts python3 -c 'import tempfile, test_guard as t
with tempfile.TemporaryDirectory() as tmp: t.test_lines_reads_triangles_not_cables(tmp)'
```

## 修改规则与文件

- `pkt_topology.py` 解析结构与端口，`pkt_lint.py` 判定。`pkt_surgery.py` 复用同一判据，参照 `find_mdix_straight()`。回归要覆盖故障命中、修复后消失和正常样本不误报。
- 修改原稿时保留 `load()` 返回的容器，按 `bytes` 处理 `cont.xml`，用 `save(xml, dst, cont)` 沿用原格式。
- `set_running_config()` 默认同步已有的 `STARTUPCONFIG` 标签，缺标签时需另调 `sync_startup()`。`autofix` 只补缺失或空的启动配置，覆盖已有内容用 `python3 scripts/pkt_surgery.py sync-startup src.pkt dst.pkt --overwrite`。
- `pkt_edit.py` 按字节定位 XML，重排链路保留 `_index`。写命令支持 `--dry-run`。DHCP 默认只处理 PC 和 Laptop，Server 须 `--only`。`autofix` 保留整机电源，遇到 `no-such-port` 用 `python3 scripts/pkt_guard.py ports src.pkt` 核对接口名。

## 实机验收

- `python3 scripts/pkt_guard.py gate lab.pkt --target 9.0.1` 按目标 PT 版本前三段比对，警告也会失败。通过后仍需在 PT 打开、检查端口三角并实测 ping，详见 `references/verification.md`。
- 改 `scripts/win/*.ps1` 后用 `scripts/xfer.sh sync-ps1` 同步。`push --versioned` 使用带哈希的 ASCII 名，GUI 脚本经 Windows MCP 交互桌面执行。`run` 仅允许 `pt_hash.ps1` 和显式指定测试 PID 的 `pt_kill.ps1`。禁止默认弃稿或清空实例，见 `references/pt-gui-automation.md`。
- 拓扑截图用 `python3 scripts/pkt_guard.py lines shot.png --require`，已知端点数用 `--min-triangles N`。`evidence` 必须有可识别拓扑，可重复 `--topology FILE`。失败返回 1，只有等待收敛时返回 3。串口红色折线不代表端口故障。
