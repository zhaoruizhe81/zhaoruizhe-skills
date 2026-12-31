"""Validate jobs without optional packages and compute independent SAV checks."""

import json
import math
import re
from collections import Counter
from pathlib import Path, PureWindowsPath

from .errors import AppError
from .sav_dictionary import supplement
from .table_model import HIGHEST, LOWEST, unpack

_RESERVED = {
    "ALL",
    "AND",
    "BY",
    "EQ",
    "GE",
    "GT",
    "LE",
    "LT",
    "NE",
    "NOT",
    "OR",
    "TO",
    "WITH",
}
_DEVICE = re.compile(r"CON|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³]", re.IGNORECASE)


def _unique_object(pairs: list[tuple]) -> dict:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"重复字段 {key!r}")
        obj[key] = value
    return obj


def _invalid_constant(value: str) -> None:
    raise ValueError(f"非法 JSON 常量 {value}")


def _finite_float(token: str) -> float:
    value = float(token)
    if not math.isfinite(value) or (value == 0 and re.search(r"[1-9]", token.lower().split("e")[0])):
        raise ValueError("JSON 数值超出浮点范围")
    return value


def strict_json(raw):
    """Use the same input rules for inline options, manifests and UTF-8 files."""
    value = json.loads(
        raw,
        object_pairs_hook=_unique_object,
        parse_constant=_invalid_constant,
        parse_float=_finite_float,
    )
    # Escaped lone surrogates survive json.loads, but cannot be sent to IBM as UTF-8.
    pending = [value]
    while pending:
        obj = pending.pop()
        if isinstance(obj, dict):
            pending.extend(obj)
            pending.extend(obj.values())
        elif isinstance(obj, list):
            pending.extend(obj)
        elif isinstance(obj, str):
            obj.encode("utf-8")
    return value


def _fields(obj: object, location: str, required: tuple[str, ...]) -> None:
    if not isinstance(obj, dict):
        raise AppError(2, f"{location} 应为 JSON 对象")
    for key in obj:
        if key not in required:
            raise AppError(2, f"{location}.{key} 是未知字段")
    for key in required:
        if key not in obj:
            raise AppError(2, f"缺少字段 {location}.{key}")


def _validate_names(names: list[str], location: str) -> None:
    if not isinstance(names, list) or not names:
        raise AppError(2, f"{location} 应为非空变量名数组")
    seen = set()
    for i, name in enumerate(names):
        # Saved user variables exclude scratch (#) and system ($) prefixes.
        if (
            not isinstance(name, str)
            or not name
            or not (name[0].isalpha() or name[0] == "@")
            or not re.fullmatch(r"[\w.@#$]+", name)
            or name.endswith(".")
            or name.upper() in _RESERVED
            or len(name.encode("utf-8")) > 64
        ):
            raise AppError(2, f"{location}[{i}] 的 SPSS 变量名无效：{name!r}")
        if name.casefold() in seen:
            raise AppError(2, f"{location}[{i}] 变量名重复：{name}")
        seen.add(name.casefold())


def resolve_input(job: dict, path: Path) -> Path:
    """Resolve a SAV path relative to the job file without modifying the job."""
    raw = job.get("input")
    if not isinstance(raw, str) or not raw.strip() or re.search(r"[\x00-\x1f\ud800-\udfff]", raw):
        raise AppError(2, "input 应为非空文件路径")
    windows = PureWindowsPath(raw)
    if windows.drive and not windows.root:
        raise AppError(2, f"input 盘符后缺少根目录：{raw}")
    if windows.suffix.lower() != ".sav" or raw.endswith(("/", "\\")):
        raise AppError(2, f"input 应为 .sav 文件：{raw}")
    try:
        source = (path.parent / raw.replace("\\", "/")).resolve(strict=True)
        if not source.is_file():
            raise AppError(2, f"input 不是普通文件：{source}")
        with source.open("rb"):
            pass
    except (OSError, RuntimeError, ValueError) as exc:
        raise AppError(2, f"input 路径无效或不可读：{raw}（{exc}）") from exc
    return source


