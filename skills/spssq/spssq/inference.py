"""Independent, unweighted inference and optional IBM OMS checks."""

import json
import math
import re
import sys
from copy import copy
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np
from scipy import stats

from . import crosstabs, data, effect_sizes, oxml, results, stat_checks
from .errors import AppError
from .oxml import _label, _number, _only, _require
from .oxml_cells import check_numeric_cells, check_visible
from .pivot_check import compare_tables
from .results import _text
from .stat_checks import _check_columns, _check_value
from .workflow import digest

_PROCEDURE = {
    "one-sample-t": "t-test",
    "paired-t": "t-test",
    "independent-t": "t-test",
    "anova": "oneway",
    "pearson": "correlations",
    "regression": "regression",
    "chi-square": "crosstabs",
}
METHODS = tuple(_PROCEDURE)


def _numeric(value):
    return type(value) in (float, int) and abs(value) <= sys.float_info.max and float(value) == value


def _variables(method, params):
    if not isinstance(method, str) or method not in METHODS or not isinstance(params, dict):
        raise AppError(2, "请指定有效的推断方法和 JSON 参数对象")
    fields = {
        "one-sample-t": ("variable", "test_value"),
        "paired-t": ("x", "y"),
        "independent-t": ("variable", "group", "groups"),
        "anova": ("variable", "group"),
        "pearson": ("x", "y"),
        "regression": ("dependent", "predictors"),
        "chi-square": ("row", "column"),
    }[method]
    if set(params) != set(fields):
        raise AppError(2, f"{method} 参数应为 {', '.join(fields)}")
    if method == "one-sample-t":
        if not _numeric(params["test_value"]):
            raise AppError(2, "test_value 应为有限数值")
        return [params["variable"]]
    if method == "independent-t":
        groups = params["groups"]
        if (
            not isinstance(groups, list)
            or len(groups) != 2
            or not all(map(_numeric, groups))
            or groups[0] == groups[1]
        ):
            raise AppError(2, "groups 应为按相减顺序给出的两个不同数值")
        return [params["variable"], params["group"]]
    if method == "regression":
        data._validate_names(params["predictors"], "predictors")
        return [params["dependent"], *params["predictors"]]
    return [params[f] for f in fields]


def _summary(delta, origin):
    # Keep the origin separate until the contrast is formed. At 2**52 even
    # a correctly rounded sample mean can lose the entire fractional part.
    n = len(delta)
    offset, sd = stat_checks._mean_sd(delta)
    parts = (origin, offset)
    return dict(n=n, mean=math.fsum(parts), stddev=sd, std_error=sd / math.sqrt(n)), parts


def _p(value):
    if not 0 < value <= 1:
        raise AppError(5, "显著性超出有效范围或下溢")
    return float(value)


def _student(t, df):
    return _p(2 * stats.t.sf(abs(t), df))


def _test(parts, se, df):
    if se <= 0:
        raise AppError(2, "均值差的标准误必须大于 0")
    if se < sys.float_info.min:
        raise AppError(5, "均值差的标准误下溢")
    difference = math.fsum(parts)
    t = difference / se
    margin = float(stats.t.ppf(0.975, df)) * se
    return dict(
        difference=difference,
        std_error=se,
        t=t,
        df=df,
        p=_student(t, df),
        ci95=[math.fsum((*parts, -margin)), math.fsum((*parts, margin))],
    )


def _pearson(x, y):
    estimate, p = stats.pearsonr(x - x[0], y - y[0])
    r = stat_checks._refine_r(x, y, estimate)
    if r == 0:
        return 0.0, 1.0
    if r != estimate or p > 1:
        df = len(x) - 2
        p = 2 * stats.t.sf(abs(r) * math.sqrt(df / ((1 - r) * (1 + r))), df)
    return r, float(p)


def _correlation(x, y):
    if len(x) < 3 or x.min() == x.max() or y.min() == y.max():
        raise AppError(2, "Pearson 推断需要至少 3 个完整个案和两个非常量变量")
    r, p = _pearson(x, y)
    if 1 - abs(r) <= 4 * np.finfo(float).eps or p == 0:
        raise AppError(2, "完全相关或尾概率过小，无法可靠核验 Pearson 显著性")
    return dict(r=float(r), df=len(x) - 2, p=_p(p))


