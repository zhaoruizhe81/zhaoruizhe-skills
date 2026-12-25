from graph import check_graph


def run(
    spec, action, ema, invoke, export_snapshot, opnet, tools, ref, std, data, project
):
    dirs = [project, data, *std]
    uses_library = bool(spec.get("library")) or any(
        l.get("model", spec["prefix"] + "_link") != spec["prefix"] + "_link"
        for l in spec["links"]
    )
    if uses_library:
        dirs.extend(
            sorted(
                {
                    f.parent
                    for f in (opnet / "models/std").rglob("*.m")
                    if f.parent not in std
                    and f.name.endswith((".ad.m", ".pr.m", ".lk.m", ".nd.m"))
                }
            )
        )
    if action in ("build", "generate"):
        ema("graph_process", [data, ref])
        ema("graph_devices", [data, ref, *dirs[2:]])
        ema("project", [data])
        ema("graph_net", [data, *dirs[2:]])
        ema("graph_sequences", [data, *std])
        for f in data.glob(spec["project"] + "*.*"):
            if f.is_file() and f.name.endswith((".prj", ".nt.m", ".seq")):
                f.rename(project / f.name)
    ema("graph_read", dirs)
    rows = export_snapshot()["graph"]
    if action == "snapshot":
        return
    check_graph(spec, rows)
    if action in ("inspect", "generate"):
        return
    for s in rows:
        if s["section"] != "sequences":
            continue
        args = []
        if uses_library:
            args.extend(["-log_file", s["network"]])
        for arg in s["arguments"]:
            args.extend(["-" + arg["name"], arg["value"]])
        invoke(
            "run-" + s["name"],
            [
                tools / "op_runsim.exe",
                "-mod_dirs",
                *dirs,
                "-net_name",
                s["network"],
                "-seed",
                s["seed"],
                "-duration",
                s["duration"],
                "-noprompt",
                "-ov_file",
                s["vector file"],
                *args,
            ],
            project,
            "Simulation Completed",
        )
