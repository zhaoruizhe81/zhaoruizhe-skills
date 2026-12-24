# 踩坑速查

按「现象 → 真因 → 处理」组织。看到报错先在这里搜错误码或关键字，别从零排查。

---

## 1. 工程能打开，仿真能启动，日志 0 条消息，但程序一行不跑

这是本类作业最常见的死法，一共四个成因。表现完全一样，必须逐项排除。

### 1a. `PROTEUS_HOME` 没指向带版本号的 Proteus

**现象**：加载工程时在 `Loading GRAPHSIM...` 阶段弹
`Internal Exception: access violation in module 'VGDVC.DLL' [0001A37A]`，或者工程能开但仿真立刻崩。

**真因**：`core/lib_scanner.py` 的 `discover_proteus_home()` 候选表里只有不带版本号的路径：

```
C:\Proteus 8 Professional
C:\Program Files (x86)\Labcenter Electronics\Proteus 8 Professional
C:\Program Files\Labcenter Electronics\Proteus 8 Professional
```

装的是目录名带版本号的安装（如 `E:\Tools\Proteus\8.17`，或早期的 `Proteus 8.17 SP5`）而没装无版本号的默认目录时，它会落到别的版本库，或者干脆扫到 8.9 的库。

**处理**：显式设置环境变量，每一步都要设：

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python build_examples.py --out E:\Projects\Proteus\gen
```

**快速判据**：生成出来的 `.pdsprj` 只有 ~5.9KB 说明用错库了；正常是 ~17KB（带完整图形数据）。

### 1b. MCU 少了晶振 / RST / EA

**现象**：同 1，完全无报错。

**真因**：AT89C51 模型不靠 `CLOCK` 属性起振，需要真实晶振电路。

**处理**：用 `circuit_kit.add_minimal_system()`，它一次补齐四样：

- `$EA$`（31 脚）→ VCC，引脚真名带 `$`，端点要写 `"U1.$EA$"`
- `RST`（9 脚）→ GND
- `XTAL1` / `XTAL2` → 12MHz `CRYSTAL`
- 晶振两端各一只 22pF 到地

这四样缺任何一个，都只设 `CLOCK` 是没用的。

### 1c. 固件路径解析不到

**现象**：按 F12 弹 `VSM Debugger: Fatal simulation error(s) encountered`。

**处理**：把 `.hex` 和 `.pdsprj` 放同一目录，`PROGRAM` 写裸文件名。相对路径**已验证可用**，Proteus 以工程文件所在目录为基准解析。绝对路径也行，但换机器就要改。

### 1d. 状态栏还停在编辑态，仿真根本没启动

**现象**：以为在跑，其实没跑。状态栏显示 `Left click the mouse to manually select a co-ordinate origin for the design.`

**处理**：运行态才会有 `ANIMATING: mm:ss`。如果点了播放没反应，先看这条，再去怀疑电路。

---

## 2. 判定「程序到底跑没跑」的可靠方法

**不要相信**这三样，程序完全没执行时它们都正常：

- 仿真日志的 `0 Message(s)`
- 底部的 `ANIMATING` 计时
- `CPU load`

**可靠信号只有两个**：

1. 放大截图看引脚方块颜色 —— 红 = 高、蓝 = 低、灰 = 浮空。程序在写 IO 才会变色。
2. 换一个必然产生视觉变化的固件（例如 P0 方波闪烁）连拍比对。

第 1 条最实用：`shot.ps1` + `crop.ps1` 放大到引脚，用像素值判读，比人眼可靠。

---

## 3. 数码管在画布上恒显示 "8"，但引脚电平是对的

**现象**：`P0=0xBF` 时 P0.6 实测为低电平（蓝色），画布上的 7SEG 仍恒定显示 `8`。同一工程里 LED、SOUNDER、示波器全部正常。

**已验证无效的尝试**：MPX8-CA / MPX8-CC / MPX1-CC / COM-CAT-GRN 四种器件，配 P0 直连、10k / 1k / 220Ω 上拉、独立电阻 —— 全部一样。

**结论**：器件模型层面的问题，不是电路也不是代码。**不要再花时间改接线**。

**应对**：拿引脚颜色截图当证据，报告里放原理图 + 引脚电平说明。客户已接受这种处理。

---

## 4. 仿真运行时点画布上的按键没反应

**这一条尚未定论，别当成已知结论用。** 早期记为「仿真线程被饿死」，后来发现当时的点击坐标落在 Windows 任务栏上，仿真很可能压根没启动，所以「饿死」这个诊断不成立。

运行态点击同时依赖三件独立的事，任何一件失效都表现为「点了没反应」，从现象上无法区分：

1. 坐标落在命中区内
2. 仿真确实在推进时间
3. 焦点在 Proteus 主窗口

已查证的官方机制：

- actuator 的可点击热区是器件旁边那颗**小红色 marker**（如双箭头的 `TOGGLE`），**不是器件本体**；点外壳时 Proteus 连 `actuate` 都不会调用
- `BUTTON` 是 momentary（`RTSWITCH`，`R(0)=100M` / `R(1)=100m`），坐标点击的 down/up 间隔可能只覆盖一两个 timestep，主循环采样不到
- 右键菜单里的 `Toggle` 快捷键是 `Space`、`Increment` 是 `Page-Up`、`Decrement` 是 `Page-Down`，**触发条件是鼠标指针在器件上，不必命中 marker**；滚轮同样能操作
- `Stop` 之后 indicator 复位但 **actuator 保留状态**，所以「Stop → 置位 → Run」能把按下状态直接带进仿真
- EasyHDL Generator 可以脚本化驱动引脚（`PIN` 声明后赋值），按键留在原理图上而自动激励

**实用替代方案**（按成本递增）：

1. 鼠标悬停在按键上按 `Space`
2. `Shift+Pause` 停止 → `Space` 锁存 → `F12` 运行
3. 固件改成上电自动轮播各种模式（键只是触发手段，报告里写清是自动演示）
4. `Generator` → Digital Types → `Easy HDL`，脚本按时序驱动 IO

第 3 条在门铃作业里已经用了，客户没异议。从批改角度看，老师想看的是功能效果而不是按键动作。

---

## 5. 点击画布坐标全部失效

**真因**：Proteus 窗口没最大化。非最大化时画布底边约在 y≈1010，而 Windows 任务栏从 y≈1040 起——按 y=1041 去点「动画工具栏播放键」实际点在任务栏上。

**处理**：动手之前先

```powershell
$h = (Get-Process PDS).MainWindowHandle
[void][W32]::ShowWindow($h, 3)   # SW_MAXIMIZE
```

然后**重新测量**所有坐标。非最大化时量的坐标（菜单栏 y≈52 那套）最大化后全部偏移，不要硬编码复用。

`core/driver.py` 内部已经固化了 `ShowWindow(SW_MAXIMIZE)`，所以走 `build_and_verify()` 这条路不会踩这个坑。

---

## 6. 自动布线报「无法为引脚找到无碰撞路径」

**现象**：`RuntimeError: 自动布线器 ... 无法为引脚 ('RP1','R7') 找到无碰撞路径`

**真因**：并行总线的通道宽需求超过了器件之间的实际间隙。这**不是算法问题，是几何无解**。

**判据**：`_diagnose_failure()` 会直接告诉你缺多少：

```
网络 N$007 共 3 个引脚，跨度 18.0 x 4.5 格
单网络并行线估算需要约 9 格通道（已含同走廊争用余量）
失败引脚所在器件 RP1 与最近的 U1 之间间隙约 6.0 格
建议把 RP1 或 U1 沿空白方向拉开 至少 7 格
```

**处理**：按建议改 `at=` 坐标把器件拉开。经验值：器件间留 **15~20 个网格单位**；三端一网（`DS1.A` + `P0.0` + `R1.1` 一次 `connect`）比拆成两次成功率高；器件超过 25 个时考虑删掉不必要的限流电阻。

已经做过 gap 扫描（8/10/12/14/16 格）验证：几何有解时新旧算法都能一轮布通。所以真正的失败一律是「塞不下」，拉开间距是唯一解。

### 用 `circuit_kit` 时最容易踩的三个（2026-12-06 首次真机实测遇到）

**端口号必须带点**。`"%s%d" % ("P1", 0)` 得到 `P10`，而 AT89C51 库里的引脚名是 `P1.0`。报错长这样：

```
KeyError: U1 没有 'P10' 开头的引脚名，可用引脚：['XTAL2','XTAL1','ALE','$EA$',...]
```

`circuit_kit.portpin("P1", 0)` → `"P1.0"`，就是这个函数存在的理由。这个 `KeyError` 其实是**好消息**，它把整张引脚表都打出来了，缺引脚名时直接看它比翻数据手册快。

**不要把一个 VCC/GND 终端拉给一排引脚**。`add_keys` 最初把 R9~R12 的 `.2` 端全部 `tie_power()` 到同一个 POWER 终端，于是这条网横跨 15 格、需要 15 格宽通道，而 R9 到终端只有 1.6 格，直接失败。Proteus 里同一个 VCC 符号本来就是全局同网，**每个引脚各挂一个符号才是常规画法**，每条网只剩 2 个引脚，布线最省事。原理图上多出几个 VCC 箭头完全不算错，真实作业图也这么画。

**按键间距至少 8 格**。默认 `dx=5` 时，每个按键自带一个 GND 终端，两键之间只剩 2.0 格，放不下 6 格迂回通道，报：

```
网络 GND_GND4 无法为引脚 ('K2','2') 找到无碰撞路径
  失败引脚所在器件 K2 与最近的 K1 之间间隙约 2.0 格
  建议把 K2 或 K1 沿空白方向拉开 至少 8 格