def _independent(x, group, levels):
    a, b = (x[group == level] for level in levels)
    n1, n2 = len(a), len(b)
    if min(n1, n2) < 2:
        raise AppError(2, "每个样本至少需要 2 个有效个案")
    centered_a, centered_b = a - a[0], b - b[0]
    first, ma = _summary(centered_a, a[0])
    second, mb = _summary(centered_b, b[0])
    # Welch's degrees of freedom contain fourth powers. Use one common unit
    # for both samples and restore it only for the two standard errors.
    unit = max(first["stddev"], second["stddev"])
    if unit == 0:
        raise AppError(2, "均值差的标准误必须大于 0")
    v1, v2 = (first["stddev"] / unit) ** 2, (second["stddev"] / unit) ** 2
    df = n1 + n2 - 2
    pooled = ((n1 - 1) * v1 + (n2 - 1) * v2) / df
    diff = (*ma, -mb[0], -mb[1])
    if abs(math.fsum(diff)) <= 8 * math.ulp(1.0) * max(abs(centered_a).max(), abs(centered_b).max()):
        # The two rounded offsets may hide an exact tie or a much smaller contrast.
        ia, ua = stat_checks._integer_units(a)
        ib, ub = stat_checks._integer_units(b)
        sa, da = sum(ia), ua * n1
        sb, db = sum(ib), ub * n2
        first["mean"], second["mean"] = sa / da, sb / db
        diff = ((sa * db - sb * da) / (da * db),)
    equal = _test(diff, unit * math.sqrt(pooled * (1 / n1 + 1 / n2)), df)
    u, v = v1 / n1, v2 / n2
    welch_df = (u + v) ** 2 / (u * u / (n1 - 1) + v * v / (n2 - 1))

    # A balanced two-point sample has identical absolute deviations, even
    # when the floating-point mean is slightly off the midpoint.
    def varying_deviations(values):
        lo, hi = values.min(), values.max()
        return lo != hi and not (
            2 * np.count_nonzero(values == lo) == len(values) == 2 * np.count_nonzero(values == hi)
        )

    levene = None
    if varying_deviations(a) or varying_deviations(b):
        f, p = stats.levene(centered_a / unit, centered_b / unit, center="mean")
        levene = dict(f=float(f), p=_p(p))
    return dict(
        groups=[dict(value=levels[0], **first), dict(value=levels[1], **second)],
        equal_variances=equal,
        welch=_test(diff, unit * math.sqrt(u + v), welch_df),
        levene=levene,
    )


def _anova(x, group):
    levels, first, index, sizes = np.unique(
        group, return_index=True, return_inverse=True, return_counts=True
    )
    k, n = len(levels), len(x)
    if not 2 <= k < n:
        raise AppError(2, "ANOVA 需要至少两组且组内自由度为正")
    # Subtract one observation per group before averaging. Constant groups must have exactly zero SS.
    delta = x - x[first][index]
    offsets = np.bincount(index, weights=delta) / sizes
    means = x[first] + offsets
    centered = x[first] - x[0] + offsets
    deviations = centered - sizes @ centered / n
    if abs(deviations).max() <= 8 * n * math.ulp(1.0) * abs(delta).max():
        # Check near ties on the original observations, before any group mean is rounded.
        units, denominator = stat_checks._integer_units(x)
        sums = [0] * k
        for i, value in zip(index, units, strict=True):
            sums[i] += value
        total = sum(sums)
        for i, size in enumerate(sizes.tolist()):
            means[i] = sums[i] / (denominator * size)
            deviations[i] = (n * sums[i] - total * size) / (denominator * size * n)
    between = float(sizes @ (deviations**2))
    within = float(np.sum((delta - offsets[index]) ** 2))
    if within <= 0:
        raise AppError(2, "ANOVA 组内方差必须大于 0")
    msb, msw = between / (k - 1), within / (n - k)
    if msw < sys.float_info.min or (msb < sys.float_info.min and deviations.any()):
        raise AppError(5, "ANOVA 均方下溢")
    f = msb / msw
    return dict(
        groups=[
            dict(value=float(value), n=int(size), mean=float(mean))
            for value, size, mean in zip(levels, sizes, means, strict=True)
        ],
        between=dict(ss=between, df=k - 1, ms=msb, f=f, p=_p(stats.f.sf(f, k - 1, n - k))),
        within=dict(ss=within, df=n - k, ms=msw),
        total=dict(ss=between + within, df=n - 1),
    )


