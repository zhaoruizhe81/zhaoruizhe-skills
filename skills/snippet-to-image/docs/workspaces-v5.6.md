# 开发工具与终端图册 · 5.6

这 42 张示例覆盖九款软件。每组都附有输入清单，可以替换其中的源码、日志或导出数据。所有图片均由离线 Chromium 绘制，示例中的断点、编译结果、连接状态和系统配置仅用于演示。

只要代码或终端内容时，原来的命令可以继续使用。要把文件树和工具栏一起放进图里，在已有内容视图上加 `--frame workspace`。例如，在项目根目录运行下列命令即可用同一份源码生成两张图。

```sh
python3 -B scripts/render_snippet.py --preset vscode-dark --view editor --input examples/summary.py --output source.png
python3 -B scripts/render_snippet.py --preset vscode-dark --view editor --frame workspace \
  --project weather-station --tabs src/summary.py,README.md --project-tree data/observations.csv \
  --input examples/summary.py --current-line 8 --output workspace.png
```

## 编辑、编译和调试

[开发工具清单](../examples/ide.json)包含 19 张图。VS Code 和 PyCharm 用同一段 [Python 源码](../examples/summary.py)展示项目导航和断点。Dev-C++ 和 Keil 分别使用 [C++ 温度统计](../examples/temperature.cpp)与 [C 采样程序](../examples/sampler.c)。

| 软件 | 全部样图 |
| --- | --- |
| VS Code | [深色编辑器](../examples/vscode-workspace.png) · [浅色编辑器](../examples/vscode-light.png) · [集成终端](../examples/vscode-terminal.png) · [断点与变量](../examples/vscode-debug.png) · [问题面板](../examples/vscode-problems.png) |
| PyCharm | [项目树和编辑器](../examples/pycharm-editor.png) · [Run](../examples/pycharm-run.png) · [终端](../examples/pycharm-terminal.png) · [Debug](../examples/pycharm-debug.png) · [解释器与包](../examples/pycharm-interpreter.png) |
| Dev-C++ | [项目管理器](../examples/devcpp-editor.png) · [编译定位](../examples/devcpp-build.png) · [运行输出](../examples/devcpp-run.png) |
| Keil µVision | [工程树和编辑器](../examples/keil-editor.png) · [Build Output](../examples/keil-build.png) · [调试工作区](../examples/keil-debug.png) · [寄存器](../examples/keil-registers.png) · [Watch](../examples/keil-watch.png) · [Memory](../examples/keil-memory.png) |

**VS Code** 的问题列表与源码按文件路径和行号对应。多个标签同名时，可在 `tabs` 和日志里写出项目相对路径。

![VS Code 问题面板与第八行定位](../examples/vscode-problems.png)

**PyCharm** 的 `editor_input` 提供源码，`text` 提供调试输出。`variable` 和 `current_line` 分别设置变量表和暂停位置。

![PyCharm 中查看温度均值和采样列表](../examples/pycharm-debug.png)

**Dev-C++** 的编译示例将 `average` 误写为 `averge`，可对照下方的诊断和上方的选中行。

![Dev-C++ 将拼写错误定位到 main.cpp](../examples/devcpp-build.png)

**Keil µVision** 的 Watch 窗口显示 `samples[0]` 和 `samples[1]` 的十进制值 65、66。右侧 Memory 在地址 `0x20000000` 显示同一组字节 `41 42` 和字符 `AB`。

![Keil 编辑器、寄存器、Watch 和 Memory](../examples/keil-debug.png)

## Python IDLE 与 Windows 终端

| 软件 | 输入清单 | 全部样图 |
| --- | --- | --- |
| Python IDLE | [idle.json](../examples/idle.json) | [编辑器](../examples/idle-editor.png) · [Shell](../examples/idle-shell.png) · [源码与运行](../examples/idle-run.png) · [重启与回溯](../examples/idle-restart.png) |
| CMD | [shells.json](../examples/shells.json) | [传统控制台](../examples/shells-cmd-console.png) · [Windows Terminal 标签](../examples/shells-cmd-tabs.png) · [双栏输出](../examples/shells-cmd-split.png) |
| PowerShell | [shells.json](../examples/shells.json) | [蓝底控制台](../examples/shells-powershell-console.png) · [多标签分屏](../examples/shells-powershell-terminal.png) · [ISE](../examples/shells-powershell-ise.png) |

**PowerShell ISE** 将脚本和控制台输出上下排列。要并排比较两份会话，用 Windows Terminal 的 `right_input` 或 `right_text`。

![PowerShell ISE 脚本与控制台](../examples/shells-powershell-ise.png)

## Ubuntu 22.04

[Ubuntu 清单](../examples/ubuntu.json)使用 Linux 外观。`workspace` 保留桌面、顶栏和启动器，`session` 只截应用窗口。文件和设置来自 JSON。

[桌面](../examples/ubuntu-desktop.png) · [桌面终端](../examples/ubuntu-terminal.png) · [标签终端](../examples/ubuntu-session.png) · [文件图标](../examples/ubuntu-files.png) · [文件列表](../examples/ubuntu-list.png) · [系统信息](../examples/ubuntu-settings.png) · [网络设置局部标注](../examples/ubuntu-network.png)

![Ubuntu 桌面的 GNOME Terminal](../examples/ubuntu-terminal.png)

## MySQL 8.0

[MySQL 清单](../examples/mysql.json)用一份 [CSV 导出表](../examples/result.csv)绘制 Workbench 结果和命令行 ASCII 表格。`connection` 展示连接表单，`client` 展示 SQL 和导出结果，带框的 `terminal` 复现已有会话。

[连接设置](../examples/mysql-connection.png) · [Workbench](../examples/mysql-client.png) · [等待续行](../examples/mysql-interaction.png) · [命令行表格](../examples/mysql-client-table.png) · [查询报错](../examples/mysql-error.png) · [退出连接](../examples/mysql-disconnected.png)

![MySQL Workbench 查询和选中单元格](../examples/mysql-client.png)

## 复现与核对

从项目根目录运行 `python3 -B scripts/render_snippet.py --batch examples/ide.json` 重建第一组。替换清单名即可重建其余各组。若只想核对图片并保留原图，在相同字体和 Chromium 环境中运行 `python3 -B tools/verify.py --strict-bytes`。

[窗口参数和输入格式](../references/renderer-selection.md#开发工具与终端窗口) · [全部视图与可截取区域](../references/capabilities.md) · [5.6 视觉回归报告](verification-v5.6.json)