```

诊断器已经把答案写出来了，照做就行。这就是那套拥塞协商的价值：它不会让你猜。

---

## 7. `ISIS.DLL [00038BC8]`，打开工程即崩

**真因**：二进制改过 `.DSN` 里的路径字符串。`.pdsprj` 是 ZIP，里面 `ROOT.DSN` 有偏移表，字符串长度一变整张表就错位。

**处理**：**永远不要**用脚本直接替换 DSN 里的路径。要改路径走 GUI：

```powershell
. C:\mcu\proteus_gui.ps1
Set-ProteusField -Dialog 'Edit Component' -Label 'Program File' -Value 'e4_stopwatch.hex'
Invoke-ProteusButton -Dialog 'Edit Component' -Button 'OK'
```

或者更省事：生成工程时 `PROGRAM` 就写对的相对文件名。

---

## 8. Proteus 启动后读不到主窗口标题，`MainWindowHandle` 是 0

**真因**：`Reports Uploading` 提示框挡住了启动流程。它是 **Qt** 窗口，类名 `QWidget`，不是 VCL 的 `#32770`。

**处理**：

```powershell
. C:\mcu\proteus_gui.ps1
Close-ProteusDialog -Dialog 'Reports Uploading'   # 自动适配 VCL / Qt
```

Qt 窗口没有 Win32 子控件，`WM_SETTEXT` / `BM_CLICK` 全部无效，只有 `PostMessage(hwnd, WM_CLOSE)` 管用。

