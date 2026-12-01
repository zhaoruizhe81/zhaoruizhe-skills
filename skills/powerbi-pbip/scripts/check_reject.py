"""反例测试：生成器必须在「会静默失败」的输入上明确报错。

跑法:
    python3 scripts/check_reject.py

每个反例都必须返回非零退出码。任何一条没拦住，这个脚本就失败。
"""
from __future__ import annotations

import copy
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
GEN = ROOT / "scripts" / "pbipgen.py"
BASE = json.loads((ROOT / "examples" / "multitable" / "spec.json").read_text(encoding="utf-8"))
DATA = ROOT / "examples" / "multitable" / "data"


def run(spec: dict, extra: list[str] | None = None) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as d:
        s = copy.deepcopy(spec)
        for t in s["tables"]:
            if t.get("csv"):
                t["csv"] = str(DATA / pathlib.Path(t["csv"]).name)
        f = pathlib.Path(d) / "spec.json"
        f.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
        out = pathlib.Path(d) / "build"
        return subprocess.run(
            [sys.executable, str(GEN), "gen", str(f), "--out", str(out)] + (extra or []),
            capture_output=True, text=True,
        )


CASES = []


def case(name: str):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


@case("card 绑定 Category（角色不存在）")
def _card_category():
    s = copy.deepcopy(BASE)
    s["pages"][0]["visuals"] = [
        {"name": "bad", "type": "card", "category": "产品表[类别]"}
    ]
    return run(s)


@case("页面内部名用中文")
def _cn_page_name():
    s = copy.deepcopy(BASE)
    s["pages"][0]["name"] = "第 1 页"
    return run(s, ["--validate-only"])


@case("关系成菱形（缺 inactive）")
def _diamond_relation():
    s = copy.deepcopy(BASE)
    s["relationships"].append(
        {"name": "rel_dup", "from": {"table": "销售订单表", "column": "客户ID"},
         "to": {"table": "客户表", "column": "客户ID"}}
    )
    return run(s, ["--validate-only", "--strict"])


@case("度量值与列重名")
def _name_clash():
    s = copy.deepcopy(BASE)
    s["tables"][0]["measures"].append({"name": "数量", "dax": "SUM('销售订单表'[数量])"})
    return run(s, ["--validate-only"])


@case("关系引用不存在的列")
def _missing_column():
    s = copy.deepcopy(BASE)
    s["relationships"][0]["to"]["column"] = "不存在的列"
    return run(s, ["--validate-only"])


def main() -> None:
    bad = []
    for name, fn in CASES:
        r = fn()
        if r.returncode == 0:
            bad.append(f"[NOT CAUGHT] {name}")
            continue
        first = ""
        for line in (r.stdout + r.stderr).splitlines():
            line = line.strip()
            if line.startswith("[ERROR]") or line.startswith("[WARN ]") or "校验失败" in line:
                first = line
                break
        print(f"[ok] {name} -> {first or '(non-zero exit)'}")

    if bad:
        print()
        print("\n".join(bad))
        raise SystemExit(1)
    print(f"\n{len(CASES)} 反例全部被拦住")


if __name__ == "__main__":
    main()
