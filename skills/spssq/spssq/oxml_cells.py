"""Shared OMS cell metadata checks. Callers verify values, precision and footnotes."""

from .errors import AppError


def check_visible(node, *, allow_hidden=False) -> None:
    hide = node.get("hide", "false")
    if hide != "false" and not (allow_hidden and node.tag == "group" and hide == "true"):
        raise AppError(5, f"OXML {node.tag} 隐藏或 hide 标记异常")
    if node.get("null", "false") != "false":
        raise AppError(5, f"OXML {node.tag} 出现意外空值或 null 标记异常")


def check_cell(cell, kind) -> None:
    """Check the expected column type, independent of the supplied display text."""
    if cell.tag != "cell" or "text" not in cell.attrib:
        raise AppError(5, "OXML 缺少单元格或显示文本")
    if "date" in cell.attrib or "duration" in cell.attrib:
        raise AppError(5, "OXML 统计单元格含日期或时长")
    if kind == "null":
        if (
            cell.get("null") != "true"
            or cell.get("text") != "."
            or len(cell)
            or cell.get("hide", "false") != "false"
        ):
            raise AppError(5, "OXML 空值单元格结构或可见性异常")
    else:
        check_visible(cell)
    if kind in {"text", "null"}:
        if any(key in cell.attrib for key in ("number", "decimals", "format")):
            raise AppError(5, "OXML 文本或空值单元格含数值或格式属性")
    elif kind in {"number", "pct"}:
        if not cell.get("number"):
            raise AppError(5, "OXML 数值单元格缺少 number")
        if cell.get("format", "g") != ("pct" if kind == "pct" else "g"):
            raise AppError(5, "OXML 数值单元格显示格式异常")
    else:
        raise ValueError(f"Unknown OMS cell kind: {kind}")


def check_numeric_cells(table) -> None:
    for cell in table.iter("cell"):
        check_cell(cell, "number")
