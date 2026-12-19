---
name: zip-mojibake
description: 诊断中文 ZIP 文件名乱码、恢复解压、把目录或 ZIP 重打包为适合 Windows 的 UTF-8 ZIP。看到 ½ªÉºÉº、Ê¯¶«¾ý、Àîê×³½、ÖÐÎÄ、问号文件名，或遇到 GBK、GB18030、EFS、跨平台解压、嵌套 ZIP 中文名异常时主动使用。仅处理 ZIP，RAR 和 7z 需另用对应工具。
---

# zip-mojibake

使用 Python 3.10+。以下命令相对技能根目录，调用时把 `scripts/` 换成当前技能的实际脚本路径，用户文件用绝对路径并加引号。参数和上限见 [README.md](README.md)。

## 只想知道为什么乱码或包里有什么

```bash
python3 scripts/diagnose.py "input.zip" --json
```

只读外层中央目录。列出推荐名、判断依据和不确定项。外层若只列出三个 ZIP，就只确认这三个条目，内层内容仍待核对。需要人工查看字节时用 `--raw-hex`。

- `method=double` 表示疑似把 GBK 字节按 Latin-1 读取后又写成 UTF-8。即使 EFS 位 `0x800` 已设置，也可能出现 `½ªÉºÉº`，可逆转为 `姜珊珊`。仅凭乱码难以确定具体工具。
- `unicode-path` 使用通过 CRC 的 Unicode Path 字段。缺 EFS 的 ZIP 也可能使用 UTF-8。检查 `confidence`、`warning` 和 `candidates`，不要将正常的 `über`、`niña` 等外文名一律当成乱码。
- `low`、`_RECOVERFAILED_`、问号或替换字符需要明确告知用户。若已确认整包的编码，可先用 `--encoding gbk`、`gb18030`、`utf-8`、`cp437` 或 `double` 预览。混合包优先 `auto`。原始字节已经丢失时不要凭空补全。

## 要恢复文件

```bash
python3 scripts/extract_fixed.py "input.zip" --out "recovered" --json
```

使用新路径或空目录。默认保留内层 ZIP，同时在独立的 `*_extracted/` 展开最多三层。只要外层就加 `--max-depth 0`。遇到损坏内层时，说明失败原因，可单独恢复外层并明确哪些内层仍未验证。

## 要交付给 Windows 用户

```bash
python3 scripts/repack_utf8.py "资料" --out "delivery.zip" --json
python3 scripts/repack_utf8.py "input.zip" --out "repaired.zip" --recursive --json
```

按来源选择一条。已有 ZIP 直接传源包，默认只修外层，要求内层也修才加 `--recursive`。目录按现有文件名打包。输出和可选 `--report` 放在源目录外，避开原件。默认过滤 `.DS_Store`、`Thumbs.db`、`._*`，要求全部保留时加 `--keep-metadata`。

## 交付前

1. 可加 `--dry-run` 检查最外层改名计划。默认自动给冲突项加编号，需要严格模式用 `--on-conflict error`。危险路径、链接和超限会中止，保留原件。
2. 实际写入会自动读回校验。核对退出码和 JSON 的 `ok`、`published`、`warnings`、`skipped`，必要时用 `python3 scripts/verify.py "delivery.zip"` 独立复核。终端显示问号时以原始字节和标志位为准。
3. 给出输出路径、改名示例、跳过项、未确认项和实际验证范围。不要将本机校验描述为 Windows 客户端实测。
