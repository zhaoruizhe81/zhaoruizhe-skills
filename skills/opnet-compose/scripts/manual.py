"""Local, version-specific Modeler help index. No web access or active HTML."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

MODES = ("docs-index", "docs", "api", "kernel", "examples")


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = []
        self.section = ""
        self.anchor = ""
        self.parts = []
        self.blocks = []

    def flush(self):
        text = " ".join("".join(self.parts).split())
        if text:
            self.blocks.append([self.anchor, text])
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("title", "script", "style", "body"):
            self.section = tag
        if tag == "a" and dict(attrs).get("name"):
            self.flush()
            self.anchor = dict(attrs)["name"]
        if tag in (
            "p",
            "br",
            "li",
            "tr",
            "div",
            "pre",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
        ):
            self.flush()
        if tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag == self.section:
            self.section = ""

    def handle_data(self, data):
        if self.section == "title":
            self.title.append(data)
        elif self.section not in ("style", "script"):
            self.parts.append(data)


def index(base, out, books):
    out.mkdir(parents=True)
    counts = {}
    for path in sorted(base.glob("*/*.html")):
        book = path.parent.name
        if books and book not in books:
            continue
        raw = path.read_bytes()
        charset = re.search(rb"charset=([a-z0-9_-]+)", raw[:1500], re.IGNORECASE)
        page = Page()
        page.feed(raw.decode(charset[1].decode() if charset else "cp1252", "replace"))
        page.close()
        page.flush()
        if not page.blocks:
            continue
        row = {
            "path": path.relative_to(base).as_posix(),
            "title": "".join(page.title).strip(),
            "blocks": page.blocks,
        }
        with (out / (book + ".jsonl")).open("a", encoding="utf8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        counts[book] = counts.get(book, 0) + 1
    if not counts or set(books) - counts.keys():
        raise ValueError("missing manuals: " + str(set(books) - counts.keys()))
    (out / "index.json").write_text(
        json.dumps({"root": str(base), "books": counts}, indent=2), encoding="utf8"
    )


def search(folder, mode, query, book=None):
    meta = json.loads((folder / "index.json").read_text(encoding="utf8"))
    q = " ".join(query.casefold().split()).removesuffix("()")
    if not q or (book and book not in meta["books"]):
        raise ValueError("请核对查询词和手册名 " + str(list(meta["books"])))
    hits = []
    for name, count in meta["books"].items():
        if book and name != book:
            continue
        if mode == "api" and name != "MFA":
            continue
        if mode == "kernel" and name != "DES":
            continue
        if mode == "examples" and "tut" not in name.lower():
            continue
        path = folder / (name + ".jsonl")
        with path.open(encoding="utf8") as stream:
            n = 0
            for n, line in enumerate(stream, 1):
                if q not in line.casefold() and q.isalnum():
                    continue
                page = json.loads(line)
                title = page["title"].casefold().removesuffix("()")
                if mode in ("api", "kernel") and q not in title:
                    continue
                blocks = page["blocks"]
                matches = [
                    i for i, (_, text) in enumerate(blocks) if q in text.casefold()
                ]
                if not matches and q not in title:
                    continue
                i = matches[0] if matches else 0
                rank = (title == q, q in title, len(matches))
                hits.append((rank, page, i))
        if n != count:
            raise ValueError("手册索引不完整 " + name)
    return sorted(hits, key=lambda hit: hit[0], reverse=True)


def commands(sub):
    p = sub.add_parser("docs-index", help="从 Windows 安装目录建立离线手册索引")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--books", nargs="+", default=[])
    for mode, label in zip(
        MODES[1:], ("全文", "EMA 等外部接口", "仿真内核函数", "教程")
    ):
        p = sub.add_parser(mode, help="离线查询" + label)
        p.add_argument("query")
        p.add_argument("--index", type=Path, required=True)
        p.add_argument("--book")
        p.add_argument("--limit", type=int, default=5)
        p.add_argument("--full", action="store_true", help="显示首个匹配页面的全部正文")


def cli(args):
    if args.action == "docs-index":
        import remote

        remote.run({}, args.out, args.action, extra={"books": args.books})
        folder = args.out / "results/manual"
        for path in folder.iterdir():
            path.rename(args.out / path.name)
        meta = json.loads((args.out / "index.json").read_text())
        print(len(meta["books"]), "册", sum(meta["books"].values()), "页", args.out)
        return
    hits = search(args.index, args.action, args.query, args.book)
    if not hits:
        raise ValueError("没有匹配页面，可用 docs 全文查找")
    for _, page, i in hits[: 1 if args.full else max(1, args.limit)]:
        blocks = page["blocks"]
        anchor = blocks[i][0]
        print(page["title"], page["path"] + ("#" + anchor if anchor else ""))
        if args.full:
            print("\n".join(t for _, t in blocks))
        else:
            text = " ".join(t for _, t in blocks[i : i + 6])
            start = max(0, text.casefold().find(args.query.casefold()) - 60)
            print(text[start : start + 380])
