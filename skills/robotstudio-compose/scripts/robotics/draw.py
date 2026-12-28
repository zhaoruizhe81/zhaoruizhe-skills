"""Drawing backend imported on demand by robotics.render."""

import math
import os
import shutil
import subprocess
from bisect import bisect_right
from pathlib import Path

from .geometry import center as object_center
from .geometry import hits_box, rotate

NAVY, INK, MUTED = '#10293F', '#16344A', '#506A7D'
PAPER, RULE, WHITE = '#EFF4F8', '#D6E1E8', '#FFFFFF'
TEAL, MINT, AMBER, RED = '#007B79', '#63E1CA', '#F39B27', '#C45137'
COLORS = (TEAL, '#4365C2', '#B85029', '#8055A4', '#1977AC', '#557725', '#B54473')


def _font_paths():
    custom = os.getenv('RSQ_FONT')
    if custom:
        yield custom, 0
        return
    windows = Path(os.getenv('WINDIR', 'C:/Windows')) / 'Fonts'
    for name in ('msyh.ttc', 'simhei.ttf', 'simsun.ttc'):
        yield windows / name, 0
    yield Path.home() / 'Library/Fonts/SourceHanSansCN-Medium.otf', 0
    yield '/System/Library/Fonts/PingFang.ttc', 0
    yield '/System/Library/Fonts/STHeiti Medium.ttc', 1
    yield '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 2
    yield '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc', 0
    if shutil.which('fc-match'):
        try:
            result = subprocess.run(
                ['fc-match', '-f', '%{file}\n%{index}', 'sans-serif:lang=zh-cn'],
                capture_output=True,
                check=True,
                timeout=5,
                text=True,
            )
            path, index = result.stdout.splitlines()
            yield path, int(index)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass


