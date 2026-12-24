#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_docx —— 把「原理图 + 引脚说明 + 代码片段」生成 Word 附图/报告。

输入是一份 JSON，输出一个或多个 docx。这样改内容不用改脚本。

spec.json 示例（单份）：
{
  "out": "实验一-独立式键盘-附图.docx",
  "title": "实验一  独立式键盘控制 8 只 LED —— 仿真附图",
  "subtitle": "电路原理图与程序清单，配合手写实验报告使用。",
  "footer": "姓名（手写）：____________        附图页",
  "figures": [{"file": "sch_e1.png", "caption": "图 1  独立式键盘控制 LED 电路原理图"}],
  "notes": ["引脚：K1~K4 → P1.0~P1.3（10k 上拉），LED1~LED8 → P3.0~P3.7。"],
  "code": {"source": "e1_key.c", "entry": "main", "max_lines": 30, "heading": "程序核心（main 函数）："}
}

spec.json 示例（多份，一次批量）：
{"documents": [ {...}, {...} ]}

相对路径全部相对 spec 文件所在目录解析，所以图片和源码可以放在 spec 旁边。

命令行：
    python make_docx.py spec.json
"""

import json
import os
import re
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

CJK_BODY = "宋体"
CJK_BOLD = "黑体"
LATIN = "Times New Roman"
MONO = "Consolas"


# ------------------------------------------------------------- 排版原语

def _set_font(run, size, latin=LATIN, cjk=CJK_BODY):
    run.font.size = Pt(size)
    run.font.name = latin
    # python-docx 不会自动写 eastAsia，必须手动塞进 rPr，否则中文回落到默认字体
    run._element.rPr.rFonts.set(qn("w:eastAsia"), cjk)


def _para(doc, text="", center=False, bold=False, size=10.5, space_after=6):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(space_after)
    r = p.add_run(text)
    r.bold = bold
    _set_font(r, size, cjk=CJK_BOLD if bold else CJK_BODY)
    return p


def _figure(doc, path, caption, width_cm=16.2, caption_size=9):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(path, width=Cm(width_cm))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.space_after = Pt(8)
    _set_font(c.add_run(caption), caption_size)


def _code_block(doc, text, size=8.5):
    # 一行一段落，行距压到 11pt，才能在一页里塞下 30 行代码
    for line in text.rstrip("\n").split("\n"):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.line_spacing = Pt(11)
        _set_font(p.add_run(line if line.strip() else " "), size, latin=MONO)


# ------------------------------------------------------------- 代码抽取

def extract_blocks(path, entry="main", max_lines=30, encoding="utf-8"):
    """从源码里抽出某个函数体。

    用花括号计数找函数起止，比正则可靠；找不到就退回取文件前 max_lines 行，
    这样即使函数写法特殊也不会把整份文档搞崩。
    """
    try:
        with open(path, encoding=encoding) as f:
            lines = f.read().split("\n")
    except OSError as e:
        return "/* 源码读取失败：%s */" % e

    pattern = re.compile(r"^\s*(?:void|int|unsigned\s+char|bit)\s+%s\s*\(" % re.escape(entry))
    start = None
    for i, ln in enumerate(lines):
        if pattern.match(ln):
            start = i
            break
    if start is None:
        return "\n".join(lines[:max_lines])

    depth = 0
    started = False
    out = []
    for ln in lines[start:]:
        out.append(ln)
        depth += ln.count("{") - ln.count("}")
        if "{" in ln:
            started = True
        if started and depth <= 0:
            break

    if len(out) > max_lines:
        out = out[:max_lines] + ["    /* ... 其余部分见源码文件 ... */", "}"]
    return "\n".join(out)


# ------------------------------------------------------------- 文档组装

def build_one(spec, base_dir):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    sec.left_margin = sec.right_margin = Cm(2.2)

    normal = doc.styles["Normal"]
    normal.font.name = LATIN
    normal.font.size = Pt(spec.get("body_size", 10.5))
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), CJK_BODY)

    footer_text = spec.get("footer", "姓名（手写）：____________        附图页")
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_font(fp.add_run(footer_text), 9)

    if spec.get("title"):
        _para(doc, spec["title"], center=True, bold=True,
              size=spec.get("title_size", 14), space_after=4)
    if spec.get("subtitle"):
        _para(doc, spec["subtitle"], center=True, size=10, space_after=12)

    fig_w = spec.get("figure_width_cm", 16.2)
    for fig in spec.get("figures", []):
        path = fig["file"]
        if not os.path.isabs(path):
            path = os.path.join(base_dir, path)
        _figure(doc, path, fig.get("caption", ""), width_cm=fig.get("width_cm", fig_w))

    for note in spec.get("notes", []):
        _para(doc, note, size=9, space_after=8)

    code = spec.get("code")
    if code:
        _para(doc, code.get("heading", "程序核心："), bold=True, size=9, space_after=2)
        src = code["source"]
        if not os.path.isabs(src):
            src = os.path.join(base_dir, src)
        snippet = extract_blocks(src,
                                 entry=code.get("entry", "main"),
                                 max_lines=code.get("max_lines", 30))
        _code_block(doc, snippet, size=code.get("code_size", 8.5))

    for note in spec.get("trailing_notes", []):
        _para(doc, note, size=9, space_after=8)

    out = spec["out"]
    if not os.path.isabs(out):
        out = os.path.join(base_dir, out)
    doc.save(out)
    print("SAVED %s (%d bytes)" % (out, os.path.getsize(out)))
    return out


def build(spec_path):
    base_dir = os.path.dirname(os.path.abspath(spec_path))
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    docs = spec.get("documents") or [spec]
    made = []
    for one in docs:
        made.append(build_one(one, base_dir))
    return made


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    for p in sys.argv[1:]:
        build(p)
