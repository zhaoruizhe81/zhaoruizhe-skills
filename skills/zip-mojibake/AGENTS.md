# zip-mojibake

从本目录用 Python 3.10+ 标准库运行脚本。安装副本独立，父目录的 npm 命令只适用于旁边的 MCP 项目。

- `python3 -B -m unittest discover -s tests -v` 自动生成样本。按模块加 `-p test_reader.py` 等。`evals/evals.json` 是技能场景，不是测试运行器。
- `zip_reader.open_archive()` 将原始名字节与 `ZipInfo` 按中央目录顺序配对。用 `zf.open(info)` 保留同名条目。普通 `ZipFile(path)` 可能把注释尾的伪 EOCD 当作空包。
- `zip_core.inventory()` 统一调用 `name_codec` 和 `path_safety`。先分配整层名字，再用 `reserve_dir()` 为嵌套展开目录避让。递归共享同一个 `Job` 的条目、字节和写入速率预算。
- 解压默认展开三层，重打包默认保留内包字节。重打包的 `--recursive` 只替换内包，勿打包展开树。修改写入顺序时保留 `cli.destinations()` 的源路径保护和发布前读回校验。
- `python3 scripts/diagnose.py sample.zip --json` 只看外层。`python3 scripts/verify.py out.zip` 读回数据核对 CRC 和编码。只列文件名无法检出内容损坏。
