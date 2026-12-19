import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { writeNativeScene } from '../scripts/zee-rp/scripts/native-scene.mjs';
import { encodePayload, field, parsePayload } from '../scripts/zee-rp/scripts/parse-payload.mjs';
import { encodeRecord, readRecords, replaceRecord } from '../scripts/zee-rp/scripts/rp-records.mjs';
import { readRp } from '../scripts/zee-rp/scripts/rp-read.mjs';

const scripts = fileURLToPath(new URL('../scripts/', import.meta.url));

function workspace(t) {
  const cwd = mkdtempSync(join(tmpdir(), 'axure-fy-'));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  function run(file, args = [], fail = false) {
    const cmd = file.endsWith('.py') || file === '-c' ? 'python3' : process.execPath;
    const entry = file === '-c' ? file : join(scripts, file);
    const result = spawnSync(cmd, [entry, ...args], { cwd, encoding: 'utf8' });
    assert.ifError(result.error);
    assert.equal(result.signal, null);
    if (fail) assert.notEqual(result.status, 0, file);
    else assert.equal(result.status, 0, result.stderr);
    return result.stderr;
  }
  return { cwd, run, read: name => readFileSync(join(cwd, name)) };
}

test('自定义目录生成 13 张透明 PNG，遮罩与图标尺寸分离，重跑保护既有文件', t => {
  const { cwd, run, read } = workspace(t);
  run('make_icons.py', ['输出/icons']);
  assert.equal(readdirSync(join(cwd, '输出/icons')).length, 13);
  run('-c', [`
from pathlib import Path
from PIL import Image
for path in Path('输出/icons').glob('*.png'):
    with Image.open(path) as img:
        assert img.mode == 'RGBA'
        if path.stem == 'dim':
            assert img.size == (8, 8) and img.getcolors() == [(64, (0, 0, 0, 84))]
        else:
            assert img.size == (48, 48) and img.getchannel('A').getextrema() == (0, 255)
`]);
  const dim = read('输出/icons/dim.png');
  run('make_icons.py', ['输出/icons'], true);
  assert.deepEqual(read('输出/icons/dim.png'), dim);
});

test('线框两列互不覆盖、按钮位于详情页、箭头指向下一页，DOCX 嵌入 8 张等比例图片', t => {
  const { cwd, run, read } = workspace(t);
  run('-c', [`
from PIL import Image
for i, name in enumerate(['home', 'login', 'detail', 'cart', 'mine']):
    Image.new('RGB', (320, 640), (80, i*50, 25)).save('mall_' + name + '.png')
`]);
  const original = read('mall_home.png');
  const args = ['.', '配图'];
  assert.match(run('make_diagrams.py', args, true), /裁剪越界/);
  assert.ok(!existsSync(join(cwd, '配图/flow.png')));
  run('make_diagrams.py', ['.', '裁剪', '--crop', '10', '20', '310', '520']);
  const cropped = read('裁剪/page_detail.png');
  assert.deepEqual([cropped.readUInt32BE(16), cropped.readUInt32BE(20)], [300, 500]);
  run('make_diagrams.py', [...args, '--no-crop']);
  assert.deepEqual(read('mall_home.png'), original);
  run('-c', [`
from PIL import Image
im = Image.open('配图/wireflow.png')
assert im.size == (1560,560)
brand, line, white = (138,75,47), (190,170,150), (255,255,255)
assert [im.getpixel((x,245)) for x in (110,210,216,222,322)] == [line,line,white,line,line]
assert [im.getpixel((x,405)) for x in (355,400,498,514)] == [white,(247,239,230),white,brand]
for i in range(4):
    x = 372 + 282*i
    assert im.getpixel((x-10,254)) == brand and im.getpixel((x+2,260)) == white
flow = Image.open('配图/flow.png')
assert flow.getpixel((1359,322)) == brand and flow.getpixel((1359,268)) == white
`]);
  const doc = ['配图', '交付/原型.docx', '--name', '试用者', '--class', '设计班'];
  run('generate_fy_doc.js', doc);
  run('-c', [`
from zipfile import ZipFile
import xml.etree.ElementTree as ET
with ZipFile('交付/原型.docx') as z:
    assert z.testzip() is None
    assert len([n for n in z.namelist() if n.startswith('word/media/') and n.endswith('.png')]) == 8
    root = ET.fromstring(z.read('word/document.xml'))
    assert len(root.findall('.//{*}tbl')) == 5
    assert '设计班' in ''.join(root.itertext()) and '试用者' in ''.join(root.itertext())
    dims = root.findall('.//{*}extent')
    assert len(dims) == 8
    assert all(int(n.get('cy')) == 2 * int(n.get('cx')) for n in dims[3:])
`]);
  const document = read(doc[1]);
  run('generate_fy_doc.js', doc, true);
  assert.deepEqual(read(doc[1]), document);
  run('generate_fy_doc.js', ['配图', 'mall_home.png'], true);
  assert.deepEqual(read('mall_home.png'), original);
  rmSync(join(cwd, '配图/page_login.png'));
  assert.match(run('make_diagrams.py', [...args, '--no-crop'], true), /已存在/);
  assert.match(run('generate_fy_doc.js', ['配图', 'missing.docx'], true), /page_login.png/);
  assert.ok(!existsSync(join(cwd, 'missing.docx')));
});