def _regression(y, predictors, names):
    x = np.column_stack(predictors)
    n, k = x.shape
    df = n - k - 1
    if df < 1 or y.min() == y.max() or np.any(x.min(axis=0) == x.max(axis=0)):
        raise AppError(2, "回归要求正残差自由度，且所有变量在完整个案中均有非零方差")
    # Fit in local coordinates. Only the intercept and its variance depend on the origin.
    dx, dy = x - x[0], y - y[0]
    # Remove measurement units before squaring for the column norms and SEs.
    units = abs(dx).max(axis=0)
    dx = dx / units
    origin = x[0] / units
    mx, my = dx.mean(axis=0), dy.mean()
    centered, dy = dx - mx, dy - my
    scale = np.linalg.norm(centered, axis=0)
    # Standardize before checking rank so different measurement units do not determine it.
    u, singular, vt = np.linalg.svd(centered / scale, full_matrices=False)
    if singular[-1] <= singular[0] * max(n, k) * np.finfo(float).eps:
        raise AppError(2, "回归设计矩阵秩不足")
    # A full-rank design can still lose half the available significant digits.
    if singular[-1] <= singular[0] * math.sqrt(sys.float_info.epsilon):
        raise AppError(2, "回归设计矩阵近共线，无法可靠核验系数和显著性")
    transform = (vt.T / singular) / scale[:, None]
    projected = u.T @ dy
    slopes = transform @ projected
    residual = dy - u @ projected
    sse, ssr, total = float(residual @ residual), float(projected @ projected), float(dy @ dy)
    if not math.isfinite(total) or total < sys.float_info.min:
        raise AppError(5, "回归总平方和超出可核验范围")
    if sse <= total * 1e-14:
        raise AppError(2, "完全拟合或残差过小，无法可靠核验回归推断")
    mse, r2 = sse / df, ssr / total
    if mse < sys.float_info.min:
        raise AppError(5, "回归残差均方下溢")
    f = (ssr / k) / mse

    def coefficient(b, variance, unit=1.0):
        se = math.sqrt(mse) * math.sqrt(variance)
        t = float(b) / se
        raw_b, raw_se = float(b / unit), float(se / unit)
        if raw_se < sys.float_info.min or (b != 0 and abs(raw_b) < sys.float_info.min):
            raise AppError(5, "回归系数或标准误下溢")
        return dict(b=raw_b, std_error=raw_se, t=t, p=_student(t, df))

    constant = math.fsum((y[0], my, *(-origin * slopes), *(-mx * slopes)))
    intercept = coefficient(constant, 1 / n + np.sum((origin @ transform + mx @ transform) ** 2))
    terms = [
        dict(
            variable=name,
            beta=float(slopes[i] * scale[i] / math.sqrt(total)),
            **coefficient(slopes[i], np.sum(transform[i] ** 2), units[i]),
        )
        for i, name in enumerate(names)
    ]
    return dict(
        model=dict(
            r=math.sqrt(r2),
            r_squared=r2,
            adjusted_r_squared=1 - mse * (n - 1) / total,
            std_error=math.sqrt(mse),
        ),
        anova=dict(
            regression=dict(ss=ssr, df=k, ms=ssr / k, f=f, p=_p(stats.f.sf(f, k, df))),
            residual=dict(ss=sse, df=df, ms=mse),
            total=dict(ss=total, df=n - 1),
        ),
        coefficients=dict(intercept=intercept, predictors=terms),
    )


def _chi_square(x, y):
    rows, i = np.unique(x, return_inverse=True)
    columns, j = np.unique(y, return_inverse=True)
    if min(len(rows), len(columns)) < 2 or len(rows) * len(columns) > 1000000:
        raise AppError(2, "卡方检验要求每维至少两个类别，交叉表最多 100 万格")
    counts = np.zeros((len(rows), len(columns)), dtype=int)
    np.add.at(counts, (i, j), 1)
    chi2, p, df, expected = stats.chi2_contingency(counts, correction=False)
    lr, lr_p, _, _ = stats.chi2_contingency(counts, correction=False, lambda_="log-likelihood")
    linear = (len(x) - 1) * _pearson(x, y)[0] ** 2
    return dict(
        row_values=rows.tolist(),
        column_values=columns.tolist(),
        counts=counts.tolist(),
        expected=expected.tolist(),
        expected_below_5=int(np.count_nonzero(expected < 5)),
        likelihood_ratio=dict(value=float(lr), df=int(df), p=_p(lr_p)),
        linear_by_linear=dict(value=linear, df=1, p=_p(stats.chi2.sf(linear, 1))),
        minimum_expected=float(expected.min()),
        chi_square=float(chi2),
        df=int(df),
        p=_p(p),
    )


def _paired_deviations(x, y, origin):
    # Keep the first contrast in the same sum so a large pair cannot hide a small one.
    delta = np.fromiter(
        (math.fsum((a, -b, -origin)) for a, b in zip(x, y, strict=True)), float, count=len(x)
    )
    if x.min() == x.max() or y.min() == y.max():
        return delta

    def uncertainty(value):
        # A small exact integer must not hide a tiny term in the other column.
        if abs(value) < 2**sys.float_info.mant_dig and float(value).is_integer():
            return 0.0
        return math.ulp(value)

    # A fixed decimal offset can vary by the input rounding error. Each pair
    # must admit the same offset. A single large value cannot decide the test.
    # Cap the error by the observed spread to preserve variation after translation.
    span = max(x.max() - x.min(), y.max() - y.min())
    limit = 4 * math.ulp(1.0) * span
    lower, upper = -math.inf, math.inf
    for a, b, d in zip(x, y, delta, strict=True):
        error = min(limit, uncertainty(a) + uncertainty(b))
        lower, upper = max(lower, d - error), min(upper, d + error)
        if lower > upper:
            return delta
    raise AppError(2, "配对差值恒定或仅有输入舍入误差，无法可靠计算标准误")


