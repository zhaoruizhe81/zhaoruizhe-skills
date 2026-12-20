"""Validate module trees and publish SVG and optional PNG files."""

from difflib import get_close_matches
import errno
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time
import unicodedata


MAX_DEPTH = 200
_INVALID_XML = re.compile(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _validate_node(node, path, depth):
    if depth > MAX_DEPTH:
        raise ValueError(f"{path}: maximum tree depth is {MAX_DEPTH}")
    if isinstance(node, str):
        label, field = node, path
    elif isinstance(node, dict):
        allowed = ("label", "children", "style") if depth == 1 else ("label", "children")
        for key in node:
            if key in allowed:
                continue
            if key == "style":
                raise ValueError(f"{path}.style: style is only allowed on the root")
            match = get_close_matches(key, allowed, n=1)
            hint = f"did you mean '{match[0]}'?" if match else f"expected {', '.join(allowed)}"
            raise ValueError(f"{path}.{key}: unknown field, {hint}")
        label, field = node.get("label"), f"{path}.label"
    else:
        raise ValueError(f"{path}: expected a string or an object with a label")
    if not isinstance(label, str) or not label.strip():
        raise ValueError(f"{field}: expected a non-blank string")
    invalid = _INVALID_XML.search(label)
    if invalid:
        raise ValueError(f"{field}: invalid XML character U+{ord(invalid[0]):04X}")
    if isinstance(node, str):
        return
    if "style" in node and not isinstance(node["style"], dict):
        raise ValueError(f"{path}.style: expected an object")
    children = node.get("children", [])
    if not isinstance(children, list):
        raise ValueError(f"{path}.children: expected an array")
    for index, child in enumerate(children):
        _validate_node(child, f"{path}.children[{index}]", depth + 1)


def load_tree(path):
    """Return the original UTF-8 JSON tree, counting the root as level one."""
    try:
        with open(path, encoding="utf-8-sig") as source:
            tree = json.load(source)
    except RecursionError as exc:
        raise ValueError(f"$: JSON nesting too deep (tree limit {MAX_DEPTH})") from exc
    except ValueError as exc:
        raise ValueError(f"$: {exc}") from exc
    _validate_node(tree, "$", 1)
    return tree


def _missing_tail(path):
    parent = path.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    return parent, path.relative_to(parent).parts


def _new_paths_conflict(first, second):
    base, left = _missing_tail(first)
    other_base, right = _missing_tail(second)
    if not base.samefile(other_base):
        return False
    # A common prefix also conflicts if one file would be the other's directory.
    for a, b in zip(left, right):
        if a == b:
            continue
        if unicodedata.normalize("NFD", a).casefold() != unicodedata.normalize("NFD", b).casefold():
            return False
        # Only the filesystem can decide whether the two spellings are aliases.
        with tempfile.TemporaryDirectory(dir=base) as probe:
            (Path(probe) / a).touch()
            if not (Path(probe) / b).exists():
                return False
    return True


def _output_paths(config, output, png, font_path):
    paths = {"config": Path(config)}
    if font_path is not None:
        paths["font_path"] = Path(font_path)
    paths["output"] = Path(output)
    if png is not None:
        paths["png"] = Path(png)
    targets = []
    seen = {}
    for name, path in paths.items():
        try:
            target = path.resolve()
        except RuntimeError as exc:  # Symlink loops on Python < 3.13.
            raise ValueError(f"{name}: {exc}") from exc
        try:
            info = (path if name == "config" else target).stat()
        except FileNotFoundError:
            info = None
        # Existing hard links share an inode. New files only have a resolved path.
        identity = (info.st_dev, info.st_ino) if info else target
        if name in ("output", "png"):
            if identity in seen:
                raise ValueError(f"{name} and {seen[identity]} refer to the same file: {path}")
            if info and not stat.S_ISREG(info.st_mode):
                raise ValueError(f"{name}: expected a regular file path: {path}")
            targets.append(target)
        seen.setdefault(identity, name)
    if png is not None and all(target in seen for target in targets):
        if _new_paths_conflict(*targets):
            raise ValueError("output and png refer to the same file or conflict as directories")
    return targets


def _rsvg_png(source, scale, cairo_error):
    try:
        result = subprocess.run(
            ["rsvg-convert", "-f", "png", "-z", str(scale)],
            input=source, capture_output=True, check=True,
        )
    except OSError as exc:
        raise ValueError(f"PNG dependencies unavailable: CairoSVG ({cairo_error}), "
                         f"rsvg-convert ({exc})") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or b"").decode("utf-8", errors="replace").strip()
        raise ValueError(f"rsvg-convert PNG rendering failed (exit {exc.returncode}): "
                         f"{detail}") from exc
    return result.stdout


def _render_png(source, scale):
    try:
        import cairosvg
    except (ImportError, OSError) as exc:
        data = _rsvg_png(source, scale, exc)
        backend = "rsvg-convert"
    else:
        backend = "CairoSVG"
        try:
            data = cairosvg.svg2png(bytestring=source, scale=scale)
        except Exception as exc:
            raise ValueError(f"CairoSVG PNG rendering failed: {exc}") from exc
    if not (isinstance(data, bytes) and data.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
            and data.endswith(b"\0\0\0\0IEND\xaeB`\x82")):
        raise ValueError(f"{backend} PNG rendering failed: missing or incomplete PNG")
    return data


def _copy_svg(source, dest, size):
    while chunk := source.read(1_000_000):
        dest.write(chunk)
        if size >= 200_000_000:
            time.sleep(len(chunk) / 20_000_000)


def _backup_svg(svg, backup):
    try:
        info = svg.stat()
    except FileNotFoundError:
        return None
    try:
        os.link(svg, backup)
        return backup
    except OSError as exc:
        if exc.errno not in (errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS, errno.EPERM, errno.EACCES):
            raise

    # Only clean up a copy we created, never an existing file at the backup path.
    dest = open(backup, "xb", opener=lambda path, flags: os.open(path, flags, info.st_mode & 0o666))
    try:
        with dest, svg.open("rb") as source:
            _copy_svg(source, dest, info.st_size)
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    return backup


def _replace_pair(staged):
    svg, png = staged
    backup = _backup_svg(svg, staged[svg].with_suffix(".bak"))
    try:
        os.replace(staged[svg], svg)
        try:
            os.replace(staged[png], png)
        except OSError as publish_error:
            try:
                if backup is None:
                    svg.unlink(missing_ok=True)
                else:
                    os.replace(backup, svg)
            except OSError as restore_error:
                recovery = f"old SVG backup: {backup}" if backup else f"new SVG remains: {svg}"
                backup = None  # Leave the recovery copy for the caller.
                raise OSError(f"PNG replacement failed: {publish_error}. SVG rollback failed: "
                              f"{restore_error}. {recovery}") from restore_error
            raise
    finally:
        if backup is not None:
            backup.unlink(missing_ok=True)


def export_diagram(svg: str, config, output, png=None, scale=1, *, font_path=None):
    """Stage all files and roll back the SVG if PNG replacement fails."""
    targets = _output_paths(config, output, png, font_path)
    contents = [svg.encode("utf-8")]
    if png is not None:
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0 < scale < math.inf:
            raise ValueError("scale must be a finite positive number")
        contents.append(_render_png(contents[0], scale))

    staged = {}
    try:
        for target, data in zip(targets, contents):
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
                staged[target] = Path(temp.name)
                temp.write(data)
        if png is None:
            os.replace(staged[targets[0]], targets[0])
        else:
            _replace_pair(staged)
    finally:
        for temp_path in staged.values():
            temp_path.unlink(missing_ok=True)
