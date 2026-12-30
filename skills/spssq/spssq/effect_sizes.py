"""Recompute the default SPSS 27 T-TEST effect sizes and check their OMS tables."""

import math
from decimal import Decimal

from scipy import optimize, special, stats

from .oxml import _label, _number, _only, _require, _variable
from .oxml_cells import check_cell, check_visible
from .results import _text
from .stat_checks import _check_value

_TITLES = {
    "one-sample-t": ("One-Sample Effect Sizes", "单样本效应大小"),
    "paired-t": ("Paired Samples Effect Sizes", "配对样本效应大小"),
    "independent-t": ("Independent Samples Effect Sizes", "独立样本效应大小"),
}
_ROWS = {
    "cohens_d": ("Cohen's d", "Cohen d"),
    "hedges_correction": ("Hedges' correction", "Hedges 修正"),
    "glass_delta": ("Glass's delta", "Glass Delta"),
}


def _interval(estimate, scale, df):
    # At a fixed observation the noncentral t CDF decreases with its noncentrality.
    # Solve for positive observations and reflect to keep sign reversals symmetric.
    t = abs(estimate) / scale
    radius = 4 * math.hypot(1, t / math.sqrt(df))
    if not math.isfinite(t + radius):
        return None

    def residual(nc, probability):
        return stats.nct.cdf(t, df, nc) - probability

    limits = []
    for probability in (0.975, 0.025):
        try:
            root = optimize.brentq(
                residual, max(-4, t - radius), t + radius, args=(probability,), xtol=1e-14
            )
            if not math.isclose(residual(root, probability), 0, abs_tol=1e-10):
                return None
        except (ArithmeticError, RuntimeError, ValueError):
            # Extreme contrasts can exceed the range of the noncentral t implementation.
            return None
        limits.append(root * scale)
    if not limits[0] < limits[1]:
        return None
    return [-limits[1], -limits[0]] if estimate < 0 else limits


def _effect(difference, sd, scale, df):
    if sd <= 0 or not math.isfinite(sd):
        return None
    estimate = difference / sd
    if not math.isfinite(estimate) or (difference != 0 and estimate == 0):
        return None
    return dict(standardizer=float(sd), estimate=estimate, ci95=_interval(estimate, scale, df))


def calculate(method: str, statistics: dict) -> dict:
    """Use only the SAV-derived sample summaries and compensated mean contrast."""
    if method == "independent-t":
        first, control = statistics["groups"]
        n1, n2 = first["n"], control["n"]
        df = n1 + n2 - 2
        scale = math.sqrt(1 / n1 + 1 / n2)
        difference = statistics["equal_variances"]["difference"]
        # Form the pooled SD without squaring the measurement unit.
        sd = math.hypot(
            first["stddev"] * math.sqrt((n1 - 1) / df),
            control["stddev"] * math.sqrt((n2 - 1) / df),
        )
    elif method in {"one-sample-t", "paired-t"}:
        sample = statistics["sample"]
        df = sample["n"] - 1
        scale = 1 / math.sqrt(sample["n"])
        difference, sd = statistics["difference"], sample["stddev"]
    else:
        raise ValueError(f"Unknown T-TEST method: {method}")

    cohen = _effect(difference, sd, scale, df)
    hedges = None
    # IBM uses 2(n-1) for paired J only. The interval still uses the paired t df.
    nu = 2 * df if method == "paired-t" else df
    if cohen is not None and nu > 1:
        # J(nu) = Gamma(nu/2) / (sqrt(nu/2) * Gamma((nu-1)/2)).
        j = float(special.poch((nu - 1) / 2, 0.5)) / math.sqrt(nu / 2)
        if j > 0 and math.isfinite(sd / j):
            limits = cohen["ci95"]
            hedges = dict(
                standardizer=sd / j,
                estimate=cohen["estimate"] * j,
                ci95=None if limits is None else [limit * j for limit in limits],
            )
    effects = dict(cohens_d=cohen, hedges_correction=hedges)
    if method == "independent-t":
        effects["glass_delta"] = _effect(difference, control["stddev"], scale, n2 - 1)
    return effects


def unverified(effects: dict) -> list[str]:
    """Keep a usable SAV-only t result when a denominator or interval is undefined."""
    missing = []
    for key, row in effects.items():
        if row is None:
            missing.append(f"effect_sizes.{key}")
        elif row["ci95"] is None:
            missing.append(f"effect_sizes.{key}.ci95")
    return missing


def _footnote(method, zh):
    en_sd, zh_sd = {
        "one-sample-t": ("sample standard deviation", "样本标准差"),
        "paired-t": ("sample standard deviation of the mean difference", "平均值差值样本标准差"),
        "independent-t": ("pooled standard deviation", "汇聚标准差"),
    }[method]
    if zh:
        text = (
            f"估算效应大小时使用的分母。 Cohen d 使用{zh_sd}。 Hedges 修正使用{zh_sd}，加上修正因子。"
        )
        if method == "independent-t":
            text += " Glass Delta 使用控制组的样本标准差。"
    else:
        text = (
            f"The denominator used in estimating the effect sizes. Cohen's d uses the {en_sd}. "
            f"Hedges' correction uses the {en_sd}, plus a correction factor."
        )
        if method == "independent-t":
            text += " Glass's delta uses the sample standard deviation of the control group."
    return text


