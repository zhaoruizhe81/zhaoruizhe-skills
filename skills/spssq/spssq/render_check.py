"""Check an IBM-exported bitmap against the chart's own geometry and fill."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageColor

from .errors import AppError
from .spv import inspect_spv
from .spv_chart import _check_display, _decode_series, _read_chart
from .workflow import digest


def _require(ok, message):
    if not ok:
        raise AppError(5, message)


def _pixels(path):
    try:
        with Image.open(path) as image:
            _require(
                image.format == "PNG"
                and image.n_frames == 1
                and min(image.size) >= 16
                and image.width * image.height <= 16_000_000,
                "需要单帧且尺寸合理的图表 PNG",
            )
            image.verify()
        with Image.open(path) as image:
            rgba = image.convert("RGBA")
            bg = Image.new("RGB", image.size, "white")
            bg.paste(rgba, mask=rgba.getchannel("A"))
            gray = np.asarray(bg.convert("L"))
            median = int(np.median(gray))
            _require(
                np.count_nonzero((gray < median - 12) | (gray > median + 12))
                >= max(32, gray.size // 1000),
                "图表渲染为空白、透明或缺少可辨内容",
            )
            return np.asarray(rgba)
    except (ValueError, SyntaxError, OSError, Image.DecompressionBombError) as exc:
        raise AppError(5, "PNG 文件损坏或尺寸不受支持") from exc


def _rectangles(pixels, color):
    # Exclude antialiased edges and find each contiguous group of filled columns.
    mask = pixels[:, :, 3] >= 250
    for channel, target in enumerate(color):
        band = pixels[:, :, channel]
        mask &= (band >= max(0, target - 5)) & (band <= min(255, target + 5))
    columns = mask.sum(0) >= 3
    edges = np.flatnonzero(np.diff(np.r_[False, columns, False])).reshape(-1, 2)
    rectangles = []
    for start, stop in edges:
        if stop - start < 3:
            continue
        section = mask[:, start:stop]
        rows = np.flatnonzero(section.sum(1) >= section.shape[1] * 0.8)
        _require(len(rows) >= 3, "柱体太小或填色不完整")
        top, bottom = int(rows[0]), int(rows[-1]) + 1
        _require(
            section[top:bottom].mean() >= 0.97
            and section.sum() <= (bottom - top + 1) * section.shape[1],
            "柱体存在空洞或遮挡",
        )
        rectangles.append([int(start), top, int(stop), bottom])
    return rectangles


def _bars(pixels, series, color):
    values = np.asarray(series["values"], dtype=float)
    positive = np.flatnonzero(values > 0)
    _require(len(positive) >= 2, "相对柱高核验至少需要两个正值")
    boxes = _rectangles(pixels, color)
    _require(len(boxes) == len(positive), "可见柱体数量与 SPV 正值类别数不符")
    left, top, right, bottom = np.array(boxes).T
    _require(np.ptp(bottom) <= 2 and np.ptp(right - left) <= 2, "柱体底线或宽度不一致")
    centers = (left + right) / 2
    spacing = (centers[-1] - centers[0]) / (positive[-1] - positive[0])
    expected = centers[0] + (positive - positive[0]) * spacing
    _require(np.max(np.abs(centers - expected)) <= 2, "柱体间距或空类别位置不符")
    heights = bottom - top
    target = values[positive] / values.max() * heights.max()
    _require(heights.max() >= 20 and target.min() >= 3, "当前分辨率不足以核验柱高")
    _require(np.max(np.abs(heights - target)) <= 2, "实际柱高比例或类别顺序与 SPV 不符")
    return dict(
        bar_geometry_verified=True,
        labels=series["labels"],
        values=series["values"],
        positive_indices=positive.tolist(),
        heights_px=heights.tolist(),
        rectangles=boxes,
        tolerance_px=2,
        fill=list(color),
    )


def verify(source, index, png, *, native=False):
    """Explicit requests require a supported bar chart. Native exports also check other PNGs for blankness."""
    source, png = Path(source), Path(png)
    sha, image_sha = digest(source), digest(png)
    items = inspect_spv(source)["items"]
    _require(
        type(index) is int and 0 <= index < len(items) and items[index]["kind"] == "chart",
        "需要图表项索引",
    )
    item = items[index]
    _require(item["visible"], "SPV 中的图表不可见")
    pixels = _pixels(png)
    report = dict(
        index=index,
        spv_sha256=sha,
        png_sha256=image_sha,
        size=list(pixels.shape[1::-1]),
        nonblank=True,
        bar_geometry_verified=False,
        unverified=["text", "axis_scale", "source_statistics"],
    )
    if "dataPath" in item["references"]:
        root, raw = _read_chart(source, index)
        marks = list(root.iter("interval"))
        if (
            len(marks) == 1
            and marks[0].find("styleBy") is None
            and not any(e.get("sourceName") == "$WEIGHT" for e in root.iter())
        ):
            series = _decode_series(
                root, raw, index, frequency=item["procedure"].casefold() == "frequencies"
            )
            _require(series["kind"] == "bar", "图表类型与柱形标记不符")
            styles = [s for s in root.iter("style") if s.get("id") == marks[0].get("style")]
            _require(len(styles) == 1, "缺少唯一的条形图样式")
            try:
                color = ImageColor.getrgb(styles[0].get("color", ""))
            except ValueError as exc:
                raise AppError(5, "不支持的条形图填充色") from exc
            _require(len(color) == 3, "需要实色柱体")
            if not native or sum(v > 0 for v in series["values"]) >= 2:
                report.update(_bars(pixels, series, color))
        else:
            _check_display(root)
    if not report["bar_geometry_verified"]:
        _require(native, "仅支持核对具有独立数据源的单系列竖向条形图")
        report["unverified"].append("geometry")
    _require(sha == digest(source) and image_sha == digest(png), "渲染核验期间文件被替换")
    return report
