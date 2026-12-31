"""Read v3 pivot tables following GNU PSPP's Light Detail Member Format.

https://www.gnu.org/software/pspp/pspp-dev/html_node/SPV-Light-Detail-Member-Format.html
"""

import math
import re
import struct
import sys
import zlib
from pathlib import Path
from typing import NamedTuple
from zipfile import BadZipFile, ZipFile

from .errors import AppError
from .spv import inspect_spv

_MAX_CATEGORIES = 100_000
_MAX_CELLS = 1_000_000  # Sparse inputs can have an arbitrarily large dense product.
_MAX_EXPANSION = 4 << 20  # Repeated template arguments and composite axis labels.
_FORMAT_NAMES = {5: "F", 31: "PCT", 40: "G"}
_TEMPLATE_PART = re.compile(
    r"\\([n%:\[\]])"  # Escaped literal or newline.
    r"|\^([1-9][0-9]*)"  # Single argument, e.g. ^1.
    r"|\[%1:([^%:\[\]^\\]*)\^1:\]([1-9][0-9]*)"  # List with separator, e.g. [%1:, ^1:]1.
    r"|[^\[\]\\^]+"
)


def _check(ok, reason):
    if not ok:
        raise AppError(5, f"SPV 透视表读取失败，{reason}")


def _numeric_format(code):
    kind = code >> 16
    # In light tables format 40 is SPSS general numeric, not system-file MTIME.
    name = _FORMAT_NAMES.get(kind)
    if name:
        return f"{name}{(code >> 8) & 255}.{code & 255}"
    return None


class _Template:
    """Defer display of title arguments until the table's label defaults are known."""

    def __init__(self, pattern, args):
        self.pattern = pattern
        self.args = args


class _Labelled(NamedTuple):
    text: str
    label: str
    show: int
    kind: int
    code: dict | None


