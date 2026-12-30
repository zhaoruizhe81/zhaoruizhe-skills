# OLED、舵机供电与引脚出线

### F401 的两条电源轨

在 [8.17 点亮示例](../examples/stm32f401/oled/README.md)中，`vccRail` 取 `3V3`。图面上所有 3.3 V 端子统一显示 `VCC`，`PWRRAILS.DAT` 中 `VCC` 与 `VDD` 都绑定 `VCC/VDD`。主控属性 `VDD=VCC` 使隐藏脚指向同名端子。若只改可见端子，原生 ERC 仍可能提示 VDD 与 VCC 同网。复核 [SDF](../build/oled/f401-oled.SDF) 时，`VCC,PT`、`VCC/VDD,PR`、`U1,PP,VDD` 和 `OLED1,PP,VCC` 应在同一网，且没有 `VDD,PT`。舵机和两只 I²C 上拉电阻仍在独立的 `+5V` 轨。

### 可见电源脚

在 [F401 关节工程](../build/joint/README.md)中，L293D 的 `VS` 和 `VSS` 显式接 `+5V`，`GND` 接地。清单按脚名接线。默认 DIL16 的 `VS`、`VSS` 分别为 8、16 脚，SO20W 则为 10、20 脚。两种封装的地脚数量也不同，换封装时应核对[真实库记录](../build/joint/j1/audit.json)。

Proteus 8.17 的 `OLED12864I2C` 与 `MOTOR-PWMSERVO` 用电源端子显式连接 `VCC` 和 `GND`。扫描器按型号、脚名和真库的可见标记识别这四个 POWER 脚。OLED 的 `VCC`、`GND` 分别是 2、1 脚，舵机库未给两脚编号，清单应使用脚名。真正隐藏的供电脚仍按器件库接入全局电源，显式接线会报出端点。

以下 v2 清单片段用 5 V 给两种模型供电，并设置舵机的脉宽范围。独立的单电源清单用 `VCC` 表示 5 V。STM32 清单可用 `5V` 和 `3V3` 分别声明两条电源轨，另按设计接入 OLED 的 `SDA`、`SCL` 和舵机的 `CTRL`。

```json
{
  "schemaVersion": 2,
  "name": "model-power",
  "layout": {"stubLengthGrids": 2},
  "components": [
    {"ref": "DS1", "device": "OLED12864I2C"},
    {"ref": "M1", "device": "MOTOR-PWMSERVO", "properties": {"PW_MIN": "0.5m", "PW_MAX": "2.5m"}}
  ],
  "nets": [["VCC", "DS1.VCC", "M1.VCC"], ["GND", "DS1.GND", "M1.GND"]]
}
```

`MODEL.SUPPLY` 在离线 ERC 中检查可见脚和实际接入的电源端子。诊断附位号、清单路径、预期电源和实际电源。两种模型的 `GND` 都接 `GND`。规则接受 OLED 的 `3V3` 或 5 V，以及舵机的 5 V。OLED 的 I²C 上拉和电平兼容性、舵机脉宽和动作需要根据具体线路和仿真记录核对。

舵机 `PW_MIN` 和 `PW_MAX` 使用库原有的属性格式，`0.5m` 与 `2.5m` 对应 0.5 ms 和 2.5 ms。生成后严格回读会比对清单覆盖值。OLED 即使没有 PCB 封装，仍在 `ROOT.CDB` 保留原生模型记录，并在 `ROOT.DSN` 保存其型号值标签。

v1 和 v2 均可使用 `layout.stubLengthGrids`。范围是 1 到 16 格，以半格为步长。省略 `layout` 或 `stubLengthGrids` 时沿用 1 格。引脚可沿配置的出线穿出自身器件的边框，遇到其他器件时可缩短出线。该字段只控制引脚外端到转弯或分支前的优先直线长度，器件符号尺寸和引脚长度由库决定。

在仓库根目录运行 `python -B -m unittest discover -s tests -p test_power_models.py -v`，可复验扫描、回读、离线供电诊断和出线长度。真实器件库断言需要设置 `PROTEUS_HOME`。原生网表和仿真结果通过 Proteus 桌面单独验收。
