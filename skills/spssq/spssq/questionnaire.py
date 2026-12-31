"""Listwise questionnaire statistics computed from SAV, independently of IBM output."""

import json
import math
import re
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from xml.etree.ElementTree import Element

import numpy as np
from scipy.stats import chi2, t

from . import data, oxml, results
from .errors import AppError
from .oxml import _label, _number, _only, _require
from .oxml_cells import check_numeric_cells, check_visible
from .pivot_check import compare_tables
from .results import _text
from .stat_checks import (
    _PEARSON_MIN_GAP,
    _check_columns,
    _check_value,
    _integer_units,
    _pearson_terms,
    _sample,
)
from .workflow import digest

_PROCEDURE = {"reliability": "reliability", "correlations": "correlations", "factor": "factor analysis"}
METHODS = tuple(_PROCEDURE)


def _scale_scores(x, delta, keep):
    terms = delta[:, keep]
    sums = terms.sum(axis=1)
    if abs(sums).max() > 8 * terms.shape[1] * math.ulp(1.0) * abs(terms).max():
        return sums

    # Revisit the original entries before any per-item subtraction rounds.
    rows = x[:, keep]
    baseline = tuple(-rows[0])
    sums = np.fromiter((math.fsum((*row, *baseline)) for row in rows), float, count=len(rows))
    if sums.any():
        # Decimal scores can have identical totals but different binary rounding.
        # Require exact equality of the round-trip decimals, even for a tiny item.
        def decimal_total(row):
            return sum(Fraction(str(float(v))) for v in row)

        first = decimal_total(rows[0])
        if all(decimal_total(row) == first for row in rows[1:]):
            sums[:] = 0
    return sums


def _reliability(x, origin, r, names):
    k = len(names)
    delta = x - origin
    total = _scale_scores(x, delta, slice(None))
    variance = total.var(ddof=1)
    variances = delta.var(axis=0, ddof=1)
    if variance <= 0 or r.sum() <= k * np.finfo(float).eps:
        raise AppError(2, "总分或标准化总分方差为零，无法计算信度")
    # The inverse correlation diagonal gives the SMC of each item on all other items.
    smc = 1 - 1 / np.linalg.inv(r).diagonal() if np.linalg.cond(r) < 1e12 else None
    # Keep exact column totals until the deleted item is excluded. A rounded
    # mean of the shifted scores may have lost the entire remaining mean.
    sums = []
    for column in x.T:
        values, unit = _integer_units(column)
        sums.append(Fraction(sum(values), unit))
    grand = sum(sums)
    items = {}
    for i, name in enumerate(names):
        # Subtracting a dominant item from the total can erase all remaining
        # scores. The same cancellation occurs for the sum of item variances.
        keep = np.arange(k) != i
        rest = _scale_scores(x, delta, keep)
        var = rest.var(ddof=1)
        corrected = None
        if var > 0:
            corrected = _pearson_terms(x[:, i], rest, np.corrcoef(delta[:, i], rest)[0, 1])[0]
        items[name] = dict(
            mean_if_deleted=float((grand - sums[i]) / len(x)),
            variance_if_deleted=float(var),
            corrected_item_total=corrected,
            squared_multiple_correlation=float(smc[i]) if smc is not None else None,
            alpha_if_deleted=(
                float((k - 1) / (k - 2) * (1 - variances[keep].sum() / var))
                if k > 2 and var > 0
                else None
            ),
        )
    return dict(
        alpha=float(k / (k - 1) * (1 - variances.sum() / variance)),
        standardized_alpha=float(k / (k - 1) * (1 - k / r.sum())),
        n_items=k,
        items=items,
    )


def _probabilities(r, residuals, n):
    # Pearson's two-sided test. The diagonal has no significance test.
    p = np.zeros_like(r)
    mask = ~np.eye(len(r), dtype=bool)
    magnitude = np.abs(r[mask])
    if np.any(1 - magnitude <= _PEARSON_MIN_GAP):
        raise AppError(2, "完全或近乎完全相关，无法可靠核验 Pearson 显著性")
    statistic = magnitude * np.sqrt((n - 2) / residuals[mask])
    p[mask] = 2 * t.sf(statistic, n - 2)
    if np.any(p[mask] <= 0):
        raise AppError(5, "Pearson 双侧显著性下溢")
    rows = p.tolist()
    for i, row in enumerate(rows):
        row[i] = None
    return rows


