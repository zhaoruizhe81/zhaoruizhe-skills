"""Shared operation declarations. Importing the registry never probes the host."""

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Callable, Literal

from . import runtime
from .engine import Engine, Incomplete


def desktop_candidate(path=None):
    if path is not None:
        return path
    home = os.environ.get('PROTEUS_HOME')
    return Path(home) / 'BIN/PDS.EXE' if home else None


def desktop_installed(path):
    return bool(path and path.name.casefold() == 'pds.exe' and path.is_file())


def desktop_path(path):
    if os.name != 'nt':
        raise OSError('采集或重开工程需要 Windows 交互桌面')
    path = desktop_candidate(path)
    if path is None:
        raise OSError('需提供 --pds 或设置 PROTEUS_HOME')
    if not desktop_installed(path):
        raise OSError(f'未找到 PDS.EXE {path}')
    return path.resolve()


def _ucsim(profile):
    from .ucsim_backend import UcsimEngine
    return UcsimEngine()


def _unicorn(profile):
    from .arm_backend import ArmEngine
    return ArmEngine(profile)


def _wave_model():
    return runtime.WAVE_MODEL, runtime.WAVE_SHA256


def _analog_model():
    return runtime.ANALOG_MODEL, runtime.ANALOG_SHA256


def _run_model():
    return runtime.RUN_MODEL, runtime.RUN_SHA256


@dataclass(frozen=True)
class Probe:
    action: str
    library: Literal['indexable', 'device', 'system'] | None = None
    template: bool = False
    desktop: bool = False
    image: bool = False
    powershell: Literal['ocr', 'msaa'] | None = None
    model: Callable[[], tuple[Path, str]] | None = None
    digital_model: Callable[[], tuple[Path, str]] | None = None
    replay_files: tuple[str, ...] = ()
    replay_image: bool = False
    engine: bool = False


@dataclass(frozen=True)
class Operation:
    action: str
    # An absent limit denotes a doctor-only entry. A missing probe needs no host checks.
    limit: str | None = None
    probe: Probe | None = None
    readback: bool = True
    # Only these operations have a verifier. A shared host check never grants execution.
    record: str | None = None


@dataclass(frozen=True)
class Backend:
    name: str
    operations: tuple[Operation, ...]
    architectures: tuple[str, ...] = ()
    factory: Callable[[dict | None], Engine] | None = None

    def load(self, profile=None):
        if self.factory is None or (profile is not None and profile['architecture'] not in self.architectures):
            raise Incomplete('当前后端无对应架构')
        return self.factory(profile)

    def probe_key(self, operation):
        return operation.probe.action if self.name == 'proteus' else self.name


def _checked(action, limit=None, *, readback=True, record=None, **dependencies):
    return Operation(action, limit, Probe(action, **dependencies), readback, record)


_VERIFY = _checked('verify', 'Windows 桌面、原生 SDF 和 ERC', library='system', desktop=True,
                   image=True, powershell='ocr')
_NATIVE = _checked('native', '桌面、标定窗口与时钟字形，操作前核对归属和遮挡', desktop=True,
                   image=True, replay_image=True, replay_files=('native.trace.json',))
_SIMULATE = Probe('simulate', engine=True)

# Order is part of the capabilities report. Aliases share the same probe object.
BACKENDS = (
    Backend('offline', (
        _checked('extract', '8.17 工程按实际回读范围判断', record='extract.json'),
        Operation('timing', '同一采集时轴和会话。模拟穿越按夹逼区间判定', readback=False),
        Operation('check-project', '动态规则需提供与工程绑定的波形和电气条件', record='check-project.json'),
        Operation('meters capture', '软件总线、触发及缓存窗口。需要数字记录或 VCD', readback=False),
        Operation('pages', '写入仅限已验证的图页结构、对象和操作', readback=False),
        Operation('placement', '完整单根图，固定未选对象，需核对电气等价'),
        Operation('fault', '只生成或恢复副本。实采另需 Proteus'),
        _checked('replay', '按原始记录复判。图像判读另需 Pillow', readback=False),
        _checked('inspect'), _checked('check'), _checked('render'),
    )),
    Backend('proteus', (
        _checked('device', '真库或显式离线索引。不能由型号推出可仿真性', library='indexable', readback=False),
        _checked('compose', '真库、模板与清单。索引不能代替器件库', library='system', template=True, readback=False),
        _VERIFY, _NATIVE,
        _checked('run', '按场景在副本插桩。需校验驱动、端点、固件及模型', desktop=True, model=_run_model,
                 record='report.json', replay_files=('replay.json', 'report.json', 'raw/0.raw', 'raw/project.SDF')),
        _checked('wave', '四态数字回调，需接到有引出脚的网络', desktop=True, model=_wave_model,
                 record='wave.report.json', replay_files=('wave.report.json', 'wave.vcd', 'group-00.raw')),
        _checked('analog', '记录求解器接受的点，启动间隙及探头负载须单独核对', desktop=True,
                 model=_analog_model, digital_model=_wave_model, record='analog.report.json',
                 replay_files=('analog.report.json', 'analog.csv', 'analog-00.raw', 'analog-00.in')),
        _checked('probe', '被动 I²C 树。每次读取相邻完整事务，序号不超过 127', desktop=True, image=True,
                 powershell='msaa', replay_files=('probe.report.json', 'probe.trace.json', 'instrument.png')),
        Operation('watch', '核对 PDS 版本、文件摘要和屏幕，运行时确认语言及调试菜单。断点另需源码和符号', _NATIVE.probe),
        Operation('fault', '注入工程副本后原生重开，行为与恢复另行判定', _VERIFY.probe),
        _checked('search', library='indexable'), _checked('library-index', library='device'),
        _checked('validate', library='system'), _checked('snapshot', library='system'),
        _checked('instrument', desktop=True),
    )),
    Backend('ucsim', (
        Operation('simulate', 'AT89C51，12 MHz。行扫描和锁存须有固件观测点', _SIMULATE, record='simulate.report.json'),
        Operation('watch', '单 MCU 离线观测，按后端支持的地址空间读取', _SIMULATE),
    ), ('mcs51',), _ucsim),
    Backend('unicorn', (
        Operation('simulate', '单 MCU，按场景声明 I²C、SPI、传感器和故障，时序为模型时间', _SIMULATE,
                  record='simulate.report.json'),
        Operation('watch', '单 MCU 离线观测。与原生调试分别取证', _SIMULATE),
    ), ('cortex-m3', 'cortex-m4'), _unicorn),
)

PROBES = {op.probe.action: op.probe for backend in BACKENDS for op in backend.operations if op.probe}
ENGINES = {backend.name: backend for backend in BACKENDS if backend.factory}


def operations(backend=None, action=None):
    for entry in BACKENDS:
        if backend is None or backend == entry.name:
            for op in entry.operations:
                if op.limit is not None and (action is None or action == op.action):
                    yield entry, op


def engine_for(profile, action):
    """Select only an engine advertising this operation for the given architecture."""
    for backend, _ in operations(action=action):
        if profile['architecture'] in backend.architectures:
            return backend
    raise Incomplete('当前后端无对应架构')
