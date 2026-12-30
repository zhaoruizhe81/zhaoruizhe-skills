"""Rebuild single-variable experiments in a disposable CubeMX MDK project copy."""

import argparse
from pathlib import Path
import json
import shutil
import subprocess
import hashlib
import re

BASE = Path(__file__).resolve().parents[1] / 'build/stm32f401/joint-servo/src'
FILES = ('Inc/joint.h', 'Inc/control.h', 'Src/main.c')
RELEASE = 'PB->BSRR=0x1c0;waitbus();waitbus();PB->BSRR=0x200;'
VARIANTS = {'original', 'stop', 'hal', 'strcmp', 'cache', 'no_i', 'constant', 'bad'}


def variant(name):
    files = {k: (BASE / Path(k).name).read_bytes() for k in FILES}

    def edit(path, old, new):
        if files[path].count(old.encode()) != 1:
            raise ValueError(f'{path} 缺少唯一替换位置 {old}')
        files[path] = files[path].replace(old.encode(), new.encode())

    header, control, main = FILES
    if name == 'reliable':
        folder = Path(__file__).resolve().parents[1] / 'examples/stm32f401/joint/reliable'
        for key in (header, control):
            files[key] = (folder / Path(key).name).read_bytes()
        return files
    if name == 'stop':
        edit(header, 'PB->BSRR=0x3c0;', RELEASE)
    elif name == 'hal':
        src = files[main]
        files[main] = (
            src[: src.index(b'  huart2.Instance=USART2;')]
            + src[src.index(b'  /* USER CODE END USART2_Init 0 */') :]
        )
    elif name == 'strcmp':
        for c in 'QRC':
            edit(header, f'different(s,"{c}")', f'strcmp(s,"{c}")')
    elif name == 'cache':
        edit(header, 'different(cache[i],s)', 'strcmp(cache[i],s)')
    elif name == 'no_i':
        edit(control, '+p->integral/12', '')
    elif name == 'constant':
        edit(control, 'mag(e)<18?0:', '')
    elif name == 'bad':
        # Seed both pages through the real bus. Flip only the younger record's CRC.
        edit(
            header,
            'panel();',
            'panel();{uint8_t a[8];encode(a,-364,7,0);writepage(0,a);'
            'encode(a,449,8,0);a[7]^=1;writepage(8,a);}',
        )
    elif name != 'original':
        raise ValueError(name)
    return files


def build(source, out, uv, names):
    for path in FILES + ('Inc/font.h', 'Inc/bus.h', 'Src/stm32f4xx_it.c'):
        if (source / path).read_bytes() != (BASE / Path(path).name).read_bytes():
            raise ValueError(f'Unexpected source {path}')
    out.mkdir(parents=True)
    work = out / 'work'
    shutil.copytree(source, work)
    mdk = work / 'MDK-ARM'
    proj = mdk / 'Joint.uvprojx'
    options = proj.read_bytes()
    if b'<Optim>4</Optim>' not in options or b'<uC99>1</uC99>' not in options:
        raise ValueError('Expected ARMCC5 O3 C99')
    for name in names:
        dest = out / name
        dest.mkdir()
        log = dest / 'compile.txt'
        image = mdk / 'Joint/Joint.hex'
        image.unlink(missing_ok=True)
        files = variant(name)
        for key, content in files.items():
            (work / key).write_bytes(content)
        result = subprocess.run(
            [str(uv), '-r', str(proj), '-t', 'Joint', '-o', str(log)], cwd=mdk, timeout=150
        )
        text = log.read_bytes().decode('gbk', errors='replace')
        if result.returncode or '0 Error(s), 0 Warning(s)' not in text or not image.is_file():
            raise RuntimeError(f'{name} exit {result.returncode}\n{text[-800:]}')
        shutil.copyfile(image, dest / image.name)
        sha = lambda b: hashlib.sha256(b).hexdigest()
        record = dict(
            name=name,
            exit=result.returncode,
            compiler=re.search(r"Using Compiler '([^']+)'", text)[1],
            target='Joint',
            optim=4,
            c99=True,
            project=sha(options),
            hex=sha(image.read_bytes()),
            files={k: sha(v) for k, v in files.items()},
        )
        (dest / 'compile.json').write_bytes(json.dumps(record, indent=2).encode())
        print(name, record['hex'], flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('project', type=Path)
    p.add_argument('names', nargs='+', choices=sorted(VARIANTS | {'reliable'}))
    p.add_argument('--uv', type=Path, required=True)
    p.add_argument('-o', type=Path, required=True)
    args = p.parse_args()
    build(args.project.resolve(), args.o.resolve(), args.uv.resolve(), args.names)