def _varimax(loadings):
    """Kaiser normalization and exact maximization for each pair of axes in turn."""
    norms = np.linalg.norm(loadings, axis=1, keepdims=True)
    # Normalizing a row of eigensolver noise gives it the weight of a full item.
    noise = 8 * len(loadings) * math.ulp(1.0) * norms.max()
    normalized = loadings / np.where(norms > noise, norms, 1)
    k = loadings.shape[1]
    rotation = np.eye(k)
    for iteration in range(1, 101):
        largest = 0.0
        for i, j in combinations(range(k), 2):
            pair = rotation[:, [i, j]]
            u, v = (normalized @ pair).T
            a, b = u**2 - v**2, 2 * u * v
            a -= a.mean()
            b -= b.mean()
            sine, cosine = 2 * (a @ b), a @ a - b @ b
            if math.hypot(sine, cosine) < 1e-14:
                continue
            angle = math.atan2(sine, cosine) / 4
            c, s = math.cos(angle), math.sin(angle)
            rotation[:, [i, j]] = pair @ [[c, -s], [s, c]]
            largest = max(largest, abs(angle))
        if largest < 1e-9:
            # Fix indeterminate column order and sign for reproducible reporting.
            order = np.argsort(-np.sum((loadings @ rotation) ** 2, axis=0))
            rotation = rotation[:, order]
            return rotation * _signs(loadings @ rotation), iteration
    raise AppError(5, "Varimax 旋转 100 次仍未收敛")


def _signs(matrix):
    peaks = np.argmax(np.abs(matrix), axis=0)
    return np.sign(matrix[peaks, np.arange(matrix.shape[1])])


def _factor(r, n, params):
    p = len(r)
    values, vectors = np.linalg.eigh(r)
    if n <= p or values[0] <= 1e-12 * values[-1]:
        raise AppError(2, "相关矩阵奇异或接近奇异，请检查完整个案数和题项共线性")
    values, vectors = values[::-1], vectors[:, ::-1]
    inv = np.linalg.inv(r)
    partial = -inv / np.sqrt(np.outer(inv.diagonal(), inv.diagonal()))
    squared = r**2
    np.fill_diagonal(squared, 0)
    np.fill_diagonal(partial, 0)
    numerator = squared.sum(axis=0)
    denominator = numerator + (partial**2).sum(axis=0)
    # With orthogonal items both KMO sums consist only of dot-product roundoff.
    noise = (p - 1) * (8 * np.finfo(float).eps) ** 2
    if np.all(numerator <= noise):
        raise AppError(2, "题项互不相关，KMO 无定义")
    statistic = -(n - 1 - (2 * p + 5) / 6) * np.linalg.slogdet(r)[1]
    df = p * (p - 1) // 2
    probability = float(chi2.sf(statistic, df))
    if probability == 0:
        raise AppError(5, "Bartlett 检验显著性下溢")
    # Eigensolver roundoff at the Kaiser boundary depends on the column order.
    tolerance = 8 * p * np.finfo(float).eps * values[0]
    k = params.get("factors", int(np.count_nonzero(values > 1 + tolerance)))
    if type(k) is not int or not 1 <= k <= p:
        raise AppError(2, f"factors 应为 1 到 {p} 的整数")
    rotation = params.get("rotation", "varimax")
    if rotation not in ("varimax", "none"):
        raise AppError(2, "rotation 应为 varimax 或 none")
    loadings = vectors[:, :k] * np.sqrt(values[:k])
    # An isolated item belongs only to the eigenspace of eigenvalue one.
    isolated = (r == 0).sum(axis=1) == p - 1
    loadings[isolated[:, None] & (abs(values[:k] - 1) > tolerance)] = 0
    loadings *= _signs(loadings)
    result = dict(
        kmo=float(numerator.sum() / denominator.sum()),
        kmo_per_item=[
            float(a / b) if a > noise else None for a, b in zip(numerator, denominator, strict=True)
        ],
        bartlett=dict(chi_square=float(statistic), df=df, p=probability),
        extraction="pca",
        factors=k,
        eigenvalues=values.tolist(),
        variance_percent=(100 * values / p).tolist(),
        cumulative_percent=(100 * values.cumsum() / p).tolist(),
        loadings=loadings.tolist(),
        communalities=(loadings**2).sum(axis=1).tolist(),
        rotation="none" if k == 1 else rotation,
    )
    if result["rotation"] == "varimax":
        matrix, iterations = _varimax(loadings)
        rotated = loadings @ matrix
        ss = (rotated**2).sum(axis=0)
        result.update(
            rotation_matrix=matrix.tolist(),
            rotation_iterations=iterations,
            rotated_loadings=rotated.tolist(),
            rotated_ss_loadings=ss.tolist(),
            rotated_variance_percent=(100 * ss / p).tolist(),
            rotated_cumulative_percent=(100 * ss.cumsum() / p).tolist(),
        )
    return result


