# zip-mojibake 2.0

用 Python 3.10+ 标准库诊断中文 ZIP 文件名、恢复解压，或将目录和 ZIP 重打包为 UTF-8 ZIP。无需安装依赖。命令在本目录运行，安装为技能时保留 [SKILL.md](SKILL.md) 和整个 `scripts/` 目录。

## 先看文件名

```bash
python3 scripts/diagnose.py input.zip --raw-hex
python3 scripts/diagnose.py input.zip --json
```

只读最外层目录，不解压内容。`EFS=Y` 表示 ZIP 声明了 UTF-8。若打包时把 GBK 字节当成 Latin-1 再写成 UTF-8，`½ªÉºÉº` 就会通过 UTF-8 校验，仍显示为乱码。`2x?=Y` 表示脚本判断可以逆转这次转码，例如恢复为 `姜珊珊`。

自动模式逐条判断，优先使用版本、CRC 和 UTF-8 校验通过的 Unicode Path 字段 `0x7075`，再考虑 EFS、严格 UTF-8、GBK 和 GB18030。对 `ÖÐ.txt` 这类短名字会保留原文，给出 `中.txt` 候选。`high`、`medium`、`low` 是启发式置信度。原始字节已经被替换成问号时，建议找回转换前的压缩包。

## 解压或重打包

```bash
python3 scripts/extract_fixed.py input.zip --dry-run
python3 scripts/extract_fixed.py input.zip --out recovered --report recovery.json
python3 scripts/repack_utf8.py input.zip --out repaired.zip --recursive
python3 scripts/repack_utf8.py ./资料 --out delivery.zip --verify
python3 scripts/verify.py delivery.zip
```

| 操作 | 默认行为 |
| --- | --- |
| 解压 | 写到源旁的 `<文件主名>_recovered/`，仅接受新路径或空目录。保留内层 `.zip`，按签名识别后另展开到 `*_extracted/`，最多三层。`--no-recursive` 或 `--max-depth 0` 只解外层。 |
| 重打包 ZIP | 写到源旁的 `<文件主名>_utf8.zip`。默认保留内层 ZIP 字节。`--recursive` 会逐层重建 `.zip`，保持嵌套结构。损坏的内层 ZIP 会让递归打包失败。 |
| 重打包目录 | 写到源旁的 `<目录名>_utf8.zip`。从目录内部开始收录，保留空目录和已有 Unicode 名称。传入 `.` 时输出在上级目录。 |

重打包默认跳过 `.DS_Store`、`Thumbs.db` 和 `._*` 文件，并在报告中记录。`--keep-metadata` 保留这些文件。重建 ZIP 会重新压缩，时间、权限、注释和扩展字段可能变化。`.jar`、`.apk`、`.docx`、`.whl` 等按普通文件处理。解压后再打包整个恢复目录会把其中实际存在的展开目录也收进去，保留原始结构请直接传入源 ZIP。

## 选项与错误处理

- `--encoding auto|utf-8|gbk|gb18030|cp437|double` 指定 ZIP 内部名字节的解释方式。强制模式覆盖自动判断，作用于所有处理到的 ZIP 条目。混合编码包先预览，强制解码失败会中止。
- `--on-conflict rename` 默认清理 Windows 保留名、禁用字符、尾部空格和句点，统一斜杠与 NFC，单个路径组件最多 255 个 UTF-8 字节。大小写、规范化和文件目录冲突按顺序加 ` (2)` 等后缀。`error` 模式遇到冲突或需替换的组件时中止。
- `--dry-run` 只预览外层计划，不写主输出。`--json` 仅向标准输出写 JSON。`--report 文件` 在成功后另存同样的报告，路径须独立且尚未使用。`entries` 含作用域 `scope`、推荐名 `name`、计划路径 `path`、大小 `size`，ZIP 来源另有原始字节 `raw_hex`、`method`、`confidence`、`candidates` 等。`total_size` 含扫描到的内层及跳过项。
- `--max-entries` 默认累计 100000 项，`--max-total-size` 默认累计 8589934592 字节，`--max-depth` 默认 3，可设 0 至 32。每包中央目录最多 64 MiB。文件内容按 512 KiB 分块，写入按解压后数据量约 20 MB/s 限速。开始写入前会检查可用空间，多个内层包和暂存文件可能需要额外空间。
- 文件先写入目标同盘的临时目录，经过 CRC、大小和 SHA-256 读回校验后发布。重打包还会核对条目集合、UTF-8 和 EFS。`--verify` 额外列出文件摘要。独立 `verify.py` 可检查 ZIP 自身的编码、重名和数据完整性，未提供原件时无法证明内容与原件一致。
- 新 ZIP 和报告通过硬链接发布，需要目标文件系统支持硬链接。`--overwrite` 仅用于明确替换已有的其他 ZIP，校验通过后原子替换。输出及报告须在源目录外。报告另存失败时主输出可能已成功生成，查看 `published`。成功退出码为 0，处理失败为 1，参数错误为 2。

绝对路径、`..`、盘符、NUL、符号链接、异常中央目录和超限输入会中止处理。支持单卷 ZIP 与常规 ZIP64，不支持加密内容解压、分卷、偏移未校正的自解压包、RAR 或 7z。文件名合法性和内容完整性分开判断，实际显示还取决于目标系统、路径长度与解压客户端。

## 回归测试

```bash
python3 -B -m unittest discover -s tests -v
```

样本均在临时目录生成。[评测场景](evals/evals.json) 供人工检查技能回答，`tests/test_workflows.py` 用合成内容复现对应文件名、嵌套结构和故障，无需原始附件。