test('四套 FY 变体同步处理配色、价格表达式与新增行 ID，预检失败不生成半套输出', t => {
  const { cwd, run, read } = workspace(t);
  const sources = {
    mall_spec: { name: '鲜果到家商城原型', color: '#ff6b35', src: '鲜果到家/莓.png', text: '合计：¥74.90' },
    cart_spec: { text: '丹东红颜草莓 2斤 ¥29.90', w: 45, price: { op: '+', left: { op: '*', left: 29.9, right: { variable: 'q0' } }, right: 45 } },
    site_spec: { text: '菜品-杨枝甘露 ¥22 / 杯', palette: { brand: '#C2453A' } },
    admin_spec_v3: { name: '大象云仓', on: { type: 'data-add', rows: [{ id: 'JD9999' }, { id: { fn: 'concat' } }, { id: { fn: 'concat' } }] } },
  };
  for (const [key, value] of Object.entries(sources)) writeFileSync(join(cwd, key + '.json'), JSON.stringify(value));
  symlinkSync('mall_spec.json', join(cwd, 'fy_admin_spec.json'));
  assert.match(run('make_fy_specs.py', [], true), /已存在/);
  assert.ok(!existsSync(join(cwd, 'fy_mall_spec.json')));
  run('make_fy_specs.py', ['.', '变体']);
  const result = key => JSON.parse(read(`变体/fy_${key}_spec.json`));
  assert.deepEqual(result('mall'), { name: '茶小满奶茶商城原型', color: '#8A4B2F', src: '鲜果到家/莓.png', text: '合计：¥29.00' });
  assert.equal(result('cart').price.left.left, 9.9);
  assert.equal(result('cart').price.right, 28);
  assert.equal(result('cart').w, 45);
  assert.equal(result('cart').text, '晨光优品中性笔 3支装 ¥9.90');
  assert.equal(result('site').text, '体验-围炉烤茶 ¥128 / 位');
  assert.equal(result('site').palette.brand, '#1F5F8B');
  assert.equal(result('admin').name, '骏达云仓');
  assert.deepEqual(result('admin').on.rows.map(r => r.id), ['JD9999', 'JD10000', 'JD10001']);
  for (const [key, value] of Object.entries(sources)) assert.equal(read(key + '.json').toString(), JSON.stringify(value));
});

test('回读九个矢量图标，验证孔洞方向、手柄、页名与非目标页保护', t => {
  const { cwd, run, read } = workspace(t);
  const sample = readFileSync(new URL('./fixtures/quick-win-rp11.rp', import.meta.url));
  const items = Array.from({ length: 9 }, (_, i) => ({ itemType: 1, type: 0, name: `rect${i}`,
    rect: { location: { x: 0, y: 0 }, size: { width: 24, height: 24 } } }));
  const scene = writeNativeScene(sample, { scene: { items } });
  const doc = readRecords(scene).find(r => r.className === 'Axure:DesignDocument');
  const graph = parsePayload(doc);
  const pkg = [...graph.objects.values()].find(o => field(o.body, 'package-name')?.text === 'Quick win');
  field(pkg.body, 'package-name').value = doc.strings.push('Page 1');
  const input = replaceRecord(scene, doc, encodeRecord(doc, doc.strings, encodePayload(graph.roots)));
  writeFileSync(join(cwd, 'in.rp'), input);
  run('make_fy_icons.mjs', ['in.rp', 'in.rp'], true);
  run('make_fy_icons.mjs', ['in.rp', 'bad.rp', '--page', 'Quick win - sample'], true);
  assert.ok(!existsSync(join(cwd, 'bad.rp')));
  run('make_fy_icons.mjs', ['in.rp', 'out.rp']);
  assert.deepEqual(read('in.rp'), input);
  const output = read('out.rp');
  const result = readRp(output, { includeVectors: true });
  assert.equal(result.counts.problems, 0);
  assert.equal(result.counts.danglingRefs, 0);
  const [page, untouched] = result.pages;
  assert.equal(page.name, '元件绘制');
  assert.deepEqual(readRecords(output)[untouched.record].raw, readRecords(input)[untouched.record].raw);
  assert.equal(page.widgets.length, 9);
  for (const w of page.widgets) {
    assert.deepEqual([w.w, w.h], [170, 170]);
    for (const [i, points] of w.controlPoints.entries()) {
      const hole = (w.name === '放大镜' && i === 1) || (w.name === '对话气泡' && i > 0);
      let area = 0;
      for (const [j, p] of points.entries()) {
        const q = points[(j + 1) % points.length];
        const { X, Y } = p.Path;
        assert.ok(X >= 0 && X <= 1 && Y >= 0 && Y <= 1);
        area += X * q.Path.Y - Y * q.Path.X;
        if (hole) {
          const dx = q.Path.X - X, dy = q.Path.Y - Y;
          assert.ok((p.HigherHandle.X - X) * dx + (p.HigherHandle.Y - Y) * dy > 0);
          assert.ok((q.Path.X - q.LowerHandle.X) * dx + (q.Path.Y - q.LowerHandle.Y) * dy > 0);
        }
      }
      assert.ok(hole ? area > 0 : area < 0, `${w.name} 子路径 ${i}`);
    }
  }
  assert.equal(page.widgets.find(w => w.name === '对话气泡').controlPoints.length, 4);
  assert.equal(page.widgets.find(w => w.name === '放大镜').controlPoints.length, 3);
});
