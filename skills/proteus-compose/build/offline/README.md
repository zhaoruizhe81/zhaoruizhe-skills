# 四键八灯离线复核记录

[原理图 SVG](review/220/e1_key.svg) · [带诊断标记的 SVG](review/220/e1_key.marked.svg) · [PNG 预览](preview.png) · [复核明细](review/results.json) · [使用说明](../../examples/e1_key/README.md#offline)

## 两版电路的检查结果

| 项目 | 220 Ω | 330 Ω |
| --- | --- | --- |
| 原生 SDF | [28 件、46 网，匹配](native/220/a7fbcd990577403cbfcee39a60e6e268/verify.report.json) | [28 件、46 网，匹配](native/330/8bb22ea87de74de48a7e968c2f6ec102/verify.report.json) |
| Proteus 8.17 ERC | [0 错误](native/220/a7fbcd990577403cbfcee39a60e6e268/erc.png) | [0 错误](native/330/8bb22ea87de74de48a7e968c2f6ec102/erc.png) |
| 离线 ERC | [0 错误，18 条告警](review/220/e1_key.erc.json) | [0 错误，1 条告警](review/330/e1_key.erc.json) |
| 估算单灯 / 八灯同亮需求 | 12.7 / 101.8 mA | 8.5 / 67.9 mA |
| 图纸 | [原图](review/220/e1_key.svg) · [诊断层](review/220/e1_key.marked.svg) | [原图](review/330/e1_key.svg) · [诊断层](review/330/e1_key.marked.svg) |

**为什么原生零错误仍有告警？** 离线检查额外估算了低电平点灯时的稳态负载。220 Ω 时，每支路都高于 LED 模型和 MCU 单脚的 10 mA 限值，`LOAD.LED` 与 `LOAD.PIN` 各 8 条。八灯同亮还超过 P3 整组 15 mA 和芯片全部输出 71 mA，`LOAD.PORT` 与 `LOAD.CHIP` 各 1 条。330 Ω 版仍有 P3 整组告警。两版都保留原清单，未豁免告警。见[模型假设及手册](../../references/offline-erc-svg.md#example)。本次未测实际电流和按键响应。

两份原生 SDF 仅 R1–R8 值不同。按电源别名合并 `+5V` 与 `VCC/VDD`，去掉纯图形终端后逐网比对。22 个单端网是 2 个未用输出和 20 个未用双向脚。U1 的 20、40 脚为隐藏电源脚。

两版各画出 28 个器件、19 个终端和 111 个可见引脚，包含 48 条折线、22 处跨线、7 个连接点和 149 个标签，样例几何告警为零。将 R1–R8 阻值文字统一后，SVG 元素树完全相同。诊断层的 40 个标记对应去重后的端点。移除该层，底图保持不变。不同版诊断被拦截。另用 C2 错值测试确认报错可定位到 C2.1 和 C2.2。

## 复验步骤

运行目录为仓库根目录，下面示范使用新目录。Windows Python 3.13.14、Proteus 8.17.02 Build 37159，Mac Python 3.14.10。原生验证使用副本，两个原件前后摘要一致。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python scripts/accept_e1.py --out data --snapshots
python prq.py verify data/220/e1_key.pdsprj --manifest examples/e1_key/manifest.json --out native/220
python prq.py verify data/330/e1_key.pdsprj --manifest data/330/input/manifest.json --out native/330
```

以上三条均退出 0。[构建报告](acceptance.json)保留 220、330、重复 220 三组快照摘要。单独 `snapshot` 在没有 HEX、模板和第三方 Python 包的环境中也成功，`--electrical-only` 产生相同的电气快照。

以下命令直接使用仓库内已回传的快照。两端均退出 0。

```sh
python -B -S scripts/accept_offline.py build/offline -o trial-review
python -B -m unittest discover -s tests
```

[Windows 回归](windows-test.txt) 75 项通过。Mac 74 项通过，缺少本地 Proteus 库跳过 `test_e1_real_library`。两端 [Mac 汇总](review/results.json) 和 [Windows 汇总](windows-results.json) 只差换行符，三组 `.erc.json`、原图和标注图摘要逐一相同。重复 220 Ω 版与首版逐字节一致。PNG 预览由 `rsvg-convert -w 2000` 另行转换，CLI 直接输出 SVG。
