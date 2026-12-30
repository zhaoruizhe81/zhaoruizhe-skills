# Proteus VSM 数字记录器

[`wave`](../../references/execution-tools.md#wave) 在 Windows 上使用随附的 [PRQ_WAVE.DLL](PRQ_WAVE.DLL)，已在 Proteus 8.17.02 的 32 位 `PDS.EXE` 中实测。Python 可以是 64 位。采集命令校验模型摘要，复制到独立的工程目录，只给本次启动的进程设置 `PRQ_WAVE_DIR`。无需把 DLL 安装到 Proteus 的全局模型目录。复判只读原始文件，用标准库即可。

## 接入和计时

[模型源码](prq_wave.cpp)实现 `IACTIVEMODEL` 与 `IDSIMMODEL`。每组沿用工程内嵌的四通道示波器符号，A 到 D 均为输入，记录器读取 `istate()`，没有输出驱动。普通 `instrument inject` 保留仪表原有模型。`wave` 只在采集副本中指定此记录器，运行前从原生 SDF 核对 `MODDLL`、`PRQGROUP`、`PRQSTOP` 和网络。档案中的采集副本用于验证接线，重新实采仍从原工程开始。

`group-00.raw` 至 `group-63.raw` 按组保存 ASCII 行。时间为整数皮秒。文件头为 `PRQ1 组号 endPs`。每次回调写入 `时间 模式 A B C D`，每列均为十进制整数。模式 `1`、`2`、`4` 分别表示启动、初始稳定和正常运行。首帧必须在零时刻。原生状态码映射见 [wave_raw.py](../../proteus_compose/wave_raw.py)，无法识别的状态导致校验失败。

每组最多记录 100 万帧。超出时写 `OVERFLOW` 并关闭文件。记录器在 `endPs + 1` 请求独立回调，写入 `END 时刻 帧数`，因此恒定信号也有终点证据。同一时刻的所有回调在原始记录中保留。生成 VCD 时采用该皮秒的最后状态，再合并未变化的相邻状态。`END` 不计为边沿。示例见[计数器原始组](../../build/wave/counter/group-01.raw)和[五路 VCD](../../build/wave/counter/wave.vcd)。

## 闭环执行模型

[`run`](../../examples/run/README.md) 使用独立的 [PRQ_RUN.DLL](PRQ_RUN.DLL)，SHA-256 为 `ce475ca6a774b5af626f9c0e25d81bed009ab6f0e26f37455a43a89260eb4fbf`。[源码](prq_run.cpp)使用下方同一构建命令，把文件名 `prq_wave` 换成 `prq_run`。构建后用实际摘要核对 [run_io.py](../../proteus_compose/run_io.py) 的 `SHA`。只给新进程设置 `PRQ_RUN_DIR`。输入文件不接受自定义模型路径。

组 0–63 记录数字电平，100–131 驱动 TXD/RTS，200–215 在 A 脚提供可断开的 1 Ω 模拟激励。组 0 在时间界限后 1 ps 交出 `stream.raw` 的完整片段。`D` 保留原始四路状态，`I` 记录实际驱动，`V` 记录滑端电压，`T` 给出已完成的仿真时刻。Python 按观测下发下一批 `reply.txt`，结束后校验 `END` 并归档为按会话编号的 `.raw`。单轮最多 100 万数字回调、65536 个输入事件。模型等待回复超过墙钟 30 秒会关闭流，缺失终点按证据不足处理。

## 开发构建

[关节实验输入模型](prq_joint.cpp)使用同一套 SDK，构建命令中换用 `prq_joint.cpp`、`prq_joint.obj`、`PRQ_JOINT.DLL`。随附 [DLL](PRQ_JOINT.DLL) 的 SHA-256 为 `812c62f3ac7bc16048023924efb17140acca2c718a1c75f5abbe063d4df9cea5`。仅[关节实验脚本](../joint_bench.py)及其会话、取屏入口在独立副本中启用。`PRQ_JOINT_INPUT` 指向三列整数表，依次为绝对皮秒、通道号和电平。每组由虚拟终端的 TXD、RTS 驱动，通道 0–4 分别对应 RX、HOME、MIN、MAX 和预警，电平 0、1、2 对应低、高、释放。普通 `wave` 仍为被动采集。

构建需要 Win32 MSVC 和兼容 `VSM_API_VERSION=110`、`DSIMTICK=1e-12` 的 VSM SDK `vsm.hpp`。仓库仅附记录器源码和已验证的 DLL。实测使用 VS2019 的 `vcvars32.bat` 和[公开示例中的头文件](https://github.com/MockbaTheBorg/VSMModel/blob/HEAD/sdk/vsm.hpp)。从仓库根目录，在已配置 x86 工具链的命令提示符中运行。将 `/I` 指向本机头文件目录。

```bat
mkdir out\vsm
cl /nologo /EHsc /O2 /MT /LD /I"C:\VSM\sdk" /Foout\vsm\prq_wave.obj scripts\vsm\prq_wave.cpp /link /OUT:out\vsm\PRQ_WAVE.DLL
certutil -hashfile out\vsm\PRQ_WAVE.DLL SHA256
```

| 实测文件 | SHA-256 |
| --- | --- |
| `vsm.hpp` | `08670e43928c1ff0de31764af53758dca191b04e5efee392bbea135af7d46137` |
| `prq_wave.cpp` | `4cb5cc1a019c9f8143512d3424d5a95b200d115acba08db28b04deca758dc9cc` |
| `PRQ_WAVE.DLL` | `4d4a5902d25393fde858061184520ba4ac40319a4bee3e735a9285a6126eafed` |

编译环境和链接时间可能改变 DLL 摘要。发布新版本时同步核对 [wave.py](../../proteus_compose/wave.py) 的 `MODEL_SHA256`，重新执行[原生采集和离线复判](../../build/wave/README.md)。旧档案按对应模型版本复核。常见的采集超时原因包括进程未加载记录器、固件缺失、Windows 路径过长、仿真提前停止或未到指定终点。先查 SDF、各组末行和报告阶段。