_TABLES = {
    "reliability": (
        ("Case Processing Summary", "个案处理摘要"),
        ("Reliability Statistics", "可靠性统计"),
        ("Inter Item Correlation Matrix", "项间相关性矩阵"),
        ("Item Total Statistics", "项总计统计"),
    ),
    "correlations": (("Correlations", "相关性"),),
    "factor": (
        ("KMO and Bartlett Test", "KMO 和巴特利特检验"),
        ("Communalities", "公因子方差"),
        ("Total Variance Explained", "总方差解释"),
        ("Factor Matrix", "成分矩阵"),
        ("Rotated Factor Matrix", "旋转后的成分矩阵"),
        ("Factor Transformation Matrix", "成分转换矩阵"),
    ),
}
_TITLES = {
    "Inter Item Correlation Matrix": "Inter-Item Correlation Matrix",
    "Item Total Statistics": "Item-Total Statistics",
    "KMO and Bartlett Test": "KMO and Bartlett's Test",
    "Factor Matrix": "Component Matrix",
    "Rotated Factor Matrix": "Rotated Component Matrix",
    "Factor Transformation Matrix": "Component Transformation Matrix",
}


def _notes(notes, report):
    _require(notes.tag == "pivotTable" and notes.get("subType") == "Notes", "缺少过程备注")
    oxml._notes(notes, report["total"])

    def entry(*labels):
        found = [row for row in notes.iter("category") if _text(_label(row)) in labels]
        _require(len(found) == 1, f"缺失或重复的备注 {labels[0]}")
        return _text(_label(_only(found[0], "cell")))

    entry("filter", "过滤器")
    entry("weight", "权重")
    entry("split file", "拆分文件")
    entry("n of rows in working data file", "工作数据文件中的行数")
    method = report["method"]
    cases = {
        "reliability": {
            "statistics are based on all cases with valid data for all variables in the procedure.",
            "统计基于所有那些对于过程中的所有变量都具有有效数据的个案。",
        },
        "correlations": {
            "statistics are based on cases with no missing data for any variable used.",
            "统计基于那些对于任何所用变量都不具有缺失数据的个案。",
        },
        "factor": {
            "listwise: statistics are based on cases with no missing values for any variable used.",
            "listwise：统计基于那些对于任何所用变量都不具有缺失值的个案。",
        },
    }
    missing = entry("definition of missing", "对缺失的定义")
    if method == "factor":
        missing = missing.removeprefix("missing=exclude: ").removeprefix("missing=exclude：")
    _require(
        missing
        in {"user-defined missing values are treated as missing.", "将用户定义的缺失值视为缺失。"}
        and entry("cases used", "使用的个案数") in cases[method],
        "缺失值处理与整行排除不符",
    )
    names = " ".join(report["params"]["variables"]).casefold()
    options = {
        "reliability": "/scale('all')=all/model=alpha/statistics=corr/summary=total.",
        "correlations": "/print=twotail nosig/missing=listwise.",
        "factor": "/missing=listwise/print=initial extraction rotation kmo/criteria=factors(2) "
        "iterate(100)/extraction=pc/rotation=varimax/method=correlation.",
    }
    syntax = re.sub(r"\s*([/=])\s*", r"\1", entry("syntax", "语法"))
    _require(
        syntax == f"{method} variables={names}{options[method]}", "仅支持问卷示例语法和指定的变量顺序"
    )


def _variables(axis, names, aliases):
    _require(len(axis) == len(names), "题项数不符")
    for node, name in zip(axis, names, strict=True):
        _require(
            node.tag == "category" and oxml._variable(node, aliases) == name.casefold(),
            f"题项 {name} 或顺序不符",
        )
    return axis


def _dimension(table, axis="row"):
    dimensions = [node for node in table if node.tag == "dimension"]
    _require(len(dimensions) == 1 and dimensions[0].get("axis") == axis, f"{_label(table)} 维度异常")
    _require(all(node.tag in {"footnote", "caption", "dimension"} for node in table), "有额外的表元素")
    return dimensions[0]


