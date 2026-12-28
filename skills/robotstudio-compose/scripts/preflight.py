"""Offline checks over the exact station instructions. Distances here are millimetres."""

import math

from actions import points
from compile_plan import jobs, poses, size
from motion_clock import Clock
from physical import check_stack, slot_error
from robotics.abb import arm, expected_tcp, same_tcp
from robotics.volumes import Scene
from scheduler import Rejected, replay


def interpolate(a, b, fraction):
    return [u + (v - u) * fraction for u, v in zip(a, b)]


def orientation_error(rotation):
    # World TCP = Ry(pi) in CellBuilder.GetJoints, for both process tools.
    trace = -rotation[0][0] + rotation[1][1] - rotation[2][2]
    return math.degrees(math.acos(max(-1, min(1, (trace - 1) / 2))))


class Trial:
    def __init__(self, p, ir):
        self.plan, self.ir = p, ir
        self.pro = p['process']
        self.release = next(c for c in p['cases'] if c['expect'] == 'release')
        self.mm = self.release['mm']
        self.world = poses(p)
        self.scene = Scene(p)
        self.description = self.scene.describe()
        self.pending = list(self.description.get('pending', []))
        self.pending += [
            'RobotWare 实际节拍、逆解分支、关节插补与加减速',
            '原生全机碰撞、关节连续性和工件随动记录',
        ]
        if 'grip_check' in self.pro:
            self.pending.append('原生 GripReady、下层工件位置、Stacked 输入与握持分支输出及实测时长')
        if 'coat_check' in self.pro:
            self.pending.append('原生检色快照、Coated 输入、放行、分支输出及实测时长')
        if 'dispatch' in self.pro:
            self.pending.append('双臂气路请求先后、实际轮换、脉冲和订单交期须用虚拟控制器复核')
        if p.get('watch',{}).get('continuous'):
            self.pending.append('原生逐对间距及每个刚体的逐步位姿，含拨片等独立移动件')
        self.parts = list(jobs(p))
        self.placed = {}
        self.stack = None
        self.held = False
        self.painting = False
        self.warnings = {}
        self.clock = Clock(p, self.warn)
        self.entry = {}
        self.models = {}
        self.xyz, self.angles = {}, {}
        self.transit = None
        self.moving = set()
        self.cursor = {role: 0 for role in p['controllers']}
        self.arm_data = {}
        self.layout_issues = self.scene.layout_issues()
        self.stats = dict(linear_samples=0, joint_samples=0, sweeps=0, releases=0, conveyed=0)
        for role, ctrl in p['controllers'].items():
            model = self.models[role] = arm(p, role)
            q = self.angles[role] = model.home if model else None
            self.xyz[role] = list(model.forward(q)) if q is not None else None
            robot = size(p, ctrl['robot'])
            self.arm_data[role] = dict(
                robot=robot,
                base_mm_deg=self.world[ctrl['robot']],
                tool=ctrl['tool'],
                modeled=model is not None,
                targets={},
                home_deg=q,
            )
            frame = expected_tcp(p, role)
            if frame:
                self.arm_data[role]['tcp'] = frame
            if 'tools' in ir:
                self.arm_data[role]['rapid_tcp'] = ir['tools'][role]
            if model is None:
                self.pending.append(
                    f'{role} {robot} 与 {ctrl["tool"]} 未建模，待核逆解、限位、TCP 与连杆'
                )
                self.layout_issues.append(dict(
                    code='unknown_model', robot=ctrl['robot'], asset=robot, tool=ctrl['tool'],
                    reason=f'{role} 的机器人或工具组合缺少可用运动学模型',
                    suggestion='核对库件版本与工具 TCP，先用 equipment 提取参数，再校准并注册运动学模型',
                ))
            else:
                self.arm_data[role]['limits_deg'] = [list(bounds) for bounds in model.limits]
        self.begin(1)

    def begin(self, piece):
        self.current = piece
        self.part = f'Panel_{piece}'
        self.position = self.pro.get('feed', self.pro['pick'])
        self.scene.place(self.part, self.position)
        self.drops = 0
        self.withdrawn = True
        self.lifted = False
        self.spawn = True

    def warn(self, code, reason, **details):
        # Keep the first occurrence, with a count, even for a long run of adjacent hits.
        tag = (
            code,
            self.entry.get('task'),
            details.get('obstacle'),
            details.get('kind'),
            details.get('window'),
        )
        if tag not in self.warnings:
            self.warnings[tag] = dict(self.entry, code=code, reason=reason, count=0, **details)
        self.warnings[tag]['count'] += 1

    def sweep(self, kind, start, end, approximate=False):
        self.stats['sweeps'] += 1
        hit = self.scene.sweep(kind, start, end)
        if not hit:
            return
        detail = dict(kind=kind, obstacle=hit['obstacle'], at_mm=hit['at_mm'], fraction=hit['fraction'])
        why = f'{kind} 与 {hit["obstacle"]} 干涉'
        fix = '调整障碍物、路径点或转移高度，检查实际工具和工件外形'
        if approximate or hit['approximate']:
            self.warn('possible_contact', why + '风险，需原生核对', suggestion=fix, **detail)
            if approximate:
                return
            hit = self.scene.sweep(kind, start, end, certain_only=True)
            if not hit:
                return
            detail.update(obstacle=hit['obstacle'], at_mm=hit['at_mm'], fraction=hit['fraction'])
            why = f'{kind} 与 {hit["obstacle"]} 干涉'
        raise Rejected('collision', why, fix, **detail)

    def check_links(self, role, q):
        pts = self.models[role].links(q)
        for start, end in zip(pts[2:-2], pts[3:-1]):
            self.sweep('link', start, end, True)

    def stationary(self, role):
        # Both Ready signals stay low throughout a conveyor segment. A tool
        # parked before Done cannot move until the next positive handshake.
        if role in self.moving:
            return False
        queue = self.ir['tasks'][role]
        for i in range(self.cursor[role], len(queue)):
            step = queue[i]
            if step[0] == 'wait' and step[2]:
                return True
            if step[0] in ('linear', 'joint'):
                return False
        return True

    def relative_contact(self, role, a, b, start, end, offset, duration, uncertain):
        kind = 'tool' if role == 'pick' else 'nozzle'
        hit = self.scene.relative(kind, a, b, start, end)
        if not hit:
            return
        at = offset + hit['fraction'] * duration
        details = dict(
            kind=kind,
            obstacle=self.part,
            robot=role,
            segment_ms=round(at, 3),
            at_mm=hit['at_mm'],
            part_mm=hit['part_mm'],
            fraction=hit['fraction'],
        )
        fix = '将工具停在输送包络外，确认撤离后再允许输送'
        if uncertain or hit['approximate']:
            self.warn(
                'possible_contact',
                '输送期间工具可能与工件干涉，核对实际时序和外形',
                suggestion=fix,
                **details,
            )
        else:
            raise Rejected('collision', f'输送工件与停驻的 {kind} 干涉', fix, **details)

    def convey(self, line):
        _, start, end, duration = line
        self.scene.remove(self.part)
        self.sweep('piece', start, end)
        self.transit = (self.entry['ms'], start, end, duration)
        self.stats['conveyed'] += 1
        self.entry.update(start_mm=start, xyz_mm=end)
        for role, here in self.xyz.items():
            if here is None:
                continue
            model, q = self.models[role], self.angles[role]
            uncertain = (
                not self.stationary(role)
                or not model
                or (role == 'pick' and orientation_error(model.rotation(q)) > 0.01)
            )
            self.relative_contact(role, here, here, start, end, 0, duration, uncertain)

    def overlap(self, role, a, b, duration):
        # Clip the tool path to the concurrent part of the belt motion. The
        # speed profile is estimated, so this sweep can produce only a warning.
        began, start, end, total = self.transit
        offset = self.entry['ms'] - began
        span = min(total - offset, duration)
        at = interpolate(start, end, offset / total)
        finish = interpolate(start, end, (offset + span) / total)
        self.relative_contact(
            role,
            a,
            interpolate(a, b, span / duration if duration else 1),
            at,
            finish,
            offset,
            span,
            True,
        )
        if offset + span < total:
            self.relative_contact(role, b, b, finish, end, offset + span, total - offset - span, True)

    def solve(self, role, name, xyz, seed, fraction=1):
        model = self.models[role]
        target = fraction == 1
        # Motion.cs solves each named jointtarget once before playback. Only
        # intermediate MoveL samples follow the preceding joint configuration.
        targets = self.arm_data[role]['targets']
        if target and name in targets:
            return targets[name]['joints_deg']
        actual = target and 'joint_targets' in self.ir
        fix = '核对基座、TCP 和目标点，移动基座或插入可达的过渡点'
        detail = dict(target=name, at_mm=xyz, fraction=fraction)
        if actual:
            joints = self.ir['joint_targets'][role][name]
        else:
            try:
                joints = model.inverse(xyz, None if target else seed)
            except ValueError as exc:
                place = '目标' if target else '直线途中'
                raise Rejected('unreachable', f'{place}不可达 {name}，{exc}', fix, **detail) from exc
        for index, (q, (lo, hi)) in enumerate(zip(joints, model.limits), 1):
            if not lo - 0.0001 <= q <= hi + 0.0001:
                raise Rejected(
                    'axis_limit',
                    f'轴 {index} 超出关节范围',
                    fix,
                    axis=index,
                    actual_deg=q,
                    range_deg=[lo, hi],
                    **detail,
                )
        back = list(model.forward(joints))
        distance = math.dist(back, xyz)
        angle = orientation_error(model.rotation(joints))
        if distance > 0.1 or angle > 0.01:
            raise Rejected(
                'target_mismatch',
                '六轴正解与目标 TCP 位置或朝向不符',
                '核对包内 jointtarget、工具和基座，按原规划重新求解',
                actual_mm=back,
                error_mm=distance,
                error_deg=angle,
                **detail,
            )
        if target:
            targets[name] = dict(
                xyz_mm=xyz,
                joints_deg=joints,
                source='RAPID' if actual else 'IK',
                error_mm=distance,
                error_deg=angle,
            )
        return joints

    def process_path(self, role, a, b, linear):
        if role == 'spray' and self.painting:
            paint, gap, half = self.pro['paint'], self.pro['gap'], self.pro['stroke'] / 2
            lateral, height = b[1] - paint[1], b[2] - paint[2] - gap
            if (
                b[0] > a[0] + 0.01
                or abs(b[0] - paint[0]) > half + self.mm
                or max(abs(lateral), abs(height)) > self.mm
            ):
                raise Rejected(
                    'spray_path',
                    '开枪期间方向、横向或喷嘴间距超出喷涂窗口',
                    '检查开枪区间的所有过渡点，保持沿负 X 方向和规定 gap',
                    at_mm=b,
                    gap_error_mm=height,
                    lateral_mm=lateral,
                    limit_mm=self.mm,
                )
            if not linear:
                self.warn('spray_joint', '开枪期间关节运动无法保证直线路径', at_mm=b)
        if role != 'pick':
            return
        clear = self.pro['clear'] - self.mm
        if self.held:
            if b[2] < self.floor or math.dist(b, self.base) > self.radius:
                raise Rejected(
                    'carry_bounds',
                    '持件途中低于两端允许高度或超过搬运半径',
                    '抬升至净空高度后转移，核对中间点、支承位置及基座距离',
                    at_mm=b,
                    minimum_z_mm=self.floor,
                    maximum_radius_mm=self.radius,
                    radius_mm=math.dist(b, self.base),
                )
            self.lifted |= b[2] >= clear
            self.position = b
        elif not self.withdrawn:
            # Check a vertical withdrawal anywhere on the line, including an intermediate crossing.
            if b[2] >= clear and math.dist(b[:2], self.position[:2]) <= self.mm:
                self.withdrawn = True
            elif linear and a[2] < clear <= b[2]:
                point = interpolate(a, b, (clear - a[2]) / (b[2] - a[2]))
                self.withdrawn = math.dist(point[:2], self.position[:2]) <= self.mm

    def move(self, role, line):
        op, name, speed = line
        a, q0 = self.xyz[role], self.angles[role]
        b = self.ir['points'][role][name]
        info = self.arm_data[role]
        if 'rapid_tcp' in info and 'tcp' in info:
            given, wanted = info['rapid_tcp'], info['tcp']
            if not same_tcp(given, wanted):
                raise Rejected(
                    'tool_mismatch',
                    'RAPID 工具 TCP 与已建模工具不符',
                    '核对运动指令所用工具的法兰偏移与方向，重新生成候选包',
                    target=name,
                    at_mm=b,
                    actual_tcp=given,
                    expected_tcp=wanted,
                )
        kind = 'tool' if role == 'pick' else 'nozzle'
        linear = op == 'linear'
        carried = role == 'pick' and self.held
        model = self.models[role]
        q1 = self.solve(role, name, b, q0) if model else None
        self.entry.update(target=name, xyz_mm=b, speed_mm_s=speed, carrying=carried)
        if a is None:
            a = b
        distance = length = math.dist(a, b)
        for body in [kind, 'piece'] if carried else [kind]:
            if linear and q0 is not None and orientation_error(model.rotation(q0)) > 0.01:
                self.sweep(body, a, b, True)
                self.sweep(body, b, b)
            else:
                self.sweep(body, a if linear else b, b)
        self.process_path(role, a, b, linear)
        if model and q0 is not None:
            if linear:
                count = max(1, math.ceil(distance / 20))
                seed = q0
                aligned = orientation_error(model.rotation(q0)) <= 0.01
                if not aligned:
                    self.warn('orientation', '起始姿态未朝下，首段 MoveL 的姿态插补待核', target=name)
                for i in range(1, count + 1) if aligned else [count]:
                    q = (
                        q1
                        if i == count
                        else self.solve(role, name, interpolate(a, b, i / count), seed, i / count)
                    )
                    if max(abs(v - u) for u, v in zip(seed, q)) > 45:
                        self.warn(
                            'joint_branch', '相邻采样关节角跨度较大，核对构型或奇异点', target=name
                        )
                    self.check_links(role, q)
                    self.stats['linear_samples'] += 1
                    seed = q
            else:
                count = max(1, math.ceil(max(abs(u - v) for u, v in zip(q0, q1)) / 3))
                length, previous = 0, a
                for i in range(1, count + 1):
                    q = interpolate(q0, q1, i / count)
                    point = list(model.forward(q))
                    length += math.dist(previous, point)
                    self.sweep(kind, previous, point, True)
                    if carried:
                        self.sweep('piece', previous, point, True)
                    self.check_links(role, q)
                    self.stats['joint_samples'] += 1
                    previous = point
        self.xyz[role], self.angles[role] = b, q1
        self.entry['path_mm'] = round(length, 4)
        # MoveAbsJ's v value does not give a certified axis speed. Only MoveL
        # contributes a hard time bound. Leave room for F4 target rounding.
        lower = math.floor(max(0, distance - 0.2) * 1000 / speed) if linear else 0
        estimate = round(length * 1000 / speed)
        if self.transit:
            self.overlap(role, a, b, estimate)
        self.moving.add(role)
        return lower, estimate

    def grip(self, value):
        here = self.xyz['pick']
        if value:
            self.require_clear(here)
            if math.dist(self.position, here) > min(30, self.mm):
                raise Rejected(
                    'grip',
                    '吸附位置与当前工件不符',
                    '检查取件位置与中转台高度',
                    at_mm=here,
                    part_mm=self.position,
                )
            self.scene.remove(self.part)
            tray, index, _ = self.parts[self.current - 1]
            destination = [*self.release.get('via', []), 'slot'][self.drops]
            target = points(self.plan, self.world, tray, index)[destination]
            self.base = self.world[self.plan['controllers']['pick']['robot']][:3]
            # Match the physical acceptance envelope at every commanded endpoint.
            self.floor = min(self.position[2], target[2]) - self.mm
            self.radius = (
                max(math.dist(self.base, [*p[:2], self.pro['clear']]) for p in (self.position, target))
                + size(self.plan, 'piece')[2]
            )
            self.held, self.lifted = True, False
            return
        if not self.lifted:
            raise Rejected(
                'lift',
                '持件路径未抬升至 clear',
                '在持件转移前加入竖直抬升点',
                at_mm=here,
                clear_mm=self.pro['clear'],
            )
        via = self.release.get('via', [])
        tray, index, _ = self.parts[self.current - 1]
        pose = dict(xyz=here, quat=[1, 0, 0, 0])
        if self.drops < len(via):
            support = via[self.drops]
            x, y, z, _ = self.world[support]
            err = math.dist(here, [x, y, z + size(self.plan, 'piece')[2]])
        else:
            support = tray
            err = slot_error(self.plan, self.world, tray, index, pose)['error_mm']
            self.placed[self.part] = dict(pose=pose)
        if err > self.mm:
            raise Rejected(
                'release',
                '工件释放位置偏离支承面',
                '核对中转路径、托盘与工件高度',
                at_mm=here,
                error_mm=err,
                support=support,
            )
        self.held, self.withdrawn = False, False
        self.scene.place(self.part, here)
        self.drops += 1
        self.stats['releases'] += 1
        self.entry['support'] = support

    def require_clear(self, here):
        if not self.withdrawn:
            raise Rejected(
                'withdraw',
                '释放后未沿落位点上方撤离至 clear',
                '松开后先移至对应的 _clear 点，再吸附或应答',
                at_mm=here,
                release_mm=self.position,
                clear_mm=self.pro['clear'],
            )

    def sense_stack(self):
        tray, index, _ = self.parts[self.current - 1]
        x, y, z = points(self.plan, self.world, tray, index)['slot']
        below = [x, y, z - size(self.plan, 'piece')[2]]
        if math.dist(self.position, self.pro['pick']) > 1:
            return None
        if any(math.dist(obj['pose']['xyz'], below) <= 1 for obj in self.placed.values()):
            return True
        return False if abs(below[2] - self.world[tray][2]) <= .001 else None

    def visit(self, entry, line, channel, duration):
        self.entry = entry
        if self.layout_issues:
            for issue in self.layout_issues:
                if not issue.get('approximate'):
                    raise Rejected(**issue)
                self.warn(**issue)
            self.layout_issues = []
        op, role, piece = line[0], entry['task'], entry['piece']
        if role != 'cell':
            self.cursor[role] += 1
        if self.transit:
            began, _, end, travel = self.transit
            if entry['ms'] >= began + travel:
                self.position = end
                self.scene.place(self.part, end)
                self.transit = None
        if self.spawn and piece == self.current:
            self.scene.remove(self.part)
            self.sweep('piece', self.position, self.position)
            self.scene.place(self.part, self.position)
            self.spawn = False
        lower = estimate = duration
        if op in ('linear', 'joint'):
            lower, estimate = self.move(role, line)
        elif op == 'convey':
            self.convey(line)
        elif op == 'set':
            entry.update(signal=channel, value=line[2])
            if channel.endswith('Done') and line[2]:
                self.moving.discard(role)
            if channel == 'Vacuum':
                self.grip(line[2])
            elif channel == 'SprayOn':
                self.painting = bool(line[2])
            elif channel == 'PickDone' and line[2]:
                here = self.xyz['pick']
                self.require_clear(here)
                if here[2] < self.pro['clear'] - self.mm:
                    raise Rejected(
                        'withdraw',
                        '应答时吸具低于 clear',
                        '在高位应答',
                        at_mm=here,
                        clear_mm=self.pro['clear'],
                    )
        elif op == 'complete':
            if piece == len(self.parts):
                try:
                    self.stack = check_stack(self.plan, self.world, self.placed)
                except ValueError as exc:
                    raise Rejected(
                        'stack', str(exc), '检查工件尺寸、节距和各层支撑', at_mm=self.position
                    ) from exc
            else:
                self.begin(piece + 1)
        return self.clock.tick(entry, line, channel, lower, estimate)

    def run(self, block, fault):
        result = replay(self.plan, self.ir, block, fault, self)
        if result['ok']:
            # A slow move must not mask an unguarded output in the signal-only
            # schedule that lint and later native evidence checks also require.
            interlock = replay(self.plan, self.ir)
            if not interlock['ok']:
                result = interlock
        if 'io' not in self.ir:
            self.pending.extend(['RAPID 及控制器求解结果', 'EIO 与实际接线'])
        if not result['ok']:
            error = result['first_unmet']
            error.setdefault('code', 'interlock')
            error.setdefault('suggestion', '检查上游信号、超时、交接顺序和故障注入设置')
        warnings = list(self.warnings.values())
        if self.clock.dispatch:
            result['schedule']=list(self.clock.schedule.values())
        return dict(
            result,
            delivered=False,
            eligible=result['ok'] and not any(w['code'] == 'time_risk' for w in warnings),
            status='prechecked' if result['ok'] else 'blocked',
            pending=self.pending,
            scene=self.description,
            robots=self.arm_data,
            estimate_ms=max(self.clock.estimated.values()),
            windows=self.clock.windows,
            warnings=warnings,
            coverage=self.stats,
            stack=self.stack,
        )


def evaluate(plan, ir, block=None, fault=None):
    return Trial(plan, ir).run(block, fault)
