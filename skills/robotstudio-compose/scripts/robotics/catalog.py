"""The action registry also defines validation and agent discovery."""

from dataclasses import dataclass


def obj(fields, required=()):
    return dict(type='object', properties=fields, required=list(required), additionalProperties=False)


def number(low=None, high=None, *, integer=False):
    out = {'type': 'integer' if integer else 'number'}
    if low is not None:
        out['minimum'] = low
    if high is not None:
        out['maximum'] = high
    return out


def seq(element, low=0, high=256):
    return dict(type='array', items=element, minItems=low, maxItems=high)


def vec(n, low=-10000, high=10000):
    return seq(number(low, high), n, n)


def enum(*choices):
    return {'enum': list(choices)}


def names(value, low=0, high=256):
    return dict(
        type='object',
        propertyNames=ID,
        additionalProperties=value,
        minProperties=low,
        maxProperties=high,
    )


ID = {'type': 'string', 'pattern': '^[A-Za-z][A-Za-z0-9_-]{0,47}$'}
BOOL = {'type': 'boolean'}
TIME = number(0.001, 86400)
LENGTH = number(0.001, 1000)
SPEED = number(0.001, 20)
XYZ = vec(3)
KINDS = ('mobile', 'arm', 'gantry')
NAV = dict(
    resolution=number(0.025, 1),
    margin=number(0, 2),
    planner=enum('astar', 'dijkstra'),
    max_wait=number(0, 120),
)
PASS = dict(
    gap=number(0.001, 5),
    width=number(0.01, 5),
    overlap=number(0, 0.9),
    speed=SPEED,
    direction=enum('u', 'v'),
    cell=number(0.002, 1),
)


@dataclass(frozen=True)
class Capability:
    name: str
    description: str
    robots: tuple
    fields: dict
    required: tuple
    uses: tuple
    handler: str

    def schema(self):
        return obj({'op': {'const': self.name}, **self.fields}, ('op', *self.required))


CATALOG = {}


def register(name, text, fields, required=(), *, robots=KINDS, uses=(), handler=None):
    if name in CATALOG or 'op' in fields or set(required) - fields.keys():
        raise ValueError(f'无效或重复的能力注册 {name}')
    CATALOG[name] = Capability(name, text, robots, fields, tuple(required), tuple(uses), handler or name)


register(
    'navigate',
    '差速底盘定位导航，输出扫描、估计姿态、地图与避障记录',
    dict(goal=XYZ, **NAV),
    ['goal'],
    robots=('mobile',),
)
register(
    'move',
    '末端直线移动到世界坐标，或相对于指定坐标系移动',
    dict(to=XYZ, speed=SPEED, frame=ID),
    ['to'],
    handler='trajectory',
)
register(
    'path',
    '末端沿顺序点列运动',
    dict(points=seq(XYZ, 1), speed=SPEED, frame=ID),
    ['points'],
    handler='trajectory',
)
register(
    'arc',
    '末端经过中间点到终点的空间圆弧',
    dict(via=XYZ, to=XYZ, speed=SPEED, frame=ID),
    ['via', 'to'],
    handler='trajectory',
)
register(
    'scan',
    '沿任意朝向平面分行加工，开口停工具，按实测轨迹复算面积及均匀度',
    dict(surface=ID, permit=ID, **PASS),
    ['surface'],
    uses=[('surface', 'surfaces'), ('permit', 'signals')],
    handler='trajectory',
)
for key, text in [('grip', '在物料中心夹取，随工具运动'), ('release', '在当前末端位置释放指定物料')]:
    register(key, text, dict(item=ID), ['item'], uses=[('item', 'items')], handler='payload')
register(
    'sample',
    '采集前方深度、接近开关、轮速计与姿态，接近状态可接入信号',
    dict(distance=LENGTH, signal=ID),
    uses=[('signal', 'signals')],
)
register('delay', '等待仿真时间', dict(seconds=TIME), ['seconds'], robots=())
register(
    'set',
    '在本轮末发布布尔信号',
    dict(signal=ID, value=BOOL),
    ['signal', 'value'],
    robots=(),
    uses=[('signal', 'signals')],
)
register(
    'wait',
    '读取上一帧信号，超时给出任务和等待对象',
    dict(signal=ID, value=BOOL, timeout=TIME),
    ['signal', 'value', 'timeout'],
    robots=(),
    uses=[('signal', 'signals')],
)
for key, text in [('acquire', '申请互斥资源，按任务名确定优先级'), ('free', '释放已持有的资源')]:
    register(
        key,
        text,
        dict(resource=ID, **({'timeout': TIME} if key == 'acquire' else {})),
        ['resource'],
        robots=(),
        uses=[('resource', 'resources')],
        handler='lock',
    )
register(
    'repeat',
    '按数量展开一组动作',
    dict(count=number(1, 200, integer=True), steps=seq({'$ref': '#/$defs/action'}, 1)),
    ['count', 'steps'],
    robots=(),
    handler='expand',
)


def predicate(name, fields, required):
    return obj(dict(id=ID, kind={'const': name}, **fields), ['id', 'kind', *required])