class _Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.expansion = _MAX_EXPANSION

    def take(self, size):
        start = self.pos
        self.pos += size
        _check(self.pos <= len(self.data), f"偏移 {start} 处数据截断或长度越界")
        return self.data[start : self.pos]

    def fields(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))

    def uint(self):
        return self.fields("<I")[0]

    def block(self):
        return self.take(self.uint())

    def optional(self, byte):
        if self.data.startswith(byte, self.pos):
            self.pos += 1
            return True
        return False

    def present(self):
        if self.optional(b"1"):
            return True
        _check(self.optional(b"X"), f"偏移 {self.pos} 处可选字段标记异常")
        return False

    def finish(self):
        _check(self.pos == len(self.data), "存在多余数据")

    def modifier(self):
        if self.present():
            self.take(2 * self.uint())  # Footnote references.
            for _ in range(self.uint()):
                self.block()
            self.block()  # Counted template and style overrides.

    def template(self, depth):
        _check(depth < 16, "模板嵌套过深")
        self.modifier()
        pattern = self.block().decode("utf-8")
        count = self.uint()
        _check(count <= 1024, "模板参数过多")
        args = []
        for _ in range(count):
            size = self.uint()
            _check(size <= _MAX_CATEGORIES, "模板参数列表过长")
            values = []
            for _ in range(size or 1):
                if size:
                    _check(self.uint() == 0, "模板列表项标记异常")
                values.append(self.value(depth=depth + 1))
            args.append(values)
        return _Template(pattern, args)

    def expand(self, template):
        # Only substitute values, never reinterpret their contents as template syntax.
        args = [[self.label(v) for v in group] for group in template.args]
        parts = []
        pos = 0
        while pos < len(template.pattern):
            match = _TEMPLATE_PART.match(template.pattern, pos)
            _check(match is not None, "不支持此表格模板语法")
            escaped, scalar, separator, sequence = match.groups()
            if scalar or sequence:
                _check(len(scalar or sequence) <= 4, "模板参数索引越界")
                index = int(scalar or sequence) - 1
                _check(index < len(args), "模板参数索引越界")
                values = args[index]
                _check(not scalar or len(values) == 1, "模板参数应为单值")
                sep = separator or ""
                self.expansion -= len(values) + sum(map(len, values)) + len(sep) * (len(values) - 1)
                _check(self.expansion >= 0, "模板展开超限")
                parts.append(sep.join(values))
            else:
                text = "\n" if escaped == "n" else escaped or match[0]
                self.expansion -= len(text)
                _check(self.expansion >= 0, "模板展开超限")
                parts.append(text)
            pos = match.end()
        return "".join(parts)

    def value(self, *, cell=False, depth=0):
        for _ in range(4):
            if not self.optional(b"\0"):
                break
        kind = self.take(1)[0]
        if kind in (1, 2):
            self.modifier()
            code, number = self.fields("<Id")
            _check(math.isfinite(number), "非有限数值")
            if number == -sys.float_info.max:
                number = None
            if kind == 2:
                variable = self.block()
                label = self.block()
                show = self.take(1)[0]
            if cell:
                return number, _numeric_format(code)
            text = "" if number is None else str(number).removesuffix(".0")
            if kind == 1:
                return text
        elif kind in (3, 6):
            local = self.block()
            self.modifier()
            self.block()  # Resource ID.
            self.block()  # Unlocalized text.
            if kind == 3:
                _check(self.take(1)[0] <= 1, "文字固定标记异常")
            text = local.decode("utf-8")
            return (text, None) if cell else text
        elif kind == 4:
            self.modifier()
            self.uint()
            label = self.block()
            variable = self.block()
            show = self.take(1)[0]
            text = self.block().decode("utf-8")
        elif kind == 5:
            self.modifier()
            text = self.block().decode("utf-8")
            label = self.block()
            show = self.take(1)[0]
        elif kind in (0x31, 0x58):
            self.pos -= 1  # The first byte of a template belongs to ValueMod.
            template = self.template(depth)
            return (self.expand(template), None) if cell else template
        else:
            raise AppError(5, f"不支持的表格值类型 0x{kind:02x}")
        if cell:
            # Keep the underlying string or variable name, just as for labeled numbers.
            _check(show <= 3, "标签显示模式异常")
            return text, None
        # Only value records carry a variable-bound code. Literal text, even "11",
        # is not evidence of a numeric category in a FREQUENCIES table.
        source = None
        if kind in (2, 4):
            source = dict(variable=variable.decode("utf-8"), value=number if kind == 2 else text)
        return _Labelled(text, label.decode("utf-8"), show, kind, source)

    def label(self, value):
        if isinstance(value, str):
            return value
        if isinstance(value, _Template):
            return self.expand(value)
        show = value.show or (self.show_variables if value.kind == 5 else self.show_values)
        _check(show <= 3, "标签显示模式异常")
        if not value.label or show in (0, 1):
            return value.text
        return value.label if show == 2 else f"{value.text} {value.label}"

    def header(self):
        _check(self.fields("<HI") == (1, 3), "仅支持 v3 lightTableData")
        _check(max(self.take(5)) <= 1, "表头标记异常")
        self.take(28)  # Widths and table identifier.
        title = self.value()
        self.optional(b"\x01")
        subtype = self.value()
        self.optional(b"\x01")
        _check(self.optional(b"1"), "缺少用户标题标记")
        user_title = self.value()
        self.optional(b"\x01")
        for _ in range(2):  # Corner and caption.
            if self.present():
                self.value()
        notes = []
        for _ in range(self.uint()):
            note = self.value()
            if self.present():
                self.value()
            if self.fields("<i")[0] > 0:
                notes.append(note)
        self.appearance()
        self.footnotes = [self.label(note) for note in notes]
        return self.label(user_title) or self.label(title), self.label(subtype)

    def appearance(self):
        self.optional(b"\0")
        for index in range(1, 9):
            _check(self.fields("BB") == (index, 0x31), "表格区域标记异常")
            self.block()
            self.take(17)
            self.block()
            self.block()
            self.take(1)
            self.block()
            self.block()
            self.take(16)
        # Borders, print settings and table settings are independently length-prefixed.
        for _ in range(3):
            _check(self.block().startswith(b"\0\0\0\1"), "显示设置块异常")
        self.take(4 * self.uint())
        self.block()  # Locale. SPSS 27 can declare GBK even for UTF-8 strings.
        self.take(13)
        for _ in range(self.uint()):
            self.block()
        formats = _Reader(self.block())
        display = _Reader(formats.block())
        # X1 supplies defaults for labels with show=0, including earlier titles.
        self.show_variables, self.show_values = display.fields("<4xBB27x")
        display.block()  # X2.
        display.finish()
        _check(formats.block().startswith(b"\x01\0"), "来源设置块异常")
        formats.finish()

    def dimension(self):
        name = self.label(self.value())
        _, _, _, hide_name, hide_labels, marker, _ = self.fields("<BBIBBBI")
        _check(marker == 1 and max(hide_name, hide_labels) <= 1, "维度属性异常")
        labels, groups, indices, codes = [], [], [], []
        remaining = _MAX_CATEGORIES

        def categories(count, depth):
            nonlocal remaining
            remaining -= count
            _check(depth <= 32 and remaining >= 0, "类别数量或嵌套深度超限")
            for _ in range(count):
                value = self.value()
                label = self.label(value)
                merge, reserved, group, kind, index, children = self.fields("<BBBIII")
                _check(not reserved and max(merge, group) <= 1, "类别标记异常")
                if group:
                    _check(index == 0xFFFFFFFF, "分组索引异常")
                    start = len(labels)
                    categories(children, depth + 1)
                    if not merge:
                        groups.append(dict(label=label, start=start, stop=len(labels)))
                else:
                    _check(not merge and kind == 2 and not children, "叶类别属性异常")
                    labels.append(label)
                    codes.append(value.code if isinstance(value, _Labelled) else None)
                    indices.append(index)

        categories(self.uint(), 0)
        # The file lists leaves in presentation order. Cells use original leaf indices.
        positions = [None] * len(labels)
        for position, index in enumerate(indices):
            _check(index < len(labels) and positions[index] is None, "叶类别索引越界或重复")
            positions[index] = position
        dimension = dict(name=name, size=len(labels), labels=labels, groups=groups)
        if any(codes):
            dimension["codes"] = codes
        if hide_labels:
            dimension["labels_hidden"] = True
        return dimension, positions

    def axis(self, dimensions, ids, name, paths):
        for i in ids:
            dimensions[i]["axis"] = name
        if not ids:
            return [None]
        inner = dimensions[ids[0]]["labels"]
        if len(ids) == 1:
            return inner
        # The axes section lists the innermost dimension first. Display paths run outside in.
        outer = dimensions[ids[1]]["labels"]
        _check(len(outer) * len(inner) <= _MAX_CATEGORIES, "复合轴类别过多")
        length = sum(map(len, outer)) * len(inner) + sum(map(len, inner)) * len(outer)
        _check(length <= _MAX_EXPANSION, "复合轴标签展开超限")
        paths[name + "_paths"] = [[a, b] for a in outer for b in inner]
        return inner * len(outer)

    def matrix(self):
        n = self.uint()
        _check(1 <= n <= 3, "仅支持一至三个维度的透视表")
        dimensions, positions = [], []
        for _ in range(n):
            dimension, order = self.dimension()
            dimensions.append(dimension)
            positions.append(order)
        counts = self.fields("<III")
        _check(
            sum(counts) == n
            and counts in ((0, 0, 1), (0, 1, 0), (0, 1, 1), (1, 1, 0), (0, 2, 1), (0, 1, 2), (1, 1, 1)),
            "不支持此表格轴布局",
        )
        layers, row_dims, _ = counts
        ids = self.fields(f"<{n}I")
        _check(sorted(ids) == list(range(n)), "轴索引异常")
        if layers:
            _check(dimensions[ids[0]]["size"] == 1, "不支持多个图层")
            dimensions[ids[0]]["axis"] = "layer"
        row_ids = ids[layers : layers + row_dims]
        col_ids = ids[layers + row_dims :]
        paths = {}
        rows = self.axis(dimensions, row_ids, "row", paths)
        columns = self.axis(dimensions, col_ids, "column", paths)
        size = len(rows) * len(columns)
        count = self.uint()
        _check(count <= size <= _MAX_CELLS, "单元格数量异常或矩阵大小超限")
        # Native indices use dimension order. Strides project each leaf onto the displayed matrix.
        strides = [0] * n
        stride = 1
        for i in col_ids + row_ids:
            strides[i] = stride
            stride *= dimensions[i]["size"]
        values = [[None] * len(columns) for _ in rows]
        numeric_formats = [[None] * len(columns) for _ in rows]
        seen = bytearray(size)
        for _ in range(count):
            index = self.fields("<Q")[0]
            _check(index < size and not seen[index], "单元格索引越界或重复")
            seen[index] = 1
            offset = 0
            for i in range(n - 1, -1, -1):
                index, leaf = divmod(index, len(positions[i]))
                offset += positions[i][leaf] * strides[i]
            r, c = divmod(offset, len(columns))
            values[r][c], numeric_formats[r][c] = self.value(cell=True)
        self.optional(b"\x01")
        self.finish()
        return dict(
            rows=rows,
            columns=columns,
            values=values,
            numeric_formats=numeric_formats,
            cells=count,
            dimensions=dimensions,
            **paths,
        )