class Text:
    def __init__(self):
        from PIL import ImageFont

        self.truetype = ImageFont.truetype
        self.cache = {}
        self.labels = {}
        for path, index in _font_paths():
            if not Path(path).is_file():
                continue
            try:
                font = ImageFont.truetype(str(path), 20, index=index)
                if bytes(font.getmask('机')) != bytes(font.getmask('器')):
                    self.face = str(path), index
                    return
            except (OSError, ValueError):
                continue
        raise ValueError('缺少可用中文字体，请将 RSQ_FONT 指向中文字体文件')

    def __call__(self, d, x, y, text, size, color=INK, limit=None, align='l'):
        from PIL import Image, ImageDraw

        if not text:
            return
        key = (text, size, limit, align)
        if key in self.labels:
            dx, dy, mask = self.labels[key]
            d.bitmap((x + dx, y + dy), mask, color)
            return
        if size not in self.cache:
            self.cache[size] = self.truetype(self.face[0], size, index=self.face[1])
        font = self.cache[size]
        text = ' '.join(str(text).splitlines())
        if limit and font.getlength(text) > limit:
            lo, hi = 0, len(text)
            while hi - lo > 1:
                k = (lo + hi) // 2
                test = text[: k - k // 3] + '…' + text[len(text) - k // 3 :]
                if font.getlength(test) <= limit:
                    lo = k
                else:
                    hi = k
            text = text[: lo - lo // 3] + '…' + text[len(text) - lo // 3 :]
        # Reuse glyphs across frames, keeping changing telemetry bounded per replay.
        dx, dy, right, bottom = font.getbbox(text, anchor=align + 'm')
        if right <= dx or bottom <= dy:
            return
        mask = Image.new('L', (right - dx, bottom - dy))
        ImageDraw.Draw(mask).text((-dx, -dy), text, 255, font, anchor=align + 'm')
        if len(self.labels) >= 512:
            self.labels.clear()
        self.labels[key] = dx, dy, mask
        d.bitmap((x + dx, y + dy), mask, color)


def _mix(a, b, amount):
    from PIL import ImageColor

    return tuple(round(x + (y - x) * amount) for x, y in zip(ImageColor.getrgb(a), ImageColor.getrgb(b)))


def _dot(d, xy, r, fill, edge=None, width=1):
    x, y = xy
    d.ellipse((x - r, y - r, x + r, y + r), fill, edge, width)


def _clock(seconds):
    minutes, ticks = divmod(round(seconds * 100), 6000)
    return f'{minutes:02d}:{ticks // 100:02d}.{ticks % 100:02d}'


def _offset(pose, u, v):
    x, y, yaw = pose
    dx, dy = rotate(u, v, yaw)
    return x + dx, y + dy


def _point(robot, state):
    return (state['pose'] if robot['kind'] == 'mobile' else state['tcp'])[:2]


def _rays(scan):
    x, y, yaw = scan['pose']
    ranges = scan['ranges']
    a = yaw + scan.get('angle_min', -math.pi)
    for i, r in enumerate(ranges):
        if r is not None and math.isfinite(r) and r > 0:
            angle = a + i * math.tau / len(ranges)
            yield i, r, (x + math.cos(angle) * r, y + math.sin(angle) * r)


class Floor:
    """Use one metric scale in both axes. The local image is twice the display size."""

    def __init__(self, plan, frames, text):
        from PIL import Image, ImageDraw

        self.text, self.frames, self.robots = text, frames, plan['robots']
        self.objects = plan['scene']['objects']
        self.w, self.h = plan['scene']['size']
        self.scale = min(1792 / self.w, 1000 / self.h)
        self.x0, self.y0 = 1020 - self.w * self.scale / 2, 558 + self.h * self.scale / 2
        unit = 10 ** math.floor(math.log10(108 / self.scale))
        self.tick = next(f * unit for f in (1, 2, 5, 10) if f * unit * self.scale >= 108)
        self.palette = {key: COLORS[i % len(COLORS)] for i, key in enumerate(self.robots)}
        self.base = Image.new('RGB', (2000, 1130), PAPER)
        d = ImageDraw.Draw(self.base)
        self._grid(d)
        self.obstacles = []
        for key, obj in self.objects.items():
            if obj['kind'] != 'item' and not obj.get('motion'):
                self.obstacles.append(self._object(d, obj, obj['pose'][:2], key))
        for surface in plan.get('surfaces', {}).values():
            u, v = surface['size']
            pts = [
                self.xy(
                    [surface['origin'][i] + a * surface['u'][i] + b * surface['v'][i] for i in (0, 1)]
                )
                for a, b in ((0, 0), (u, 0), (u, v), (0, v))
            ]
            d.line(pts + pts[:1], '#9960B7', 5)
        self.past = self.base.copy()
        self.ink = Image.new('L', self.base.size)
        self.index = 0

    def xy(self, point):
        return round(self.x0 + point[0] * self.scale), round(self.y0 - point[1] * self.scale)

    def _grid(self, d):
        x0, y0 = self.xy((0, 0))
        x1, y1 = self.xy((self.w, self.h))
        d.rectangle((x0, y1, x1, y0), WHITE)
        for axis, length in enumerate((self.w, self.h)):
            for i in range(1 + math.floor(length * 4 / self.tick)):
                value = i * self.tick / 4
                x, y = self.xy((0, value) if axis else (value, 0))
                d.line(
                    (x, y, x1 if axis else x, y if axis else y1),
                    '#E7EEF3' if i % 4 else '#C6D7E2',
                    1 if i % 4 else 2,
                )
                if not i % 4:
                    self.text(
                        d,
                        x - 21 if axis else x,
                        y if axis else y + 32,
                        f'{value:g}',
                        26,
                        MUTED,
                        align='r' if axis else 'm',
                    )
        d.rectangle((x0, y1, x1, y0), None, '#7592A7', 2)
        for x in (x0, x1):
            for y in (y0, y1):
                d.line((x - 8, y, x + 8, y), INK, 3)
                d.line((x, y - 8, x, y + 8), INK, 3)
        self.text(d, x1 + 28, y0, 'X', 27)
        self.text(d, x0, y1 - 31, 'Y', 27, align='m')

    def _object(self, d, obj, center, name=''):
        w, h = obj['size'][0] / 2, obj['size'][1] / 2
        pose = (*center[:2], obj['pose'][3])
        kind, dynamic = obj['kind'], bool(obj.get('motion'))
        item = kind == 'item'
        color = AMBER if item else RED if dynamic else obj.get('color', '#537587')
        fill = _mix(color, WHITE, 0.16 if item or kind == 'wall' else 0.60)
        edge = _mix(color, NAVY, 0.25)
        x, y = self.xy(center)
        if kind == 'cylinder':
            r = w * self.scale
            _dot(d, (x, y), r, fill, edge, 3)
            if r > 12:
                _dot(d, (x, y), r - 8, None, WHITE, 2)
            return x - r, y - r, x + r, y + r
        else:
            pts = [self.xy(_offset(pose, a, b)) for a, b in ((-w, -h), (w, -h), (w, h), (-w, h))]
            d.polygon(pts, fill, edge, 3)
            if item or dynamic:
                for k in (0,) if item else (-0.55, 0, 0.55):
                    a = self.xy(_offset(pose, (k - 0.22 * dynamic) * w, -0.76 * h))
                    b = self.xy(_offset(pose, (k + 0.22 * dynamic) * w, 0.76 * h))
                    d.line([a, b], WHITE if item else RED, 4)
            elif min(w, h) * self.scale > 9:
                d.line(pts[:2], edge, 6)
        if item and min(w, h) * self.scale < 5:
            _dot(d, (x, y), 8, AMBER, NAVY, 2)
        if name and obj.get('solid') and kind in ('box', 'obstacle') and abs(pose[2]) < 0.01:
            if h * self.scale > 24 and w * self.scale > 53:
                self.text(d, x, y, name, 26, INK, 2 * w * self.scale - 15, 'm')
        xs, ys = zip(*pts)
        return min(xs), min(ys), max(xs), max(ys)

    def _history(self, index):
        from PIL import ImageDraw

        if index < self.index:
            self.index, self.past = 0, self.base.copy()
            self.ink.paste(0, (0, 0, *self.ink.size))
        d = ImageDraw.Draw(self.past)
        mask = ImageDraw.Draw(self.ink)
        for k in range(self.index + 1, index + 1):
            for key, robot in self.robots.items():
                a, b = (self.frames[j]['robots'][key] for j in (k - 1, k))
                base = robot['kind'] == 'mobile' and b.get('op') not in ('move', 'path', 'arc', 'scan')
                field = 'pose' if base else 'tcp'
                p, q = self.xy(a[field]), self.xy(b[field])
                if p != q:
                    d.line((p, q), self.palette[key], 6)
                    _dot(d, q, 3, self.palette[key])
                    mask.line((p, q), 255, 8)
        self.index = index

    def _navigation(self, d, key, nav, scan):
        if scan:
            center = self.xy(scan['pose'])
            skip = max(1, math.ceil(len(scan['ranges']) / 90))
            limit = self.robots[key]['sensors']['range']
            for i, r, xy in _rays(scan):
                hit = self.xy(xy)
                if not i % skip:
                    d.line([center, hit], (7, 166, 170, 88), 2)
                if r < limit:
                    _dot(d, hit, 3, '#06928F')
        path = [self.xy(pt) for pt in nav.get('prior_path', nav.get('path', []))]
        color = self.palette[key]
        for a, b in zip(path, path[1:]):
            length = math.dist(a, b)
            for start in range(0, int(length), 28):
                segment = [
                    tuple(x + (y - x) * f / length for x, y in zip(a, b))
                    for f in (start, min(length, start + 14))
                ]
                d.line(segment, _mix(color, WHITE, 0.34), 4)

    def _robot(self, d, key, state):
        model, color = self.robots[key], self.palette[key]
        kind = model['kind']
        pose = state['pose']
        base, tcp = self.xy(pose), self.xy(state['tcp'])
        r = max(9, self.scale * model['radius'])
        _dot(d, base, r + 3, WHITE)
        _dot(d, base, r, color, NAVY, 3)
        if kind == 'mobile':
            for side in (-1, 1):
                pts = [
                    self.xy(_offset(pose, a * model['radius'], side * b * model['radius']))
                    for a, b in ((-0.43, 0.74), (0.43, 0.74), (0.43, 0.94), (-0.43, 0.94))
                ]
                d.polygon(pts, NAVY)
            arrow = [
                self.xy(_offset(pose, a * r / self.scale, b * r / self.scale))
                for a, b in ((0.78, 0), (-0.4, 0.5), (-0.18, 0), (-0.4, -0.5))
            ]
            d.polygon(arrow, WHITE)
            if math.dist(base, tcp) < r * 0.5 and not state.get('tool') and not state.get('held'):
                return []
            route = [base, tcp]
        else:
            q = state['q']
            elbow = (
                _offset(pose, model['links'][0] * math.cos(q[0]), model['links'][0] * math.sin(q[0]))
                if kind == 'arm'
                else _offset(pose, q[0], 0)
            )
            route = [base, self.xy(elbow), tcp]
        width = round(max(9, min(24, r * 0.70)))
        for a, b in zip(route, route[1:]):
            d.line((a, b), NAVY, width + 5)
            d.line((a, b), _mix(color, WHITE, 0.34), width)
            d.line((a, b), WHITE, 2)
        for x, y in route[:-1]:
            if kind == 'gantry':
                d.rectangle((x - 12, y - 12, x + 12, y + 12), WHITE, NAVY, 4)
            else:
                _dot(d, (x, y), width * 0.73, WHITE, NAVY, 4)
                _dot(d, (x, y), width * 0.32, color)
        active = state.get('tool')
        if state.get('held'):
            _dot(d, tcp, 21, None, NAVY, 4)
        else:
            _dot(d, tcp, 13, AMBER if active else WHITE, NAVY, 4)
            _dot(d, tcp, 5, NAVY if active else color)
        if active:
            _dot(d, tcp, 20, None, AMBER, 4)
            axis = state.get('axis')
            if axis and math.hypot(*axis[:2]) > 0.1:
                d.line((tcp[0], tcp[1], tcp[0] + axis[0] * 46, tcp[1] - axis[1] * 46), RED, 5)
        return zip(route, route[1:])

    def _labels(self, d, states, occupied, links):
        for key, state in states.items():
            x, y = self.xy(state['pose'])
            r = self.scale * self.robots[key]['radius'] + 7
            occupied.append((x - r, y - r, x + r, y + r))
            tx, ty = self.xy(state['tcp'])
            occupied.append((tx - 22, ty - 22, tx + 22, ty + 22))
        for i, key in enumerate(self.robots, 1):
            x, y = self.xy(states[key]['pose'])
            r = max(18, self.scale * self.robots[key]['radius'])
            for sx, sy in ((1, 0), (-1, 0), (1, -1), (-1, -1), (1, 1), (-1, 1), (0, -1), (0, 1)):
                u, v = x + sx * (r + 41), y + sy * (r + 31)
                if not (34 <= u <= 1966 and 24 <= v <= 1106):
                    continue
                if any(a - 32 < u < c + 32 and b - 22 < v < e + 22 for a, b, c, e in occupied):
                    continue
                if any(hits_box((a - u, b - v), (c - u, e - v), (45, 35)) for (a, b), (c, e) in links):
                    continue
                if self.ink.crop((u - 32, v - 22, u + 32, v + 22)).getbbox():
                    continue
                occupied.append((u - 30, v - 20, u + 30, v + 20))
                d.rounded_rectangle(occupied[-1], 8, self.palette[key], WHITE, 2)
                self.text(d, u, v - 1, f'{i:02}', 27, WHITE, align='m')
                break

    def draw(self, image, index, navigation, goals):
        from PIL import ImageDraw

        frame = self.frames[index]
        self._history(index)
        layer = self.past.copy()
        d = ImageDraw.Draw(layer, 'RGBA')
        for key, (nav, scan) in navigation.items():
            self._navigation(d, key, nav, scan)
        if navigation:
            box = self.ink.getbbox()
            if box:
                layer.paste(self.past.crop(box), box, self.ink.crop(box))
        occupied, links = self.obstacles.copy(), []
        for obj in self.objects.values():
            if obj.get('motion') and obj['kind'] != 'item':
                occupied.append(self._object(d, obj, object_center(obj, frame['t'])))
        for key, robot in self.robots.items():
            color = self.palette[key]
            start = self.xy(_point(robot, self.frames[0]['robots'][key]))
            _dot(d, start, 12, WHITE, color, 5)
            x, y = start
            occupied.append((x - 12, y - 12, x + 12, y + 12))
            if key in goals:
                x, y = self.xy(goals[key])
                r = 18
                d.polygon([(x - r, y), (x, y - r), (x + r, y), (x, y + r)], WHITE, color, 5)
                _dot(d, (x, y), 5, color)
                occupied.append((x - r, y - r, x + r, y + r))
        for key, state in frame['robots'].items():
            links.extend(self._robot(d, key, state))
        for key, center in frame.get('items', {}).items():
            occupied.append(self._object(d, self.objects[key], center))
        self._labels(d, frame['robots'], occupied, links)
        image.paste(layer.reduce(2), (0, 120))


def _heatmap(result, size, extent):
    """Sample actual cells at pixel centers. Hole boundaries can split cells unevenly."""
    import numpy as np
    from PIL import Image

    grid = np.asarray(result['grid'], dtype=float)
    if grid.ndim != 2 or not grid.size or not np.isfinite(grid).all():
        raise ValueError('verdict.surfaces.grid 需要非空有限二维剂量网格')
    indices = []
    for axis, pixels, length, cells in zip(('u', 'v'), size, extent, grid.shape[::-1]):
        edges = result.get(axis + '_edges')
        if edges is None:
            edges = np.linspace(0, length, cells + 1)
        coords = (np.arange(pixels) + 0.5) * (length / pixels)
        indices.append(np.clip(np.searchsorted(edges, coords, side='right') - 1, 0, cells - 1))
    u, v = indices
    samples = grid[v[::-1, None], u]
    peak = max(0.0, float(grid.max()))
    colors = np.array([(217, 229, 236), (45, 112, 159), (0, 155, 146), (149, 211, 142), (255, 189, 69)])
    rgb = np.stack(
        [
            np.interp(samples / (peak or 1), np.linspace(0, 1, len(colors)), channel)
            for channel in colors.T
        ],
        axis=-1,
    ).astype('uint8')
    rgb[samples < 0] = (255, 255, 255)
    return Image.fromarray(rgb), peak


class SurfaceView:
    def __init__(self, process, surface, frames):
        from PIL import Image

        self.process, self.surface = process, surface
        self.index = bisect_right(frames, process['start'], key=lambda f: f['t']) - 1
        w, h = surface['size']
        self.scale = min(335 / w, 152 / h)
        self.size = max(1, round(w * self.scale)), max(1, round(h * self.scale))
        self.pos = 1220 - self.size[0] // 2, 549 - self.size[1] // 2
        self.trail = Image.new('RGB', self.size, '#DFE9F0')
        self.final = None

    def _uv(self, pt):
        delta = [a - b for a, b in zip(pt, self.surface['origin'])]
        u, v = (sum(a * b for a, b in zip(delta, self.surface[k])) for k in ('u', 'v'))
        return round(u * self.scale), self.size[1] - 1 - round(v * self.scale)

    def update(self, frames, index, result):
        from PIL import ImageDraw

        if result and frames[index]['t'] >= self.process['end'] > self.process['start']:
            if self.final is None:
                self.final = _heatmap(result, self.size, self.surface['size'])
            return self.final
        key = self.process['robot']
        d = ImageDraw.Draw(self.trail)
        for i in range(max(1, self.index + 1), index + 1):
            state = frames[i]['robots'][key]
            if (
                self.process['start'] < frames[i]['t'] <= self.process['end']
                and state.get('tool')
                and state.get('step') == self.process['step']
            ):
                prev = frames[i - 1]['robots'][key]
                d.line([self._uv(prev['tcp']), self._uv(state['tcp'])], TEAL, 3)
        self.index = index
        for u, v, w, h in self.surface.get('holes', []):
            y = self.size[1] - 1 - v * self.scale
            d.rectangle((u * self.scale, y - h * self.scale, (u + w) * self.scale, y), WHITE, '#ADBECD')
        pane = self.trail.copy()
        state = frames[index]['robots'][key]
        if state.get('step') == self.process['step']:
            _dot(
                ImageDraw.Draw(pane),
                self._uv(state['tcp']),
                6,
                AMBER if state.get('tool') else WHITE,
                NAVY,
                2,
            )
        return pane, None


def _operation(op):
    return {
        'idle': '待机',
        'navigate': '导航',
        'move': '直线移动',
        'path': '路径跟随',
        'arc': '圆弧移动',
        'grip': '夹取',
        'release': '释放',
        'scan': '表面加工',
        'delay': '延时',
        'set': '设置信号',
        'wait': '等待信号',
        'acquire': '申请资源',
        'free': '释放资源',
        'sample': '传感采样',
    }.get(op, op or '待机')


class Replay:
    size = (1440, 810)

    def __init__(self, plan, trace, verdict, speed):
        self.plan, self.verdict, self.speed = plan, verdict, speed
        self.frames = trace['frames']
        self.end = self.frames[-1]['t']
        self.text = Text()
        self.floor = Floor(plan, self.frames, self.text)
        self.names = list(plan['robots'])
        self.numbers = {name: f'{n:02}' for n, name in enumerate(self.names, 1)}
        self.navigation = {nav['step']: nav for nav in trace.get('navigation', [])}
        self.processes = sorted(trace.get('processes', []), key=lambda r: r['start'])
        self.by_step = {row['step']: row for row in self.processes}
        self.events = sorted(trace.get('events', []), key=lambda e: e['t'])
        self.view = None
        self.goals, targets = {}, {}
        for name, task in plan.get('tasks', {}).items():
            rid = task.get('robot')
            for i, step in enumerate(task['steps'], 1):
                target = step.get('goal', step.get('to'))
                if step['op'] == 'path':
                    target = step['points'][-1]
                if target:
                    targets[f'{name}/{i}'] = target
                    self.goals.setdefault(rid, target)
        for step, nav in self.navigation.items():
            if nav.get('path'):
                targets.setdefault(step, nav['path'][-1])
                self.goals.setdefault(nav['robot'], targets[step])
        for check in plan.get('checks', []):
            if check['kind'] in ('base', 'position'):
                self.goals.setdefault(check['robot'], check['at'])
        self.goal_changes = {key: [] for key in self.names}
        for i, frame in enumerate(self.frames):
            for key, state in frame['robots'].items():
                target = targets.get(state.get('step'))
                changes = self.goal_changes[key]
                if target and (not changes or target != changes[-1][1]):
                    changes.append((i, target))
        self.base = self._layout()

    def _layout(self):
        from PIL import Image, ImageDraw

        image = Image.new('RGB', self.size, WHITE)
        d, label = ImageDraw.Draw(image), self.text
        d.rectangle((0, 0, 1440, 77), NAVY)
        d.rectangle((0, 78, 999, 723), PAPER)
        d.line((1000, 78, 1000, 723), RULE)
        # A jointed arm beside the title identifies the replay in both stills and video.
        joints = [(38, 53), (49, 25), (68, 37)]
        d.line(joints, MINT, 5)
        for pt in joints:
            _dot(d, pt, 6, NAVY, MINT, 3)
        d.line((26, 60, 51, 60), MINT, 3)
        label(d, 91, 24, '机器人仿真   /   离线复盘', 14, MINT)
        label(d, 90, 51, self.plan['title'], 25, WHITE, 730)
        label(d, 838, 39, '仿真时间', 16, '#C4D7E5')
        label(d, 1169, 39, '/  ' + _clock(self.end), 18, '#C4D7E5', 114, 'r')
        label(d, 1232, 39, f'{self.speed:g} ×', 18, MINT, 80, 'm')
        d.line((1288, 24, 1288, 54), '#426076')
        label(d, 28, 105, '俯视平面', 19)
        label(d, 126, 105, 'XY', 16, MUTED)
        label(
            d,
            971,
            105,
            f'{self.floor.w:g} × {self.floor.h:g} m       网格 {self.floor.tick:g} m',
            16,
            MUTED,
            520,
            'r',
        )
        label(d, 1028, 109, '设备状态', 20)
        d.line((1028, 136, 1412, 136), RULE)
        d.line((1000, 387, 1440, 387), RULE)
        d.rectangle((0, 724, 1440, 810), NAVY)
        label(d, 29, 766, '时间轴', 17, WHITE)
        d.rounded_rectangle((116, 750, 1300, 756), 3, '#436074')
        if self.end:
            for i in range(9):
                x = 116 + i * 148
                d.line((x, 761, x, 766), '#68869D')
                label(d, x, 784, f'{(self.end * i / 8):.3g} s', 14, '#BCD1DF', 115, 'm')
        return image

    def _time(self, d, t, last):
        self.text(d, 1044, 38, _clock(t), 24, WHITE, 137, 'r')
        color, status = MINT, '运行中'
        if last:
            color, status = (MINT, '验收通过') if self.verdict['ok'] else ('#FFA584', '未通过')
        _dot(d, (1316, 39), 5, color)
        self.text(d, 1332, 39, status, 18, color)
        progress = t / self.end if self.end else 1.0
        x = round(116 + 1184 * progress)
        d.rectangle((116, 750, x, 756), MINT)
        _dot(d, (x, 753), 9, WHITE, TEAL, 3)
        self.text(d, 1407, 764, f'{progress:.1%}', 20, MINT, 91, 'r')

    def _legend(self, d, navigation):
        entries = ['起点']
        if self.goals:
            entries.append('目标')
        entries.append('已走轨迹')
        if any(v[0].get('path') for v in navigation.values()):
            entries.append('规划路径')
        if any(v[1] for v in navigation.values()):
            entries.append('激光扫描')
        if self.plan.get('surfaces'):
            entries.append('加工面')
        if any(o.get('motion') for o in self.floor.objects.values()):
            entries.append('动态障碍')
        if any(o['kind'] == 'item' for o in self.floor.objects.values()):
            entries.append('物料')
        gap = min(122, 958 / len(entries))
        for i, entry in enumerate(entries):
            x = round(503 + gap * (i - (len(entries) - 1) / 2) - 36)
            if entry == '起点':
                _dot(d, (x, 700), 6, WHITE, TEAL, 2)
            elif entry == '目标':
                d.polygon([(x - 8, 700), (x, 692), (x + 8, 700), (x, 708)], WHITE, TEAL, 2)
            elif entry == '规划路径':
                for a in (-10, -2, 6):
                    d.line((x + a, 700, x + a + 4, 700), TEAL, 2)
            elif entry == '动态障碍':
                d.rectangle((x - 8, 694, x + 8, 706), '#F2C4B9', RED)
                d.line((x - 3, 704, x + 3, 696), RED, 2)
            elif entry == '物料':
                d.rectangle((x - 7, 694, x + 7, 706), AMBER, NAVY)
                d.line((x, 695, x, 705), WHITE, 2)
            elif entry == '激光扫描':
                for a in (-7, 0, 7):
                    d.line((x - 7, 700, x + 8, 700 + a), '#06928F', 1)
            else:
                d.line((x - 9, 700, x + 9, 700), '#9960B7' if entry == '加工面' else TEAL, 3)
            self.text(d, x + 18, 699, entry, 15, MUTED)

    def _devices(self, d, frame):
        label, names = self.text, self.names
        pages = math.ceil(len(names) / 3)
        turn = min(self.speed * 3, self.end / pages) if self.end else 1
        page = int(frame['t'] / turn) % pages
        summary = f'{len(names)} 台设备'
        if pages > 1:
            summary += f'    {page + 1} / {pages} 页'
        label(d, 1412, 109, summary, 15, MUTED, align='r')
        visible = names[page * 3 : page * 3 + 3]
        for i, key in enumerate(visible):
            y = 162 + i * (81 if len(visible) == 3 else 120)
            r, color = frame['robots'][key], self.floor.palette[key]
            kind = self.plan['robots'][key]['kind']
            typ = {'mobile': '移动底盘', 'gantry': '龙门机构', 'arm': '机械臂'}[kind]
            d.rounded_rectangle((1028, y - 12, 1062, y + 12), 5, color)
            label(d, 1045, y - 1, self.numbers[key], 16, WHITE, align='m')
            label(d, 1073, y, key, 18, INK, 222)
            op = '夹持中' if r.get('held') else '工具开启' if r.get('tool') else _operation(r.get('op'))
            label(d, 1412, y, op, 17, color, 106, 'r')
            a, b, c = r['q']
            x, yb, yaw = r['pose']
            if kind == 'arm':
                data = f'J1 {math.degrees(a):.1f}°    J2 {math.degrees(b):.1f}°    Z {c:.2f} m'
            elif kind == 'mobile':
                data = f'X {x:.2f}    Y {yb:.2f} m    航向 {math.degrees(yaw):.1f}°'
            else:
                data = f'X {a:.2f}    Y {b:.2f}    Z {c:.2f} m'
            label(d, 1028, y + 30, typ, 15, MUTED)
            label(d, 1412, y + 30, data, 15, MUTED, 305, 'r')
            if len(visible) < 3:
                label(d, 1028, y + 62, '夹持物料' if r.get('held') else '执行步骤', 15, MUTED)
                label(
                    d,
                    1412,
                    y + 62,
                    r.get('held') or r.get('step') or _operation(r.get('op')),
                    16,
                    INK,
                    290,
                    'r',
                )
            if len(visible) == 1:
                d.line((1028, y + 88, 1412, y + 88), RULE)
                label(d, 1028, y + 118, '工具中心点    /    世界坐标 · m', 15, MUTED)
                for j, (axis, coord) in enumerate(zip('XYZ', r['tcp'])):
                    left = 1028 + 135 * j
                    label(d, left, y + 160, axis, 16, color)
                    label(d, left + 22, y + 160, f'{coord:.3f}', 22, INK, 101)
                if kind == 'mobile' and r.get('op') == 'navigate' and r.get('wheels'):
                    left, right = r['wheels']
                    detail = f'轮角    左 {left:.2f} rad      右 {right:.2f} rad'
                elif r.get('step') in self.by_step:
                    detail = f'工具 {"开启" if r.get("tool") else "关闭"}'
                    if r.get('axis'):
                        detail += '      轴向  (' + ',  '.join(f'{q:.2f}' for q in r['axis']) + ')'
                else:
                    detail = f'底座位置    X {x:.2f}    Y {yb:.2f} m      朝向 {math.degrees(yaw):.1f}°'
                label(d, 1028, y + 197, detail, 15, MUTED, 382)

    def _surface(self, image, d, process, i):
        name = process['surface']
        surface = self.plan['surfaces'][name]
        if not self.view or self.view.process is not process or i < self.view.index:
            self.view = SurfaceView(process, surface, self.frames)
        t, label = self.frames[i]['t'], self.text
        result = self.verdict.get('surfaces', {}).get(process['step'])
        pane, peak = self.view.update(self.frames, i, result)
        label(d, 1028, 418, '剂量热图' if peak is not None else '工具轨迹', 20)
        label(d, 1412, 418, name, 17, TEAL, 272, 'r')
        w, h = surface['size']
        label(d, 1028, 447, f'加工面  {w:g} × {h:g} m', 15, MUTED, 205)
        label(d, 1412, 447, process['step'], 15, MUTED, 170, 'r')
        x, y = self.view.pos
        u, v = self.view.size
        image.paste(pane, (x, y))
        d.rectangle((x - 1, y - 1, x + u, y + v), None, '#7290A3')
        label(d, x - 17, y + 6, 'V', 14, MUTED)
        label(d, x + u + 8, y + v - 5, 'U', 14, MUTED)
        if peak is not None:
            label(d, 1028, 655, f'覆盖率   {result["coverage"]:.1%}', 17, TEAL, 181)
            label(d, 1412, 655, f'均匀度   {result["uniformity"]:.1%}', 17, TEAL, 181, 'r')
            label(d, 1028, 692, f'有效面积 {result["area"]:.3g} m²', 15, MUTED, 178)
            label(d, 1220, 692, '0', 14, MUTED)
            if peak > 0:
                ramp = {'grid': [[k / 95 for k in range(96)]]}
                image.paste(_heatmap(ramp, (96, 9), (1, 1))[0], (1236, 689))
            label(d, 1412, 692, f'{peak:.3g} s', 14, MUTED, 76, 'r')
        else:
            start, end = process['start'], process['end']
            progress = min(1.0, max(0.0, (t - start) / (end - start))) if end > start else 0.0
            status = '等待加工' if t <= start else '结束' if t >= end else '加工中'
            label(d, 1028, 655, status, 17, TEAL)
            label(d, 1412, 655, f'工序时间   {progress:.1%}', 16, MUTED, align='r')
            d.rounded_rectangle((1028, 684, 1412, 691), 3, RULE)
            if progress:
                d.rectangle((1028, 684, 1028 + 384 * progress, 691), TEAL)

    def _laser(self, d, key, scan):
        label = self.text
        label(d, 1028, 418, '激光扫描', 20)
        label(d, 1412, 418, self.numbers[key] + '   /   ' + key, 16, TEAL, 267, 'r')
        x, y, _ = scan['pose']
        limit = self.plan['robots'][key]['sensors']['range']
        center = (1137, 564)
        for radius in (104, 78, 52, 26):
            _dot(d, center, radius, PAPER, '#C5D5DF')
        d.line((1033, 564, 1241, 564), '#C5D5DF')
        d.line((1137, 460, 1137, 668), '#C5D5DF')
        hits = []
        for _, r, (a, b) in _rays(scan):
            if r < limit:
                hits.append(r)
                _dot(d, (1137 + (a - x) * 104 / limit, 564 - (b - y) * 104 / limit), 2, TEAL)
        _dot(d, center, 5, NAVY)
        for j, (name, value) in enumerate(
            (
                ('扫描时刻', _clock(scan['t'])),
                ('回波 / 束数', f'{len(hits)} / {len(scan["ranges"])}'),
                ('最近回波', f'{min(hits):.2f} m' if hits else '无回波'),
            )
        ):
            label(d, 1272, 474 + j * 72, name, 15, MUTED)
            label(d, 1272, 503 + j * 72, value, 20, INK, 140)
        label(
            d,
            1028,
            695,
            f'量程  {limit:g} m     /     估计位姿    X {x:.2f}    Y {y:.2f} m',
            15,
            MUTED,
            382,
        )

    def _log(self, d, frame):
        label = self.text
        label(d, 1028, 418, '运行记录', 20)
        n = bisect_right(self.events, frame['t'], key=lambda event: event['t'])
        label(d, 1412, 418, f'{n} 条事件', 15, MUTED, align='r')
        if not n:
            label(d, 1028, 467, '等待首条事件', 17, MUTED)
        for j, row in enumerate(reversed(self.events[max(0, n - 5) : n])):
            y = 461 + j * 43
            color = TEAL if j == 0 else MUTED
            _dot(d, (1033, y), 4, color)
            label(d, 1048, y, _clock(row['t']), 15, color, 84)
            label(d, 1140, y, row['step'], 16, INK, 138)
            status = '启动' if row['kind'] == 'start' else '结束'
            label(d, 1412, y, f'{_operation(row["op"])} · {status}', 15, color, 128, 'r')
        context = []
        if frame.get('signals'):
            context.append(f'接通信号 {sum(frame["signals"].values())} / {len(frame["signals"])}')
        if frame.get('locks'):
            context.append(f'已占资源 {len(frame["locks"])}')
        if frame.get('items'):
            context.append(f'物料 {len(frame["items"])} 件')
        label(d, 1028, 689, '      '.join(context), 15, MUTED, 382)

    def frame(self, i):
        from PIL import ImageDraw

        frame, image = self.frames[i], self.base.copy()
        t, d = frame['t'], ImageDraw.Draw(image)
        active = {}
        goals = self.goals.copy()
        for key, state in frame['robots'].items():
            step = state.get('step')
            changes = self.goal_changes[key]
            n = bisect_right(changes, i, key=lambda row: row[0])
            if n:
                goals[key] = changes[n - 1][1]
            nav = self.navigation.get(step)
            if nav:
                scans = nav.get('scans', [])
                # Controller timestamps round to 9 decimals, laser samples retain t0 + n * dt.
                n = bisect_right(scans, t, key=lambda s: round(s['t'], 9))
                active[key] = nav, scans[n - 1] if n else None
        self.floor.draw(image, i, active, goals)
        self._legend(d, active)
        self._time(d, t, i == len(self.frames) - 1)
        self._devices(d, frame)
        scans = [(key, s) for key, (_, s) in active.items() if s]
        running = [
            self.by_step[r['step']] for r in frame['robots'].values() if r.get('step') in self.by_step
        ]
        turn = int(t / (self.speed * 3))
        if running:
            self._surface(image, d, running[turn % len(running)], i)
        elif scans and (not self.processes or t < self.end):
            self._laser(d, *scans[turn % len(scans)])
        elif self.processes:
            n = bisect_right(self.processes, t, key=lambda row: row['start'])
            self._surface(image, d, self.processes[max(0, n - 1)], i)
        else:
            self._log(d, frame)
        return image