def _calculate(method, params, columns):
    x, *rest = columns
    if method == "one-sample-t":
        sample, mean = _summary(x - x[0], x[0])
        test = _test((*mean, -params["test_value"]), sample["std_error"], len(x) - 1)
        return dict(sample=sample, **test)
    if method == "paired-t":
        y = rest[0]
        origin = x[0] - y[0]
        delta = _paired_deviations(x, y, origin)
        sample, difference = _summary(delta, origin)
        result = dict(sample=sample, **_test(difference, sample["std_error"], len(x) - 1))
        dx, dy = x - x[0], y - y[0]
        result["x"], _ = _summary(dx, x[0])
        result["y"], _ = _summary(dy, y[0])
        if len(x) >= 3 and min(result["x"]["stddev"], result["y"]["stddev"]) > 0:
            r, p = _pearson(x, y)
            if 1 - abs(r) > 4 * np.finfo(float).eps and p > 0:
                result["correlation"] = dict(r=r, p=_p(p))
        return result
    if method == "independent-t":
        return _independent(x, rest[0], params["groups"])
    if method == "anova":
        return _anova(x, rest[0])
    if method == "pearson":
        return _correlation(x, rest[0])
    if method == "regression":
        return _regression(x, rest, params["predictors"])
    return _chi_square(x, rest[0])


_CASES = {
    "t-test": {
        "statistics for each analysis are based on the cases with no missing or out-of-range data for any variable in the analysis.",
        "每项分析的统计都基于符合以下条件的个案：对于该分析中的任何变量，都不具有缺失数据或超范围数据。",
    },
    "oneway": {
        "statistics for each analysis are based on cases with no missing data for any variable in the analysis.",
        "每项分析的统计都基于那些对于该分析中使用的任何变量都不具有缺失数据的个案。",
    },
    "correlations": {
        "statistics for each pair of variables are based on all the cases with valid data for that pair.",
        "每对变量的统计都基于所有对于该对变量具有有效数据的个案。",
    },
    "crosstabs": {
        "statistics for each table are based on all the cases with valid data in the specified range(s) for all variables in each table.",
        "每个表的统计都基于每个表中所有符合以下条件的个案：对于所有变量，都具有指定范围内的有效数据。",
    },
}

_SUBTYPES = {
    "one-sample-t": ["One Sample Statistics", "One Sample Test", "One Sample Effect Sizes"],
    "paired-t": [
        "Paired Samples Statistics",
        "Paired Samples Correlations",
        "Paired Samples Test",
        "Paired Samples Effect Sizes",
    ],
    "independent-t": [
        "Group Statistics",
        "Independent Samples Test",
        "Independent Samples Effect Sizes",
    ],
    "anova": ["ANOVA"],
    "pearson": ["Correlations"],
    "chi-square": ["Case Processing Summary", "Crosstabulation", "Chi Square Tests"],
}


def _number_text(value):
    return str(int(value)) if value == int(value) else str(value)


def _syntax(method, p):
    if method == "one-sample-t":
        return f"t-test/testval={_number_text(p['test_value'])}/variables={p['variable']}."
    if method == "paired-t":
        return f"t-test pairs={p['x']} with {p['y']} (paired)."
    if method == "independent-t":
        levels = " ".join(map(_number_text, p["groups"]))
        return f"t-test groups={p['group']}({levels})/variables={p['variable']}."
    if method == "anova":
        return f"oneway {p['variable']} by {p['group']}."
    if method == "pearson":
        return f"correlations/variables={p['x']} {p['y']}/print=twotail nosig."
    return f"crosstabs/tables={p['row']} by {p['column']}/statistics=chisq/cells=count."


def _tables(xml, report):
    method, procedure = report["method"], report["procedure"]
    root = oxml._read(xml)
    command = _only(root, "command")
    _require(command.get("command").casefold() == procedure, f"需要单个 {procedure} 过程")
    _require(
        all(n.tag == "pivotTable" for n in command)
        and [n.get("subType") for n in command] == ["Notes", *_SUBTYPES[method]],
        "表类型、数量或顺序不符",
    )
    chi_groups = set(command[-1].findall("./dimension/group")) if method == "chi-square" else set()
    for node in root.iter():
        _require(
            not oxml._alert(node) and not (node.tail or "").strip() and not (node.text or "").strip(),
            "存在警告、错误或意外文本",
        )
        check_visible(node, allow_hidden=node in chi_groups and node.get("text") in {"A", "B"})
    notes = command[0]
    oxml._notes(notes, report["total"])

    def entry(en, zh):
        rows = [n for n in notes.iter("category") if _text(_label(n)) in {en, zh}]
        _require(len(rows) == 1, f"备注缺少或重复 {zh}")
        cell = _only(rows[0], "cell")
        _require(not len(cell), "备注单元格包含额外内容")
        return _text(_label(cell))

    entry("filter", "过滤器")
    entry("weight", "权重")
    entry("split file", "拆分文件")
    entry("n of rows in working data file", "工作数据文件中的行数")
    _require(
        entry("definition of missing", "对缺失的定义").replace("user-defined", "user defined")
        in {"user defined missing values are treated as missing.", "将用户定义的缺失值视为缺失。"},
        "缺失值定义异常",
    )
    _require(entry("cases used", "使用的个案数") in _CASES[procedure], "个案排除规则异常")
    syntax = re.sub(r"\s*([/=])\s*", r"\1", entry("syntax", "语法"))
    _require(syntax == _syntax(method, report["params"]).casefold(), "语法、变量或选项与指定分析不符")
    return command[1:]


