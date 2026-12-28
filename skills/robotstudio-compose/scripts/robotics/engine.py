"""Integer-tick controller. Decisions use the previous frame, then commit together."""

from copy import deepcopy

from .catalog import CATALOG, NAV, PASS
from .coordination import Coordinator
from .geometry import angle, collision, depth, joints, mount, offset, refine_arm


class Stop(Exception):
    def __init__(self, code, detail, **data):
        self.issue = dict(code=code, detail=detail, **data)


def initial(p):
    frame = dict(t=0.0, robots={}, items=deepcopy(p['items']), signals=dict(p['signals']), locks={})
    for k, r in p['robots'].items():
        pose, tcp = r['pose'], r['tcp']
        frame['robots'][k] = dict(
            pose=pose,
            tcp=tcp,
            q=joints(r, pose, tcp),
            wheels=[0.0, 0.0],
            held=None,
            tool=False,
            axis=[0, 0, -1],
            step='',
            op='idle',
        )
    return frame


class Controller:
    def __init__(self, p, block=None):
        self.p, self.dt, self.block = p, p['dt'], block
        self.tr = dict(frames=[initial(p)], events=[], navigation=[], processes=[], samples=[])
        self.jobs = {name: dict(i=0) for name in sorted(p['tasks'])}
        self.coord = Coordinator(p, block)
        if block:
            self.tr['blocked_signal'] = block
            self.tr['frames'][0]['signals'][block] = False

    def start(self, step, job, old):
        op = step['op']
        handler = CATALOG[op].handler
        robot = old['robots'].get(self.rid)
        if handler == 'trajectory':
            from . import surface

            start = robot['tcp']
            if op == 'scan':
                opts = {k: step[k] for k in PASS}
                target = step['surface']
                data = surface.raster(self.p['surfaces'][target], start, opts, self.dt)
            else:
                if op == 'arc':
                    points = surface.arc(start, step['via'], step['to'], step['speed'], self.dt)
                else:
                    points = surface.polyline(
                        start, step['points'] if op == 'path' else [step['to']], step['speed'], self.dt
                    )
                data = [dict(tcp=pt) for pt in points] or [dict(tcp=start)]
            mechanism = self.p['robots'][self.rid]
            if mechanism['kind'] == 'arm' and op != 'arc':
                data = refine_arm(
                    mechanism,
                    robot['pose'],
                    start,
                    data,
                    int((self.p['timeout'] - old['t']) / self.dt + 1e-8),
                )
            if op == 'scan':
                self.tr['processes'].append(
                    dict(
                        step=self.sid,
                        robot=self.rid,
                        surface=target,
                        op=op,
                        settings=opts,
                        start=old['t'],
                        end=round(old['t'] + len(data) * self.dt, 9),
                    )
                )
            job['path'] = data
        elif handler == 'navigate':
            from .navigation import route

            route_data = route(
                self.p, self.rid, robot['pose'], step['goal'], old['t'], {k: step[k] for k in NAV}
            )
            poses = route_data.pop('poses')
            wheels = route_data.pop('wheels')
            if len(poses) != len(wheels):
                raise ValueError('车轮与定位帧数不符')
            local = offset(robot['pose'], robot['tcp'])
            job['path'] = [
                dict(pose=pt, tcp=mount(pt, local), wheels=[a + b for a, b in zip(robot['wheels'], wh)])
                for pt, wh in zip(poses, wheels)
            ] or [{}]
            self.tr['navigation'].append(dict(route_data, step=self.sid, robot=self.rid))
        elif handler not in ('lock', 'delay', 'wait', 'set', 'payload', 'sample'):
            raise ValueError(f'未安装 {handler} 执行器')

    def tick(self, step, job, prev, new, n):
        op = step['op']
        state = new['robots'].get(self.rid)
        elapsed = (n - job['begin']) * self.dt
        if state:
            state.update(step=self.sid, op=op)
        if 'path' in job:
            index = n - job['begin'] - 1
            state.update(job['path'][index])
            if op == 'scan':
                # Actuate against the last committed input image, not another task's pending write.
                required = {step['permit']} if 'permit' in step else set()
                if 'SupplyEnabled' in prev['signals']:
                    required.add('SupplyEnabled')
                if required:
                    command = state['tool']
                    state['tool'] = command and all(prev['signals'][k] for k in required)
                    if 'permit' in step or command != state['tool']:
                        state['requested'] = command
            state['q'] = joints(self.p['robots'][self.rid], state['pose'], state['tcp'])
            if self.p['robots'][self.rid]['kind'] == 'arm':
                prior = prev['robots'][self.rid]['q'][0]
                state['q'][0] = prior + angle(state['q'][0] - prior)
            if state['held']:
                new['items'][state['held']] = state['tcp']
            return index + 1 == len(job['path'])
        if op == 'delay':
            return elapsed + 1e-10 >= step['seconds']
        if op in ('wait', 'acquire', 'free', 'grip', 'release'):
            since = self.tr['frames'][job['begin']]['t']
            return self.coord.tick(self.sid, step, since, elapsed, prev, new)
        if op in ('set', 'sample'):
            if op == 'sample':
                reading = depth(self.p, self.rid, prev)
                hit = reading < self.p['robots'][self.rid]['sensors']['range']
                value = hit and reading <= step.get('distance', 0.5)
                self.tr['samples'].append(
                    dict(
                        t=prev['t'],
                        robot=self.rid,
                        step=self.sid,
                        depth=reading,
                        hit=hit,
                        switch=value,
                        yaw=state['pose'][2],
                        encoders=state['wheels'],
                    )
                )
            else:
                value = step['value']
            signal = step.get('signal')
            if signal and signal != self.block:
                new['signals'][signal] = value
        return True

    def step(self, n):
        prev = self.tr['frames'][-1]
        new = deepcopy(prev)
        new['t'] = round(n * self.dt, 9)
        self.coord.begin(self.jobs)
        for state in new['robots'].values():
            state.update(tool=False, step='', op='idle')
            state.pop('requested', None)
        for name, job in self.jobs.items():
            self.name = name
            task = self.p['tasks'][name]
            i = job['i']
            if i >= len(task['steps']) or prev['t'] + 1e-10 < task['start']:
                continue
            step = task['steps'][i]
            self.sid = f'{self.name}/{i + 1}'
            self.rid = task.get('robot')
            event = dict(step=self.sid, robot=self.rid, task=self.name, op=step['op'])
            if 'begin' not in job:
                job['begin'] = n - 1
                self.tr['events'].append(dict(event, t=prev['t'], kind='start'))
                self.start(step, job, prev)
            if self.tick(step, job, prev, new, n):
                self.tr['events'].append(dict(event, t=new['t'], kind='finish'))
                job.clear()
                job['i'] = i + 1
        self.tr['frames'].append(new)
        hit = collision(self.p, prev, new)
        if hit:
            self.sid = new['robots'][hit[0]]['step']
            if hit == [hit[0], 'unreachable']:
                raise Stop('infeasible', '相邻帧之间穿过二连杆不可达区', robot=hit[0])
            raise Stop('collision', f'检测到接触 {hit}', objects=hit)
        issue = self.coord.finish(prev, new)
        if issue:
            self.tr['failure'] = issue
        return bool(issue) or all(
            v['i'] == len(self.p['tasks'][k]['steps']) for k, v in self.jobs.items()
        )

    def run(self):
        self.sid = 'initial'
        try:
            first = self.tr['frames'][0]
            hit = collision(self.p, first, first)
            if hit:
                raise Stop('collision', f'初始位置冲突 {hit}', objects=hit)
            for tick in range(1, int(self.p['timeout'] / self.dt + 1e-8) + 1):
                if self.step(tick):
                    evidence = self.coord.log.export('failure' in self.tr)
                    if evidence:
                        self.tr['coordination'] = evidence
                    return self.tr
            pending = [
                f'{k}/{v["i"] + 1}'
                for k, v in self.jobs.items()
                if v['i'] < len(self.p['tasks'][k]['steps'])
            ]
            self.sid = pending[0]
            evidence = self.coord.log.export(bool(self.coord.edges))
            if evidence:
                self.tr['coordination'] = evidence
                raise Stop(
                    'deadline',
                    '达到全局时限',
                    waiting=pending,
                    dependencies=list(self.coord.edges.values()),
                )
            raise Stop('deadline', '达到全局时限', waiting=pending)
        except Stop as exc:
            issue = exc.issue
        except ValueError as exc:
            issue = dict(code='infeasible', detail=str(exc))
        self.tr['failure'] = dict(issue, step=self.sid, t=self.tr['frames'][-1]['t'])
        return self.tr


def simulate(p, block=None):
    if block is not None and block not in p['signals']:
        raise ValueError(f'未知阻断信号 {block}')
    return Controller(p, block).run()
