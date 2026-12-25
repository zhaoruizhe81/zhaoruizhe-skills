"""Recheck this release's seven recorded runs without launching Proteus."""
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples/stm32'
BASE = ROOT / 'build/stm32'
LEVEL = {(255, 64, 64): 'H', (64, 64, 255): 'L'}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, source):
    if not condition:
        raise ValueError(f'验收记录不符 {source}')


def project(name, *, base=BASE, examples=EXAMPLES, unbonded=None):
    out = base / 'out' / name
    manifest = examples / f'{name}.json'
    fw = examples / read(manifest)['mcu']['firmware']
    prj = out / f'{name}.pdsprj'
    built = read(out / f'{name}.report.json')
    for filename, sha in built['artifacts'].items():
        require(digest(out / filename) == sha, out / filename)
    (report_path,) = (base / 'native' / name).glob('*/verify.report.json')
    native = read(report_path)
    inputs = dict(manifest=digest(manifest), firmware=digest(fw))
    require(built['inputs'] == inputs and built['exitCode'] == 0, manifest)
    require(native['inputs'] == dict(inputs, project=digest(prj)), report_path)
    require(native['exitCode'] == 0 and native['originalsUnchanged'] and native['erc']['errors'] == 0,
            report_path)
    for check in ('readback', 'sdf', 'erc', 'open'):
        require(native['checks'][check]['status'] == 'pass', (name, check))
    sdf = native['sdf']
    require(digest(report_path.parent / sdf['file']) == sdf['sha256'], sdf['file'])
    if unbonded is None:
        unbonded = 0 if name.startswith('board') else 14
    require(len(sdf['unbonded']) == unbonded, name)
    offline = read(out / f'{name}.erc.json')
    require(offline['designId'] == built['designId'] and offline['status'] == 'pass' and not offline['issues'], name)
    return dict(inputs={prj.name: digest(prj), fw.name: digest(fw)}, sdf=sdf['summary'],
                nativeReport=str(report_path.relative_to(base).as_posix()),
                ercImageSha256=digest(report_path.parent / native['erc']['image']))


def capture(name, spec, inputs):
    folder = BASE / 'run' / name
    run = read(folder / 'samples.json')
    require(run['inputs'] == inputs and run['originalsUnchanged'], folder)
    times = spec['ms']
    require(len(times) == len(run['samples']) and all(a < b for a, b in zip(times, times[1:])), name)
    pc, pa, on = '', '', ''
    for index, sample in enumerate(run['samples']):
        path = folder / sample['file']
        require(index == sample['index'] and digest(path) == sample['sha256'], path)
        with Image.open(path) as image:
            rgb = image.convert('RGB')
            pc += LEVEL[rgb.getpixel(tuple(spec['pc13']))]
            # The only dark green pixels in these specific crops belong to D1.
            count = dict((color, n) for n, color in rgb.getcolors(rgb.width * rgb.height)).get((0, 43, 0), 0)
            require(count == 0 or count > 400, path)
            on += '1' if count else '0'
            require(bool(count) == (pc[-1] == 'L'), path)
            if 'pa0' in spec:
                pa += LEVEL[rgb.getpixel(tuple(spec['pa0']))]
                require(sample['down'] == (pa[-1] == 'L') and pa[-1] == pc[-1], path)
    result = dict(frames=len(times), pc13=pc, ledOn=on, samplesSha256=digest(folder / 'samples.json'))
    if pa:
        require(pa == ('HHHHHHH' if name.startswith('control_') else 'HHLLLHHHH'), name)
        result.update(pa0=pa)
    else:
        # Each observed edge lies between consecutive samples. Report a bracket, not an exact period.
        edges = [(times[i-1], times[i]) for i in range(1, len(pc)) if pc[i] != pc[i-1]]
        require(len(edges) >= 11 and max(b - a for a, b in zip(times, times[1:])) < 250, name)
        cycles = (len(edges) - 1) // 2
        first, last = edges[0], edges[cycles * 2]
        low, high = (last[0] - first[1]) / cycles, (last[1] - first[0]) / cycles
        require(low <= 500 <= high, (name, low, high))
        result.update(observedEdges=len(edges), cycles=cycles, meanPeriodBracketMs=[low, high])
    return result


def contact_sheet():
    # Keep both signals, the LED and the original Proteus time bar together.
    sheet = Image.new('RGB', (3 * 702 + 32, 2 * 376 + 10), '#f3f5f7')
    draw = ImageDraw.Draw(sheet)
    for row, (name, label) in enumerate([('bare', 'STM32F103C8T6'), ('board', 'Blue Pill')]):
        for col, (index, state) in enumerate([(1, 'K1  /  IDLE'), (3, 'K1  /  PRESSED'), (5, 'K1  /  RELEASED')]):
            x, y = 8 + 710 * col, 6 + 376 * row
            draw.rectangle((x, y, x + 701, y + 27), fill='#193651')
            draw.text((x + 10, y + 7), f'{label}     |     {state}', fill='white')
            with Image.open(BASE / 'run' / name / f'screen-{index:02d}.png') as raw:
                sheet.paste(raw.crop((40, 42, 742, 384)), (x, y + 28))
    sheet.save(BASE / 'evidence.png')


def main():
    times = read(BASE / 'capture-times.json')
    projects = {name: project(name) for name in ('bare', 'board', 'bare_blink', 'board_blink', 'hse')}
    runs = {name: capture(name, times[name], projects[name.removeprefix('control_')]['inputs'])
            for name in (*projects, 'control_bare', 'control_board')}
    contact_sheet()
    review = dict(timeSource=times['source'], projects=projects, runs=runs,
                  frames=sum(r['frames'] for r in runs.values()))
    (BASE / 'review.json').write_text(json.dumps(review, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"{len(projects)} 个工程，{len(runs)} 组记录，{review['frames']} 帧核对通过")


if __name__ == '__main__':
    main()
