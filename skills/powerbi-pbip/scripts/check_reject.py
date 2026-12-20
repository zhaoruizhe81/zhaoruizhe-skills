"""反例测试：生成器必须在「会静默失败」的输入上明确报错。

跑法:
    python3 scripts/check_reject.py

每个反例都要以校验失败退出并报告预期诊断。脚本崩溃也算失败。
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
            [sys.executable, "-B", str(GEN), "gen", str(f), "--out", str(out)] + (extra or []),
            capture_output=True, text=True,
        )


CASES = []


def case(name: str, expected: str):
    def deco(fn):
        CASES.append((name, expected, fn))
        return fn
    return deco


@case("card 绑定 Category（角色不存在）", '无角色 Category')
def _card_category():
    s = copy.deepcopy(BASE)
    s["pages"][0]["visuals"] = [
        {"name": "bad", "type": "card", "category": "产品表[类别]"}
    ]
    return run(s, ['--validate-only'])


@case("页面内部名用中文", '页面内部名必须是 ASCII')
def _cn_page_name():
    s = copy.deepcopy(BASE)
    s["pages"][0]["name"] = "第 1 页"
    return run(s, ["--validate-only"])


@case("平行关系（缺 inactive）", '第二条筛选路径')
def _diamond_relation():
    s = copy.deepcopy(BASE)
    s["relationships"].append(
        {"name": "rel_dup", "from": {"table": "销售订单表", "column": "客户ID"},
         "to": {"table": "客户表", "column": "客户ID"}}
    )
    return run(s, ["--validate-only", "--strict"])


@case("度量值与列重名", '度量值与列重名')
def _name_clash():
    s = copy.deepcopy(BASE)
    s["tables"][0]["measures"].append({"name": "数量", "dax": "SUM('销售订单表'[数量])"})
    return run(s, ["--validate-only"])


@case("关系引用不存在的列", 'to 列不存在')
def _missing_column():
    s = copy.deepcopy(BASE)
    s["relationships"][0]["to"]["column"] = "不存在的列"
    return run(s, ["--validate-only"])


def main() -> None:
    bad = []
    for name, expected, fn in CASES:
        r = fn()
        diagnostic = next((s for s in r.stdout.splitlines()
                           if s.startswith(('[ERROR]', '[WARN ]')) and expected in s), None)
        if (r.returncode != 1 or not diagnostic or '校验失败' not in r.stderr
                or 'Traceback' in r.stderr):
            bad.append(f'[FAIL] {name} exit={r.returncode}\n{r.stdout}{r.stderr}')
            continue
        print(f'[ok] {name} -> {diagnostic}')

    if bad:
        print()
        print("\n".join(bad))
        raise SystemExit(1)
    print(f"\n{len(CASES)} 反例全部被拦住")


if __name__ == "__main__":
    main()
