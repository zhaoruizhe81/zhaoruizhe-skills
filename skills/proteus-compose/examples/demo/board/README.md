# 双轴演示电路与布局复核

在仓库根目录运行。将独立演示固件 `Master.hex` 和 `Slave.hex` 放在同一输入目录。脚本按 U1、U2 的顺序核对 ARM 镜像和工程内相对文件名。每次构建使用新目录，输出 `Demo.pdsprj`、双 HEX、`board.json`、`Demo.extract.json` 和 `Demo.report.json`。前面三份运行文件可放在同一新目录中复开。后面的 JSON 分别记录构建清单、最终工程回读和审计结果。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python -B scripts/build_demo.py --firmware out/firmware -o out/a
python -B scripts/build_demo.py --firmware out/firmware --layout b -o out/b
python -B scripts/build_demo.py --firmware out/firmware --pull resistor -o out/a-resistor
python -BS scripts/demo_layout.py out/a/Demo.pdsprj out/b/Demo.pdsprj -o out/compare.json
```

构建从 [双节点基础电路](../../dual/board.json) 继承双 F401、16 MHz HSI、L293D、编码电机、串口和双向联锁。原点和限位保留 10 kΩ 上拉。原独立夹持按键换成两只单刀双掷开关。默认 `--layout a --pull digital`。数字 `PULLUP` 只用于仿真，电阻对照为两只 4.7 kΩ。两版均接 3.3 V。控制器与 OLED 共用 3.3 V，驱动桥接 5 V。

## 操作位置

A 版按主从轴各自分区，驱动和电机下方是原点与限位，反馈开关和指示灯在下一排。B 版将六个操作控件集中在下沿，上方为指示灯，两轴共用中间的 OLED。控件按位号定位。下表为居中后的器件锚点，单位为图纸网格，向右、向上为正。实际点击位置取原生控制点。`Demo.report.json` 中的 `geometry.controls` 记录检查用的保留区域。

| 位号 | 信号 | A | B |
| --- | --- | --- | --- |
| K1、K2 | U1 的 PB3 原点、PB4 限位，按下为低 | (-105, 3)、(-87, 3) | (-109, -24)、(-91, -24) |
| K5、K6 | U2 的 PB3 原点、PB4 限位，按下为低 | (18, 3)、(36, 3) | (14, -24)、(32, -24) |
| SW1、SW2 | 公共端接地，NC 释放反馈 PB8，NO 夹紧反馈 PB5 | (-108, -22)、(15, -22) | (-69, -24)、(54, -24) |
| D1、D2 | 主轴 PB9 夹持请求、PB10 报警 | (-73, -21)、(-60, -21) | (-96, 3)、(-83, 3) |
| D3、D4 | 从轴 PB9 夹持请求、PB10 报警 | (50, -21)、(63, -21) | (27, 3)、(40, 3) |

终端位于上方，9600、8N1，TXD 同时接两端 PA3，RXD 只接 U1.PA2。U2.PA2 和 RTS、CTS 悬空。OLED1 接 U1.PB13 时钟和 PB14 数据。两端的 PA4、PA5、PA7、PB12 固定接地。复开后先核对开关释放与按键松开，再依次测试 K1、K5、终端 `G`、SW1、SW2、K6。绿色灯代表夹持请求，反馈看 SW 位置和状态回报。单端夹紧时核对 `CO` 且无运动，双端夹紧时核对 `CC` 和正反向同步，触发限位后核对两轴停驱及保持夹持。

## 采集副本

```powershell
python -B scripts/build_demo.py --firmware out/firmware --fixture -o out/fixture
python -B scripts/build_demo.py --firmware out/firmware --fixture --pull resistor -o out/fixture-resistor
```

`--fixture` 供 `prq.py run` 主动施加串口、反馈和故障输入。保留两端 PA3 共线、按键、双电机、显示和指示灯。移除虚拟终端、SW1、SW2、R3、R4、R7、R8 和八根扰动接地线。每端 PA2、PB5、PB8、PA4、PA5、PA7、PB12 均单独悬空。采集副本不加框或文字，运行时须由场景定义输入初值。与独立工程分开留证。

## 审计结果

`scripts/demo_layout.py` 直接读取 A、B 两个成品，比较器件位号、型号、属性、封装脚、端子、电源轨与逐网端点，包含悬空脚。`comparison.rerouted` 列出走线形状变化的信号网，忽略整网平移、路径反向和编号变化。`sameFirmware` 单列两端 HEX 是否齐全且摘要相同。对比应使用相同上拉方案。电阻版和数字版的 R13、R14 型号不同。

几何检查按图纸中的实际器件包围框、正交导线段、操作热区和显示区判定。检查导线穿过器件、同一直线上的导线段重叠，允许垂直交叉和端点相接。原生文字使用默认字体并预留边距，所有区域均用 `[左, 下, 右, 上]`。`a.geometry` 与 `b.geometry` 应通过。

另将 [白底遮挡反例](white-box.json) 的不透明矩形叠到 A 版的几何数据上，要求 `counterexample.status` 为 `fail`，冲突包含 `white:0` 和 `control:SW1`。反例只用于几何计算，两份成品都没有该矩形。原生复开、实际点击、图形显示、SDF 和时序仍需单独验收。

```sh
python -BS -m unittest discover -s tests -p test_demo_board.py
```
