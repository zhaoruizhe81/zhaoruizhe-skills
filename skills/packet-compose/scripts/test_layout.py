"""布局算法、PT 遮挡反例和两种预览的定向回归。"""
from copy import deepcopy
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image

from pkt_compose import layout


def _example(name="basic-lan"):
    return json.loads((Path(__file__).resolve().parents[1] / "examples" / name / "plan.json").read_text())


def two_sites():
    """沿用真实 basic-lan 的网关和链路，用串口连接分部的独立 LAN。"""
    p = _example()
    p.update(id="branch-wan", layout="sites")
    for d in p["devices"]:
        d["site"] = "南京总部"
        d.pop("x")
        d.pop("y")
    p["devices"][0]["modules"] = [{"slot": 0, "model": "WIC-2T"}]
    p["devices"][0]["interfaces"]["Serial0/0/0"] = {"ip": "10.0.0.1/30"}
    p["devices"] += [
        {"id": "R2", "site": "苏州分部", "model": "1841", "interfaces": {
            "Serial0/0/0": {"ip": "10.0.0.2/30"}, "FastEthernet0/0": {"ip": "192.168.48.1/24"}}},
        {"id": "Web", "site": "苏州分部", "model": "Server-PT",
         "ip": "192.168.48.12/24", "gateway": "192.168.48.1"},
    ]
    p["links"] += [
        {"id": "wan", "a": "R1:Serial0/0/0", "b": "R2:Serial0/0/0", "type": "serial",
         "dce": "R1", "clock": 64000},
        {"id": "branch", "a": "R2:FastEthernet0/0", "b": "Web:FastEthernet0", "type": "cross"},
    ]
    p["notes"] = [{"x": 1040, "y": 525, "text": "广域网  10.0.0.0/30\n时钟源  R1  ·  64 kbit/s"}]
    return p


def _coords(p):
    return {d["id"]: (d["x"], d["y"]) for d in p["devices"]}


def _codes(p):
    return {issue["code"] for issue in layout.check(p)}


def test_layout_preserves_plan_and_lock(tmp):
    p = _example()
    p["devices"][0].update(name="核心路由器", locked=True, x=302.5, y=280.25)
    p["devices"][1].update(ios=["hostname SW1"], startup=["hostname SW1"])
    p["source"] = {"unknown": [2, 3]}
    before = deepcopy(p)
    for style in ("layered", "star", "sites", "vlan"):
        a = layout.arrange(p, style)
        assert a["layout"] == style
        assert a == layout.arrange(a, style)
        assert not layout.check(a), layout.check(a)
        assert a["devices"][0] == before["devices"][0]
        a.pop("layout")
        for old, new in zip(before["devices"], a["devices"]):
            new.update(x=old["x"], y=old["y"])
        assert a == before
        a["source"]["unknown"].clear()
        assert p == before


def test_layout_layered_star_and_serial(tmp):
    p = _example()
    assert layout.check(p) == []
    levels = _coords(layout.arrange(p, "layered"))
    assert levels["R1"][0] < levels["SW1"][0] < levels["Client"][0] == levels["Peer"][0]
    assert levels["R1"][1] == levels["SW1"][1]
    star = layout.arrange(p, "star")
    pos = _coords(star)
    for axis in (0, 1):
        coords = [point[axis] for point in pos.values()]
        assert min(coords) < pos["SW1"][axis] < max(coords)
    assert not layout.check(star)
    serial = _example("serial")
    serial["links"][0]["type"] = "cross"
    serial["links"][1]["type"] = "serial"
    serial["devices"][1].update(x=260, y=390)
    assert "port-obscured" in _codes(serial)
    fixed = layout.arrange(serial, "layered")
    assert _coords(fixed)["Router2"][1] == _coords(fixed)["PC4"][1]
    assert fixed["links"] == serial["links"] and fixed["notes"] == serial["notes"]
    assert not layout.check(fixed)


def test_layout_sites_and_vlan(tmp):
    sites = layout.arrange(two_sites(), "sites")
    pos = _coords(sites)
    assert pos["SW1"][0] < pos["R1"][0] < pos["R2"][0] < pos["Web"][0]
    assert pos["R1"][1] == pos["R2"][1]
    assert layout.check(sites) == []
    p = _example()
    p["devices"][2].update(vlan=10)
    p["devices"][3].update(vlan=20)
    p["devices"].append({"id": "Desk", "model": "PC-PT", "vlan": 10})
    p["links"].append({"id": "desk", "a": "SW1:FastEthernet0/4", "b": "Desk:FastEthernet0"})
    vlan = layout.arrange(p, "vlan")
    pos = _coords(vlan)
    assert pos["Client"][1] < pos["Desk"][1] < pos["Peer"][1]
    assert not layout.check(vlan)
    path = Path(tmp) / "vlan.svg"
    layout.render(vlan, path)
    assert {"共享设备", "VLAN 10", "VLAN 20"} <= set(ET.parse(path).getroot().itertext())


