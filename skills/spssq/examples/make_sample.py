"""Recreate the six-case example in examples/data when it is absent."""

from pathlib import Path

import pandas as pd
import pyreadstat


def main() -> None:
    path = Path(__file__).resolve().parent / "data" / "练习 01.sav"
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        raise SystemExit(f"已存在，保留原文件：{path}")
    cases = pd.DataFrame({"id": range(1, 7), "group": [1, 1, 2, 2, 2, None]})
    pyreadstat.write_sav(
        cases,
        str(path),
        variable_format={"id": "F8.0", "group": "F8.0"},
        variable_measure={"id": "nominal", "group": "nominal"},
    )


if __name__ == "__main__":
    main()
