"""逻辑视图坐标、端口标注和离线几何检查。坐标指向设备中心或注释左上角。"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from itertools import accumulate, combinations
import math
import re
from statistics import median
from typing import NamedTuple
import unicodedata


# 对应 pkt_image.DEFAULT_BOX 的可视尺寸，不是 PT 工程的坐标上限。
WIDTH, HEIGHT = 1895, 690
STYLES = ("layered", "star", "sites", "vlan")
_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


class Rect(NamedTuple):
    x: float
    y: float
    w: float
    h: float

    @property
    def center(self):
        return self.x + self.w / 2, self.y + self.h / 2

    def pad(self, n):
        return Rect(self.x - n, self.y - n, self.w + 2*n, self.h + 2*n)

    def inside(self):
        return 0 <= self.x <= WIDTH - self.w and 0 <= self.y <= HEIGHT - self.h

    def overlaps(self, other):
        return (self.x < other.x + other.w and other.x < self.x + self.w and
                self.y < other.y + other.h and other.y < self.y + self.h)

    def cuts(self, p, q):
        # 分离轴为 x、y 和线段法向量，包含水平、垂直及端点落在矩形内的情况。
        dx, dy = q[0] - p[0], q[1] - p[1]
        x, y = self.center
        return (abs(2*x - p[0] - q[0]) <= self.w + abs(dx) and
                abs(2*y - p[1] - q[1]) <= self.h + abs(dy) and
                2*abs(dx*(y-p[1]) - dy*(x-p[0])) <= self.w*abs(dy) + self.h*abs(dx))


class Label(NamedTuple):
    kind: str
    owner: str
    rect: Rect
    text: str


def text_width(value, size):
    """固定字宽预算，布局不随本机安装的字体变化。"""
    def em(c):
        if unicodedata.east_asian_width(c) in "WF":
            return 1
        if c in "ilI./ :|-":
            return .34
        if c in "MWmw@%":
            return .94
        return .72 if c.isupper() else .61
    return math.ceil(sum(map(em, value)) * size)


def role(device):
    kind = device.get("kind", "").lower()
    model = device.get("model", "").lower()
    if "wrt" in model or "wirelessrouter" in kind:
        return "wireless"
    if "switch" in kind or model.startswith(("295", "296", "356", "365", "switch")):
        return "switch"
    if "router" in kind or model.startswith(("18", "19", "28", "29", "isr", "router")):
        return "router"
    for name in ("server", "laptop", "pc"):
        if name in kind or model.startswith(name):
            return name
    return "other"


def group(device, style):
    if style == "sites":
        return device.get("site") or ""
    if style == "vlan" and device.get("vlan") is not None:
        return f"VLAN {device['vlan']}"
    return ""


def _point(item, path):
    for key in ("x", "y"):
        v = item.get(key)
        if type(v) not in (int, float) or not -1e9 < v < 1e9:
            raise ValueError(f"{path}.{key}: 需要有效的坐标数值")
    return item["x"], item["y"]


def _index(plan, moving=False):
    devices, edges, notes = {}, {}, []
    for i, d in enumerate(plan.get("devices", [])):
        if not d.get("id") or d["id"] in devices:
            raise ValueError(f"devices[{i}].id: 设备 ID 缺失或重复")
        for key in ("site", "name", "model"):
            if key in d and (not isinstance(d[key], str) or _INVALID_XML.search(d[key])):
                raise ValueError(f"devices[{i}].{key}: 需要有效的 XML 文字")
        if not moving or d.get("locked"):
            _point(d, f"devices[{i}]")
        devices[d["id"]] = d
    for i, link in enumerate(plan.get("links", [])):
        if not link.get("id") or link["id"] in edges:
            raise ValueError(f"links[{i}].id: 链路 ID 缺失或重复")
        ends = []
        for side in ("a", "b"):
            ident, _, port = str(link.get(side, "")).partition(":")
            if ident not in devices or not port:
                raise ValueError(f"links[{i}].{side}: 找不到设备或缺少端口")
            ends.append(ident)
        edges[link["id"]] = tuple(ends)
    for i, n in enumerate(plan.get("notes", [])):
        key = f"notes[{i}]"
        x, y = _point(n, key)
        if not isinstance(n.get("text"), str) or _INVALID_XML.search(n["text"]):
            raise ValueError(f"{key}.text: 需要有效的 XML 文字")
        lines = n["text"].splitlines() or [""]
        w = max(text_width(s, 15) for s in lines) + 30
        notes.append(Label("note", key, Rect(x, y, w, len(lines)*21+15), n["text"]))
    return devices, edges, notes


def _captions(d, x, y):
    name, model = d.get("name") or d["id"], d.get("model", "")
    address = d.get("ip") or d.get("ipv6")
    if address:
        model = "  ·  ".join(v for v in (model, "DHCP" if address == "dhcp" else address) if v)
    for kind, value, size, offset in (("name", name, 18, 29), ("detail", model, 14, 51)):
        if value:
            w = text_width(value, size) + 6
            yield Label(kind, d["id"], Rect(x-w/2, y+offset, w, 20), value)


def _priority(d):
    return {"router": 0, "wireless": 0, "switch": 1}.get(role(d), 2)


def _columns(ids, devices, adj, ingress):
    """按跳数分层，同一层的设备按上一层邻居的平均位置排列。"""
    todo = {k for k in ids if adj[k]}
    isolated = sorted(set(ids) - todo)
    columns = []
    top = 0
    while todo:
        roots = todo & ingress
        if not roots:
            roots = {min(todo, key=lambda k: (_priority(devices[k]), -len(adj[k]), k))}
        row = sorted(roots)
        component = []
        while row:
            component.append(row)
            todo.difference_update(row)
            order = {k: i for i, k in enumerate(row)}
            parents = defaultdict(list)
            for k in row:
                for neighbour in adj[k] & todo:
                    parents[neighbour].append(order[k])
            row = sorted(parents, key=lambda k: (sum(parents[k])/len(parents[k]), k))
        height = max(map(len, component))
        for i, members in enumerate(component):
            if i == len(columns):
                columns.append([])
            for j, key in enumerate(members):
                columns[i].append((key, top+(height-len(members))/2+j))
        top += height
    if isolated:
        while len(columns) < math.ceil(math.sqrt(len(isolated))):
            columns.append([])
        for i, key in enumerate(isolated):
            columns[i % len(columns)].append((key, top+i//len(columns)))
        top += math.ceil(len(isolated)/len(columns))
    return columns, top


def _layered(devices, adj, style):
    groups = defaultdict(list)
    for key, d in devices.items():
        groups[group(d, style)].append(key)
    blocks = []
    for ids in groups.values():
        members = set(ids)
        ingress = {k for k in ids if adj[k] - members}
        blocks.append(_columns(ids, devices, adj, ingress))
    positions = {}

    def place(block, left, top):
        for col in block[0]:
            for k, y in col:
                positions[k] = (left, top+y)
            left += 1
        return left

    if len(blocks) == 1:
        place(blocks[0], 0, 0)
        height = blocks[0][1]
    else:
        # 共享设备或外联最多的站点在左，面向各接入分区的网关相对。
        def degree(name):
            ids = set(groups[name])
            return sum(len(adj[k]-ids) for k in ids)
        core = "" if "" in groups else max(groups, key=degree)
        backbone = blocks.pop(list(groups).index(core))
        if degree(core):
            backbone[0].reverse()
        rows = sum(b[1] for b in blocks)
        height = max(rows, backbone[1])
        left = place(backbone, 0, (height-backbone[1])/2)
        top = (height-rows)/2
        for block in blocks:
            place(block, left, top)
            top += block[1]

    last = max(p[0] for p in positions.values())
    dy = min(212, 540 / max(1, height-1))
    # 留出扇出空间。越陡的跨列连线越容易藏在上方设备的名称下。
    gaps = [382] * last
    for k, (x, y) in positions.items():
        for peer in adj[k]:
            col, row = positions[peer]
            if col == x+1:
                gaps[x] = max(gaps[x], abs(row-y)*dy*3)
    xs = list(accumulate(gaps, initial=0))
    scale = min(1, (WIDTH-320)/max(1, xs[-1]))
    return {k: (xs[x]*scale, y*dy) for k, (x, y) in positions.items()}


def _star(devices, adj):
    hub = min(devices, key=lambda k: (-len(adj[k]), _priority(devices[k]), k))
    seeds = sorted(adj[hub], key=lambda k: (-len(adj[k]), _priority(devices[k]), k))
    # 非纯星形时把下游设备留在父节点一侧，独立连通分量也各自占一个方向。
    sides = {k: i % 2 for i, k in enumerate(seeds)}
    todo = set(devices) - set(seeds) - {hub}
    frontier = seeds.copy()
    while todo:
        if not frontier:
            root = min(todo, key=lambda k: (-len(adj[k]), _priority(devices[k]), k))
            sides[root] = len(seeds) % 2
            seeds.append(root)
            todo.remove(root)
            frontier.append(root)
        next_row = []
        for k in frontier:
            for neighbour in sorted(adj[k] & todo):
                sides[neighbour] = sides[k]
                todo.remove(neighbour)
                next_row.append(neighbour)
        frontier = next_row
    positions = {hub: (0, 0)}
    # 椭圆两端的弧形避开图标正下方的名称和端口三角。
    for side, sign in enumerate((-1, 1)):
        ids = [k for k in sides if sides[k] == side]
        columns, height = _columns(ids, devices, adj, set(seeds))
        dy = min(220, 440 / max(1, height-1))
        radius = 730 if height > 2 else 425
        for depth, col in enumerate(columns):
            for key, row in col:
                y = (row - (height-1)/2) * dy
                x = radius * math.sqrt(1 - (y/530)**2) + depth*320
                positions[key] = (sign*x, y)
    xs = [v[0] for v in positions.values()]
    scale = min(1, (WIDTH-320)/max(1, max(xs)-min(xs)))
    return {k: (x*scale, y) for k, (x, y) in positions.items()}


def _footprint(d, x, y):
    w = max(76, *(c.rect.w for c in _captions(d, x, y)))
    return Rect(x-w/2, y-26, w, 98).pad(4)


def _available(d, point, taken, peers):
    """保持原位优先，遇到锁定设备、注释或边界时尝试最近的空位。"""
    x, y = point
    def free(p):
        r = _footprint(d, *p)
        return r.inside() and not any(r.overlaps(b) for b in taken)

    def penalty(p):
        return sum(500 for a, b in peers if abs(a-p[0]) < max(150, abs(b-p[1])))

    if free(point) and not penalty(point):
        return point
    choices = [(a, b) for a in range(115, WIDTH-90, 132) for b in (y, *range(78, HEIGHT-80, 128))]
    def cost(p):
        return math.dist(p, point) + penalty(p)
    return min(filter(free, choices), key=cost, default=(x, y))


def arrange(plan, style=None):
    """复制规划，只写入布局方式和未锁定设备的逻辑坐标。"""
    if style is None:
        style = plan.get("layout", "layered")
    if style not in STYLES:
        raise ValueError(f"layout: 需要 {' / '.join(STYLES)}")
    result = deepcopy(plan)
    result["layout"] = style
    devices, edges, notes = _index(result, moving=True)
    if not devices:
        return result
    adj = {k: set() for k in devices}
    for a, b in edges.values():
        adj[a].add(b)
        adj[b].add(a)
    coords = _star(devices, adj) if style == "star" else _layered(devices, adj, style)
    fixed = {k: (d["x"], d["y"]) for k, d in devices.items() if d.get("locked")}

    def offset(axis, low, high):
        values = [v[axis] for v in coords.values()]
        deltas = [p[axis]-coords[k][axis] for k, p in fixed.items()]
        mid = median(deltas) if deltas else (low+high-min(values)-max(values))/2
        return max(low-min(values), min(mid, high-max(values)))

    ox, oy = offset(0, 160, WIDTH-160), offset(1, 62, HEIGHT-88)
    taken = [n.rect for n in notes] + [_footprint(devices[k], *p) for k, p in fixed.items()]
    for k, (x, y) in coords.items():
        if k in fixed:
            continue
        d = devices[k]
        point = round(ox+x), round(oy+y)
        peers = [fixed[n] for n in adj[k] if n in fixed]
        fixed[k] = _available(d, point, taken, peers)
        d["x"], d["y"] = fixed[k]
        taken.append(_footprint(d, *fixed[k]))
    return result


def _short_port(endpoint, dce):
    key, port = endpoint.split(":", 1)
    for name, short in (("FastEthernet", "Fa"), ("GigabitEthernet", "Gi"), ("Ethernet", "Et"),
                        ("TenGigabitEthernet", "Te"), ("Serial", "Se")):
        if port.startswith(name):
            port = short + port[len(name):].strip()
            break
    return port + (" · DCE" if dce == key else "")


def _port_label(key, text, p, q, boxes, segments):
    width = text_width(text, 14) + 10
    length = max(1, math.dist(p, q))
    dx, dy = (q[0]-p[0])/length, (q[1]-p[1])/length
    # 文本水平放置。沿法向投影半个包围框，留出引线与文字的间隔。
    gap = abs(dy)*width/2 + abs(dx)*10 + 5
    nx, ny = (-dy, dx) if dx < 0 else (dy, -dx)
    reach = min(.35*length, max(89, width/2+50, length*.25))
    best, cost = None, math.inf
    for distance in (reach, length*.39, reach*.75, length*.47):
        for side in (1, -1, 2, -2):
            x = p[0]+dx*distance + side*nx*gap
            y = p[1]+dy*distance + side*ny*gap
            rect = Rect(x-width/2, y-10, width, 20)
            score = (not rect.inside()) + sum(rect.pad(2).overlaps(b.rect) for b in boxes)
            # 端口标注要更靠近所属线段，否则在多条辐射线之间容易读错端口。
            for ident, (a, b) in segments.items():
                if ident == key:
                    continue
                ax, ay = b[0]-a[0], b[1]-a[1]
                t = ((x-a[0])*ax + (y-a[1])*ay) / max(1, ax*ax+ay*ay)
                t = min(1, max(0, t))
                if rect.cuts(a, b):
                    score += 2
                elif math.hypot(a[0]+ax*t-x, a[1]+ay*t-y) < abs(side)*gap+3:
                    score += .25
            if score < cost:
                best, cost = rect, score
            if cost == 0:
                return Label("port", key, best, text)
    return Label("port", key, best, text)


def _intersection(p, q, r, s):
    def cross(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    u, v = cross(p, q, r), cross(p, q, s)
    if u*v < 0 and cross(r, s, p)*cross(r, s, q) < 0:
        return "link-crossing"
    if abs(u) < 1e-6 and abs(v) < 1e-6 and max(min(p, q), min(r, s)) < min(max(p, q), max(r, s)):
        return "link-overlap"
    return None


def _geometry(plan):
    devices, edges, notes = _index(plan)
    points = {k: (d["x"], d["y"]) for k, d in devices.items()}
    segments = {key: (points[a], points[b]) for key, (a, b) in edges.items()}
    boxes = list(notes)
    for k, (x, y) in points.items():
        boxes.append(Label("icon", k, Rect(x-32, y-24, 64, 48), ""))
        boxes.extend(_captions(devices[k], x, y))
    for link in plan.get("links", []):
        key = link["id"]
        p, q = segments[key]
        for side, a, b in (("a", p, q), ("b", q, p)):
            text = _short_port(link[side], link.get("dce"))
            boxes.append(_port_label(key, text, a, b, boxes, segments))

    issues, reported = [], set()
    def warn(code, message, *ids):
        if (code, ids) in reported:
            return
        reported.add((code, ids))
        issues.append({"severity": "warning", "code": code, "ids": list(ids), "message": message})

    for a, b in combinations(segments, 2):
        code = _intersection(*segments[a], *segments[b])
        if code:
            warn(code, "链路交叉" if code == "link-crossing" else "链路共线重叠", a, b)
    for a, b in combinations(boxes, 2):
        if a.rect.overlaps(b.rect):
            if a.kind == b.kind == "icon":
                warn("device-overlap", "设备图标重叠", a.owner, b.owner)
            else:
                warn("label-overlap", "设备名、端口标签或注释被遮挡", a.owner, b.owner)
    for box in boxes:
        if not box.rect.inside():
            warn("out-of-bounds", f"超出 {WIDTH} × {HEIGHT} 逻辑视图可见区域", box.owner)
        for key, (p, q) in segments.items():
            if box.kind == "icon" and box.owner in edges[key]:
                continue
            if box.rect.cuts(p, q):
                if box.kind == "icon":
                    warn("link-through-device", "链路穿过其他设备", key, box.owner)
                else:
                    warn("label-overlap", "链路穿过文字或注释", key, box.owner)
    # PT 8.2.0 截图中，端口三角约在距设备中心 37 像素处，名称固定在下方。
    for key, (a, b) in edges.items():
        for k, other in ((a, b), (b, a)):
            p, q = points[k], points[other]
            t = min(.45, 37/max(1, math.dist(p, q)))
            dx, dy = (q[0]-p[0])*t, (q[1]-p[1])*t
            d = devices[k]
            w = max(text_width(v, 11) for v in (d.get("name") or k, d.get("model", "")))
            if dy >= 13 and abs(dx) < w/2+6:
                warn("port-obscured", "PT 设备文字可能遮住端口三角，建议横向拉开", k, key)
    return devices, segments, boxes, issues


def check(plan):
    """检查给定坐标，不触发重排。"""
    return _geometry(plan)[-1]


def render(plan, path):
    """按文件后缀导出当前逻辑视图，保留已有坐标和诊断。"""
    from .rendering import draw
    return draw(plan, path, *_geometry(plan))