def test_layout_dense_access_and_shared_core(tmp):
    p = _example()
    p["devices"] = p["devices"][:2]
    p["links"] = p["links"][:1]
    for i in range(6):
        key = f"Station{i}"
        p["devices"].append({"id": key, "model": "PC-PT", "vlan": (i//2+1)*10,
                             "ip": f"192.168.47.{i+2}/24"})
        p["links"].append({"id": f"access-{i}", "a": f"SW1:FastEthernet0/{i+2}", "b": key+":FastEthernet0"})
    for style in ("vlan", "star"):
        a = layout.arrange(p, style)
        assert not layout.check(a), layout.check(a)
    p = _example("ios-routing")
    a = layout.arrange(p, "vlan")
    assert not layout.check(a), layout.check(a)
    pos = _coords(a)
    assert pos["RemotePC"][0] < pos["Hub"][0] < pos["Core"][0] < pos["LabPC"][0]


def test_layout_conflicts_and_bounds(tmp):
    p = {"devices": [{"id": k, "x": x, "y": y} for k, (x, y) in zip("ABCD", (
        (190, 140), (750, 490), (190, 490), (750, 140)))],
        "links": [{"id": "first", "a": "A:Fa0", "b": "B:Fa0"},
                  {"id": "second", "a": "C:Fa0", "b": "D:Fa0"}]}
    assert any(i["code"] == "link-crossing" and i["ids"] == ["first", "second"] for i in layout.check(p))
    p["devices"][2].update(x=300, y=208.75)
    p["devices"][3].update(x=510, y=340)
    assert {"link-overlap", "link-through-device"} <= _codes(p)
    p["devices"][0].update(x=-20, y=140, locked=True)
    p["devices"][2].update(x=-20, y=140, locked=True)
    assert {"device-overlap", "out-of-bounds"} <= _codes(layout.arrange(p, "layered"))
    for d in p["devices"]:
        d.pop("locked", None)
    assert not layout.check(layout.arrange(p, "layered"))
    p = _example()
    p["notes"] = [{"x": 730, "y": 280, "text": "被遮住的说明"},
                  {"x": 1870, "y": 650, "text": "越界\n第二行"}]
    assert {"label-overlap", "out-of-bounds"} <= _codes(p)
    p["notes"].pop()
    assert not layout.check(layout.arrange(p, "layered"))


def test_layout_render_pair(tmp):
    p = layout.arrange(two_sites(), "sites")
    p["devices"][4]["name"] = "分部路由"
    p["notes"][0]["text"] += "\n维护 <10> & 复核"
    before = deepcopy(p)
    svg_path = Path(tmp) / "nested" / "拓扑.SVG"
    svg = layout.render(p, svg_path)
    root = ET.parse(svg_path).getroot()
    text = "\n".join(root.itertext())
    for value in ("南京总部", "苏州分部", "分部路由", "维护 <10> & 复核", "R1:Serial0/0/0", "Se0/0/0 · DCE",
                  "直通线", "交叉线", "串口线", "服务器", "DHCP", "Fa0/3"):
        assert value in text, value
    assert svg["format"] == "svg" and svg["path"] == str(svg_path)
    png = layout.render(p, Path(tmp) / "preview.png")
    assert png["diagnostics"] == svg["diagnostics"] == layout.check(p)
    with Image.open(png["path"]) as im:
        assert im.size == (svg["width"], svg["height"]) == (png["width"], png["height"])
        assert im.format == "PNG" and im.getcolors(128) is None
    assert p == before


def test_layout_bad_inputs(tmp):
    p = _example()
    p["links"][0]["b"] = "UNKNOWN:FastEthernet0"
    for expected, action in (
        ("links[0].b", lambda: layout.check(p)),
        ("layout", lambda: layout.arrange(_example(), "unknown")),
        ("devices[0].x", lambda: layout.arrange({"devices": [{"id": "R", "locked": True}]})),
        ("notes[0].y", lambda: layout.check({"notes": [{"x": 1, "y": float("nan")}]})),
        ("notes[0].text", lambda: layout.check({"notes": [{"x": 1, "y": 1, "text": "\x00"}]})),
        ("render.path", lambda: layout.render(_example(), Path(tmp) / "test.pkt")),
        ("render.png", lambda: layout.render({"devices": [{"id": "A", "x": 20, "y": 20},
                                                           {"id": "B", "x": 100000, "y": 100000}]},
                                             Path(tmp) / "huge.png")),
    ):
        try:
            action()
        except ValueError as exc:
            assert expected in str(exc), str(exc)
        else:
            raise AssertionError(expected)
