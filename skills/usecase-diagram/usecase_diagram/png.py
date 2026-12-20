from __future__ import annotations

from math import atan2, ceil, cos, degrees, hypot, isfinite, radians, sin
from pathlib import Path
from sys import float_info
from typing import TYPE_CHECKING

from .icons import load_raster_icon
from .model import ArrowHead, BoundaryShape, Diagram, Edge, LineStyle, Node, NodeKind, Point
from .typography import display_label, font

if TYPE_CHECKING:
    from PIL import Image, ImageDraw

    from .router import Route
    from .scene import Label, Scene


_MAX_DIMENSION = 32768
_MAX_PIXELS = 64_000_000


def write_png(
    diagram: Diagram,
    output: Path,
    *,
    scale: float = 3.0,
    output_width: int | None = None,
    output_height: int | None = None,
    base_dir: Path | None = None,
    trim_whitespace: bool = True,
    scene: Scene | None = None,
) -> None:
    from .scene import prepare_scene

    if scene is None:
        scene = prepare_scene(diagram)
    diagram = scene.diagram
    pixel_width, pixel_height, scale_x, scale_y = _resolve_png_size(
        diagram.width if diagram.width is not None else 640,
        diagram.height if diagram.height is not None else 360,
        scale,
        output_width,
        output_height,
    )

    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("PNG export requires Pillow. Run python3 -m pip install Pillow") from exc

    image = Image.new("RGB", (pixel_width, pixel_height), "white")
    ctx = _DrawContext(image=image, scale_x=scale_x, scale_y=scale_y, theme=scene.theme)
    _draw_scene(ctx, scene, base_dir)
    padding = ctx.width(12)
    del ctx  # Release the drawing surface before resizing the cropped image.
    if trim_whitespace:
        image = _trim_whitespace(image, padding=padding)
        image = _resize_to_requested_size(
            image,
            output_width=output_width,
            output_height=output_height,
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, "PNG")


def _draw_scene(ctx: _DrawContext, scene: Scene, base_dir: Path | None) -> None:
    diagram = scene.diagram
    routes = scene.routes
    nodes = diagram.visible_nodes()
    default_association_arrow = diagram.layout.resolved_association_arrow()

    for node in nodes:
        if node.kind is NodeKind.BOUNDARY:
            _draw_boundary(ctx, node, diagram)

    for route in routes:
        _draw_edge(ctx, route, default_association_arrow=default_association_arrow)
    for label in scene.labels:
        if label is not None:
            _draw_label(ctx, label, size=12)

    for node in nodes:
        if node.kind is NodeKind.ACTOR:
            _draw_actor(ctx, node, base_dir=base_dir)
        elif node.kind is NodeKind.USECASE:
            _draw_usecase(ctx, node)

    if scene.title is not None:
        _draw_label(ctx, scene.title, size=16)