CHECKS = [
    predicate('position', dict(robot=ID, at=XYZ, tolerance=LENGTH), ['robot', 'at', 'tolerance']),
    predicate(
        'base',
        dict(robot=ID, at=XYZ, tolerance=LENGTH, yaw_error=number(0, 3.142)),
        ['robot', 'at', 'tolerance', 'yaw_error'],
    ),
    predicate('placed', dict(item=ID, at=XYZ, tolerance=LENGTH), ['item', 'at', 'tolerance']),
    predicate(
        'coverage',
        dict(surface=ID, minimum=number(0, 1), uniformity=number(0, 1)),
        ['surface', 'minimum'],
    ),
    predicate('signal', dict(signal=ID, value=BOOL), ['signal', 'value']),
    predicate('duration', dict(maximum=TIME), ['maximum']),
    predicate(
        'navigation',
        dict(
            robot=ID, max_error=LENGTH, max_distance=LENGTH, min_scans=number(1, 1000000, integer=True)
        ),
        ['robot', 'max_error'],
    ),
    predicate('overlap', dict(tasks=seq(ID, 2, 2), minimum=TIME), ['tasks', 'minimum']),
    predicate('order', dict(before={'type': 'string'}, after={'type': 'string'}), ['before', 'after']),
    predicate(
        'count',
        dict(
            robot=ID, op=enum(*sorted(set(CATALOG) - {'repeat'})), exact=number(0, 20000, integer=True)
        ),
        ['op', 'exact'],
    ),
]


def schema():
    frame = obj(dict(parent=ID, pose=vec(4)), ['pose'])
    solid = obj(
        dict(
            kind=enum('wall', 'box', 'cylinder', 'item', 'fixture', 'obstacle'),
            pose=vec(4),
            size=vec(3, 0.0001),
            solid=BOOL,
            motion=seq(XYZ, 2),
            frame=ID,
            color={'type': 'string', 'pattern': '^#[a-fA-F0-9]{6}$'},
        ),
        ['kind', 'pose', 'size'],
    )
    scene = obj(dict(size=vec(2, 0.1, 1000), height=LENGTH, objects=names(solid, high=1024)), ['size'])
    sensors = obj(
        dict(beams=number(12, 720, integer=True), range=number(0.05, 100), noise=number(0, 0.2))
    )
    robot = obj(
        dict(
            kind=enum(*KINDS),
            pose=XYZ,
            radius=LENGTH,
            height=LENGTH,
            speed=SPEED,
            turn_rate=number(0.01, 20),
            reach=LENGTH,
            z_range=vec(2, 0),
            tcp=XYZ,
            frame=ID,
            sensors=sensors,
            wheelbase=LENGTH,
            wheel_radius=LENGTH,
            links=vec(2, 0.001),
        ),
        ['kind', 'pose'],
    )
    surface = obj(
        dict(
            origin=XYZ,
            u=vec(3, -1, 1),
            v=vec(3, -1, 1),
            size=vec(2, 0.001),
            holes=seq(vec(4, 0)),
            frame=ID,
        ),
        ['origin', 'u', 'v', 'size'],
    )
    task = obj(
        dict(robot=ID, start=number(0, 86400), steps=seq({'$ref': '#/$defs/action'}, 1, 1024)), ['steps']
    )
    strategy = obj(
        dict(
            navigation=obj(NAV),
            starts=names(number(0, 86400)),
            process=obj({k: PASS[k] for k in ['overlap', 'speed', 'direction']}),
        )
    )
    text = {'type': 'string', 'minLength': 1, 'maxLength': 300}
    spec = obj(
        dict(
            version={'const': 2},
            title=text,
            dt=number(0.01, 1),
            timeout=TIME,
            seed=number(0, 2147483647, integer=True),
            scene=scene,
            frames=names(frame),
            robots=names(robot, 1, 32),
            surfaces=names(surface),
            tasks=names(task, 1, 64),
            signals=names(BOOL),
            resources=dict(seq(ID), uniqueItems=True),
            checks=seq({'oneOf': CHECKS}, 1),
            strategies=seq(strategy, 0, 8),
            assumptions=seq(text),
            notes=seq(
                obj(
                    dict(title=text, text={'type': 'string', 'minLength': 1, 'maxLength': 3000}),
                    ['title', 'text'],
                ),
                0,
                30,
            ),
        ),
        ['version', 'title', 'scene', 'robots', 'tasks', 'checks'],
    )
    spec['$schema'] = 'https://json-schema.org/draft/2020-12/schema'
    spec['$defs'] = {'action': {'oneOf': [c.schema() for c in CATALOG.values()]}}
    return spec


def discover(key=None, kind=None, full=False):
    if key and key not in CATALOG:
        raise ValueError(f'未知能力 {key}')
    if full:
        return dict(ok=True, schema=schema())
    rows = {
        c.name: dict(
            description=c.description,
            robots=c.robots or ['*'],
            references=dict(c.uses),
            parameters=c.schema() if key else list(c.fields),
        )
        for c in CATALOG.values()
        if (not key or c.name == key) and (not kind or not c.robots or kind in c.robots)
    }
    return dict(
        ok=bool(rows),
        version=2,
        units=['m', 's', 'rad'],
        actions=rows,
        predicates=[v['properties']['kind']['const'] for v in CHECKS],
        backends=['kinematic', 'mujoco'],
        schema_command='rsq discover --schema',
    )