def _verify_reliability(tables, report, aliases):
    cases, reliability, correlations, items = tables
    stats = report["statistics"]
    names = report["params"]["variables"]
    group = _only(_dimension(cases), "group")
    _require(len(group) == 3 and _text(_label(group)) in {"cases", "个案"}, "个案处理摘要结构异常")
    for row, labels, key in zip(
        group,
        ({"valid", "有效"}, {"excluded", "排除"}, {"total", "总计"}),
        ("n", "excluded", "total"),
        strict=True,
    ):
        _require(row.tag == "category" and _text(_label(row)) in labels, "个案状态不符")
        _check_columns(
            _dimension(row, "column"),
            ({"n", "个案数"}, {"%"}),
            {key: report[key], "percent": report[key] * 100 / report["total"]},
        )
    _check_columns(
        _dimension(reliability, "column"),
        (
            {"cronbach's alpha", "克隆巴赫 alpha"},
            {"cronbach's alpha based on standardized items", "基于标准化项的克隆巴赫 alpha"},
            {"n of items", "项数"},
        ),
        {key: stats[key] for key in ("alpha", "standardized_alpha", "n_items")},
    )
    rows = _variables(_dimension(correlations), names, aliases)
    for i, row in enumerate(rows):
        cells = _variables(_only(row, "dimension", "column"), names, aliases)
        for j, cell in enumerate(cells):
            _check_value(
                _only(cell, "cell"), stats["correlations"][i][j], f"{names[i]}/{names[j]}", None
            )
    labels = (
        {"scale mean if item deleted", "删除项后的标度平均值"},
        {"scale variance if item deleted", "删除项后的标度方差"},
        {"corrected item-total correlation", "修正后的项与总计相关性"},
        {"squared multiple correlation", "平方多重相关性"},
        {"cronbach's alpha if item deleted", "删除项后的克隆巴赫 alpha"},
    )
    for row, name in zip(_variables(_dimension(items), names, aliases), names, strict=True):
        values = stats["items"][name]
        _require(None not in values.values(), "删题统计存在无定义值，无法逐项核对")
        _check_columns(_only(row, "dimension", "column"), labels, values)


def _verify_correlations(tables, report, aliases):
    (table,) = tables
    n = report["n"]
    names = report["params"]["variables"]
    stats = report["statistics"]
    _require(
        len(table) == 2
        and table[0].tag == "footnote"
        and _text(_label(_only(table[0], "note"))) in {f"listwise n={n}", f"成列 n={n}"},
        "成列 N 不符",
    )
    for i, row in enumerate(_variables(_dimension(table), names, aliases)):
        details = _only(row, "dimension", "row")
        _require(
            len(details) == 2
            and all(x.tag == "category" for x in details)
            and _text(_label(details[0])) in {"pearson correlation", "皮尔逊相关性"}
            and _text(_label(details[1])) in {"sig. (2-tailed)", "显著性 （双尾）"},
            "相关统计类型异常",
        )
        coefficients = _variables(_only(details[0], "dimension", "column"), names, aliases)
        tests = _variables(
            _only(details[1], "dimension", "column"), names[:i] + names[i + 1 :], aliases
        )
        for j, col in enumerate(coefficients):
            cell = _only(col, "cell")
            p = stats["p_values"][i][j]
            if i != j:
                _check_value(_only(tests[j if j < i else j - 1], "cell"), p, "p", None)
            if p is not None and p < 0.05:
                level, stars = ("0.01", "**") if p < 0.01 else ("0.05", "*")
                note = _only(cell, "footnote")
                _require(
                    len(note) == 2
                    and note[0].tag == "marker"
                    and _label(note[0]) == stars
                    and note[1].tag == "note"
                    and _text(_label(note[1]))
                    in {
                        f"correlation is significant at the {level} level (2-tailed).",
                        f"在 {level} 级别（双尾），相关性显著。",
                    },
                    "显著性标记或脚注不符",
                )
                cell = Element("cell", cell.attrib)
            _check_value(cell, stats["correlations"][i][j], f"{names[i]}/{names[j]}", None)


def _components(axis, count):
    _require(len(axis) == count, "成分个数不符")
    for i, node in enumerate(axis, 1):
        _require(
            node.tag == "category" and _number(node) == i and _label(node) == str(i),
            "成分编号或顺序异常",
        )
    return axis


