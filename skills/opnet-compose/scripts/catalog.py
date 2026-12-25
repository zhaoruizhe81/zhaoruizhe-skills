"""Inventory installed models once. Enrich selected names through native EMA."""

import json
import os
from pathlib import Path

TYPES = {
    "nd.m": "node",
    "lk.m": "link",
    "pr.m": "process",
    "pk.m": "packet",
    "nd.d": "node",
    "lk.d": "link",
    "nt.m": "network",
    "pb.m": "probes",
    "seq": "sequence",
}
DEFAULT = (
    "ethernet16_switch",
    "ethernet_wkstn",
    "100BaseT",
    "simple_source",
    "pc_fifo",
    "sink",
    "pksw2_nd_proc_ref",
    "pksw_format_ref",
    "pksw_link_ref",
)


def inventory(base):
    rows = []
    for folder, _, files in os.walk(base):
        for filename in files:
            ext = ".".join(filename.split(".")[-2:])
            if filename.endswith(".seq"):
                ext = "seq"
            if ext not in TYPES:
                continue
            f = Path(folder) / filename
            rows.append(
                {
                    "name": filename[: -len(ext) - 1],
                    "type": TYPES[ext],
                    "ext": ext,
                    "path": f.relative_to(base).as_posix(),
                    "bytes": f.stat().st_size,
                }
            )
    return sorted(rows, key=lambda r: r["path"].casefold())


