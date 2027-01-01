# 剪映专业版界面图册

`snip render --app jy -o editor.png` 直接生成下面的工作区。内置示例《沿着海岸线》使用四张本机生成的风景静帧。片段名称、草稿信息与波形均为演示数据。每条命令只在本机绘制 PNG。

![剪映工作区，左侧素材库，中间灯塔画面和字幕，右侧画面属性，下方四条轨道](../examples/jy-editor.png)

## 选择画面

| 要展示的内容 | 在 `snip render --app jy` 后添加 | 预览 |
| --- | --- | --- |
| 草稿首页 | `--view home -o home.png` | [四张草稿卡片](../examples/jy-home.png) |
| 剪辑工作区 | `-o editor.png` | [导入与画面属性](../examples/jy-editor.png) |
| 音频面板 | `--panel audio --node audio1 --playhead 1.5 --frame session -o audio.png` | [音量与选中轨道](../examples/jy-audio.png) |
| 字幕校对 | `--view captions --playhead 10.8 -o captions.png` | [字幕与时间码](../examples/jy-captions.png) |
| 多轨时间线 | `--view timeline --node clip3 --playhead 16 -o timeline.png` | [选中第三段视频](../examples/jy-timeline.png) |
| 导出设置 | `--view export --playhead 23 -o export.png` | [封面、编码与分辨率](../examples/jy-export.png) |

选择 `clip3` 后，白框标出公路镜头，播放头停在第 16 秒。单独截图可加 `--region clip`。不指定 `--playhead` 时，`--node` 会把播放头移到片段起点。

![文本、特效、视频和音频四轨，第三个视频片段带选框](../examples/jy-timeline.png)

## 使用自己的字幕或草稿

在技能目录运行下面两条命令。将 [SRT 字幕](../examples/jianying/coast.srt) 或[明文草稿示例](../examples/jianying/draft_content.json)换成自己的文件即可。`title` 是示例的片段 ID，使用其他草稿时可省略 `--node` 和 `--annotations`。

```sh
snip render examples/jianying/coast.srt --app jy --view captions --frame none --width 960 --playhead 0 -o srt.png
snip render examples/jianying/draft_content.json --app jy --view timeline --node title --playhead 2 --annotations '[{"target":"clip","label":"字幕片段"}]' -o draft.png
```

![SRT 中的四条字幕及各自的起止时间码](../examples/jy-srt.png)

![明文草稿的三轨时间线，字幕片段带红框标注](../examples/jy-draft.png)

草稿解析保留轨道时序和素材名称，忽略原始素材路径。没有静帧时，视频轨道显示占位图标。需要自定义画面、字幕和导出参数时，见[场景 JSON 与区域名称](../references/renderer-selection.md#剪映专业版)。导出界面只用于演示设置，不会创建视频文件。

![导出窗口，左侧封面预览，右侧视频和音频参数](../examples/jy-export.png)

开发目录中可用 `snip batch examples/jianying.json` 重建[全部八张图](../examples/jianying.json)。安装版用 `snip verify --suite jianying --strict-bytes` 在临时目录复核。