def _expect(node, tag, *labels):
    _require(
        node.tag == tag and _text(_label(node)) in labels,
        f"需要 {tag} {labels[0]}，实际 {node.get('text')}",
    )
    return node


def _variable(node, name, aliases):
    _require(
        node.tag == "category" and oxml._variable(node, aliases) == name.casefold(),
        f"变量 {name} 或顺序不符",
    )


def _columns(row):
    return _only(row, "dimension", "column")


_N = {"n", "个案数"}
_TWO_SIDED = {"sig. (2-tailed)", "显著性 （双尾）"}
_T = ({"t"}, {"df", "自由度"}, _TWO_SIDED)
_MEAN = {"mean", "平均值"}
_SD = {"std. deviation", "标准差"}
_SE = {"std. error mean", "标准误差平均值"}


def _check_interval(group, test):
    _expect(group, "group", "95% confidence interval of the difference", "差值 95% 置信区间")
    _require(len(group) == 2, "置信区间列数不符")
    # Quantile errors scale with the interval width, even if an endpoint is near zero.
    lower, upper = test["ci95"]
    for col, names, limit in zip(
        group, (("lower", "下限"), ("upper", "上限")), (lower, upper), strict=True
    ):
        _expect(col, "category", *names)
        cell = _only(col, "cell")
        raw = float(_number(cell))
        _check_value(cell, raw, names[0], None)
        unit = Decimal(1).scaleb(-int(cell.get("decimals", "0")))
        _require(
            math.isclose(raw, limit, abs_tol=1e-12 * (upper - lower), rel_tol=1e-12)
            and abs(Decimal(_label(cell)) - Decimal(str(limit))) * 2 <= unit,
            "置信区间与 SAV 不符",
        )


def _check_t(group, test, independent=False):
    values = {key: test[key] for key in ("t", "df", "p", "difference")}
    names = (*_T, {"mean difference", "平均值差值"})
    if independent:
        names += ({"std. error difference", "标准误差差值"},)
        values["std_error"] = test["std_error"]
    _check_columns(group[:-1], names, values)
    _check_interval(group[-1], test)


def _check_single(tables, report, aliases):
    summary, test, _ = tables
    p, s = report["params"], report["statistics"]
    _expect(summary, "pivotTable", "one-sample statistics", "单样本统计")
    _expect(test, "pivotTable", "one-sample test", "单样本检验")
    rows = [_only(_only(table, "dimension", "row"), "category") for table in (summary, test)]
    for row in rows:
        _variable(row, p["variable"], aliases)
    _check_columns(_columns(rows[0]), (_N, _MEAN, _SD, _SE), s["sample"])
    group = _only(_columns(rows[1]), "group")
    value = _number_text(p["test_value"])
    _expect(group, "group", f"test value = {value}", f"检验值 = {value}")
    _check_t(group, s)


def _check_paired(tables, report, aliases):
    p, s = report["params"], report["statistics"]
    _require("correlation" in s, "配对样本相关性不可核验")
    groups = []
    for table, zh in zip(tables[:3], ("配对样本统计", "配对样本相关性", "配对样本检验"), strict=True):
        _expect(table, "pivotTable", _text(table.get("subType")), zh)
        groups.append(
            _expect(_only(_only(table, "dimension", "row"), "group"), "group", "pair 1", "配对 1")
        )
    summary, corr, test = groups
    _require(len(summary) == 2, "配对变量数量不符")
    for row, key in zip(summary, ("x", "y"), strict=True):
        _variable(row, p[key], aliases)
        _check_columns(
            _columns(row),
            (_MEAN, _N, _SD, _SE),
            {k: s[key][k] for k in ("mean", "n", "stddev", "std_error")},
        )
    x, y = (_text(_label(row)) for row in summary)
    pair = _expect(_only(corr, "category"), "category", f"{x} & {y}")
    _check_columns(
        _columns(pair),
        (_N, {"correlation", "相关性"}, stat_checks._SIG),
        dict(n=report["n"], **s["correlation"]),
    )
    pair = _expect(_only(test, "category"), "category", f"{x} - {y}")
    cols = _columns(pair)
    _require(len(cols) == 4, "配对检验列数不符")
    diff = _expect(cols[0], "group", "paired differences", "配对差值")
    _check_columns(
        diff[:-1], (_MEAN, _SD, _SE), {k: s["sample"][k] for k in ("mean", "stddev", "std_error")}
    )
    _check_interval(diff[-1], s)
    _check_columns(cols[1:], _T, {k: s[k] for k in ("t", "df", "p")})


