"""Offline checks for standard IBM OMS descriptive statistics and simple OLS."""

import math
import re
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

from . import data, oxml, results
from .errors import AppError
from .oxml import _label, _number, _only, _require
from .oxml_cells import check_cell, check_numeric_cells, check_visible
from .results import _text

_UNVERIFIED = ("sav_filter", "sav_split", "source_identity", "spv", "rendering")
_PEARSON_MIN_GAP = 4 * math.ulp(1.0)


def _sample(sav, names):
    data._validate_names(names, "variables")
    metadata = data.describe(sav)
    if metadata["weight_index"] != 0:
        raise AppError(2, "SAV 存在加权设置或加权状态未知")
    variables = {v["name"].casefold(): v for v in metadata["variables"]}
    if len(variables) != len(metadata["variables"]):
        raise AppError(2, "SAV 变量名忽略大小写后重复")
    columns = []
    for name in names:
        var = variables.get(name.casefold())
        if not var or var["type"] != "numeric" or results._TEMPORAL.match(var["format"] or ""):
            raise AppError(2, f"需要 SAV 中的普通数值变量：{name}")
        columns.append(var["name"])
    values, _ = data._read_sav(sav, usecols=columns, user_missing=False)
    sample = {}
    for name, col in zip(names, columns, strict=True):
        if len(values[col]) != metadata["rows"] or any(
            data._present(v) and not math.isfinite(v) for v in values[col]
        ):
            raise AppError(2, f"SAV 变量 {name} 行数异常或含无穷值")
        sample[name] = values[col]
    return metadata, sample


def _tables(path, procedure, rows, subtypes):
    root = oxml._read(path)
    command = _only(root, "command")
    _require(command.get("command").casefold() == procedure, f"需要单个 {procedure.upper()} 过程")
    for node in root.iter():
        _require(not oxml._alert(node), "发现警告或错误")
        _require(not (node.tail or "").strip() and not (node.text or "").strip(), "有意外的文本内容")
        if node.tag != "cell":
            check_visible(node)
    _require(
        all(node.tag == "pivotTable" for node in command)
        and [node.get("subType") for node in command] == ["Notes", *subtypes],
        f"{procedure} 输出表类型、数量或顺序异常",
    )
    notes = command[0]
    oxml._notes(notes, rows)
    for cell in notes.iter("cell"):
        check_visible(cell)
    for table in command[1:]:
        if table.get("subType") != "Variables Entered Removed":
            check_numeric_cells(table)
    entries = list(notes.iter("category"))

    def entry(*labels):
        matches = [node for node in entries if _text(_label(node)) in labels]
        _require(len(matches) == 1, f"备注缺少或重复 {labels[0]}")
        cell = _only(matches[0], "cell")
        _require(not len(cell), "备注单元格包含额外内容")
        return _text(_label(cell))

    entry("filter", "过滤器")
    entry("weight", "权重")
    entry("split file", "拆分文件")
    entry("n of rows in working data file", "工作数据文件中的行数")
    _require(
        entry("definition of missing", "对缺失的定义").replace("user-defined", "user defined")
        in {"user defined missing values are treated as missing.", "将用户定义的缺失值视为缺失。"},
        "不支持的用户缺失值处理",
    )
    cases = {
        "descriptives": {"all non-missing data are used.", "使用了所有非缺失数据。"},
        "regression": {
            "statistics are based on cases with no missing values for any variable used.",
            "统计基于那些对于任何所用变量都不具有缺失值的个案。",
        },
    }
    _require(entry("cases used", "使用的个案数") in cases[procedure], "不支持的个案排除规则")
    syntax = re.sub(r"\s*([/=])\s*", r"\1", entry("syntax", "语法"))
    return command[1:], syntax


def _footnote(node, labels):
    _require(node.tag == "footnote", "缺少脚注")
    note = _only(node, "note")
    _require(not len(note) and _text(_label(note)) in labels, "脚注内容或变量不符")


