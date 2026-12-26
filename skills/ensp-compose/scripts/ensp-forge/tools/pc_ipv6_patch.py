"""给 eNSP 现场工程的 PC 补静态 IPv6（最小 diff）。

eNSP 的 PC 配置存在 .topo 的 settings 属性里。GUI 里一台台点太慢，这个脚本
只改 -simpc_ipv6 / -simpc_prefix / -simpc_gatewayv6 三个字段，其余字节
（已租到的 IPv4、dhcp_state、MAC、UUID）一律不动，所以不会破坏已保存的工程。

用法：python3 tools/pc_ipv6_patch.py <in.topo> <out.topo> [plan.json]
"""
import json
import re
import sys
from pathlib import Path

V6_RE = re.compile(r"-simpc_ipv6 (\S+)\s+-simpc_prefix (\d+)\s+-simpc_gatewayv6 (\S+)")
DEV_RE = re.compile(r"<dev\b[^>]*>")
SETTINGS_RE = re.compile(r'settings="([^"]*)"')


def plan_v6(plan_path: Path) -> dict[str, tuple[str, str, str]]:
    """从规划文件取每台 PC 的 (ipv6, prefix, gateway)。"""
    p = json.loads(plan_path.read_text(encoding="utf-8"))
    out = {}
    for d in p["devices"]:
        t = d.get("terminal") or {}
        if t.get("ipv6"):
            addr, plen = t["ipv6"].split("/")
            out[d["name"]] = (addr, plen, t["ipv6_gateway"])
    return out


def patch(topo_text: str, v6map: dict[str, tuple[str, str, str]]) -> tuple[str, int]:
    changed = 0

    def fix(m: re.Match) -> str:
        nonlocal changed
        tag = m.group(0)
        name_m = re.search(r'name="([^"]+)"', tag)
        if not name_m or name_m.group(1) not in v6map:
            return tag
        s_m = SETTINGS_RE.search(tag)
        if not s_m or "-simpc_" not in s_m.group(1):
            return tag
        old = s_m.group(1)
        addr, plen, gw = v6map[name_m.group(1)]
        new = V6_RE.sub(lambda _: f"-simpc_ipv6 {addr}  -simpc_prefix {plen}  -simpc_gatewayv6 {gw}", old, count=1)
        if new != old:
            changed += 1
        return tag[: s_m.start(1)] + new + tag[s_m.end(1):]

    return DEV_RE.sub(fix, topo_text), changed


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    plan = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(__file__).resolve().parents[1] / "examples" / "a1_chain_restaurant.json"
    # newline="" 读：不做 CRLF→LF 转换，否则写回会把行尾改掉
    with open(src, encoding="utf-8", newline="") as fh:
        text = fh.read()
    new, n = patch(text, plan_v6(plan))
    dst.parent.mkdir(parents=True, exist_ok=True)
    # eNSP 的 .topo 是 UTF-8 + CRLF，newline="" 原样写回
    dst.write_text(new, encoding="utf-8", newline="")
    print(f"patched {n} PC -> {dst} ({len(new.encode('utf-8'))} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
