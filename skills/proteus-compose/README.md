# Proteus Compose

用 JSON 描述电路，用 `prq.py` 生成可编辑的 Proteus 工程，再用网表、引脚波形和断言核对结果。入口见 [SKILL.md](SKILL.md)。

![4×4 矩阵键盘与七段数码管原理图](build/digital/matrix.png)

## 先试 16 个键

进入包含 `prq.py` 的目录，用 Python 3.10+ 执行以下命令。复判使用随包的 Windows 采样记录，只依赖 Python 标准库。每次选择新的输出目录。

```sh
python -S prq.py validate examples/digital/matrix/manifest.json --syntax-only
python -S prq.py simulate examples/digital/matrix/manifest.json --scenario build/digital/windows/all-keys.json --electrical build/digital/out/matrix/matrix.electrical.json --replay build/digital/windows/all-keys -o out/all-keys
```

打开 `out/all-keys/simulate.report.json`，查看 `checks.offlineInput` 和 `checks.offlineFunction`。这组测试依次按下、释放 `0` 到 `F`，检验键值、显示内容和松键消隐。改过固件、接线或测试场景时，用 `--sim /path/to/ucsim_51` 替换 `--replay` 及其目录，重新采样。

## 生成工程

Windows 上安装 Proteus，配置实际安装路径。以下示例用预编译的 HEX 生成工程，`verify` 会在交互桌面打开工程副本，导出 SDF 并读取原生 ERC 对话框。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python -m pip install Pillow pywin32
python prq.py compose examples/digital/matrix/manifest.json --snapshots -o out/matrix/matrix.pdsprj
python prq.py verify out/matrix/matrix.pdsprj --manifest examples/digital/matrix/manifest.json
```

把生成的工程与 HEX 放在同一目录。`verify` 需要 Windows OCR。原生网表与 ERC、离线电气规则和固件测试分别给出结论。检查告警和 `untested` 项，再决定是否交付。

| 想做的事 | 从这里开始 |
| --- | --- |
| 搭纯逻辑电路、增加器件或换端口 | [清单 v2](references/manifest-v2.md) · [工程包](build/general/examples-v2.zip) |
| 验证按键、LED、矩阵键盘、七段显示、PWM 和蜂鸣器数字驱动 | [外设字段](references/digital-peripherals.md) · [三个示例](examples/digital/README.md) · [工程包](build/digital/digital-projects.zip) |
| 在 Mac 或 Windows 从快照检查接线、出 SVG | [四键八灯](examples/e1_key/README.md#offline) · [离线检查说明](references/offline-erc-svg.md) |
| 换 HEX 测试新程序 | [uCsim 构建](build/f0/README.md) · [仿真范围](references/offline-8051.md) |
| 从源码和附图生成实验报告 | [报告格式](SKILL.md#6-报告与附图) · [生成脚本](scripts/make_docx.py)，另装 `python-docx` |

## 安装与复验

从[技能合集](https://github.com/zhaoruizhe81/zhaoruizhe-skills#安装)安装 `proteus-compose`。保留整个目录，升级时将旧版移出客户端的技能目录，避免重复加载。运行 `python -B -m unittest discover -s tests` 可检查安装副本。缺少 Proteus 器件库时，依赖真库的测试会跳过。

离线固件测试当前使用 uCsim 0.9.12，按 AT89C51、12 MHz、12T、4 KiB 程序空间建模。数字信号能验证固件驱动，实际电流、亮度、声音及 Proteus 画布交互需要单独测量。发布包只保留复验所需的部分记录，报告中的本机路径已做替换。Proteus、器件库、Keil 和模拟器可执行文件需另行安装。

工程生成使用随附的 [proteus-auto](https://github.com/AwAIreE/proteus-auto)，原作者 awaire，保留 [MIT 许可](vendor/proteus-auto/LICENSE)。本项目调整了工程写入、布线信息读取和严格回读等逻辑。其他资料来源见[电气规则与绘图调研](references/offline-erc-svg.md)和[8051 仿真调研](references/offline-8051.md)。
