"""Lower a checked graph to calls into the installed 14.5 EMA runtime."""

import json

from attributes import BUILTINS, shape
from graph import plan


def q(s):
    return json.dumps(s, ensure_ascii=True).replace("?", r"\?")


def generate(m):
    g = plan(m)
    buf = []
    emit = buf.append

    def setv(key, value, obj="o"):
        emit(f"SET(m,{obj},{q(key)},{value});")

    def string(key, value):
        setv(key, q(value))

    def toggle(key, value):
        emit(f"Ema_Object_Attr_Set(m,o,{q(key)},COMP_TOGGLE,{value},EMAC_EOL);")

    def block(key, ls, model=False):
        target = "Ema_Model_Attr_Set(m," if model else "Ema_Object_Attr_Set(m,o,"
        emit("{ const char *v[]={" + (",".join(map(q, ls)) or "NULL") + "};")
        emit(f"{target}{q(key)},COMP_CONTENTS,text(v,{len(ls)}),EMAC_EOL);}}")

    def create(kind, r):
        emit(f"o=Ema_Object_Create(m,OBJ_{kind});")
        string("name", r["name"])
        if "x" in r and not kind.startswith("NT"):
            setv(
                "position", f"pos(m,OBJ_{kind[:2]}_POS,{float(r['x'])},{float(r['y'])})"
            )

    def start(fn):
        emit(f"static void {fn}(void) {{ Model m; Obj o,c,b,t,a[512]; int i;")

    def finish():
        emit("}")

    def dtype(value):
        return 5 if isinstance(value, list) else shape(value)

    def literal(value):
        return str(int(value)) if type(value) is bool else q(value)

    def assign(obj, key, value):
        if isinstance(value, list):
            emit(f"SET(m,{obj},{q(key)},{compound(value)});")
        else:
            comp = "COMP_TOGGLE" if type(value) is bool else "COMP_CONTENTS"
            emit(
                f"Ema_Object_Attr_Set(m,{obj},{q(key)},{comp},{literal(value)},EMAC_EOL);"
            )

    serial = 0

    def helper(body):
        nonlocal serial
        serial += 1
        fn = f"prop_{serial}"
        begin = len(buf)
        body()
        helpers.append(
            f"static Obj {fn}(Model m) {{\n" + "\n".join(buf[begin:]) + "\n}"
        )
        del buf[begin:]
        return fn + "(m)"

    helpers = []

    def props(value):
        def body():
            emit(f"Obj p=new_props(m,{dtype(value)});")
            if isinstance(value, list):
                emit(f'SET(m,p,"count properties",{props(len(value))});')
                for i, (field, v) in enumerate(value[0].items()):
                    emit(f"add_field(m,p,{i},{q(field)},{props(v)});")
            else:
                assign("p", "default value", value)
            emit("return p;")

        return helper(body)

    def compound(value):
        def body():
            emit(
                f'Obj o,arr=Ema_Object_Create(m,OBJ_ATTR_COMP_VALUE); SET(m,arr,"count",{len(value)});'
            )
            for i, row in enumerate(value):
                emit("o=Ema_Object_Create(m,OBJ_ATTR_COMP_OBJ);")
                for key, v in row.items():
                    emit(f"Ema_Object_Prom_Attr_Set(m,o,{q(key)},{props(v)});")
                    assign("o", key, v)
                emit(
                    f'Ema_Object_Attr_Set(m,arr,"list",COMP_ARRAY_CONTENTS({i}),o,EMAC_EOL);'
                )
            emit("return arr;")

        return helper(body)

    def write_attr(obj, kind, r):
        key, value = r["name"], r["value"]
        if key not in BUILTINS[kind]:
            default = type(value)() if not isinstance(value, list) else value
            emit(f"Ema_Object_Prom_Attr_Set(m,{obj},{q(key)},{props(default)});")
        assign(obj, key, value)
        if key not in BUILTINS[kind]:
            emit(
                f"Ema_Object_Attr_Set(m,{obj},{q(key)},COMP_PROMOTE,{r['promote']},{q(key)},COMP_USER_INTENDED,EMAC_ENABLED,EMAC_EOL);"
            )

    def read_attr(section, model, kind, r):
        typ = {
            "processor": "ND_PROCESSOR",
            "queue": "ND_QUEUE",
            "node": "NT_NODE_FIXED",
            "subnet": "NT_SUBNET_FIX",
            "link": "NT_PTDUP_LINK",
        }[kind]
        emit(
            f"o=named(m,OBJ_{typ},{q(r['module'])});read_attribute(m,o,{q(section)},{model},{q(r['name'])},{dtype(r['value'])},{int(r['name'] in BUILTINS[kind])});"
        )

    start("make_fsm")
    for name, rows in g["processes"].items():
        emit("m=Ema_Model_Create(MOD_PROCESS);")
        block("ext fileset", ["link_delay"], True)
        for key in [
            "state vars",
            "header block",
            "function block",
            "termination block",
        ]:
            block(key, rows[0][key], True)
        coords = {}
        index = {}
        for i, r in enumerate(rows[1:]):
            if r["kind"] == "parameter":
                emit(f"Ema_Model_Attr_Add(m,{q(r['name'])},{props(r['value'])});")
            elif r["kind"] == "state":
                create("PR_STATE", r)
                toggle("initial", r["initial"])
                toggle("status", r["forced"])
                for key in ("Enter Execs", "Exit Execs"):
                    block(key, r[key])
                coords[r["name"]] = r["x"], r["y"]
                index[r["name"]] = i
                emit(f"a[{i}]=o;")
            else:
                create("PR_TRANS", r)
                u, v = r["src state"], r["dest state"]
                for key, st in [("src state", u), ("dest state", v)]:
                    setv(key, f"a[{index[st]}]")
                for key in ("condition", "executive"):
                    string(key, r[key])
                x, y = coords[u]
                x2, y2 = coords[v]
                path = [(x, y), (x2, y2)]
                lx, ly = (x + x2) / 2, (y + y2) / 2 - 25
                if u == v:
                    sy = 1 if i % 2 else -1
                    dy = sy * (80 + 18 * i)
                    path = [(x, y), (x - 60, y + dy), (x + 60, y + dy), (x, y)]
                    lx, ly = x, y + dy
                setv("label pos", f"pos(m,OBJ_PR_POS,{lx},{ly})")
                for j, (xx, yy) in enumerate(path):
                    emit(
                        f'Ema_Object_Attr_Set(m,o,"path",COMP_ARRAY_CONTENTS({j}),pos(m,OBJ_PR_POS,{float(xx)},{float(yy)}),EMAC_EOL);'
                    )
        emit(f"save(m,{q(name)});")
    finish()
    start("make_devices")
    for name, info in g["derived"].items():
        model, kind = (
            ("MOD_DER_NODE", "OBJ_NDDER_ATTR_ASSGN")
            if info["kind"] == "node"
            else ("MOD_DER_LINK", "OBJ_LNKDER_ATTR_ASSGN")
        )
        emit(f"m=load({model},{q(info['source'])});")
        for key, value in info["assignments"].items():
            emit(
                f'o=named(m,{kind},{q(key)});SET(m,o,"type",{dtype(value)});SET(m,o,"operation",OPC_AA_SET);Ema_Object_Attr_Set(m,o,"value",COMP_CONTENTS_TYPE,{dtype(value)},EMAC_EOL);'
            )
            assign("o", "value", value)
        emit(f"save(m,{q(name)});")
    emit(
        'save(load(MOD_PK_FORMAT,"pksw_format_ref"),FORMAT);m=load(MOD_LINK,"pksw_link_ref");o=named(m,OBJ_LNK_ATTR_ASSGN,"packet formats"); Ema_Object_Attr_Set(m,o,"value",COMP_CONTENTS_TYPE,EMAC_STRING,EMAC_EOL); SET(m,o,"value",FORMAT);save(m,LINK);'
    )
    for name, rows in g["models"].items():
        emit(
            'm=Ema_Model_Create(MOD_NODE); Ema_Model_Attr_Set(m,"fixed icon",COMP_CONTENTS,"fixed_node",EMAC_EOL);'
        )
        index = {}
        for i, r in enumerate(rows):
            kind = r["kind"]
            if kind == "attribute":
                target = index[r["module"]]
                write_attr(f"a[{target}]", rows[target]["kind"], r)
                continue
            if kind in ("stream", "statwire"):
                create("ND_STRM" if kind == "stream" else "ND_STATWIRE", r)
                for attr in ("src module", "dest module"):
                    setv(attr, f"a[{index[r[attr]]}]")
                for attr in (
                    ("src stream", "dest stream")
                    if kind == "stream"
                    else ("src stat", "dest stat")
                ):
                    setv(attr, q(r[attr]))
                for j, (xx, yy) in enumerate(r["path"]):
                    emit(
                        f'Ema_Object_Attr_Set(m,o,"path",COMP_ARRAY_CONTENTS({j}),pos(m,OBJ_ND_POS,{float(xx)},{float(yy)}),EMAC_EOL);'
                    )
                continue
            if kind in ("rx", "tx"):
                emit(f"o=transceiver(m,OBJ_ND_PT_{kind.upper()},{q(r['name'])},1);")
                setv("position", f"pos(m,OBJ_ND_POS,{float(r['x'])},{float(r['y'])})")
                emit(
                    f'c=channel(m,o); SET(m,c,"packet formats",FORMAT);SET(m,c,"data rate",{float(r["rate"])});'
                )
            else:
                create("ND_" + kind.upper(), r)
                string("process model", r["process model"])
                if kind == "queue":
                    emit(
                        'c=Ema_Object_Create(m,OBJ_ATTR_COMP_VALUE); b=Ema_Object_Create(m,OBJ_ND_SUBQ);SET(m,c,"count",1); Ema_Object_Attr_Set(m,c,"list",COMP_ARRAY_CONTENTS(0),b,EMAC_EOL);'
                    )
                    setv("pk capacity", float(r["capacity"]), "b")
                    setv("subqueue", "c")
                else:
                    toggle("begsim intrpt", r["begin"])
                    toggle("endsim intrpt", r["end"])
            index[r["name"]] = i
            emit(f"a[{i}]=o;")
        emit(f"save(m,{q(name)});")
    finish()
    start("make_nets")
    emit(
        'for(i=0;i<LEN(runs);i++){ m=Ema_Model_Create(MOD_NETWORK); t=Ema_Object_Create(m,OBJ_NT_SUBNET_FIX);subnet(m,t,Ema_Object_Create(m,OBJ_NT_SUBNET_VIEW),EMAC_NULL_OBJ_ID,"top"); Ema_Model_Attr_Set(m,"view subnet",COMP_CONTENTS,t,"ext fileset",COMP_CONTENTS,prg_list_create(),"keywords list",COMP_CONTENTS,prg_list_create(),"view index list",COMP_CONTENTS,prg_list_create(),EMAC_EOL);'
    )
    refs = {"top": "t"}
    points = {}
    for i, r in enumerate(g["network"]):
        name = r["name"]
        k = r["kind"]
        parent = r["subnet"]
        sub = refs[parent]
        if k != "link":
            pts = points[name] = (float(r["x"]), float(r["y"]))
            if k == "subnet":
                emit(
                    f"o=Ema_Object_Create(m,OBJ_NT_SUBNET_FIX);subnet(m,o,Ema_Object_Create(m,OBJ_NT_SUBNET_VIEW),t,{q(name)});"
                )
                setv("x position", pts[0])
                setv("y position", pts[1])
                setv(
                    "x span",
                    max(
                        30.0,
                        max(
                            abs(float(n["x"])) * 2 + 10
                            for n in g["network"]
                            if n["kind"] == "node" and n["subnet"] == name
                        ),
                    ),
                )
                setv(
                    "y span",
                    max(
                        25.0,
                        max(
                            abs(float(n["y"])) * 2 + 10
                            for n in g["network"]
                            if n["kind"] == "node" and n["subnet"] == name
                        ),
                    ),
                )
            else:
                emit(
                    f"o=Ema_Object_Create(m,OBJ_NT_NODE_FIXED);locate(m,o,{sub},{q(name)},{pts[0]},{pts[1]});"
                )
            refs[name] = f"a[{i}]"
            emit(f"a[{i}]=o;")
        else:
            create("NT_PTDUP_LINK", r)
            setv("subnet", sub)
        if "model" in r:
            emit(f'string_attr(m,o,"model",{q(r["model"])},0);')
        if k == "link":
            if "rate" in r:
                setv("packet formats", "FORMAT")
                setv("data rate", float(r["rate"]))
                string("error model", "error_zero_err")
                string("ecc model", "ecc_zero_err")
            for j, side in enumerate("ab"):
                target = r["site " + side]
                setv("site " + side, refs[target])
                x, y = points[target]
                emit(
                    f'Ema_Object_Attr_Set(m,o,"path",COMP_ARRAY_CONTENTS({j}),pos(m,OBJ_NT_POS,{x},{y}),EMAC_EOL);'
                )
                for key in ("transmitter " + side, "receiver " + side):
                    string(key, r[key])
                    emit(
                        f"Ema_Object_Attr_Set(m,o,{q(key)},COMP_INTENDED,EMAC_DISABLED,{q(key)},COMP_USER_INTENDED,EMAC_ENABLED,EMAC_EOL);"
                    )
        for attr in g["network_attributes"]:
            if attr["module"] == name:
                write_attr("o", k, attr)
    emit("save(m,runs[i].net);save(load(MOD_NETWORK,runs[i].net),runs[i].net);}")
    finish()
    start("make_sequences")
    for i, s in enumerate(g["scenarios"]):
        emit(
            f"i={i};m=Ema_Model_Create(MOD_SIM_SEQ);o=Ema_Object_Create(m,OBJ_SEQ_RUN);"
        )
        for key, val in [
            ("name", "name"),
            ("network", "net"),
            ("seed", "seed"),
            ("duration", "duration"),
        ]:
            setv(key, "runs[i]." + val)
        string("vector file", m["project"] + "-" + s["id"] + "-DES-1")
        toggle("noprompt", 1)
        setv("pos", "pos(m,OBJ_SEQ_POS,50.,50.)")
        for j, (key, value) in enumerate(s.get("arguments", {}).items()):
            emit(
                f'c=Ema_Object_Create(m,OBJ_SEQ_ARG);SET(m,c,"name",{q(key)});SET(m,c,"value",{q(value)});Ema_Object_Attr_Set(m,o,"argument list",COMP_ARRAY_CONTENTS({j}),c,EMAC_EOL);'
            )
        emit("save(m,runs[i].net);")
    finish()
    start("read_graph")
    emit('project(1);out=fopen(getenv("OPQ_DUMP"),"wb");REQUIRE(out,"snapshot");')
    for name, info in g["derived"].items():
        model = "MOD_DER_NODE" if info["kind"] == "node" else "MOD_DER_LINK"
        emit(
            f'{{char parent[EMAC_STR_LEN]={{0}};int n=0;m=load({model},{q(name)});begin_row("derived",{q(name)},{q(info["kind"])});Ema_Model_Attr_Get(m,"parent model",COMP_CONTENTS,parent,"attribute assignments",COMP_ARRAY_SIZE,&n,EMAC_EOL);fputs(",\\"parent model\\":",out);quoted(parent);'
        )
        emit('fputs(",\\"assignments\\":{",out);')
        kind = (
            "OBJ_NDDER_ATTR_ASSGN"
            if info["kind"] == "node"
            else "OBJ_LNKDER_ATTR_ASSGN"
        )
        for i, (key, value) in enumerate(info["assignments"].items()):
            if i:
                emit("fputc(',',out);")
            emit(
                f'o=named(m,{kind},{q(key)});REQUIRE(number(m,o,"operation")==OPC_AA_SET && number(m,o,"type")=={dtype(value)},"assignment type");string_value(m,o,"name");fputc(\':\',out);read_value(m,o,"value",number(m,o,"type"),0);'
            )
        emit("fputc('}',out);end_row();Ema_Model_Destroy(m);}")
    emit(
        'm=load(MOD_PK_FORMAT,FORMAT);rows(m,"packet",FORMAT,OBJ_PF_FIELD,"field");Ema_Model_Destroy(m);m=load(MOD_LINK,LINK);rows(m,"link",LINK,OBJ_LNK_ATTR_ASSGN,"assignment");Ema_Model_Destroy(m);'
    )
    for name in g["processes"]:
        emit(f'm=load(MOD_PROCESS,{q(name)});begin_row("process",{q(name)},"code");')
        for key in [
            "state vars",
            "header block",
            "function block",
            "termination block",
        ]:
            emit(f"lines(m,EMAC_NULL_OBJ_ID,{q(key)});")
        emit(
            f'end_row();rows(m,"process",{q(name)},OBJ_PR_STATE,"state");rows(m,"process",{q(name)},OBJ_PR_TRANS,"transition");'
        )
        for r in g["processes"][name]:
            if r["kind"] != "parameter":
                continue
            key = q(r["name"])
            typ = dtype(r["value"])
            emit(
                f'Ema_Model_Attr_Get(m,{key},COMP_PROPS,&o,EMAC_EOL);REQUIRE(o!=EMAC_NULL_OBJ_ID && number(m,o,"data type")=={typ},{key});begin_row("process",{q(name)},"parameter");fputs(",\\"name\\":",out);quoted({key});fputs(",\\"value\\":",out);'
            )
            if typ == 5:
                emit("properties(m,o,0);")
            else:
                emit(f'scalar(m,o,"default value",{typ});')
            emit("end_row();")
        emit("Ema_Model_Destroy(m);")
    for name, rows in g["models"].items():
        emit(f"m=load(MOD_NODE,{q(name)});")
        for kind, typ in [
            ("processor", "PROCESSOR"),
            ("queue", "QUEUE"),
            ("rx", "PT_RX"),
            ("tx", "PT_TX"),
            ("stream", "STRM"),
            ("statwire", "STATWIRE"),
        ]:
            emit(f'rows(m,"device",{q(name)},OBJ_ND_{typ},{q(kind)});')
        for r in rows:
            if r["kind"] == "attribute":
                kind = next(x["kind"] for x in rows if x["name"] == r["module"])
                read_attr("device", q(name), kind, r)
        emit("Ema_Model_Destroy(m);")
    emit(
        'for(i=0;i<LEN(runs);i++){char *n=runs[i].net;m=load(MOD_NETWORK,n);rows(m,"network",n,OBJ_NT_SUBNET_FIX,"subnet");rows(m,"network",n,OBJ_NT_NODE_FIXED,"node");rows(m,"network",n,OBJ_NT_PTDUP_LINK,"link");'
    )
    for r in g["network_attributes"]:
        kind = next(x["kind"] for x in g["network"] if x["name"] == r["module"])
        read_attr("network", "n", kind, r)
    emit(
        'Ema_Model_Destroy(m);m=load(MOD_SIM_SEQ,n);rows(m,"sequences",n,OBJ_SEQ_RUN,"run");Ema_Model_Destroy(m);}REQUIRE(!fclose(out),"snapshot");'
    )
    finish()
    emit(
        'static void graph(char *mode){if(!strcmp(mode,"process"))make_fsm();else if(!strcmp(mode,"devices"))make_devices();else if(!strcmp(mode,"net"))make_nets();else if(!strcmp(mode,"sequences"))make_sequences();else if(!strcmp(mode,"read"))read_graph();else REQUIRE(0,"graph mode");}'
    )
    return "\n".join(helpers + buf) + "\n"
