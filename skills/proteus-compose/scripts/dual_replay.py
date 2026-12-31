"""从单次原生采集的回调重建双轴波形，不在此判定控制效果。"""

import json
import re
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from proteus_compose.cli import main
from proteus_compose.digital_wave import read_vcd
from proteus_compose.instruments import read_json, require
from proteus_compose.pipeline import digest
from proteus_compose.scenario_run import save


def _replay(project: Path, scenario: Path, archive: Path, firmware: tuple[str, ...], *, screenshots=()):
    args = ['run', project, '--scenario', scenario, '--replay', archive]
    try:
        with TemporaryDirectory() as work:
            out = Path(work) / 'run'
            # run 重新注入工程，比较原生 SDF，并逐帧校验输入命令、回调及引脚回读。
            with redirect_stdout(StringIO()) as log:
                code = main(list(map(str, [*args, '-o', out])))
            report = json.loads(log.getvalue())
            if code:
                raise ValueError(report.get('error') or f'run 退出码 {code}')
            require(report == read_json(out / 'report.json') and report['source'] == 'replay',
                    '复判报告不符')
            # run 已核对原生各检查项、输入及结果，另排除用离线报告替代原件。
            native = read_json(archive / 'report.json')
            require(native.get('source') == 'vsm' and type(native['exitCode']) is int
                    and type(native['protocolVersion']) is int and native.get('diagnostics') == []
                    and 'error' not in native, '缺少有效的 VSM 原生报告')

            receipt = read_json(out / 'replay.json')
            expected = {name: digest(project.parent / name) for name in firmware}
            require(receipt['binding']['firmware'] == expected, '工程绑定的固件集合不符')
            required = {'raw/0.raw', 'raw/project.SDF'}
            for name in screenshots:
                required.update((f'screenshots/{name}', f'screenshots/clock-{name}'))
            require(receipt['files'].keys() == required, '需要单会话及完整的预定截图集合')
            # Windows 与复判机的目录枚举顺序可能不同，仅还原 files 中的键序。
            original = archive / 'replay.json'
            files = receipt['files']
            receipt['files'] = {key: files[key] for key in read_json(original)['files']}
            ordered = Path(work) / 'replay.json'
            save(ordered, receipt)
            require(ordered.read_bytes() == original.read_bytes(), '复判回执与原件不一致')

            wave = (out / 'wave.vcd').read_bytes()
            require(wave == (archive / 'wave.vcd').read_bytes(), '重建波形与原件不一致')
            signals, start, end = read_vcd(wave.decode('utf-8'))
            require(start == 0 and end == receipt['result']['sessions'][0]['endPs'],
                    '波形与采集时间窗不符')
            return signals, end
    except (OSError, ValueError) as exc:
        raise ValueError(f'{archive.name} 复判失败，{exc}') from exc


def replay(root: Path, name: str) -> tuple[dict[str, list[list]], int]:
    """返回从原始回调复算的通道及窗口终点（ps），含末次跳变后的静止时间。"""
    require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_-]+', name), '场景名无效')
    base = root / 'examples/dual'
    return _replay(base / 'Dual.pdsprj', base / 'cases' / f'{name}.json',
                   root / 'build/dual' / name, ('Master.hex', 'Slave.hex'))