另外在那个框里勾上「Don't ask again」能永久免打扰。

---

## 9. 找不到 Proteus 的对话框

**真因**：Proteus 8.17 是**混合框架**程序。

- VCL 对话框（`Edit Component`、`Select File Name`）：类名 `#32770`
- Qt 对话框（`Reports Uploading`）：类名 `QWidget`

`FindWindow` 只给标题、不给类名会返回 0。用 `Get-DialogHandle -Title 'xxx'` 让它自动依次探测两种类名。

---

## 10. 改 `Edit Component` 里的某个字段，却改错了框

**真因**：Part Reference / Part Value / Program File 三个 Edit 的**控件 ID 全是 256**，`GetDlgItem` 区分不了。

**处理**：按「与标签 Static 同一行（Y 差 ≤6）」定位。`Set-ProteusField -Label 'Program File'` 就是干这个的。

---

## 11. SendKeys 打字打不出来 / 打错

**真因**：中文输入法吃掉了字母键（`n` 变成拼音候选）。`Clipboard` + `Ctrl+V` 仍有焦点依赖。

**处理**：控件级 `SendMessage WM_SETTEXT`，完全绕开输入法和焦点。见第 7 条的 `Set-ProteusField`。

---

## 12. C51 编译流水线报错

`BL51` 的输出文件名**不带扩展名**，`OH51` 读的就是这个无扩展文件：

```powershell
$env:PATH = 'C:\Keil_v5\C51\BIN;' + $env:PATH
Set-Location E:\Projects\Proteus\src
& C51.EXE e4_stopwatch.c
& BL51.EXE 'e4_stopwatch.OBJ TO e4_stopwatch'   # 输出名叫 e4_stopwatch，无扩展
& OH51.EXE e4_stopwatch                          # 产出 e4_stopwatch.hex
```

另外要在**源文件所在目录**执行，头文件按相对路径找。

---

## 13. 解析 `.pdsprj` 查网表

`.pdsprj` 是 ZIP，网表在 `ROOT.DSN`：

```powershell
python -c "import zipfile,re; d=zipfile.ZipFile(r'X.pdsprj').read('ROOT.DSN'); [print(m.group(0).decode('latin1')) for m in re.finditer(rb'PROGRAM=[^}]*}', d)]"
```

用来核验固件路径是否真的落盘了，比肉眼看属性框可靠。

---

## 14. 截图截出来不对

- Proteus 窗口**没最大化**时，截到的坐标全废（见第 5 条）
- MCP 自带截图工具的 `region` 参数在部分机器上不生效（永远返回全屏），`save_path` 也未必落盘
- 需要精确取图就用 `shot.ps1`（DPI 感知，`-X -Y -W -H -Path`）+ `crop.ps1`（裁剪并最近邻放大，`-Src -X -Y -W -H -Scale -Out`）
- 放大判读引脚颜色时，裁剪窗口要留足左边距，引脚电平的小方块容易被切掉
