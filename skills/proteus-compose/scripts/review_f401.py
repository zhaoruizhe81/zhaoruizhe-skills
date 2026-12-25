"""Recheck the recorded 8.17 projects, SDFs and CCU6 screen crops without a live GUI."""
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from review_stm32 import LEVEL, digest, project, read, require

BASE = ROOT/'build/stm32f401'
EXAMPLES = ROOT/'examples/stm32f401'


def variants():
    folder = BASE/'variants'
    table = read(folder/'packages.json')
    require(set(table) == {f'stm32f401{s}{d}{suffix}' for s, suffix in
                           [('c','u6'), ('r','t6'), ('v','t6')] for d in 'bcde'}, 'packages')
    for key, row in table.items():
        d = folder/key/'project'
        built = read(d/(key+'.report.json'))
        require(built['exitCode'] == 0 and built['checks']['readback']['status'] == 'pass', key)
        for filename, expected in built['artifacts'].items():
            require(digest(d/filename) == expected, d/filename)
        require(digest(d/(key+'.pdsprj')) == row['project'], key)
        require(built['inputs']['manifest'] == digest(folder/key/'manifest.json'), key)
        require(built['inputs']['firmware'] == digest(EXAMPLES/'firmware/button.hex'), key)
        require(read(folder/key/'manifest.json')['mcu']['profile'] == key, key)
        erc = read(d/(key+'.erc.json'))
        require(erc['designId'] == built['designId'] and erc['status'] == 'pass', key)
        require((d/(key+'.svg')).is_file(), key)
    return len(table)


def capture(name, inputs):
    d = BASE/'run'/name
    run = read(d/'samples.json')
    require(run['originalsUnchanged'] and run['inputs'] == inputs, name)
    pc, pa, led = '', '', ''
    for index, sample in enumerate(run['samples']):
        src = d/sample['file']
        require(sample['index'] == index and digest(src) == sample['sha256'], src)
        with Image.open(src) as frame:
            rgb = frame.convert('RGB')
            require(rgb.size == (550,820), src)
            pc += LEVEL[rgb.getpixel((375,719))]
            green = sum(n for n, c in rgb.crop((165,701,205,743)).getcolors(1680) if c == (0,43,0))
            require((green > 400 and pc[-1] == 'L') or (green == 0 and pc[-1] == 'H'), src)
            led += '1' if green else '0'
            if name != 'blink':
                pa += LEVEL[rgb.getpixel((375,130))]
                require((pa[-1]=='L') == sample['down'] and pc[-1] == pa[-1], src)
    result = dict(frames=len(pc), pc13=pc, ledOn=led, samplesSha256=digest(d/'samples.json'))
    if name == 'blink':
        transitions = sum(a != b for a,b in zip(pc,pc[1:]))
        require(len(pc) == 24 and transitions >= 10, pc)
        result.update(observedTransitions=transitions)
    else:
        require(pa == ('HHLLLHHHH' if name == 'button' else 'HHHHHHH'), pa)
        result.update(pa0=pa)
    return result


def contact_sheet():
    sheet = Image.new('RGB', (1020, 574), '#eef2f3')
    draw = ImageDraw.Draw(sheet)
    for row, (name, frames) in enumerate([('button', (1,3,5)), ('blink', (1,2,3))]):
        for col, i in enumerate(frames):
            x, y = col*338+7, row*284+6
            title = ('K1  /  IDLE', 'K1  /  PRESSED', 'K1  /  RELEASED')[col] if not row else 'BLINK'
            draw.rectangle((x,y,x+327,y+25), fill='#18324b')
            draw.text((x+9,y+6), f'STM32F401CCU6   |   {title}   |   {i:02d}', fill='white')
            with Image.open(BASE/'run'/name/f'screen-{i:02d}.png') as im:
                sheet.paste(im.crop((105,96,433,218)), (x,y+26))
                sheet.paste(im.crop((105,668,433,765)), (x,y+151))
                sheet.paste(im.crop((276,796,550,820)), (x+27,y+251))
    sheet.save(BASE/'evidence.png')


if __name__ == '__main__':
    projects = {name: project(name, base=BASE, examples=EXAMPLES, unbonded=count)
                for name, count in [('button',48), ('blink',48), ('pll',34), ('pll25',1)]}
    samples = {name: capture(name, projects['button' if name == 'idle' else name]['inputs'])
               for name in ('button','idle','blink')}
    report = dict(variants=variants(), projects=projects, captures=samples)
    contact_sheet()
    (BASE/'review.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(report['variants'], 'variants,', len(projects), 'verified projects,',
          sum(s['frames'] for s in samples.values()), 'frames checked')
