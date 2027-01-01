"""Bundled engine and recorder identities. Importing this module loads neither."""

from pathlib import Path
import sys

from .evidence_io import ROOT


_VSM = Path(__file__).resolve().parent / 'resources/vsm'
WAVE_MODEL = _VSM / 'PRQ_WAVE.DLL'
WAVE_SHA256 = '4d4a5902d25393fde858061184520ba4ac40319a4bee3e735a9285a6126eafed'
ANALOG_MODEL = _VSM / 'PRQ_ANALOG.DLL'
ANALOG_SHA256 = 'b3af1330bea1d27ac18b37611d8e7fb57a4e76ec59ca9d541f9f5127dfea1d14'
RUN_MODEL = _VSM / 'PRQ_RUN.DLL'
RUN_SHA256 = 'ce475ca6a774b5af626f9c0e25d81bed009ab6f0e26f37455a43a89260eb4fbf'


def ensure_bundled_core():
    """只在需要引擎时定位 core，后续绝对导入沿用该包的搜索路径。"""
    engine = ROOT / 'vendor' / 'proteus-auto'
    expected = engine / 'core' / '__init__.py'
    if not expected.is_file():
        raise ImportError(f'缺少随附引擎 {expected}')
    sys.path.insert(0, str(engine))
    try:
        import core
    finally:
        sys.path.pop(0)
    # 已导入的同名包优先于 sys.path，混用两份引擎会导致类型和接线规则不一致。
    loaded = getattr(core, '__file__', None)
    if not loaded or Path(loaded).resolve() != expected.resolve():
        raise ImportError(f'已加载其他 core 引擎 {loaded}，本工具需要 {expected}')
