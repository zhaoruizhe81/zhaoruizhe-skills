# 环境与版本

`inspect`、`validate`、`testgen`、独立的 `merge_pins.py` 和 XML 单测只需 Python 3.10+。其余命令使用 JDK 21+（含同目录的 `java`、`javac`）、Logisim-evolution **3.9.0** 完整 JAR 及 logisim-toolkit。检查脚本与 3.9.0 的 Java API 和 RAM 引脚绑定。

先执行 `python3 "$S/scripts/circq" doctor`。退出码 0 表示已取得诊断，逐项读以下状态。首次部署还要跑一遍 `examples/xor.json`，确认原生加载、仿真和 PNG 渲染。

- `toolkit_status` 按实际导入目录的 Git 提交与修改状态判定。固定提交且源码干净为 `match`，提交不符或有修改为 `mismatch`，缺版本证据为 `unknown`。仅有 `toolkit_version` 不能确认提交。
- `jar_status` 比较 `jar_sha256` 与下列固定摘要。`jdk_status` 检查 `java_version` 与 `javac_version` 是否均达到 21。路径错误或依赖缺失时先修复下方环境变量。

## 已有安装

`PYTHONPATH` 应指向含 `logisim/` 的仓库根目录。`LOGISIM_JAVA` 指向可执行文件，可优先于自动探测指定 JDK。示例按实际位置替换。

```bash
export PYTHONPATH="/path/to/logisim-toolkit${PYTHONPATH:+:$PYTHONPATH}"
export LOGISIM_JAR=/path/to/logisim-evolution-3.9.0-all.jar
export LOGISIM_JAVA=/path/to/jdk-21/bin/java
python3 "$S/scripts/circq" doctor
```

macOS Apple Silicon 上会尝试 `/opt/homebrew/opt/openjdk@21`。若系统 `java` 只是启动占位程序，指定真正的 JDK。Windows 使用 `java.exe` 和 `javac.exe`。

## 新环境

下列命令适用于空缓存目录及已装 JDK 的 macOS / Linux。已有同名依赖时先核对路径与版本，另选目录安装可通过上面的环境变量指定。

```bash
set -e
D="$HOME/.cache/circ-compose"
mkdir -p "$D"
git clone https://github.com/SalihAwesome/logisim-toolkit.git "$D/logisim-toolkit"
git -C "$D/logisim-toolkit" switch --detach 552b36f1b0ce5925955c9e80791be1c1a5bde582
jar=logisim-evolution-3.9.0-all.jar
curl -fL "https://github.com/logisim-evolution/logisim-evolution/releases/download/v3.9.0/$jar" -o "$D/$jar.part"
printf '%s  %s\n' 43153587a2cacd6cb6e70b57804b9f3d3d0ab08b0b86b2a7abd091712e0c9737 "$D/$jar.part" | shasum -a 256 -c -
mv "$D/$jar.part" "$D/$jar"
python3 "$S/scripts/circq" doctor
```

无桌面时直接调用 `java -jar … -n` 或 `-w` 可能触发 `HeadlessException`。`circq` 用 `CircuitCheck.java` 直接调用 Logisim 加载器与传播器，PNG 交给 toolkit 的渲染探针。无需启动 GUI。仅在用户要求界面操作或确认目标机器兼容性时另开编辑器。