def _check_independent(tables, report, aliases, variables):
    summary, test, _ = tables
    p, s = report["params"], report["statistics"]
    _expect(summary, "pivotTable", "group statistics", "组统计")
    _expect(test, "pivotTable", "independent samples test", "独立样本检验")
    _require(s["levene"] is not None, "Levene 方差检验不可核验")
    rows = []
    for table in (summary, test):
        row = _only(_only(table, "dimension", "row"), "category")
        _variable(row, p["variable"], aliases)
        rows.append(_only(row, "dimension", "row"))
    levels, assumptions = rows
    group = p["group"].casefold()
    _require(
        oxml._variable(levels, aliases) == group and len(levels) == len(assumptions) == 2,
        "分组或行数不符",
    )
    labels = {v["value"]: v["label"] for v in variables[group]["values"]}
    for row, expected in zip(levels, s["groups"], strict=True):
        code = expected["value"]
        try:
            match = (
                _label(row) == labels[code]
                if code in labels
                else results._numeric_label(_label(row)) == Decimal(str(code))
            )
        except InvalidOperation as exc:
            raise AppError(5, "OXML 组别标签异常") from exc
        _require(
            match
            and row.tag == "category"
            and row.get("varName", "").casefold() == group
            and _number(row) == Decimal(str(code)),
            "组别或顺序不符",
        )
        _check_columns(
            _columns(row), (_N, _MEAN, _SD, _SE), {k: v for k, v in expected.items() if k != "value"}
        )
    _expect(assumptions[0], "category", "equal variances assumed", "假定等方差")
    _expect(assumptions[1], "category", "equal variances not assumed", "不假定等方差")
    equal, welch = map(_columns, assumptions)
    _require(len(equal) == 2 and len(welch) == 1, "独立样本检验结构异常")
    _expect(equal[0], "group", "levene's test for equality of variances", "莱文方差等同性检验")
    _check_columns(equal[0], ({"f"}, stat_checks._SIG), s["levene"])
    for cols, key in ((equal, "equal_variances"), (welch, "welch")):
        _expect(cols[-1], "group", "t-test for equality of means", "平均值等同性 t 检验")
        _check_t(cols[-1], s[key], independent=True)


def _verify_regression(xml, metadata, report):
    params, fit = report["params"], report["statistics"]
    tables, syntax = stat_checks._tables(xml, "regression", report["total"], stat_checks._REGRESSION)
    dep = params["dependent"].casefold()
    predictors = [name.casefold() for name in params["predictors"]]
    _require(
        syntax == f"regression/dependent {dep}/method=enter {' '.join(predictors)}.",
        "回归语法、模型或变量不符",
    )
    aliases = results._aliases(metadata)
    dep_note = {
        prefix + label
        for label, names in aliases.items()
        if names == {dep}
        for prefix in ("dependent variable: ", "因变量：")
    }
    entered, summary, anova, coefficients = tables
    model = stat_checks._model(entered, {"variables entered/removed", "输入/除去的变量"}, dep_note)
    columns = _only(model, "dimension", "column")
    _require(len(columns) == 3, "输入变量表结构异常")
    entered_text = _text(_label(_only(columns[0], "cell")))
    # ENTER lists in IBM notes can differ from coefficient order. Require the same unique variables.
    labels = entered_text.split(", ")
    _require(
        len(labels) == len(predictors)
        and all(len(aliases.get(label, ())) == 1 for label in labels)
        and set().union(*(aliases[label] for label in labels)) == set(predictors),
        "输入变量不符",
    )
    stat_checks._check_method(model, {entered_text})
    pred_note = {prefix + entered_text for prefix in ("predictors: (constant), ", "预测变量：(常量), ")}
    model = stat_checks._model(summary, {"model summary", "模型摘要"})
    _check_columns(
        _only(model, "dimension", "column"), stat_checks._SUMMARY, fit["model"], {"r": pred_note}
    )
    stat_checks._check_anova(stat_checks._model(anova, {"anova"}, dep_note), fit["anova"], pred_note)
    model = stat_checks._model(coefficients, {"coefficients", "系数"}, dep_note)
    rows = _only(model, "dimension", "row")
    _require(
        _text(_label(rows)) in {"variables", "变量"} and len(rows) == len(predictors) + 1,
        "系数表变量结构异常",
    )
    terms = fit["coefficients"]
    for i, (row, term) in enumerate(zip(rows, [terms["intercept"], *terms["predictors"]], strict=True)):
        _require(row.tag == "category", "系数行结构异常")
        if i == 0:
            _require(
                "varName" not in row.attrib and _text(_label(row)) in {"(constant)", "(常量)"},
                "缺少截距",
            )
        else:
            _require(oxml._variable(row, aliases) == predictors[i - 1], "系数表自变量或顺序不符")
        cols = _only(row, "dimension", "column")
        _require(
            len(cols) == (4 if i else 3)
            and cols[0].tag == "group"
            and _text(_label(cols[0])) in {"unstandardized coefficients", "未标准化系数"},
            "系数列异常",
        )
        _check_columns(
            cols[0], ({"b"}, {"std. error", "标准错误"}), dict(b=term["b"], std_error=term["std_error"])
        )
        if i:
            _require(
                cols[1].tag == "group"
                and _text(_label(cols[1])) in {"standardized coefficients", "标准化系数"},
                "缺少标准化系数",
            )
            _check_columns(cols[1], ({"beta"},), dict(beta=term["beta"]))
        _check_columns(cols[-2:], ({"t"}, stat_checks._SIG), dict(t=term["t"], p=term["p"]))
    return tables