def _trim_whitespace(image: Image.Image, *, padding: int = 0) -> Image.Image:
    from PIL import ImageChops

    # Keep RGB precision for nearly white icons, with at most 1 MP per strip.
    rows = max(1, 1_000_000 // image.width)
    left, top, right, bottom = image.width, image.height, 0, 0
    for y in range(0, image.height, rows):
        strip = image.crop((0, y, image.width, min(y + rows, image.height)))
        bbox = ImageChops.invert(strip).getbbox()
        if bbox is not None:
            left, top = min(left, bbox[0]), min(top, y + bbox[1])
            right, bottom = max(right, bbox[2]), y + bbox[3]
    if not right:
        return image

    left = max(0, left - padding)
    top = max(0, top - padding)
    right = min(image.width, right + padding)
    bottom = min(image.height, bottom + padding)
    if (left, top, right, bottom) == (0, 0, image.width, image.height):
        return image
    return image.crop((left, top, right, bottom))


def _resize_to_requested_size(
    image: Image.Image,
    *,
    output_width: int | None,
    output_height: int | None,
) -> Image.Image:
    if output_width is None and output_height is None:
        return image

    from PIL import Image

    width, height, _, _ = _resolve_png_size(image.width, image.height, 1, output_width, output_height)
    target_size = width, height
    if image.size == target_size:
        return image
    return image.resize(target_size, Image.Resampling.LANCZOS)


class _DrawContext:
    def __init__(
        self,
        *,
        image: Image.Image,
        scale_x: float,
        scale_y: float,
        theme: str,
    ) -> None:
        from PIL import ImageDraw

        self.image = image
        self.draw = ImageDraw.Draw(image)
        self.scale_x = scale_x
        self.scale_y = scale_y
        self.font_scale = min(scale_x, scale_y)
        self.theme = theme

    def x(self, value: float) -> int:
        return round(value * self.scale_x)

    def y(self, value: float) -> int:
        return round(value * self.scale_y)

    def point(self, point: Point) -> tuple[int, int]:
        return self.x(point.x), self.y(point.y)

    def width(self, value: float) -> int:
        return max(1, round(value * self.font_scale))


def _check_size(width: int, height: int) -> None:
    if min(width, height) < 1 or max(width, height) > _MAX_DIMENSION or width * height > _MAX_PIXELS:
        raise ValueError(
            f"PNG dimensions must be 1..{_MAX_DIMENSION} pixels per side and at most {_MAX_PIXELS} pixels in total"
        )


def _resolve_png_size(
    base_width: float,
    base_height: float,
    scale: float,
    output_width: int | None,
    output_height: int | None,
) -> tuple[int, int, float, float]:
    if not 0 < scale <= float_info.max:
        raise ValueError("--scale must be finite and greater than 0")
    for flag, value in (("--png-width", output_width), ("--png-height", output_height)):
        if value is not None and (type(value) is not int or not 1 <= value <= _MAX_DIMENSION):
            raise ValueError(f"{flag} must be an integer between 1 and {_MAX_DIMENSION}")
    if not all(0 < side <= float_info.max for side in (base_width, base_height)):
        raise ValueError("PNG canvas dimensions must be finite and greater than 0")

    if output_width is not None:
        scale = output_width / base_width
    elif output_height is not None:
        scale = output_height / base_height
    scale_y = output_height / base_height if output_height is not None else scale
    width = output_width or base_width * scale
    height = output_height or base_height * scale_y
    if not all(isfinite(value) for value in (width, height, scale, scale_y)):
        raise ValueError("PNG dimensions are too large")
    width, height = round(width), round(height)
    _check_size(width, height)
    return width, height, scale, scale_y


def _draw_boundary(ctx: _DrawContext, node: Node, diagram: Diagram) -> None:
    from .scene import boundary_label_start, boundary_shape, boundary_tab_points

    box = node.bbox()
    stroke = ctx.width(1.2)
    ctx.draw.rectangle(
        [ctx.x(box.left), ctx.y(box.top), ctx.x(box.right), ctx.y(box.bottom)],
        outline="#111",
        width=stroke,
    )

    if boundary_shape(node, diagram) is BoundaryShape.FRAME:
        points = [ctx.point(point) for point in boundary_tab_points(node)]
        ctx.draw.polygon(points, fill="white")
        ctx.draw.line(points + [points[0]], fill="#111", width=stroke)
    start = boundary_label_start(node, diagram)
    _draw_text(ctx, ctx.draw, display_label(node), ctx.point(start), align_left=True)


def _draw_actor(ctx: _DrawContext, node: Node, *, base_dir: Path | None = None) -> None:
    from .scene import actor_label_center, actor_strokes

    if node.icon:
        _draw_actor_icon(ctx, node, base_dir=base_dir)
    else:
        box = node.bbox()
        cx, top = box.center.x, box.top
        stroke = ctx.width(1.4)
        _ellipse_center(ctx, cx, top + 18, 10, 10, outline="#111", width=stroke)
        for start, end in actor_strokes(node):
            _line(ctx, start, end, width=stroke)
    _draw_text(ctx, ctx.draw, display_label(node), ctx.point(actor_label_center(node)))


def _draw_actor_icon(ctx: _DrawContext, node: Node, *, base_dir: Path | None = None) -> None:
    from PIL import Image

    from .scene import actor_icon_box

    image_box = actor_icon_box(node)
    icon = load_raster_icon(node.icon or "", base_dir)
    target_width, target_height = _contain_size(
        icon.width,
        icon.height,
        ctx.x(image_box.width),
        ctx.y(image_box.height),
    )
    _check_size(target_width, target_height)
    resized = icon.resize((target_width, target_height), Image.Resampling.LANCZOS)
    left = ctx.x(image_box.x) + (ctx.x(image_box.width) - target_width) // 2
    top = ctx.y(image_box.y) + (ctx.y(image_box.height) - target_height) // 2
    ctx.image.paste(resized, (left, top), resized)


def _contain_size(
    source_width: int,
    source_height: int,
    max_width: int,
    max_height: int,
) -> tuple[int, int]:
    ratio = min(max_width / source_width, max_height / source_height)
    return max(1, round(source_width * ratio)), max(1, round(source_height * ratio))


def _draw_usecase(ctx: _DrawContext, node: Node) -> None:
    box = node.bbox()
    ctx.draw.ellipse(
        [ctx.x(box.left), ctx.y(box.top), ctx.x(box.right), ctx.y(box.bottom)],
        fill="white",
        outline="#111",
        width=ctx.width(1.4),
    )
    _draw_text(ctx, ctx.draw, display_label(node), ctx.point(box.center))


def _draw_edge(
    ctx: _DrawContext,
    route: Route,
    *,
    default_association_arrow: ArrowHead,
) -> None:
    edge = route.edge
    points = route.points
    width = ctx.width(1.35)
    if edge.resolved_style() is LineStyle.DASHED:
        _dashed_polyline(ctx, points, dash=6, gap=4, width=width)
    else:
        _polyline(ctx, points, width=width)

    _draw_arrow(ctx, edge, points, width, default_association_arrow)


def _draw_arrow(
    ctx: _DrawContext,
    edge: Edge,
    points: list[Point],
    width: int,
    default_association_arrow: ArrowHead,
) -> None:
    arrow = edge.resolved_arrow(default_association_arrow)
    if arrow is ArrowHead.NONE or len(points) < 2:
        return

    end = points[-1]
    prev = next((point for point in reversed(points[:-1]) if point != end), points[-2])
    angle = atan2(ctx.y(end.y) - ctx.y(prev.y), ctx.x(end.x) - ctx.x(prev.x))
    tip = ctx.point(end)
    length = ctx.width(11)
    spread = radians(32)

    left = (
        round(tip[0] - length * cos(angle - spread)),
        round(tip[1] - length * sin(angle - spread)),
    )
    right = (
        round(tip[0] - length * cos(angle + spread)),
        round(tip[1] - length * sin(angle + spread)),
    )

    if arrow is ArrowHead.OPEN:
        ctx.draw.line([left, tip, right], fill="#111", width=width, joint="curve")
    elif arrow in (ArrowHead.TRIANGLE, ArrowHead.FILLED):
        fill = "#111" if arrow is ArrowHead.FILLED else "white"
        ctx.draw.polygon([tip, left, right], fill=fill, outline="#111")
        ctx.draw.line([tip, left, right, tip], fill="#111", width=width)


def _polyline(ctx: _DrawContext, points: list[Point], *, width: int) -> None:
    for start, end in zip(points, points[1:]):
        _line(ctx, start, end, width=width)


def _dashed_polyline(
    ctx: _DrawContext,
    points: list[Point],
    *,
    dash: float,
    gap: float,
    width: int,
) -> None:
    dash_px = max(1.0, dash * ctx.font_scale)
    gap_px = max(1.0, gap * ctx.font_scale)
    pattern = dash_px + gap_px

    for start, end in zip(points, points[1:]):
        x1, y1 = ctx.point(start)
        x2, y2 = ctx.point(end)
        dx = x2 - x1
        dy = y2 - y1
        length = hypot(dx, dy)
        if length == 0:
            continue
        unit_x = dx / length
        unit_y = dy / length
        distance = 0.0
        while distance < length:
            visible = min(dash_px, length - distance)
            seg_start = (
                round(x1 + unit_x * distance),
                round(y1 + unit_y * distance),
            )
            seg_end = (
                round(x1 + unit_x * (distance + visible)),
                round(y1 + unit_y * (distance + visible)),
            )
            ctx.draw.line([seg_start, seg_end], fill="#111", width=width)
            distance += pattern


def _line(ctx: _DrawContext, start: Point, end: Point, *, width: int) -> None:
    ctx.draw.line([ctx.point(start), ctx.point(end)], fill="#111", width=width)


def _ellipse_center(
    ctx: _DrawContext,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    *,
    outline: str,
    width: int,
) -> None:
    ctx.draw.ellipse(
        [ctx.x(cx - rx), ctx.y(cy - ry), ctx.x(cx + rx), ctx.y(cy + ry)],
        fill="white",
        outline=outline,
        width=width,
    )


def _draw_text(
    ctx: _DrawContext,
    draw: ImageDraw.ImageDraw,
    label: str,
    center: tuple[int, int],
    *,
    size: int = 13,
    align_left: bool = False,
) -> None:
    face = font(ctx.width(size), ctx.theme)
    lines = label.splitlines() or [label]
    line_height = ctx.width(size + 3)
    x, y = center
    first_y = y - line_height * (len(lines) - 1) / 2
    for index, line in enumerate(lines):
        left, top, right, bottom = draw.textbbox((0, 0), line, font=face)
        text_x = x - (left if align_left else (left + right) / 2)
        text_y = first_y + index * line_height - (top + bottom) / 2
        draw.text((round(text_x), round(text_y)), line, fill="#111", font=face)


def _draw_label(ctx: _DrawContext, label: Label, *, size: int) -> None:
    from PIL import Image, ImageDraw

    width, height = ctx.width(label.width), ctx.width(label.height)
    _check_size(width, height)
    x, y = ctx.point(label.center)
    if not label.angle:
        left, top = x - width // 2, y - height // 2
        ctx.draw.rectangle((left, top, left + width - 1, top + height - 1), fill="white")
        _draw_text(ctx, ctx.draw, label.text, (x, y), size=size)
        return

    # Transform the baseline direction into pixel space before rotating the text.
    theta = radians(label.angle)
    angle = atan2(ctx.scale_y * sin(theta), ctx.scale_x * cos(theta))
    c, s = abs(cos(angle)), abs(sin(angle))
    _check_size(ceil(width * c + height * s), ceil(width * s + height * c))
    tile = Image.new("RGBA", (width, height), "white")
    _draw_text(ctx, ImageDraw.Draw(tile), label.text, (width // 2, height // 2), size=size)
    rotated = tile.rotate(-degrees(angle), expand=True, resample=Image.Resampling.BICUBIC)
    ctx.image.paste(rotated, (x - rotated.width // 2, y - rotated.height // 2), rotated)
