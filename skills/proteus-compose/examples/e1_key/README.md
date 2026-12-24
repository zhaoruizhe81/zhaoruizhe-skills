# AT89C51 四键八灯

在仓库根目录运行。Python 3.10+ 可离线检查 JSON。生成需要真实 Proteus 库、模板和 Pillow，桌面验证另需 pywin32 和 Windows OCR。示例已附 Keil 编译的 HEX。

```powershell
python prq.py validate examples/e1_key/manifest.json --syntax-only
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py compose examples/e1_key/manifest.json -o out/e1_key.pdsprj
python prq.py verify out/e1_key.pdsprj --manifest examples/e1_key/manifest.json --frames
```

`compose` 把工程、同名 HEX、预览、展开结果和报告放在 `out/`。再次构建请选新目录。`verify` 在独立目录打开副本，检查 SDF 和 ERC。`--frames` 采集原图和时间，需另行判读。运行 `python scripts/accept_e1.py --out trial` 可在新目录比较 220 Ω、330 Ω 和重复构建版。

<a id="offline"></a>
## 离线检查与 SVG

有器件库时，设置上面的 `PROTEUS_HOME` 后执行 `python prq.py snapshot examples/e1_key/manifest.json -o snapshots`。无需模板、HEX、Pillow 或 Windows 桌面。加 `--electrical-only` 可跳过布线，只导出电气快照。需要工程时可用 `compose --snapshots` 一起生成，替换带快照的工程也要保留这个参数。

无库时可直接在仓库根目录试用以下命令。换成自己的设计时，将 `build/offline/220` 换成新快照所在目录，同时指定对应清单。输出文件须使用新路径。

```sh
python -S prq.py check build/offline/220/e1_key.electrical.json --manifest examples/e1_key/manifest.json -o review/e1_key.erc.json
python -S prq.py render build/offline/220/e1_key.scene.json --manifest examples/e1_key/manifest.json -o review/e1_key.svg
python -S prq.py render build/offline/220/e1_key.scene.json --manifest examples/e1_key/manifest.json --erc review/e1_key.erc.json -o review/e1_key.marked.svg
```

`--manifest` 会核对当前清单。省略时只复核快照内的设计。`--erc` 只接受同版诊断，标记放在独立的 `erc` 图层，悬停标记可查看规则和端点。SVG 采用标准符号，文字可搜索，标签宽度按字形估算。它不含仿真状态。

| `check` 退出码 | 含义 |
| --- | --- |
| 0 | 必检项通过，仍可能有 `warning`。查看 `checks.offlineErc.active` 和 `.erc.json` 的 `issues` |
| 1 | 有未豁免的错误或输入无效。规则报错时仍可用生成的 `.erc.json` 定位引脚 |
| 2 | 文件或执行环境异常 |
| 3 | 资料不足，存在 `untested` 项 |

`--waivers 文件.json` 接受数组，每项含诊断中的 `fingerprint` 和非空 `reason`。仅错误与告警可豁免。原始结论保留在 `rawStatus`，失效记录见 `waivers.stale`。更换阻值后重新核对负载风险。

看[两版原理图和实测记录](../../build/offline/README.md)或用 `python -S scripts/accept_offline.py build/offline -o trial-review` 在新目录重放。

<a id="simulate"></a>
## 离线按键测试

可先用 Python 标准库复判随仓库保存的 K2 记录。运行目录须为新路径。

```sh
python -S prq.py simulate examples/e1_key/manifest.json --scenario examples/e1_key/scenarios/k2.json --electrical build/offline/220/e1_key.electrical.json --replay build/m4a/mac/1/k2 -o out/k2-review
```

实跑新固件时，将 `--sim` 后的路径换成本机 [uCsim 0.9.12](../../build/f0/README.md) 可执行文件。也可设置环境变量 `UCSIM_51` 并省略 `--sim`。默认使用清单中的 HEX，加 `--hex` 可指定其他固件。

```sh
python -S prq.py simulate examples/e1_key/manifest.json --scenario examples/e1_key/scenarios/k2.json --sim /path/to/ucsim_51 -o out/k2
```

换用 [scenarios](scenarios) 中的文件可测静置、自检、K1–K4、长按切换、组合转单键、同时释放、短脉冲和抖动。`--electrical` 可额外核对接线。复判须沿用原来的清单、场景、固件和可选快照。两个消抖场景要求有 CPU 读取证据，目前只核实了示例主固件的读取位置。

查看 `simulate.report.json` 中的 `checks.offlineInput` 与 `checks.offlineFunction`。`evaluation.firstDifference` 定位第一次错误，`trace.jsonl` 可逐行核查。退出码 `0` 通过、`1` 输入无效或断言失败、`2` 环境异常、`3` 证据不足。见[场景字段](../../references/offline-8051.md#contract)和[双端结果](../../build/m4a/README.md)。

## 固件

`firmware/e1_key.c` 使用 12 MHz 时钟，P3 低电平点灯。上电逐灯扫描一次，随后等候 P1.0–P1.3 低电平输入。K1 正向、K2 反向、K3 奇偶交替、K4 全闪。`constant.c` 仅用于对照，初始化后 P3 保持 `0xFE`。

重新编译后，可在 Mac 或 Windows 直接加载清单指定的 HEX。将 `--sim` 换成本机 uCsim 0.9.12 可执行文件路径，输出目录须为新路径。每次采集无按键的 P1、P3 波形，默认运行 6 秒。第二条命令临时换用恒定输出固件，预期执行通过、自检失败，退出码为 `1`。

```sh
python -B -S scripts/run_8051.py examples/e1_key/manifest.json --sim /path/to/ucsim_51 --check-startup -o out/main
python -B -S scripts/run_8051.py examples/e1_key/manifest.json --sim /path/to/ucsim_51 --hex examples/e1_key/firmware/constant.hex --check-startup -o out/constant
```

省略 `--check-startup` 时只验证执行和采样。详见[四组记录和支持范围](../../build/f2/README.md)。固定样例另可用 `python -B -S scripts/f0_probe.py --sim /path/to/ucsim_51 -o out/f0` 复测 K2。该实验绑定两份固件摘要和指令地址，重编后内容变化须重新核对。见[双端实测和 Windows 构建说明](../../build/f0/README.md)。

重编主固件时按本机修改 Keil 目录。重编对照时将下列命令内的 `e1_key` 文件名换成 `constant`，保留两个 HEX。

```powershell
$env:PATH = 'E:\Tools\Keil_v5\C51\BIN;' + $env:PATH
Push-Location examples/e1_key/firmware
& C51.EXE e1_key.c
& BL51.EXE 'e1_key.OBJ TO e1_key'
& OH51.EXE e1_key
Pop-Location
```

复测对照组时，将清单、工程和固件复制到独立目录，用 `constant.hex` 同时替换副本的 `firmware/e1_key.hex` 和工程旁的 `e1_key.hex`。对照组和主组分别指定 `verify --out` 目录。详见[实测记录](../../build/README.md)。