def _check_anova(table, report, aliases):
    _expect(table, "pivotTable", "anova")
    layer = _only(_only(table, "dimension", "layer"), "category")
    _variable(layer, report["params"]["variable"], aliases)
    rows = _only(layer, "dimension", "row")
    _require(len(rows) == 3, "ANOVA 行数异常")
    labels = (("between groups", "组间"), ("within groups", "组内"), ("total", "总计"))
    for row, names, key in zip(rows, labels, ("between", "within", "total"), strict=True):
        _expect(row, "category", *names)
        values = report["statistics"][key]
        _check_columns(_columns(row), stat_checks._ANOVA[: len(values)], values)


def _check_pearson(table, report, aliases):
    _expect(table, "pivotTable", "correlations", "相关性")
    variables = _only(table, "dimension", "row")
    names = [report["params"][k] for k in ("x", "y")]
    s = report["statistics"]
    _require(len(variables) == 2, "需要两个相关变量")
    for i, row in enumerate(variables):
        _variable(row, names[i], aliases)
        rows = _only(row, "dimension", "row")
        _require(len(rows) == 3, "相关矩阵统计行不符")
        for stat, key, labels in zip(
            rows,
            ("r", "p", "n"),
            ({"pearson correlation", "皮尔逊相关性"}, _TWO_SIDED, _N),
            strict=True,
        ):
            _expect(stat, "category", *labels)
            cols = _columns(stat)
            indices = [1 - i] if key == "p" else [0, 1]
            _require(len(cols) == len(indices), "相关矩阵列数不符")
            for col, j in zip(cols, indices, strict=True):
                _variable(col, names[j], aliases)
                cell = _only(col, "cell")
                if key == "n":
                    count = s["n_by_variable"][names[i]] if i == j else report["n"]
                    _check_value(cell, count, key, None)
                    continue
                if i == j:
                    _check_value(cell, 1, key, None)
                    continue
                if key == "r" and s["p"] < 0.05:
                    level, marker = ("0.01", "**") if s["p"] < 0.01 else ("0.05", "*")
                    note = _only(cell, "footnote")
                    _require(
                        len(note) == 2 and not any(len(child) for child in note), "相关性脚注结构异常"
                    )
                    _expect(note[0], "marker", marker)
                    _expect(
                        note[1],
                        "note",
                        f"correlation is significant at the {level} level (2-tailed).",
                        f"在 {level} 级别（双尾），相关性显著。",
                    )
                    cell = copy(cell)
                    del cell[:]
                _check_value(cell, s[key], key, None)


def _check_chi(tables, report, variables):
    summary, cross, tests = tables
    p, s = report["params"], report["statistics"]
    row, column = (variables[p[k].casefold()] for k in ("row", "column"))
    pair = " * ".join(v["label"] or v["name"] for v in (row, column))
    crosstabs._summary(summary, pair, report["n"], report["total"])
    _require(_label(cross) in {f"{pair} Crosstabulation", f"{pair} 交叉表"}, "交叉表变量不符")
    layer = _only(_only(cross, "dimension", "layer"), "category")
    _expect(layer, "category", "count", "计数")
    row_labels, col_labels = (
        {item["value"]: item["label"] for item in v["values"]} for v in (row, column)
    )
    rows = crosstabs._axis(layer, "row", row, s["row_values"], row_labels)
    totals = [sum(col) for col in zip(*s["counts"], strict=True)]
    for node, counts in zip(rows, [*s["counts"], totals], strict=True):
        cols = crosstabs._axis(node, "column", column, s["column_values"], col_labels)
        for col, count in zip(cols, [*counts, sum(counts)], strict=True):
            crosstabs._check_cell(col, count)
    _expect(tests, "pivotTable", "chi-square tests", "卡方检验")
    rows = _only(tests, "dimension", "row")
    _require(len(rows) == 4, "仅核验标准四行卡方表，不含 2×2 的额外检验")
    pearson = _only(_expect(rows[0], "group", "a"), "category")
    ratio = _only(_expect(rows[1], "group", "b"), "category")
    _expect(pearson, "category", "pearson chi-square", "皮尔逊卡方")
    _expect(ratio, "category", "likelihood ratio", "似然比")
    _expect(rows[2], "category", "linear-by-linear association", "线性关联")
    _expect(rows[3], "category", "n of valid cases", "有效个案数")
    names = (
        {"value", "值"},
        {"df", "自由度"},
        {"asymptotic significance (2-sided)", "渐进显著性（双侧）"},
    )
    low = s["expected_below_5"]
    percent = f"{100 * low / (len(s['row_values']) * len(s['column_values'])):.1f}".removeprefix("0")
    minimum = f"{s['minimum_expected']:.2f}".removeprefix("0")
    footnotes = {
        f"{low} cells ({percent}%) have expected count less than 5. the minimum expected count is {minimum}.",
        f"{low} 个单元格 ({percent}%) 的期望计数小于 5。最小期望计数为 {minimum}。",
    }
    _check_columns(
        _columns(pearson),
        names,
        dict(value=s["chi_square"], df=s["df"], p=s["p"]),
        {"value": footnotes},
    )
    _check_columns(_columns(ratio), names, s["likelihood_ratio"])
    _check_columns(_columns(rows[2]), names, s["linear_by_linear"])
    _check_columns(_columns(rows[3]), names[:1], dict(n=report["n"]))


