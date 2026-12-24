# 常用数字外设示例

从仓库根目录运行命令，输出目录每次选一个新路径。三个例子使用 AT89C51、12 MHz 和已编译的 Keil HEX。可以直接打开[工程包](../../build/digital/digital-projects.zip)中的工程，解压后保留对应 HEX 在同一目录。原理图、原生检查结果与离线测量见[验收记录](../../build/digital/README.md)。

| 示例 | 电路与场景 | 固件 | 主要检查 |
| --- | --- | --- | --- |
| 4×4 键盘 | [接线](matrix/manifest.json) · [场景](matrix/test.json) | [C](matrix/matrix.c) · [HEX](matrix/matrix.hex) | P1 高四位逐行扫描，低四位读列。P2 驱动共阳数码管，按下显示 `5`、`A`，松开消隐 |
| 双位扫描 | [接线](display/manifest.json) · [场景](display/test.json) | [C](display/display.c) · [HEX](display/display.hex) | P1 输出七段和小数点，P2.0、P2.1 选位。显示 `1.2`，每位刷新率至少 400 Hz |
| 按键与脉冲 | [接线](outputs/manifest.json) · [场景](outputs/test.json) | [C](outputs/outputs.c) · [HEX](outputs/outputs.hex) | P2.3 按键控制 P1.5 指示灯、P3.1 有源使能和 P3.0 脉冲，松开后恢复空闲 |

## 无需安装 Proteus 或模拟器的复判

下面的命令用 Python 3.10+ 和仓库保存的 Windows 轨迹，复核从 `0` 到 `F` 的 16 次按下与释放。

```sh
python -S prq.py simulate examples/digital/matrix/manifest.json --scenario build/digital/windows/all-keys.json --electrical build/digital/out/matrix/matrix.electrical.json --replay build/digital/windows/all-keys -o out/all-keys
```

在 `out/all-keys/simulate.report.json` 里看 `checks.offlineInput`、`checks.offlineFunction` 和 `evaluation.firstDifference`。旧记录绑定采集时的清单、场景、固件、模型和快照。改动输入后重新运行模拟器。

## 改固件后重测

修改 C 后在对应目录用 Keil C51、BL51、OH51 重建 HEX，下面以 `matrix` 为例。命令假设这三个工具已经在 PATH 中。

```powershell
Push-Location examples/digital/matrix
& C51.EXE matrix.c
& BL51.EXE 'matrix.OBJ TO matrix'
& OH51.EXE matrix
Pop-Location
```

在根目录用 [uCsim 0.9.12](../../build/f0/README.md) 采集新的数字波形。更换接线后应重新导出快照并替换 `--electrical` 路径。

```sh
python -S prq.py simulate examples/digital/matrix/manifest.json --scenario examples/digital/matrix/test.json --electrical build/digital/out/matrix/matrix.electrical.json --sim /path/to/ucsim_51 -o out/new-matrix
python -S scripts/accept_digital.py --projects build/digital/out --sim /path/to/ucsim_51 -o out/digital-accept
```

第一行测单个场景。第二行运行三套主场景、全键场景和三套故意写错预期的反例，并逐一复判。只要预期失败的场景被误判通过，验收脚本就会报错。

## Windows 重建与原生复验

构建需要器件库、模板与 Pillow。原生复验还需交互桌面、pywin32 与 Windows OCR，详见[清单 v2](../../references/manifest-v2.md)。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
foreach ($name in 'matrix','display','outputs') {
    $manifest = "examples/digital/$name/manifest.json"
    $project = "out/projects/$name/$name.pdsprj"
    python prq.py compose $manifest --snapshots -o $project
    if ($LASTEXITCODE) { throw "compose $name" }
    python prq.py verify $project --manifest $manifest --out "out/native/$name"
    if ($LASTEXITCODE) { throw "verify $name" }
}
```

将验收脚本的 `--projects` 指向 `out/projects` 即可核对新快照。[数字外设说明](../../references/digital-peripherals.md)说明了扫描限制、每个字段和判定单位。