def _check_value(cell, expected, key, note):
    _require("null" not in cell.attrib and len(cell) == int(note is not None), f"{key} 单元格结构异常")
    if note is not None:
        _footnote(cell[0], note)
    raw = _number(cell)
    text = _label(cell).strip()
    _require(
        len(text) <= 64 and re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]*\.[0-9]+)", text), f"{key} 显示数值异常"
    )
    shown = Decimal(text)
    digits = -shown.as_tuple().exponent
    _require(str(digits) == cell.get("decimals", "0"), f"{key} 显示精度异常")
    if isinstance(expected, int):
        _require(raw == shown == expected and digits == 0, f"{key} 计数与 SAV 不符")
        return
    _require(math.isfinite(expected), f"{key} 计算值非有限")
    reference = Decimal(str(expected))
    # OMS rounds the raw result to significant digits. An absolute floor would
    # allow a small coefficient to change sign or disappear altogether.
    tolerance = abs(reference) * Decimal("1e-12")
    if key == "p":
        _require(digits >= 3, "显著性显示精度不足三位小数")
        _require(0 < raw <= 1 and 0 < expected <= 1, "显著性超出有效范围或下溢")
        tolerance = min(Decimal("1e-12"), reference * Decimal("1e-9"))
    _require(
        abs(raw - reference) <= tolerance,
        f"{key} 原始值与 SAV 不符，期望 {expected}，实际 {raw}",
    )
    unit = Decimal(1).scaleb(-digits)
    _require(abs(shown - raw) * 2 <= unit, f"{key} 显示值与原始值不符")
    _require(abs(shown - reference) * 2 <= unit, f"{key} 显示值与 SAV 不符")


def _check_columns(parent, labels, values, notes=None):
    _require(len(parent) == len(values), "统计列数量不符")
    for column, names, (key, expected) in zip(parent, labels, values.items(), strict=True):
        _require(column.tag == "category" and _text(_label(column)) in names, f"{key} 列名或顺序不符")
        _check_value(_only(column, "cell"), expected, key, (notes or {}).get(key))


