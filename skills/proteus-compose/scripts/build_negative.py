"""用 Keil C51 编译两份故意写错的反例。只在新的测试目录创建文件。"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


SOURCE = Path(__file__).resolve().parents[1] / 'examples/e1_key/firmware/e1_key.c'
MUTATIONS = {
    'wrong_dir': ('0x80u >>', '1u <<'),
    # 12 MHz / 12T，Timer 0 从 0xEC78 数到溢出只需 5000 个周期。
    'half_time': ('TH0 = 0xD8;\n    TL0 = 0xF0;', 'TH0 = 0xEC;\n    TL0 = 0x78;'),
}


def build(out):
    out.mkdir(parents=True)
    src = SOURCE.read_text(encoding='ascii')
    report = {}
    for name, (before, after) in MUTATIONS.items():
        if src.count(before) != 1:
            raise ValueError(f'{name} 反例源码定位失败')
        altered = src.replace(before, after).encode('ascii')
        (out / f'{name}.c').write_bytes(altered)
        commands = [['C51.EXE', name + '.c'], ['BL51.EXE', f'{name}.OBJ TO {name}'], ['OH51.EXE', name]]
        for command in commands:
            subprocess.run(command, cwd=out, check=True)
        report[name] = {'commands': commands, 'source': hashlib.sha256(altered).hexdigest(),
                        'sha256': hashlib.sha256((out / f'{name}.hex').read_bytes()).hexdigest()}
    (out / 'compile.json').write_text(json.dumps(report, indent=2) + '\n', encoding='ascii')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-o', '--out', type=Path, required=True)
    build(parser.parse_args().out)