def collect(base, output, requested, inspect):
    rows = inventory(base)
    by_name = {}
    for r in rows:
        by_name.setdefault(r["name"].lower(), []).append(r)

    def resolve(key, extensions):
        options = [r for r in by_name.get(key.lower(), []) if r["ext"] in extensions]
        if not options:
            options = [r for r in rows if r["path"] == key and r["ext"] in extensions]
        if len(options) != 1:
            raise ValueError(f"{key}: candidate paths {[r['path'] for r in options]}")
        return options[0]

    failures = {}
    enriched = {}
    for key in requested:
        try:
            r = resolve(key, list(TYPES)[:6])
            chain = []
            while True:
                if len(chain) >= 12:
                    raise ValueError("parent model cycle")
                if r["path"] not in enriched:
                    enriched[r["path"]] = inspect(r)
                meta = enriched[r["path"]]
                chain.append(meta)
                if "parent" not in meta:
                    break
                r = resolve(meta["parent"], [r["ext"][:3] + "d", r["ext"][:3] + "m"])
            resolve(key, list(TYPES)[:6])["detail"] = chain
        except ValueError as exc:
            failures[key] = str(exc)[:400]
    for r in rows:
        if r["path"] in enriched and "parent" not in enriched[r["path"]]:
            r["detail"] = [enriched[r["path"]]]
    output.write_text(
        json.dumps(
            {"version": 1, "root": str(base), "models": rows, "failures": failures},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def bind(m, path):
    from attributes import BUILTINS, normalize, references, schema
    from manifest import require

    require(isinstance(m, dict) and m.get("version") == 2, "--catalog 仅用于版本 2")
    m.update(references(m))
    for key in ("nodes", "links", "node_models"):
        require(type(m.get(key, [])) is list, key + " 应为数组")
    path = path / "catalog.json" if path.is_dir() else path
    models = json.loads(path.read_text(encoding="utf8"))["models"]

    def lookup(name, kind):
        hits = [r for r in models if r["name"] == name and r["type"] == kind]
        require(
            len(hits) == 1 and hits[0].get("detail"),
            f"{name} 缺少唯一的 EMA 详情，请用 catalog --detail 采集",
        )
        return hits[0]["detail"]

    def bind_attrs(obj, kind, chain):
        fields = schema(chain)
        attrs = obj.get("attributes", {})
        require(type(attrs) is dict, "attributes 应为对象")
        for key, raw in attrs.items():
            if key in BUILTINS[kind]:
                continue
            prop = fields.get(key, {}).get("properties")
            require(prop, key + " 无可验证的 EMA 属性定义")
            require(
                prop["code"] != 5 or prop.get("fields"),
                key + " 安装库未公开复合字段定义",
            )
            if kind in ("node", "link"):
                require(
                    chain[0].get("parent") and key in chain[0].get("assignments", []),
                    key + " 当前型号没有可覆盖的派生赋值",
                )
                obj["parent"] = chain[0]["parent"]
            value = normalize(key, raw, prop)
            attrs[key] = (
                {"value": value, "promote": True}
                if isinstance(raw, dict) and raw.get("promote")
                else value
            )
            require(type(obj.get("bound", {})) is dict, "bound 应为属性类型表")
            obj.setdefault("bound", {})[key] = prop["code"]

    for device in m.get("node_models", []):
        if not isinstance(device, dict) or type(device.get("modules")) is not list:
            continue
        for mod in device["modules"]:
            if (
                not isinstance(mod, dict)
                or mod.get("type") not in ("processor", "queue")
                or not mod.get("attributes")
            ):
                continue
            proc = mod.get(
                "process", "sink" if mod["type"] == "processor" else "pc_fifo"
            )
            if (
                isinstance(mod["attributes"], dict)
                and mod["attributes"].keys() <= BUILTINS[mod["type"]].keys()
            ):
                continue
            if proc in (
                "simple_source",
                "sink",
                "pc_fifo",
                "pf_fifo",
                "acb_fifo",
                "acp_fifo",
            ):
                bind_attrs(mod, mod["type"], lookup(proc, "process"))

    custom = [d.get("id") for d in m.get("node_models", []) if isinstance(d, dict)]
    for node in m.get("nodes", []):
        if not isinstance(node, dict) or "model" not in node or node["model"] in custom:
            continue
        name = node["model"]
        chain = lookup(name, "node")
        bind_attrs(node, "node", chain)
        meta = chain[-1]
        ports = {"rx": meta["receivers"], "tx": meta["transmitters"]}
        library = m.setdefault("library", {})
        require(
            isinstance(library, dict) and library.setdefault(name, ports) == ports,
            name + " 端口与库不符",
        )
    for link in m.get("links", []):
        if (
            isinstance(link, dict)
            and "model" in link
            and link["model"] != str(m.get("prefix")) + "_link"
        ):
            bind_attrs(link, "link", lookup(link["model"], "link"))


def commands(sub):
    p = sub.add_parser("catalog", help="扫描安装库并读取指定设备的原生元数据")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--detail", nargs="+", default=DEFAULT)
    p.add_argument("--index-only", action="store_true")
    for mode, label in {
        "search": "离线搜索模型",
        "device": "读取型号详情和父模型链",
        "attrs": "列出模型属性",
        "attr": "查询单个属性的类型、默认值和约束",
        "schema": "导出模型属性定义与内置可写字段",
    }.items():
        p = sub.add_parser(
            mode,
            help=label,
        )
        p.add_argument("query")
        if mode == "attr":
            p.add_argument("field")
        p.add_argument("--catalog", type=Path, required=True)
        p.add_argument("--type", choices=sorted(set(TYPES.values())))
        p.add_argument("--limit", type=int, default=25)


def cli(args, root):
    if args.action == "catalog":
        import remote
        from manifest import read

        requested = [] if args.index_only else args.detail
        if len(requested) > 40 or args.out.exists():
            raise ValueError("单次最多 40 个详情，输出目录须为新路径")
        remote.run(
            read(root / "examples/four.json"),
            args.out,
            "catalog",
            extra={"detail": requested},
        )
        path = args.out / "results/catalog.json"
        path.rename(args.out / "catalog.json")
        data = json.loads((args.out / "catalog.json").read_text())
        print(
            f"索引 {len(data['models'])} 条，原生详情 {sum('detail' in r for r in data['models'])} 条",
            args.out / "catalog.json",
        )
        if data["failures"]:
            raise ValueError("部分详情读取失败，索引已保留 " + str(data["failures"]))
        return
    path = args.catalog / "catalog.json" if args.catalog.is_dir() else args.catalog
    records = json.loads(path.read_text(encoding="utf-8"))["models"]
    rows = [r for r in records if not args.type or r["type"] == args.type]
    q = args.query.casefold()
    if args.action == "search":
        found = [
            r
            for r in rows
            if q in r["path"].casefold()
            or q in json.dumps(r.get("detail", []), ensure_ascii=False).casefold()
        ]
        for r in found[: max(1, args.limit)]:
            print(r["type"], r["name"], r["path"], "[EMA]" if "detail" in r else "")
        print("共", len(found), "条")
    else:
        found = [r for r in rows if q in (r["name"].casefold(), r["path"].casefold())]
        if len(found) != 1:
            raise ValueError(
                "需唯一名称或库内相对路径 " + str([r["path"] for r in found])
            )
        if args.action != "device":
            from attributes import BUILTINS, schema
            from attributes import TYPES as names

            chain = found[0].get("detail", [])
            if not chain or "definitions" not in chain[-1]:
                raise ValueError("缺少属性详情，请重新 catalog --detail " + args.query)
            fields = schema(chain)
            builtin = {
                k: names[v] for k, v in BUILTINS.get(found[0]["type"], {}).items()
            }
            if args.action == "attrs":
                for name, entry in fields.items():
                    print(name, entry.get("type", "-"), entry["owner"], sep="\t")
                return
            if args.action == "attr":
                if args.field not in fields and args.field not in builtin:
                    raise ValueError("没有该属性 " + args.field)
                data = {
                    "name": args.field,
                    **fields.get(args.field, {}),
                    "instance_type": builtin.get(args.field),
                }
            else:
                data = {
                    "model": found[0]["name"],
                    "chain": [r["name"] for r in chain],
                    "fields": fields,
                    "instance_builtins": builtin,
                }
            print(json.dumps(data, ensure_ascii=False, indent=2))
            return
        print(json.dumps(found[0], ensure_ascii=False, indent=2))
        if "detail" not in found[0]:
            print("仅文件索引。节点、链路、进程和包格式可用 catalog --detail 补采。")
