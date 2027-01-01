"""Read the firmware once, bind the source and prepare a checked 8051 program image."""
from .evidence_io import save, sha
from .engine import require
from .ihex import encode_hex, parse_hex
from .manifest import load_manifest
from .mcs51 import check_code


def load_program(source, override, out, report, manifest=None):
    if manifest is None:
        manifest = load_manifest(source)
    require('mcu' in manifest, '纯逻辑工程没有可执行固件')
    mcu = manifest['mcu']
    snapshot = out / 'manifest.json'
    save(snapshot, manifest)
    path = override if override is not None else source.parent / mcu['firmware']
    report['input'] = info = {'manifest': str(source), 'manifestSnapshotSha256': sha(snapshot.read_bytes()),
                              'firmware': str(path), 'override': override is not None}
    require(mcu['clockHz'] == 12000000, f"/mcu/clockHz 暂未覆盖 {mcu['clockHz']} Hz，仅校准 12 MHz")
    if manifest['schemaVersion'] == 1:
        wiring = {m['type']: (m['port'], m['start'], m['count'], m['active']) for m in manifest['modules']}
        require(wiring == {'keys': ('P1', 0, 4, 'low'), 'led_bar': ('P3', 0, 8, 'low')},
                '/modules v1 仅覆盖 P1.0–3 四键、P3.0–7 八灯，均低有效')
    if not path.is_file():
        raise ValueError(f'缺少 HEX 文件 {path}')
    raw = path.read_bytes()
    (out / 'source.hex').write_bytes(raw)
    info['sha256'] = sha(raw)
    image = parse_hex(raw)
    binary = encode_hex(image)
    info.update(loadedBytes=len(image), normalizedSha256=sha(binary))
    starts = check_code(image)
    info['reachableInstructions'] = len(starts)
    return binary, image, starts
