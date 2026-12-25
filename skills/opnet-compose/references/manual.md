# 本机 Modeler 手册

`docs-index` 从 Windows 安装目录 `doc/modeler/` 读取 HTML。它提取标题、正文、相对路径及页内锚点，跳过脚本和样式，无需启动 Modeler。索引只需在安装或升级后重新生成一次。使用新的输出目录，保留旧版本以便对照。

```sh
./opq docs-index --out build/help
./opq api Ema_Object_Attr_Set --index build/help --full
./opq kernel op_pk_send --index build/help
./opq docs 'compound attribute' --index build/help --book MFA --limit 3
./opq examples queue --index build/help --limit 3
```

只需要部分手册时用 `./opq docs-index --books MFA DES MdlrOnlyTut --out build/help-small`。`index.json` 记录安装路径、书名和页数，各册的 `.jsonl` 保留逐页正文。索引留在本地工作区，工程 ZIP 不包含手册。缺册或行数异常时重新采集。

| 要核实的内容 | 命令及检索范围 |
|---|---|
| 术语、字段、表格和函数调用示例 | `docs` 在标题和正文中查连续词组，可用 `--book` 限定为 `index.json` 中的书名 |
| 外部模型访问接口 | `api` 在 MFA 标题中查找，函数名可以带 `()` |
| 离散事件仿真内核 | `kernel` 在 DES 标题中查找 |
| 教程操作 | `examples` 在书名含 `Tut` 的手册中查找标题和正文 |

检索忽略大小写，优先显示标题完全匹配的页面。默认显示前五页的节选，`--full` 展开第一条的整页文本。记录书名、页面路径及可用的 `#` 锚点。函数名只在正文出现时用 `docs` 复查。表格和代码会合并空白，精确排版看原页。库型号实际暴露的属性、端口和默认值另用 [EMA 属性查询](attributes.md) 核实。