def _variance(table, stats):
    rows = _components(_dimension(table), len(stats["eigenvalues"]))
    labels = ({"total", "总计"}, {"% of variance", "方差百分比"}, {"cumulative %", "累积 %"})
    phase_labels = (
        {"initial eigenvalues", "初始特征值"},
        {"extraction sums of squared loadings", "提取载荷平方和"},
        {"rotation sums of squared loadings", "旋转载荷平方和"},
    )
    for i, row in enumerate(rows):
        phases = _only(row, "dimension", "column")
        _require(len(phases) == (3 if i < stats["factors"] else 1), "方差解释阶段数量不符")
        for j, phase in enumerate(phases):
            _require(
                phase.tag == "category" and _text(_label(phase)) in phase_labels[j], "方差阶段不符"
            )
            keys = (
                ("rotated_ss_loadings", "rotated_variance_percent", "rotated_cumulative_percent")
                if j == 2
                else ("eigenvalues", "variance_percent", "cumulative_percent")
            )
            _check_columns(
                _only(phase, "dimension", "column"), labels, {key: stats[key][i] for key in keys}
            )


def _loadings(table, expected, names, aliases):
    rows = _variables(_dimension(table), names, aliases)
    matrix = np.asarray(expected)
    cells = [_components(_only(row, "dimension", "column"), matrix.shape[1]) for row in rows]
    # Each entire component may be reflected. Never take absolute values cell by cell.
    signs = []
    for j, peak in enumerate(np.argmax(abs(matrix), axis=0)):
        raw = _number(_only(cells[peak][j], "cell"))
        sign = 1 if (raw > 0) == (matrix[peak, j] > 0) else -1
        signs.append(sign)
        for i, row in enumerate(cells):
            _check_value(_only(row[j], "cell"), sign * matrix[i, j], f"{names[i]} 成分 {j + 1}", None)
    return np.asarray(signs)


def _verify_factor(tables, report, aliases):
    kmo, communalities, variance, initial, rotated, transform = tables
    stats = report["statistics"]
    names = report["params"]["variables"]
    k = stats["factors"]
    _require(k == 2 and stats["rotation"] == "varimax", "因子 OXML 核验仅覆盖两个成分的 Varimax 旋转")
    rows = _dimension(kmo)
    _require(
        len(rows) == 2
        and rows[1].tag == "group"
        and _text(_label(rows[1])) in {"bartlett's test of sphericity", "巴特利特球形度检验"},
        "缺少 Bartlett 球形度检验",
    )
    _check_columns(
        rows[:1],
        ({"kaiser-meyer-olkin measure of sampling adequacy.", "kmo 取样适切性量数。"},),
        {"kmo": stats["kmo"]},
    )
    _check_columns(
        rows[1],
        ({"approx. chi-square", "近似卡方"}, {"df", "自由度"}, {"sig.", "显著性"}),
        stats["bartlett"],
    )
    for i, row in enumerate(_variables(_dimension(communalities), names, aliases)):
        _check_columns(
            _only(row, "dimension", "column"),
            ({"initial", "初始"}, {"extraction", "提取"}),
            {"initial": 1.0, "extraction": stats["communalities"][i]},
        )
    _variance(variance, stats)
    before = _loadings(initial, stats["loadings"], names, aliases)
    after = _loadings(rotated, stats["rotated_loadings"], names, aliases)
    expected = before[:, None] * stats["rotation_matrix"] * after
    for i, row in enumerate(_components(_dimension(transform), k)):
        for j, col in enumerate(_components(_only(row, "dimension", "column"), k)):
            _check_value(_only(col, "cell"), expected[i, j], f"成分转换 {i + 1}/{j + 1}", None)
    report["unverified"].extend(["kmo_per_item", "correlations", "rotation_iterations"])


