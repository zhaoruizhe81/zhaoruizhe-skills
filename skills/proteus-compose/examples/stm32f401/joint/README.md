# STM32F401CCU6 关节伺服

在 Proteus 8.17 打开 [Servo.pdsprj](Servo.pdsprj)，让 [Joint.hex](Joint.hex) 留在同一目录。交互工程已接好 9600 8N1 虚拟终端，无需安装实验用的输入模型。电机为 MOTOR-ENCODER，90 PPR 四倍频，每个有效 AB 边沿计 1°。HSI 为 16 MHz，MCU 供电 3.3 V，L293D 的 VS 和 VSS 均接 5 V。

## 交互复现

1. 保持 RV1 在约 80%，启动仿真。空记录时电机会寻零，按下再释放 K1 模拟原点，等待 `HOME ZERO SAVED`。
2. 在虚拟终端输入 `450` 并回车。等待运动结束，按 `Q`。再输入 `-365` 并回车，稳定后再按 `Q`。实测位置为 449° 和 −364°，允许误差 ±1°。`TURN` 与 `DEG` 分别显示整圈数和 0–359° 余角。
3. 给定 `900` 后按 K3 模拟正限位。再给 `1000` 应出现 `LIMIT BLOCK`。给定 `-900` 后按 K2 模拟负限位，再给 `-1000` 检查相同保护。反向给定可离开受限方向。有效目标为 −1080° 至 1080°。
4. 另开一份副本，完成回零和运动后将 RV1 调低至 ADC 低于 2300。检查 `LOW VOLT SAVED`、制动及锁定。调高 RV1 后仍应拒绝运动。在同一窗口停止再运行，检查 `CRC OK  RESTORED`。本次关闭窗口重开时两槽均为空，重新寻零。

数字命令以回车结束。`Q` 立即查询，`C` 在跟踪状态清除记录，`R` 在 ADC 正常且 PWM 为零时重新加载。低压输入模拟预警。制动后轴仍可能移动，恢复值对应保存瞬间的位置。实际掉电保持时间和断电轴移均未测。

## 复判和重采

在仓库根目录运行，输出路径每次换新。首条命令只用 Python 3.10+ 标准库。第二条需 Pillow，另核对五帧首行的每个显示点。失败对照也必须复现各自的预期现象。详见[判据和证据索引](../../../build/joint/README.md)。

```sh
python -BS scripts/review_joint.py
python -B scripts/review_joint.py --pixels -o out/joint-review.json
```

Windows 重采需要 Proteus 8.17 器件库、交互桌面、pywin32、Pillow 与 NumPy。用 [board.json](board.json) 生成基础工程，再按 [term.json](term.json) 加交互终端。采集和自动激励均从**未加终端的基础工程**开始，避免两个输出同时驱动 PA3。[wave.json](wave.json) 只覆盖启动 260 ms。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
$d = 'examples/stm32f401/joint'
$base = 'out/joint-base/Servo.pdsprj'
python prq.py compose "$d/board.json" -o $base
python prq.py instrument inject $base --plan "$d/term.json" -o out/joint-terminal --verify
python prq.py wave $base --plan "$d/wave.json" -o out/joint-boot
python scripts/joint_bench.py $base motion -o out/joint-motion
python scripts/joint_bench.py $base save -o out/joint-save
python scripts/joint_session.py $base -o out/joint-cycle
python scripts/joint_session.py --replay out/joint-cycle
python scripts/joint_frames.py "$d/board.json" -o out/joint-frames
```

[场景脚本](../../../scripts/joint_bench.py)生成输入时间表、测量清单及独立工程。[会话脚本](../../../scripts/joint_session.py)在同一窗口停止再运行，然后关闭重开。会话复判使用本次归档的基础工程校验电路与固件。[取屏脚本](../../../scripts/joint_frames.py)平移整张图，让 OLED 落在原生导出区域。再次取屏需读取新状态栏，按总线提交时刻选帧，原帧号只适用于留存记录。

## 重建固件和反例

使用 [Joint.ioc](../../../build/stm32f401/joint-servo/Joint.ioc) 在 CubeMX 生成 MDK 工程，保留 HAL、启动文件和工程配置。将[应用源码](../../../build/stm32f401/joint-servo/src/)中的 `joint.h`、`control.h`、`bus.h`、`font.h` 放在 `Inc`，`main.c` 和 `stm32f4xx_it.c` 放在 `Src`。检查 `joint_run()` 与 `joint_tick()` 的调用。使用 `MDK-ARM/Joint.uvprojx`、目标 `Joint`、ARMCC 5.05 update 1 build 106、C99、O3，并启用 HEX 输出。仓库保留应用源码及实测固件，未附带第三方 HAL 工程树。

```powershell
python scripts/joint_variants.py C:\work\Joint original stop bad no_i constant hal strcmp cache --uv E:\Tools\Keil_v5\UV4\UV4.exe -o out/joint-builds
```

[构建脚本](../../../scripts/joint_variants.py)核对输入源码，在独立副本中逐次从基线切换变量。给每个待测 HEX 配一份同名基础工程 `Servo.pdsprj`，分别用 `boot` 测 `stop` 和 `bad`，用 `step` 测 `no_i` 和 `constant`，用 `compare` 测 `original`、`hal`、`strcmp` 和 `cache`。WP 对照另用[写保护清单](../../../build/joint/wp/board.json)与原始 `Joint.hex` 同目录生成工程，运行 `wp` 场景。实测 `strcmp` 版未接受归零给定，`cache` 版只见屏幕初始化，`hal` 版未解出 TX 字节。结论限于本组构建与仿真条件。
