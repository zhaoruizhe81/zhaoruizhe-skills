"""Synthetic data for the analysis examples. No real survey responses."""

from pathlib import Path
from random import Random

import pandas as pd
import pyreadstat


def survey():
    rng = Random(270106)
    rows = []
    for i, size in enumerate((6, 12, 11, 9, 13, 9)):
        for _ in range(size):
            group, binary = i // 2 + 1, i % 2 + 1
            x, z = rng.gauss(47, 6), rng.gauss(5, 1.4)
            y = 23 + 0.56 * x + rng.gauss(0, 5)
            score = 6 + 0.7 * x + 1.4 * z + 2 * group + binary + rng.gauss(0, 4)
            a = rng.gauss(0, 1)
            b = rng.gauss(0, 1) + 0.22 * a
            items = [min(5, max(1, round(3 + f + rng.gauss(0, 0.52)))) for f in (a, a, a, b, b, b)]
            rows.append([group, binary, *(round(v, 2) for v in (x, y, z, score)), *items])
    columns = ["group", "binary", "x", "y", "z", "score"] + [f"q{i}" for i in range(1, 7)]
    return pd.DataFrame(rows, columns=columns)


if __name__ == "__main__":
    frame = survey()
    path = Path(__file__).with_name("data") / "survey.sav"
    pyreadstat.write_sav(
        frame,
        str(path),
        variable_format={k: "F8.2" if k in ("x", "y", "z", "score") else "F8.0" for k in frame.columns},
    )