def _verify(xml, spv, metadata, report):
    root = oxml._read(xml)
    command = _only(root, "command")
    method = report["method"]
    _require(command.get("command").casefold() == report["procedure"] and len(command), "问卷过程不符")
    for node in root.iter():
        check_visible(node)
        _require(
            not oxml._alert(node) and not (node.text or "").strip() and not (node.tail or "").strip(),
            "发现警告、错误或额外文本",
        )
        if node.tag in {"caption", "note", "marker"}:
            _require(not len(node) and _label(node).strip(), "表注内容异常")
        elif node.tag == "footnote":
            _require([child.tag for child in node] in (["note"], ["marker", "note"]), "脚注结构异常")
    _notes(command[0], report)
    if method == "reliability":
        _require(
            len(command) == 2
            and command[1].tag == "heading"
            and _text(_label(command[1])) in {"scale: all", "标度：all"},
            "应仅有一个 All 标度",
        )
        tables = list(command[1])
    else:
        tables = command[1:]
    expected = _TABLES[method]
    _require(len(tables) == len(expected), "问卷统计表数量不符")
    for node, (subtype, zh) in zip(tables, expected, strict=True):
        _require(
            node.tag == "pivotTable"
            and node.get("subType") == subtype
            and _label(node) in {_TITLES.get(subtype, subtype), zh},
            f"{subtype} 标题或顺序不符",
        )
        check_numeric_cells(node)
    verifier = {
        "factor": _verify_factor,
        "reliability": _verify_reliability,
        "correlations": _verify_correlations,
    }[method]
    verifier(tables, report, results._aliases(metadata))
    count = sum(1 for table in tables for _ in table.iter("cell"))
    report["oxml_checked"] = dict(tables=len(tables), cells=count)
    report["validated"] = True
    report["unverified"].append("captions_and_annotations")
    if spv is not None:
        report["spv_checked"] = compare_tables(xml, spv, report["procedure"])
        report["spv_tables_verified"] = True
        report["unverified"].append("spv_formatting_and_annotations")


def analyze(
    sav: Path, method: str, params: dict, xml: Path | None = None, spv: Path | None = None
) -> dict:
    """All matrix axes follow params['variables']. Only supplied IBM outputs can be verified."""
    if method not in METHODS or not isinstance(params, dict):
        raise AppError(2, "问卷方法或参数对象无效")
    allowed = {"variables", "factors", "rotation"} if method == "factor" else {"variables"}
    if set(params) - allowed:
        raise AppError(2, f"{method} 不支持参数 {set(params) - allowed}")
    names = params.get("variables")
    data._validate_names(names, "variables")
    if len(names) < 2:
        raise AppError(2, "问卷分析至少需要两项")
    if spv is not None and xml is None:
        raise AppError(2, "核验 SPV 需同时指定 OXML")
    paths = [path for path in (sav, xml, spv) if path is not None]
    hashes = [digest(path) for path in paths]
    metadata, sample = _sample(sav, names)
    x = np.asarray(list(sample.values()), dtype=float).T
    x = x[~np.isnan(x).any(axis=1)]
    n = len(x)
    if n < (3 if method == "correlations" else 2):
        raise AppError(2, "完整个案数不足")
    if np.any(x.max(axis=0) == x.min(axis=0)):
        raise AppError(2, "完整个案中存在零方差题项")
    report = dict(
        method=method,
        procedure=_PROCEDURE[method],
        params=params,
        total=metadata["rows"],
        missing="listwise",
        n=n,
        excluded=metadata["rows"] - n,
        validated=False,
        oxml_checked=None,
        spv_tables_verified=False,
        unverified=["sav_filter", "sav_split", "source_identity", "rendering"],
    )
    try:
        with np.errstate(invalid="raise", divide="raise", over="raise"):
            # Keep complete cases together and fix the reduction order for
            # covariance, deletion statistics and the subsequent eigensolver.
            x = x[np.lexsort(x.T)]
            # Keep the original observations for contrasts lost during centering.
            origin = x[0]
            delta = x - origin
            scaled = delta / abs(delta).max(axis=0)
            r = np.corrcoef(scaled.T)
            r = (r + r.T) / 2
            np.fill_diagonal(r, 1)
            residuals = np.zeros_like(r) if method == "correlations" else None
            for i, j in combinations(range(len(names)), 2):
                coefficient, residual = _pearson_terms(x[:, i], x[:, j], r[i, j])
                r[i, j] = r[j, i] = coefficient
                if residuals is not None:
                    residuals[i, j] = residuals[j, i] = residual
            stats = {"correlations": r.tolist()}
            if method == "reliability":
                with np.errstate(under="raise"):
                    stats.update(_reliability(x, origin, r, names))
            elif method == "correlations":
                stats["p_values"] = _probabilities(r, residuals, n)
            else:
                stats.update(_factor(r, n, params))
            json.dumps(stats, allow_nan=False)
            report["statistics"] = stats
    except (ArithmeticError, ValueError, np.linalg.LinAlgError) as exc:
        raise AppError(5, "问卷统计数值异常或矩阵分解失败") from exc
    if xml is None:
        report["unverified"].append("oxml")
    else:
        _verify(xml, spv, metadata, report)
    if spv is None:
        report["unverified"].append("spv")
    if hashes != [digest(path) for path in paths]:
        raise AppError(5, "问卷核算期间输入文件已改变")
    return report