def load_job(path: Path) -> dict:
    """Check version 1 structure and file access. Defer all SAV parsing."""
    try:
        job = strict_json(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:
        raise AppError(2, f"读取任务 JSON 失败：{path}（{exc}）") from exc
    _fields(job, "$", ("version", "input", "steps"))
    if type(job["version"]) is not int or job["version"] != 1:
        raise AppError(2, "version 仅支持整数 1")
    steps = job["steps"]
    if not isinstance(steps, list) or not steps:
        raise AppError(2, "steps 应为非空数组")
    ids = set()
    for index, step in enumerate(steps):
        loc = f"steps[{index}]"
        _fields(step, loc, ("id", "action", "variables"))
        key = step["id"]
        # The step ID also names a screenshots subdirectory on Windows.
        if (
            not isinstance(key, str)
            or not re.fullmatch(r"\w[\w-]{0,63}", key)
            or _DEVICE.fullmatch(key)
        ):
            raise AppError(2, f"{loc}.id 题号无效：{key!r}")
        if key.casefold() in ids:
            raise AppError(2, f"{loc}.id 题号重复：{key}")
        ids.add(key.casefold())
        if step["action"] != "frequencies":
            raise AppError(2, f"{loc}.action 仅支持 frequencies")
        _validate_names(step["variables"], f"{loc}.variables")
    if len(steps) != 1:
        raise AppError(2, "steps 当前仅支持一个 frequencies 步骤，可在 variables 中指定多个变量")
    resolve_input(job, path)
    return job


def _read_sav(path: Path, **kwargs):
    try:
        import pyreadstat
    except ImportError as exc:
        raise AppError(3, f"读取 SAV 需要安装 pyreadstat：{exc}") from exc
    try:
        return pyreadstat.read_sav(
            str(path), output_format="dict", disable_datetime_conversion=True, **kwargs
        )
    except (
        OSError,
        ValueError,
        pyreadstat.ReadstatError,
        pyreadstat.PyreadstatError,
    ) as exc:
        raise AppError(2, f"读取 SAV 失败：{path}（{exc}）") from exc


def _weight_index(path: Path) -> int | None:
    # SAV header: layout_code selects endianness. A nonzero weight_index
    # is a dictionary slot, not a column number (long strings span slots).
    try:
        with path.open("rb") as stream:
            header = stream.read(80)
    except OSError as exc:
        raise AppError(2, f"读取 SAV 文件头失败：{path}（{exc}）") from exc
    if len(header) == 80 and header[:4] in (b"$FL2", b"$FL3"):
        for order in ("little", "big"):
            if int.from_bytes(header[64:68], order) in (2, 3):
                return int.from_bytes(header[76:80], order)
    return None


def describe(path: Path) -> dict:
    """Describe the saved dictionary. Live SPSS session settings need separate checks."""
    _, meta = _read_sav(path, metadataonly=True, user_missing=True)
    rows = meta.number_rows
    if rows is None or rows < 0:
        first = meta.column_names[0]
        data, _ = _read_sav(path, usecols=[first])
        rows = len(data[first])
    weight = _weight_index(path)
    info = {
        "rows": rows,
        "columns": len(meta.column_names),
        "file_label": meta.file_label,
        "notes": meta.notes,
        "mr_sets": getattr(meta, "mr_sets", {}),
        "variables": [
            {
                "name": name,
                "label": meta.column_names_to_labels.get(name),
                "type": "string" if meta.readstat_variable_types[name] == "string" else "numeric",
                "format": meta.original_variable_types.get(name),
                "measure": meta.variable_measure.get(name, "unknown"),
                "missing": meta.missing_ranges.get(name, []),
                "values": [
                    dict(value=value, label=label)
                    for value, label in sorted(meta.variable_value_labels.get(name, {}).items())
                ],
                "align": meta.variable_alignment.get(name, "unknown"),
                "columns": meta.variable_display_width.get(name),
                "role": "input",
            }
            for name in meta.column_names
        ],
        "weight_index": weight,
        "filter": None,
        "split": None,
        "unverified": ["filter", "split"] + (["weight"] if weight is None else []),
    }
    for var in info["variables"]:
        try:
            _, width, decimals = unpack(var["format"])
        except ValueError as exc:
            raise AppError(5, f"无法核对 {var['name']} 的显示格式") from exc
        var.update(width=width, decimals=decimals)
        if var["type"] == "string":
            var["width"] = meta.variable_storage_width[var["name"]]
        for pair in var["missing"]:
            if pair["lo"] == -math.inf:
                pair["lo"] = LOWEST
            if pair["hi"] == math.inf:
                pair["hi"] = HIGHEST
    supplement(path, info, meta.file_encoding)
    return info


def _present(value):
    return value is not None and not (isinstance(value, float) and math.isnan(value))


def _categories(name, counts, labels, *, raw_codes):
    rows = []
    seen = set()
    for value, count in sorted(counts.items()):
        if not isinstance(value, str) and not math.isfinite(value):
            raise AppError(2, f"{name} 含非有限数值，无法核对类别")
        literal = value in labels or isinstance(value, str)
        if literal:
            label = labels.get(value, value)
            if not label.strip():
                label = ""
        else:
            label = str(int(value)) if float(value).is_integer() else str(value)
        if label in seen:
            raise AppError(2, f"{name} 的不同取值显示为重复类别 {label!r}")
        seen.add(label)
        row = {"label": label, "count": count}
        if raw_codes and not isinstance(value, str):
            row["code"] = value
        if literal:
            # Numeric-looking strings and value labels must retain their spelling.
            row["literal"] = True
        rows.append(row)
    return rows


def expected(
    path: Path, names: list[str], *, categories: bool = False, raw_codes: bool = False
) -> dict:
    """Count SAV values. OMS needs observed numeric codes in addition to Viewer labels."""
    categories = categories or raw_codes
    _validate_names(names, "variables")
    _, meta = _read_sav(path, metadataonly=True, user_missing=True)
    if _weight_index(path) != 0:
        raise AppError(2, "SAV 存在加权设置或加权状态未知，不能按未加权频数核验")
    lookup = {name.casefold(): name for name in meta.column_names}
    if len(lookup) != len(meta.column_names):
        raise AppError(2, "SAV 变量名忽略大小写后有重复，无法唯一匹配")
    unknown = [name for name in names if name.casefold() not in lookup]
    if unknown:
        raise AppError(2, f"SAV 中不存在变量：{', '.join(unknown)}")
    columns = [lookup[name.casefold()] for name in names]
    # ReadStat maps both user-defined missing values and system missing to null.
    # Empty strings remain valid unless explicitly declared missing in the SAV.
    data, _ = _read_sav(path, usecols=columns, user_missing=False)
    # Consult the original codes only for columns with user-defined missing values.
    coded = [name for name in columns if name in meta.missing_ranges]
    original = {}
    if categories and coded:
        original, _ = _read_sav(path, usecols=coded, user_missing=True)
    result = {}
    for requested, actual in zip(names, columns, strict=True):
        values = data[actual]
        counts = Counter(v for v in values if _present(v))
        valid = counts.total()
        result[requested] = {
            "valid": valid,
            "missing": len(values) - valid,
            "counts": sorted(counts.values()),
        }
        if categories:
            labels = meta.variable_value_labels.get(actual, {})
            result[requested]["categories"] = _categories(actual, counts, labels, raw_codes=raw_codes)
            if actual in original:
                missing = Counter(v for v in original[actual] if _present(v)) - counts
                result[requested]["missing_categories"] = _categories(
                    actual, missing, labels, raw_codes=raw_codes
                )
    return result
