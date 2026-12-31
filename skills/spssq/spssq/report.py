"""Preserve Chinese headings when the SPSS PDF exporter loses glyphs."""

import hashlib
import io
import os
import re
from collections import Counter
from pathlib import Path

from .errors import AppError
from .output_files import completed_digest, publish_new
from .results import REPORT_FOOTER, ROWS_PER_PAGE, needs_label_encoding, report_label, verify_pdf

NATIVE = "SPSS"
TYPESET = "Viewer + embedded Chinese font"


def headers_present(path, parsed):
    from pypdf import PdfReader

    # Check complete header rows: 百分比 also occurs inside 有效百分比.
    headers = Counter()
    for table in parsed.values():
        row = "".join(table["raw"]["column_labels"][-1])
        if re.search("[一-鿿]", row):
            headers["".join(row.split())] += 1
    if not headers:
        return True
    with path.open("rb") as stream:
        text = "".join(page.extract_text() for page in PdfReader(stream).pages)
    text = "".join(text.split())
    return all(text.count(row) >= count for row, count in headers.items())


def render(path, question, parsed):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    file = next(
        (fonts / f for f in ("msyh.ttc", "simsun.ttc", "simhei.ttf") if (fonts / f).is_file()), None
    )
    if not file:
        raise AppError(5, "PDF 需要重排，未找到可嵌入的系统中文字体")
    font = "SpssqCJK"
    pdfmetrics.registerFont(TTFont(font, str(file)))
    w, h = A4
    buffer = io.BytesIO()
    pdf = Canvas(buffer, pagesize=A4)
    pdf.setTitle(f"{question}  频数分布")
    pdf.setAuthor("spssq")
    ink, teal = "#162E42", "#136C6B"

    def text(x, y, value, size=10, color=ink, width=120, right=False):
        value = str(value).strip()
        if not value:
            return
        size = min(size, width * size / pdfmetrics.stringWidth(value, font, size))
        if size < 7 or "\n" in value:
            raise AppError(5, f"表格文字过长，请查看原始 SPV {value}")
        pdf.setFillColor(HexColor(color))
        pdf.setFont(font, size)
        (pdf.drawRightString if right else pdf.drawString)(x, y, value)

    for name, table in parsed.items():
        raw = table["raw"]
        cols = raw["column_labels"][-1]
        rows = list(zip(raw["row_labels"], raw["cells"], strict=True))
        for start in range(0, len(rows), ROWS_PER_PAGE):
            text(44, h - 54, "SPSS    /    频数分布", 12, teal, 245)
            text(w - 44, h - 54, question, 11, teal, 220, True)
            if start == 0:
                text(44, h - 105, name, 23, ink, w - 88)
            else:
                text(44, h - 105, f"{name}   续表", 17, ink, w - 88)
            text(
                44,
                h - 136,
                f"有效个案   {table['valid']}          缺失个案   {table['missing']}",
                11,
                ink,
                w - 88,
            )
            y = h - 179
            pdf.setFillColor(HexColor(ink))
            pdf.rect(44, y - 9, w - 88, 28, fill=1, stroke=0)
            text(55, y, "状态", 10, "#FFFFFF")
            text(111, y, "类别", 10, "#FFFFFF")
            for k, label in enumerate(cols):
                text(296 + 81 * k, y, " ".join(label.split()), 10, "#FFFFFF", 76, True)
            for i, (labels, cells) in enumerate(rows[start : start + ROWS_PER_PAGE]):
                y -= 26
                if i % 2 == 0:
                    pdf.setFillColor(HexColor("#EFF5F6"))
                    pdf.rect(44, y - 9, w - 88, 26, fill=1, stroke=0)
                if len(labels) > 1:
                    text(55, y, labels[-2], 10, teal, 52)
                text(111, y, report_label(labels), 10, ink, 113)
                for k, value in enumerate(cells):
                    text(296 + 81 * k, y, value, 10, ink, 70, True)
            pdf.setStrokeColor(HexColor(teal))
            pdf.line(44, y - 9, w - 44, y - 9)
            text(44, 43, REPORT_FOOTER, 9, teal, w - 140)
            text(w - 44, 43, pdf.getPageNumber(), 10, teal, 40, True)
            pdf.showPage()
    pdf.save()
    # Hash the renderer's own bytes, never a later occupant of the staging path.
    content = buffer.getbuffer()
    checksum = hashlib.sha256(content).hexdigest()
    with path.open("xb") as stream:
        stream.write(content)
    return checksum


def finish_pdf(
    native, target, question, parsed, metadata, *, native_sha256=None, typeset_sha256=None, prepare=None
):
    """Bind the selected bytes before verification and publish without overwriting."""
    try:
        if os.path.lexists(target):
            raise AppError(5, "已有发布文件，停止覆盖")
        original = completed_digest(native)
        if native_sha256 is not None and original != native_sha256:
            raise AppError(5, "排版前原生 PDF 已改变")
        direct = headers_present(native, parsed) and not needs_label_encoding(parsed)
        if completed_digest(native) != original:
            raise AppError(5, "检查列名期间原生 PDF 已改变")
        if direct:
            candidate, checksum, method = native, original, NATIVE
        else:
            candidate, method = native.with_name("typeset.pdf"), TYPESET
            if typeset_sha256 is None and os.path.lexists(candidate):
                raise AppError(5, "已有重排文件但缺少原始摘要，保留断点，禁止覆盖")
            checksum = typeset_sha256 or render(candidate, question, parsed)
        if prepare:
            prepare(method, checksum)
        if completed_digest(candidate) != checksum:
            raise AppError(5, "核验前候选 PDF 已改变")
        if not direct and not headers_present(candidate, parsed):
            raise AppError(5, "重排后仍缺少中文列名")
        pages = verify_pdf(candidate, parsed, metadata, question=question)
        if not direct and completed_digest(native) != original:
            raise AppError(5, "重排期间原生 PDF 已改变")
        if completed_digest(candidate) != checksum:
            raise AppError(5, "核验期间候选 PDF 已改变")
        publish_new(candidate, target)
        if completed_digest(target) != checksum:
            raise AppError(5, "发布期间 PDF 已改变")
        return pages, method
    except Exception as exc:
        raise AppError(5, f"生成或复核 PDF 失败 {exc}") from exc