def _verify(xml, metadata, report):
    method = report["method"]
    variables = {v["name"].casefold(): v for v in metadata["variables"]}
    aliases = results._aliases(metadata)
    if method == "regression":
        tables = _verify_regression(xml, metadata, report)
    else:
        tables = _tables(xml, report)
        if method == "anova":
            _check_anova(tables[0], report, aliases)
            report["unverified"].append("group_descriptives_not_in_oxml")
        elif method == "pearson":
            _check_pearson(tables[0], report, aliases)
        elif method == "chi-square":
            _check_chi(tables, report, variables)
        else:
            if method == "one-sample-t":
                _check_single(tables, report, aliases)
            elif method == "paired-t":
                _check_paired(tables, report, aliases)
            else:
                _check_independent(tables, report, aliases, variables)
            effect_sizes.verify(tables, report, aliases)
        # The first two chi-square tables use crosstabs' per-column count and pct checks.
        for table in tables[-1:] if method == "chi-square" else tables:
            check_numeric_cells(table)
    return dict(
        tables=len(tables),
        subtypes=[t.get("subType") for t in tables],
        cells=sum(1 for table in tables for _ in table.iter("cell")),
    )


def analyze(
    sav: Path, method: str, params: dict, xml: Path | None = None, spv: Path | None = None
) -> dict:
    """Recompute from SAV. Only a matched OMS export establishes validated=True."""
    names = _variables(method, params)
    if spv is not None and xml is None:
        raise AppError(2, "核对 SPV 需要对应的 OXML")
    sources = [p for p in (sav, xml, spv) if p is not None]
    hashes = [digest(p) for p in sources]
    metadata, sample = stat_checks._sample(sav, names)
    columns = np.asarray(list(sample.values()), dtype=float)
    valid = np.isfinite(columns)
    complete = np.all(valid, axis=0)
    if method == "independent-t":
        complete &= np.isin(columns[1], params["groups"])
    n = int(complete.sum())
    if n < 2:
        raise AppError(2, "有效个案不足 2")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            statistics = _calculate(method, params, columns[:, complete])
            if _PROCEDURE[method] == "t-test":
                statistics["effect_sizes"] = effect_sizes.calculate(method, statistics)
            if method == "pearson":
                # CORRELATIONS uses each variable's own cases on the diagonal only.
                statistics["n_by_variable"] = dict(zip(names, valid.sum(axis=1).tolist(), strict=True))
            json.dumps(statistics, allow_nan=False)
    except (ArithmeticError, ValueError, np.linalg.LinAlgError) as exc:
        raise AppError(5, "推断数值超出可核验范围") from exc
    unverified = ["sav_filter", "sav_split", "source_identity", "rendering"]
    if "effect_sizes" in statistics:
        unverified.extend(effect_sizes.unverified(statistics["effect_sizes"]))
    report = dict(
        method=method,
        procedure=_PROCEDURE[method],
        params=params,
        total=metadata["rows"],
        missing="pairwise" if method == "pearson" else "listwise",
        n=n,
        excluded=metadata["rows"] - n,
        statistics=statistics,
        validated=False,
        oxml_checked=None,
        spv_tables_verified=False,
        unverified=unverified,
    )
    if xml is None:
        unverified.append("oxml")
    else:
        report["oxml_checked"] = _verify(xml, metadata, report)
        report["validated"] = True
    if spv is None:
        unverified.append("spv")
    else:
        report["spv_checked"] = compare_tables(xml, spv, report["procedure"])
        report["spv_tables_verified"] = True
        unverified.append("spv_formatting_and_annotations")
    _require(hashes == [digest(p) for p in sources], "核验期间输入文件已改变")
    return report
