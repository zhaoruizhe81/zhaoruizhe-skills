# 双轴主从同步与双端夹持

[Dual.pdsprj](Dual.pdsprj) 使用两颗 STM32F401CC。U1 加载 [Master.hex](Master.hex)，U2 加载 [Slave.hex](Slave.hex)。三个文件放在同一目录。每轴各有一片 L293D 和一台带正交编码器的电机。控制周期 1 ms，节点每 5 ms 交换一次状态。两套最小系统共用电源轨，使用各自的 16 MHz HSI。

## 复现一次联动

从仓库根目录执行。仅复判已有的 [24 组原生记录](../../build/dual/README.md)需要 Python 3.10+ 标准库。

```sh
python -BS scripts/review_dual.py -o out/dual-review.json
```

新采集需要 Windows 交互桌面、Proteus 8.17、Python 和 [run 模型及依赖](../../scripts/vsm/README.md)。用全新的输出目录。`run` 在工程副本接入试验台，驱动输入并记录 36 路电平。直接打开基础工程时没有上位机命令，夹具和试验输入也没有自动操作。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py run examples/dual/Dual.pdsprj --scenario examples/dual/cases/feed.json -o out/dual-feed --timeout 600
```

[feed.json](cases/feed.json) 在两端松开时向主轴发 `H`，依次触发两轴原点。两端收到 `C`，松开反馈撤销后再分别给出闭合反馈。主轴收到 `F1`、`K0`、`D0` 和 `M90,300;-60,240`，先去 +90°，再反向到 −60°，规划速度分别为 300 和 240°/s。停稳后两端收到 `O` 并分别反馈松开。各条命令以回车结尾。完整参数和故障恢复见[控制器协议](control.md)。

`run` 的成功表示场景操作和记录成功。要核对本次运动，在根目录运行下列命令。它从新采集的原始回调重建波形，核对工程、固件和 SDF，再检查位置、夹持和运动过程。

```powershell
python -BS -c "from pathlib import Path; from scripts.dual_replay import _replay; from scripts.review_dual import cases, evaluate; ex = Path('examples/dual'); s, end = _replay(ex/'Dual.pdsprj', ex/'cases/feed.json', Path('out/dual-feed'), ('Master.hex','Slave.hex')); print(evaluate('feed', s, end, cases()['feed'])['trajectory'])"
```

## 接线与测量

| 每个节点 | 作用 |
|---|---|
| PA6、PB0、PB1 | TIM3 约 1 kHz PWM、正反向。两方向同时低且使能高为制动。 |
| PA8、PA9 | A/B 相，每圈 90 脉冲，四倍频后每计数 1°。回零后继续累计滑移。 |
| PB6 → 对端 PB7 | USART1 双向交叉，115200 8N1。两个方向各一根网，核对接收序号和反馈值。 |
| PA3 | 两个节点分别接收 9600 8N1 上位机命令。 |
| PA15 → 对端 PB15 | 独立停机联锁，高有效。 |
| PB3、PB4、PB5、PB8 | 原点、限位、夹紧到位、释放到位，低有效。主轴 K1–K4，从轴 K5–K8。 |
| PB9、PB10 | 夹紧请求、报警输出，高有效。夹紧输出和两路到位反馈分别测量。 |
| PA4、PA5、PA7、PB12 | 试验台高电平分别触发静默、坏校验、输出缩至三分之一、强制制动。正常时由场景驱动低电平。 |

节点帧为 20 字节，小端。依次是 `A5 5A`、节点号、递增序号、四个有符号 16 位字段（位置 °、速度 °/s、目标 °、偏差 °）、模式、故障、夹紧请求、报警、状态位、最后收到的合法对端序号、前 18 字节和的低 8 位、`0A`。序号按 256 回绕。确认字段初值 255。控制器会忽略校验失败和重复的帧。

## 重建工程和场景

[board.json](board.json) 由双节点脚本读取，通用 v2 清单继续支持单个 `mcu`。固件使用 ARMCC 5.05 update 1、Cortex-M4、SoftVFP、`-O2`。在 Windows PowerShell 中运行以下命令，按安装位置调整编译器目录。已有两个 HEX 时可以跳过编译并省略 `--firmware`。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
& .\examples\dual\build.ps1 -Out out/dual-fw -Bin 'E:\Tools\Keil_v5\ARM\ARMCC\bin'
python scripts/build_dual.py --firmware out/dual-fw -o out/dual-board
python -BS scripts/dual_cases.py -o out/dual-cases
```

[节点代码](node.c) 负责 GPIO、计时、中断和帧收发，[控制器](control.h) 负责联锁和轨迹。[主机测试](host.c) 可以独立验证算法。改动固件、接线或输入条件后需在新目录重采，保留原版记录作对照。夹具反馈由试验台提供，实际夹紧力、负载刚度、驱动器电气保护与机械制动距离需另测。
