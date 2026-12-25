# STM32F401 · Proteus 8.17

完整解压后打开 `out/button/button.pdsprj`。保留旁边的 `button.hex`。启动仿真，按住 K1 直到 D1 点亮，松开后 D1 熄灭。根目录的 `evidence.png` 展示按键与闪灯在 Proteus 中的采样画面。

| 工程 | 用途 | 固件 |
| --- | --- | --- |
| `out/button/button.pdsprj` | CCU6，PA0 控制 PC13 | `button.hex` |
| `out/blink/blink.pdsprj` | CCU6，PC13 每 250 ms 翻转 | `blink.elf` |
| `out/pll/pll.pdsprj` | RET6，8 MHz 晶振，PLL 至 84 MHz | `pll.axf` |
| `out/pll25/pll25.pdsprj` | VET6，25 MHz 晶振，PLL 至 84 MHz | `pll25.hex` |

两档 PLL 固件都在 PA1 输出 1 kHz、25% 占空比的 PWM。此数值来自离线测量。两份工程在 Proteus 中核对了原生网表和电气规则。CCU6 还核对了按键和闪灯画面。

其他型号从 `variants/完整型号/project/` 打开各自的按键工程，保留同目录的 `button.hex`。这批工程均经过生成、严格回读和静态电气检查。随附 SVG 可用浏览器查看，无需启动 Proteus。

使用的 Proteus 版本为 8.17.37159，需安装并启用 STM32F401 仿真模型。工程使用裸片及外部 LED。固件许可声明见 `NOTICE.txt`。