def _expect(node, tag, label):
    _require(node.tag == tag and _label(node) == label, f"效应量 {tag} 标签或顺序不符，预期 {label}")


def _check_interval(group, limits, key, zh):
    _expect(group, "group", "95% 置信区间" if zh else "95% Confidence Interval")
    _require(len(group) == 2, "效应量置信区间列数不符")
    # IBM 27 reference endpoints differ from full-precision inversion by up to
    # 1.03e-7 of the span. This tolerance applies only to the raw endpoints.
    tolerance = 2e-7 * (limits[1] - limits[0])
    names = ("下限", "上限") if zh else ("Lower", "Upper")
    for col, name, limit in zip(group, names, limits, strict=True):
        _expect(col, "category", name)
        cell = _only(col, "cell")
        check_cell(cell, "number")
        _require(cell.get("decimals") == "3", "效应量置信区间显示精度异常")
        raw = float(_number(cell))
        _check_value(cell, raw, f"{key}.{name}", None)
        _require(
            math.isclose(raw, limit, rel_tol=1e-12, abs_tol=tolerance)
            and abs(Decimal(_label(cell)) - Decimal(str(limit))) <= Decimal("0.0005"),
            f"{key} 置信区间 {name} 与 SAV 不符",
        )


def _check_row(row, key, effect, method, zh, sd_digits):
    _expect(row, "category", _ROWS[key][zh])
    cols = _only(row, "dimension", "column")
    _expect(cols, "dimension", "统计" if zh else "Statistics")
    _require(len(cols) == 3, "效应量列数不符")
    standardizer, point, interval = cols
    _expect(standardizer, "category", "标准化量" if zh else "Standardizer")
    _require(len(standardizer) == 2 and standardizer[0].tag == "footnote", "效应量分母脚注结构异常")
    note = _only(standardizer[0], "note")
    _require(
        not len(note) and _text(_label(note).replace(r"\n", " ")) == _text(_footnote(method, zh)),
        "效应量分母脚注与检验方法不符",
    )
    _expect(point, "category", "点估算" if zh else "Point Estimate")
    for cell, field, digits in (
        (standardizer[1], "standardizer", sd_digits),
        (_only(point, "cell"), "estimate", "3"),
    ):
        check_cell(cell, "number")
        _require(cell.get("decimals") == digits, f"{key}.{field} 显示精度异常")
        _check_value(cell, effect[field], f"{key}.{field}", None)
    _check_interval(interval, effect["ci95"], key, zh)


def verify(tables, report: dict, aliases: dict) -> None:
    """Check the last table against SAV effects and the already checked T-TEST labels."""
    method, params = report["method"], report["params"]
    effects = report["statistics"]["effect_sizes"]
    missing = unverified(effects)
    _require(not missing, f"效应量缺少可核验结果 {', '.join(missing)}")
    summary, table = tables[0], tables[-1]
    en, cn = _TITLES[method]
    zh = _label(table) == cn
    _expect(table, "pivotTable", cn if zh else en)
    _require(table.get("subType") == en.replace("-", " "), "效应量表类型不符")
    rows = _only(table, "dimension", "row")
    group = _only(rows, "group")
    variables = _only(summary, "dimension", "row")
    if method == "paired-t":
        _expect(rows, "dimension", "配对" if zh else "Pairs")
        _expect(group, "group", "配对 1" if zh else "Pair 1")
        group = _only(group, "group")
        pair = _only(variables, "group")
        _require(len(pair) == 2, "效应量配对变量数量不符")
        _expect(group, "group", f"{_label(pair[0])} - {_label(pair[1])}")
        sd_table = tables[-2]
    else:
        _expect(rows, "dimension", "变量" if zh else "Variables")
        _require(
            group.get("variable") == "true"
            and _variable(group, aliases) == params["variable"].casefold()
            and _label(group) == _label(_only(variables, "category")),
            "效应量变量或标签不符",
        )
        sd_table = summary
    for node in table.iter():
        check_visible(node)
        if node is not group or method == "paired-t":
            _require(
                "varName" not in node.attrib and "variable" not in node.attrib, "效应量变量标记异常"
            )
    # The unstandardized denominator follows the SD's display precision.
    label = "标准差" if zh else "Std. Deviation"
    sd = sd_table.find(f".//category[@text='{label}']/cell")
    _require(sd is not None and sd.get("decimals"), "效应量表缺少对应的标准差精度")
    keys = list(_ROWS) if method == "independent-t" else ["cohens_d", "hedges_correction"]
    _require(len(group) == len(keys), "效应量行数不符")
    for row, key in zip(group, keys, strict=True):
        _check_row(row, key, effects[key], method, zh, sd.get("decimals"))
