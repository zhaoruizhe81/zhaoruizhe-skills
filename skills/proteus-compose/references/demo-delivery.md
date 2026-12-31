# 双控制器演示报告与交付包

`scripts/demo_delivery.py` 把同一次演示的工程、固件、整图、步骤截图和录像整理成一个 ZIP。`build` 创建一次归档，关闭后重新打开，解压到新目录复查。通过后才发布 `delivery.zip`。复验已有包用 `verify`，无需重做报告或归档。

## 输入

在仓库根目录运行。使用 Python 3.10+，安装 `python-docx`、`Pillow`、`PyMuPDF`，确保 `soffice`、`ffprobe`、`ffmpeg` 位于 PATH。本机排版使用微软雅黑、宋体、Arial、Times New Roman 和 Courier New。工程回读使用仓库内的 8.17 单张根图解析器，无需启动 Proteus。

以下 JSON 仅说明字段，摘要和实测文字均须换成本次记录。文件路径相对 JSON 所在目录解析，也接受绝对路径。`-o` 使用全新目录。

```json
{
  "title": "双轴控制演示实测报告",
  "summary": "填写工程版本、仿真条件和本次观察到的结果。",
  "project": "run/Demo.pdsprj",
  "master": {"ref": "U1", "file": "run/Master.hex", "sha256": "清洁构建记录中主控的 64 位 SHA-256"},
  "slave": {"ref": "U2", "file": "run/Slave.hex", "sha256": "清洁构建记录中从控的 64 位 SHA-256"},
  "build_record": "rebuild/build.json",
  "sources": {
    "master": ["firmware/App/start.s", "firmware/App/node.c", "firmware/App/oled.c"],
    "slave": ["firmware/App/start.s", "firmware/App/node.c"]
  },
  "schematic": "capture/full.png",
  "steps": [
    {
      "title": "回零",
      "text": "填写本次按键、仿真时刻、实际读数和判定。",
      "caption": "填写截图中能复核的状态和对应时刻",
      "image": "capture/home.png"
    }
  ],
  "video": "capture/demo.mp4",
  "extras": {
    "Keil": "firmware",
    "过程记录/主控.log": "rebuild/Master-build.log",
    "过程记录/从控.log": "rebuild/Slave-build.log",
    "讲解": "narration"
  }
}
```

- `summary` 省略时显示工程文件名和步骤数。`steps` 按实测顺序排列，一项一页，标题、正文、图注和图像均必填。`schematic` 使用完整电路图。所有图片使用 PNG 或 JPEG，图号自动连续编号。横向 A4 每页建议正文约 120 个汉字以内，文字溢出会触发分页检查。
- `master` 和 `slave` 各声明一个位号、HEX 文件和独立留存的编译摘要。工程的 `PROGRAM` 必须与对应文件名完全相同。用构建端留存的摘要作为基准，避免从待验文件重新计算基准。两份固件须能按摘要区分。
- `sources` 逐端列出实际参与汇编和编译的文件，保留同一端内的相对目录。共享源码在两端分别列出。`build_record` 可选，配合 [D05 构建脚本](../scripts/demo_build.py) 产生的 `build.json` 交叉核对 `targets[位号]` 的 `program`、`sha256`、`compiled` 以及 `inputsLF` 的源码摘要。构建记录的摘要按 LF 换行计算，包内清单按原始字节计算。使用前先完成 D05 的日志复判。其他项目可省略该字段，此时编译参与情况由填表人依据实际编译日志确认。
- `extras` 可省略。键为包内相对路径，值为原文件或目录。目录下普通文件都将收录，请明确选择本次需要的目录，避免把旧截图、历史固件或大视频副本一起交付。头文件、链接脚本、完整编译工程和日志可在此单列。避开输出目录、链接、大小写冲突和保留名称 `project`、`sources`、`video`、`originals`、`figures`、`report.docx`、`report.pdf`、`manifest.json`。

## 生成与复核

```sh
python -B scripts/demo_delivery.py build run/spec.json -o out/delivery
```

`report.docx` 和 `report.pdf` 以整图开篇，逐步列出实测记录，附录每页最多 8 个编译输入，列出两端完整固件摘要和各源码摘要前 16 位。`figures/` 为含图注的独立 PNG。包内 `originals/` 保留原始分辨率和原字节，`project/` 放工程与两份 HEX，`video/` 放录像，`sources/` 放编译单元及可选构建记录。

保留包外 `manifest.json` 与 `review.json`。前者列出全部载荷的路径、大小、完整 SHA-256 和固件绑定，包内另附相同清单，清单本身不计入载荷数。后者记录归档和清单的摘要、解压工程的 `PROGRAM`、图注、逐页检查结果、视频分辨率、时长和解码帧数。`pages/` 留在包外供逐页目视检查，尤其要看整图接线、数字正负号、图注所指位置和附录长路径。退出码非零或只留下 `.partial` 时，保留现场排查，修正后换新输出目录。

收到传输副本后，可在保留原始 spec 和源文件的机器上重新验包。默认读取 ZIP 旁的 `manifest.json`，单独保管清单时加 `--manifest`。

```sh
python -B scripts/demo_delivery.py verify run/spec.json incoming/delivery.zip --manifest out/delivery/manifest.json -o out/review
```

核验覆盖以下内容。

1. 对照原件、清单和 ZIP 实际成员，检查漏件、额外成员、重复项、路径冲突、大小和逐件摘要。归档及解压以 512 KiB 分块，单向限速 20 MB/s。解压临时目录在核对后自动清理。
2. 检查 Intel HEX 记录、校验和与 EOF。在新解压目录严格回读工程图纸和器件库记录，核对两端位号、相邻固件路径及 SHA-256。原生冷启动和按键反馈另看 D01、D08。
3. 回读 Word 的显式分页、图文位置、嵌图字节与源码表。`build` 用独立配置的本机 LibreOffice 转 PDF，逐页渲染并核对正文、页码、图注位置、实绘缩略图和附录，再核对解压 PDF 和导出图的摘要。`verify` 直接从解压 PDF 逐页重查，并比对导出图像素。复验建议使用同版 PyMuPDF，渲染版本变化可能影响逐像素对照。
4. `ffprobe` 读取首个非封面视频流，`ffmpeg` 从解压文件完整解码该视频流及已有音轨，至少需要两帧。画面事件、音轨是否为本人讲解、截图与录像是否对应仍需按 D09 的时间轴判读。

## 定向回归

```sh
python -B -m unittest discover -s tests -p test_demo_delivery.py -v
```

反例只构造小型临时文件，分别删件、替换同长度旧 HEX、互换主从、改位号绑定、损坏 HEX 校验和、改变源码或图注、引入包外路径及损坏录像。排版往返测试使用临时工程解析替身和短测试视频，实际调用本机转换与解码工具。缺少相关依赖时该项会跳过。测试材料随临时目录清理，交付命令只读取 spec 指定的材料。