def read_table(path: Path, member: str) -> dict:
    """Read one referenced pivot. Labels and values follow presentation order.

    Missing records and SYSMIS are None. Text keeps its whitespace. Numeric values
    are unscaled, with F, PCT and G formats in numeric_formats (None otherwise).
    Group spans are zero-based and half-open within each dimension. Composite
    axes expose row_paths or column_paths from outer to inner, while rows and
    columns give the innermost label. Empty categories remain in the matrix.
    Dimensions with coded leaves expose codes in label order, with a variable
    and raw value per coded leaf and None for literals such as subtotals.
    Visible footnotes are plain text without markers or reference styling.
    A missing row or column axis is represented by a single unnamed leaf.
    """
    inventory = inspect_spv(path)
    _check(
        member in inventory["members"]
        and member.endswith("lightTableData.bin")
        and any(
            item["format"] == "lightTable" and item["references"].get("dataPath") == member
            for item in inventory["items"]
        ),
        "指定成员不是查看器引用的 lightTableData.bin",
    )
    try:
        with ZipFile(path) as archive, archive.open(member) as stream:
            data = stream.read((16 << 20) + 1)
        _check(len(data) <= 16 << 20, "成员大小超限")
        reader = _Reader(data)
        title, subtype = reader.header()
        result = dict(member=member, version=3, title=title, subtype=subtype, **reader.matrix())
        if reader.footnotes:
            result["footnotes"] = reader.footnotes
        return result
    except UnicodeDecodeError as exc:
        raise AppError(5, "仅支持 UTF-8 表格文本") from exc
    except (
        OSError,
        EOFError,
        KeyError,
        ValueError,
        RuntimeError,
        BadZipFile,
        struct.error,
        zlib.error,
    ) as exc:
        raise AppError(5, f"SPV 透视表读取失败，{str(exc)[:240]}") from exc