def _integer_units(values):
    # Binary floats have power-of-two denominators, so the largest is a common unit.
    ratios = [float(value).as_integer_ratio() for value in values]
    unit = max(den for _, den in ratios)
    return [num * (unit // den) for num, den in ratios], unit


def _root_ratio(numerator, denominator):
    # A variance may exceed the float range even when the SD is representable.
    with localcontext() as context:
        context.prec = 40
        return float((Decimal(numerator) / denominator).sqrt())


def _sample_moments(values, unit):
    """Mean and sample SD of integer numerators sharing a binary denominator."""
    from sys import float_info

    n = len(values)
    total = sum(values)
    ss = n * sum(v * v for v in values) - total * total
    # Retain the exact mean until a test value or another mean has been removed.
    mean = Fraction(total, unit * n)
    sd = _root_ratio(ss, n * (n - 1) * unit**2)
    if not math.isfinite(sd) or (ss and sd < float_info.min):
        raise AppError(5, "样本标准差超出可核验范围")
    return mean, sd


def _cross_products(a, b):
    """Centered sums of products multiplied by n, in each column's integer units."""
    n = len(a)
    sx, sy = sum(a), sum(b)
    xx = n * sum(u * u for u in a) - sx * sx
    xy = n * sum(u * v for u, v in zip(a, b, strict=True)) - sx * sy
    yy = n * sum(v * v for v in b) - sy * sy
    return xx, xy, yy


def _correlation_terms(xx, xy, yy):
    if not xy:
        return 0.0, 1.0
    # Subtract before conversion: even a correctly rounded r can lose most
    # significant digits of the tail when |r| is close to one.
    product = xx * yy
    residual = (product - xy * xy) / product
    with localcontext() as context:
        context.prec = 40
        r = float(Decimal(xy) / Decimal(product).sqrt())
    if not r:
        raise AppError(5, "Pearson 相关系数下溢")
    return r, residual


def _pearson_terms(x, y, estimate=None):
    """Return r and 1-r², preserving small cross-products and residuals independently."""
    # Large questionnaire matrices can keep their vectorized estimates away
    # from cancellation at zero and the ill-conditioned tails near +/-1.
    if estimate is not None and 32 * math.ulp(1.0) < abs(estimate) < 0.99:
        return float(estimate), (1 - estimate) * (1 + estimate)
    a, _ = _integer_units(x)
    b, _ = _integer_units(y)
    return _correlation_terms(*_cross_products(a, b))


_DESCRIPTIVES = (
    {"n", "个案数"},
    {"minimum", "最小值"},
    {"maximum", "最大值"},
    {"mean", "平均值"},
    {"std. deviation", "标准差"},
)


def _mean_sd(values):
    mean, sd = _sample_moments(*_integer_units(values))
    return float(mean), sd


def verify_descriptives(path: Path, sav: Path, names: list[str]) -> dict:
    """Check per-variable statistics and the complete-case count independently."""
    metadata, sample = _sample(sav, names)
    (table,), syntax = _tables(path, "descriptives", metadata["rows"], ["Descriptive Statistics"])
    command, slash, options = syntax.removesuffix(".").partition("/")
    requested = " ".join(names).casefold()
    _require(
        syntax.endswith(".")
        and command in {f"descriptives variables={requested}", f"descriptives {requested}"}
        and (
            not slash
            or options == "statistics=default"
            or (
                options.startswith("statistics=")
                and sorted(options.removeprefix("statistics=").split())
                == ["max", "mean", "min", "stddev"]
            )
        ),
        "描述统计语法或变量不符",
    )
    _require(_text(_label(table)) in {"descriptive statistics", "描述统计"}, "描述统计表标题异常")
    rows = _only(table, "dimension", "row")
    _require(len(rows) == len(names) + 1, "描述统计变量或整行有效数缺失或重复")
    aliases = results._aliases(metadata)
    variables = {}
    for row, (name, column) in zip(rows[:-1], sample.items(), strict=True):
        _require(
            row.tag == "category" and oxml._variable(row, aliases) == name.casefold(),
            f"描述统计变量 {name} 或顺序不符",
        )
        values = [x for x in column if data._present(x)]
        n = len(values)
        if n < 2:
            raise AppError(2, f"{name} 有效个案不足 2，无法核对样本标准差")
        try:
            mean, sd = _mean_sd(values)
        except ArithmeticError as exc:
            raise AppError(5, f"{name} 描述统计数值溢出") from exc
        stats = dict(n=n, minimum=min(values), maximum=max(values), mean=mean, stddev=sd)
        _check_columns(_only(row, "dimension", "column"), _DESCRIPTIVES, stats)
        variables[name] = stats
    last = rows[-1]
    _require(
        last.tag == "category"
        and "varName" not in last.attrib
        and _text(_label(last)) in {"valid n (listwise)", "有效个案数（成列）", "有效个案数 (成列)"},
        "整行有效数标签异常",
    )
    complete = sum(all(map(data._present, row)) for row in zip(*sample.values(), strict=True))
    _check_columns(_only(last, "dimension", "column"), _DESCRIPTIVES[:1], {"n": complete})
    return dict(
        validated=True,
        procedure="descriptives",
        variables=variables,
        valid_listwise=complete,
        unverified=list(_UNVERIFIED),
    )


def _two_sided_t(t, df):
    """Two-sided Student probability for positive integer residual degrees of freedom."""
    angle = math.atan2(abs(t), math.sqrt(df))
    decay = math.log1p(t * t / df)  # -log(cos(angle) ** 2)
    tail = abs(t) >= 4

    def terms():
        # t = sqrt(df) tan(theta). Integration by parts reduces the integral
        # of cos(theta) ** (df - 1) to a series with positive terms.
        weight = math.sin(angle)
        if df % 2:
            weight *= 2 / math.pi
        if df % 2 and not tail:
            yield 2 * angle / math.pi
        # For small probabilities sum the omitted tail directly. The ratio of
        # successive terms is at most exp(-decay), so the remainder is < e^-40.
        stop = df + 2 * max(1, math.ceil(40 / decay)) if tail else df
        for k in range(df % 2, stop, 2):
            if not tail or k >= df:
                yield weight * math.exp(-0.5 * k * decay)
            weight *= (k + 1) / (k + 2)

    probability = math.fsum(terms())
    return probability if tail else 1.0 - probability


def _fit(y, x, *, student=_two_sided_t):
    from sys import float_info

    n = len(x)
    df = n - 2
    if df < 1:
        raise AppError(2, "回归需要至少 3 个完整个案")
    if min(x) == max(x) or min(y) == max(y):
        raise AppError(2, "回归变量在完整个案中须有非零方差")
    a, ux = _integer_units(x)
    b, uy = _integer_units(y)
    xx, xy, yy = _cross_products(a, b)
    total = yy / (n * uy**2)
    if not math.isfinite(total) or total < float_info.min:
        raise AppError(5, "回归总平方和超出可核验范围")
    # Form slopes, intercept and residual SS before rounding the centered products.
    slope = xy * ux / (xx * uy)
    sx = sum(a)
    intercept = (xx * sum(b) - xy * sx) / (n * xx * uy)
    determinant = xx * yy - xy * xy
    residual = determinant / (n * xx * uy**2)
    if residual <= total * 1e-14:
        raise AppError(2, "完全拟合或残差过小，无法可靠核验回归推断")
    explained = xy * xy / (n * xx * uy**2)
    mse = residual / df
    if mse < float_info.min:
        raise AppError(5, "回归残差均方下溢")
    beta, _ = _correlation_terms(xx, xy, yy)
    r2 = xy * xy / (xx * yy)
    model = dict(
        r=abs(beta),
        r_squared=r2,
        adjusted_r_squared=1 - mse / (total / (n - 1)),
        std_error=math.sqrt(mse),
    )
    slope_se = _root_ratio(determinant * ux**2, df * (xx * uy) ** 2)
    intercept_se = math.sqrt(mse) * math.sqrt((xx + sx * sx) / (n * xx))
    if slope_se < float_info.min or (xy and abs(slope) < float_info.min):
        raise AppError(5, "回归系数或标准误下溢")
    slope_t = slope / slope_se
    intercept_t = intercept / intercept_se
    p = student(slope_t, df)
    coefficients = dict(
        intercept=dict(b=intercept, std_error=intercept_se, t=intercept_t, p=student(intercept_t, df)),
        predictor=dict(b=slope, std_error=slope_se, beta=beta, t=slope_t, p=p),
    )
    # F(1, df) equals the square of Student's t for the single predictor.
    anova = dict(
        regression=dict(ss=explained, df=1, ms=explained, f=explained / mse, p=p),
        residual=dict(ss=residual, df=df, ms=mse),
        total=dict(ss=total, df=n - 1),
    )
    return dict(n=n, model=model, anova=anova, coefficients=coefficients)


_REGRESSION = ["Variables Entered Removed", "Model Summary", "ANOVA", "Coefficients"]
_SUMMARY = (
    {"r"},
    {"r square", "r 方"},
    {"adjusted r square", "调整后 r 方"},
    {"std. error of the estimate", "标准估算的错误"},
)
_SIG = {"sig.", "显著性"}
_ANOVA = ({"sum of squares", "平方和"}, {"df", "自由度"}, {"mean square", "均方"}, {"f"}, _SIG)


def _model(table, titles, dependent_note=None):
    _require(
        _text(_label(table)) in titles and len(table) == 1 + int(dependent_note is not None),
        f"{table.get('subType')} 标题或结构异常",
    )
    if dependent_note is not None:
        _footnote(table[0], dependent_note)
    rows = table[-1]
    _require(
        rows.tag == "dimension"
        and rows.get("axis") == "row"
        and _text(_label(rows)) in {"model", "模型"},
        "模型维度异常",
    )
    model = _only(rows, "category")
    _require(_number(model) == 1 and _label(model) == "1", "仅支持模型 1")
    return model


def _check_method(model, predictor):
    details = _only(model, "dimension", "column")
    labels = (
        {"variables entered", "输入的变量"},
        {"variables removed", "除去的变量"},
        {"method", "方法"},
    )
    _require(len(details) == 3, "输入变量表结构异常")
    for col, names in zip(details, labels, strict=True):
        _require(col.tag == "category" and _text(_label(col)) in names, "输入变量表列名不符")
    entered, removed, method = (_only(col, "cell") for col in details)
    check_cell(entered, "text")
    check_cell(removed, "null")
    check_cell(method, "text")
    _require(_text(_label(entered)) in predictor and len(entered) == 1, "输入变量不符")
    _footnote(entered[0], {"all requested variables entered.", "已输入所请求的所有变量。"})
    _require(not len(method) and _text(_label(method)) in {"enter", "输入"}, "仅支持 ENTER 方法")


def _check_anova(model, anova, predictor_note):
    rows = _only(model, "dimension", "row")
    _require(len(rows) == 3 and _text(_label(rows)) in {"source", "源"}, "ANOVA 来源结构异常")
    labels = ({"regression", "回归"}, {"residual", "残差"}, {"total", "总计"})
    for row, names, stats in zip(rows, labels, anova.values(), strict=True):
        _require(row.tag == "category" and _text(_label(row)) in names, "ANOVA 行名或顺序不符")
        _check_columns(
            _only(row, "dimension", "column"), _ANOVA[: len(stats)], stats, {"p": predictor_note}
        )


def _check_coefficients(model, coefficients, predictor, aliases):
    rows = _only(model, "dimension", "row")
    _require(len(rows) == 2 and _text(_label(rows)) in {"variables", "变量"}, "系数表变量结构异常")
    constant, variable = rows
    _require(
        constant.tag == "category"
        and "varName" not in constant.attrib
        and _text(_label(constant)) in {"(constant)", "(常量)"},
        "缺少截距",
    )
    _require(
        variable.tag == "category" and oxml._variable(variable, aliases) == predictor,
        "系数表自变量不符",
    )
    for row, stats in zip(rows, coefficients.values(), strict=True):
        columns = _only(row, "dimension", "column")
        _require(len(columns) == (4 if row is variable else 3), "系数表列数异常")
        group = columns[0]
        _require(
            group.tag == "group"
            and _text(_label(group)) in {"unstandardized coefficients", "未标准化系数"},
            "缺少未标准化系数",
        )
        _check_columns(
            group, ({"b"}, {"std. error", "标准错误"}), dict(b=stats["b"], std_error=stats["std_error"])
        )
        if row is variable:
            group = columns[1]
            _require(
                group.tag == "group"
                and _text(_label(group)) in {"standardized coefficients", "标准化系数"},
                "缺少标准化系数",
            )
            _check_columns(group, ({"beta"},), dict(beta=stats["beta"]))
        _check_columns(columns[-2:], ({"t"}, _SIG), dict(t=stats["t"], p=stats["p"]))


def verify_regression(path: Path, sav: Path, dependent: str, predictor: str) -> dict:
    """Check the default single-predictor ENTER model, including intercept and significance."""
    metadata, sample = _sample(sav, [dependent, predictor])
    tables, syntax = _tables(path, "regression", metadata["rows"], _REGRESSION)
    dep, pred = dependent.casefold(), predictor.casefold()
    _require(
        syntax == f"regression/dependent {dep}/method=enter {pred}.",
        "仅支持 REGRESSION /DEPENDENT 因变量 /METHOD=ENTER 自变量. 默认语法",
    )
    x, y = [], []
    for yi, xi in zip(*sample.values(), strict=True):
        if data._present(yi) and data._present(xi):
            x.append(xi)
            y.append(yi)
    try:
        fit = _fit(y, x)
    except (ArithmeticError, ValueError) as exc:
        raise AppError(5, "回归数值超出可核验范围") from exc
    aliases = results._aliases(metadata)
    dep_note = {
        prefix + label
        for label, match in aliases.items()
        if match == {dep}
        for prefix in ("dependent variable: ", "因变量：")
    }
    predictors = {label for label, match in aliases.items() if match == {pred}}
    pred_note = {
        prefix + label
        for label in predictors
        for prefix in ("predictors: (constant), ", "预测变量：(常量), ")
    }
    entered, summary, anova, coefficients = tables
    _check_method(
        _model(entered, {"variables entered/removed", "输入/除去的变量"}, dep_note), predictors
    )
    model = _model(summary, {"model summary", "模型摘要"})
    _check_columns(_only(model, "dimension", "column"), _SUMMARY, fit["model"], {"r": pred_note})
    _check_anova(_model(anova, {"anova"}, dep_note), fit["anova"], pred_note)
    _check_coefficients(
        _model(coefficients, {"coefficients", "系数"}, dep_note), fit["coefficients"], pred, aliases
    )
    return dict(
        validated=True,
        procedure="regression",
        dependent=dependent,
        predictor=predictor,
        unverified=list(_UNVERIFIED),
        **fit,
    )
