import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { extractMaterial } from '../src/extract.js';

function setup(t, name = '课件.pdf') {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'xxt-extract-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const dir = path.join(root, 'materials');
  fs.mkdirSync(dir);
  const task = { id: 'a'.repeat(32), type: name.endsWith('.pdf') ? 'pdf' : 'ppt', title: '第一讲',
    content: { text: '课件预览', links: [] } };
  const file = path.join(dir, name);
  const manifest = path.join(root, `content-${task.id}.json`);
  function write(materials, id = task.id) {
    fs.writeFileSync(manifest, JSON.stringify({ id, type: task.type, content: task.content, materials }));
  }
  function save(data) {
    fs.writeFileSync(file, data);
    write([{ name, path: file, bytes: data.length }]);
  }
  return { root, dir, task, file, name, manifest, save, write, read: () => extractMaterial(task, root) };
}

function requires(module) {
  const result = spawnSync('python3', ['-I', '-B', '-c', `import ${module}`]);
  return { skip: result.status === 0 ? false : `需要本地 Python 3 和 ${module}` };
}

function fixture(program, ...args) {
  return execFileSync('python3', ['-I', '-B', '-c', program, ...args], { timeout: 10000 });
}

test('图文只取索引中的正文和 HTTP 资源，去掉凭据和签名，未分页', async () => {
  const task = { id: 'b'.repeat(32), type: 'article', title: '阅读', draft: { text: 'SECRET' },
    content: { text: '图文正文', links: ['https://example.org/a.jpg?token=SECRET#x',
      'https://example.org/a.jpg', 'file:///SECRET', 'https://user:SECRET@example.org/', 'javascript:SECRET'] } };
  const result = await extractMaterial(task);
  assert.equal(result.text, '图文正文');
  assert.equal(result.summary, '图文正文');
  assert.deepEqual(result.links, ['https://example.org/a.jpg']);
  assert.equal(result.pageCount, null);
  assert.doesNotMatch(JSON.stringify(result), /SECRET/);
  assert.equal((await extractMaterial({ ...task, content: null })).missing, true);
  assert.equal((await extractMaterial({ ...task, content: { text: '甲'.repeat(4000) } })).truncated, true);
  await assert.rejects(extractMaterial({ ...task, type: 'quiz' }), { code: 'ARGS' });
  await assert.rejects(extractMaterial({ ...task, id: '../x' }), { code: 'ARGS' });
});

test('缺失、预览、下载失败和错误清单均保留预览，不把同目录文件当成正文', async t => {
  const { file, write, read, save } = setup(t);
  fs.writeFileSync(file, 'SECRET');
  for (const [materials, code] of [[null, 'missing-file'], [[], 'preview-only'], [[{ error: 'SECRET' }], 'download-failed']]) {
    if (materials) write(materials);
    const result = await read();
    assert.equal(result.missing, true);
    assert.equal(result.pageCount, null);
    assert.equal(result.text, '课件预览');
    assert.deepEqual(result.diagnostics, [code]);
    assert.doesNotMatch(JSON.stringify(result), /SECRET/);
  }
  write([], 'other');
  assert.deepEqual((await read()).diagnostics, ['invalid-manifest']);
  save(Buffer.from('<html>SECRET'));
  assert.deepEqual((await read()).diagnostics, ['format-mismatch']);
  fs.truncateSync(file, 64 * 1024 ** 2 + 1);
  assert.deepEqual((await read()).diagnostics, ['too-large']);
});

test('只接受本任务清单中的普通文件，拒绝越界路径、硬链接及软链接', async t => {
  const { root, dir, file, write, read, manifest, name } = setup(t);
  const outside = path.join(root, 'other.pdf');
  fs.writeFileSync(outside, 'SECRET');
  async function unsafe() {
    assert.deepEqual((await read()).diagnostics, ['unsafe-path']);
  }
  write([{ name, path: outside, bytes: 6 }]);
  await unsafe();
  write([{ name: '../other.pdf', path: outside, bytes: 6 }]);
  await unsafe();
  write([{ name, path: file, bytes: 6 }]);
  fs.linkSync(outside, file);
  await unsafe();
  fs.unlinkSync(file);
  fs.symlinkSync(outside, file);
  await unsafe();
  fs.unlinkSync(file);
  fs.rmdirSync(dir);
  fs.symlinkSync(root, dir);
  await unsafe();
  fs.unlinkSync(manifest);
  fs.symlinkSync(outside, manifest);
  await unsafe();
});

test('PDF 核对物理页数、混排图片和纯扫描页，空白页独立诊断', requires('pymupdf'), async t => {
  const { save, read } = setup(t);
  const pdf = String.raw`
import pymupdf, sys
d = pymupdf.open()
for char in sys.argv[1]:
    p = d.new_page()
    if char == 't': p.insert_text((50, 100), 'Lesson 1\nAn introduction')
    if char == 'i': p.insert_image(p.rect, stream=b'P6\n1 1\n255\n\xff\x00\x00')
sys.stdout.buffer.write(d.tobytes())`;
  save(fixture(pdf, 'ti'));
  const result = await read();
  assert.equal(result.pageCount, 2, JSON.stringify(result));
  assert.equal(result.pages[0].title, 'Lesson 1');
  assert.equal(result.pages[1].images, 1);
  assert.match(result.notes, /第1页.*Lesson 1/);
  assert.deepEqual(result.diagnostics, ['image-only-pages']);
  save(fixture(pdf, 'i'));
  const scanned = await read();
  assert.equal(scanned.scanned, true);
  assert.equal(scanned.pageCount, 1);
  assert.equal(scanned.text, '');
  assert.deepEqual(scanned.diagnostics, ['possible-scan']);
  save(fixture(pdf, 'b'));
  assert.deepEqual((await read()).diagnostics, ['no-text']);
  save(Buffer.from('%PDF-1.7\ninvalid'));
  assert.deepEqual((await read()).diagnostics, ['invalid-document']);
});

const slides = String.raw`
import io, sys, zipfile
out = io.BytesIO()
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    z.writestr('ppt/presentation.xml','<presentation xmlns:r="urn:r"><sldIdLst><sldId r:id="two"/><sldId r:id="one"/></sldIdLst></presentation>')
    z.writestr('ppt/_rels/presentation.xml.rels','<Relationships><Relationship Id="two" Type="rel/slide" Target="slides/slide2.xml"/><Relationship Id="one" Type="rel/slide" Target="slides/slide1.xml"/></Relationships>')
    z.writestr('ppt/slides/slide1.xml','<sld xmlns="urn:p"><pic/></sld>')
    z.writestr('ppt/slides/slide3.xml','<sld xmlns="urn:p"><p><t>SECRET</t></p></sld>')
    z.writestr('ppt/slides/_rels/slide2.xml.rels','<Relationships><Relationship Id="n" Type="rel/notesSlide" Target="../notesSlides/notesSlide1.xml"/><Relationship Id="x" Type="rel/notesSlide" TargetMode="External" Target="file:///SECRET"/></Relationships>')
    z.writestr('ppt/notesSlides/notesSlide1.xml','<notes><sp><ph type="body"/><p><t>课堂提示</t></p></sp></notes>')
    slide = '<sld xmlns="urn:p"><sp><ph type="title"/><p><t>第一</t><t>讲</t></p></sp><tbl><tr><tc><p><t>甲</t></p></tc><tc><p><t>乙</t></p></tc></tr></tbl></sld>'
    if sys.argv[1] == 'dtd': slide = '<!DOCTYPE sld [<!ENTITY x SYSTEM "file:///SECRET">]>'+slide
    if sys.argv[1] == 'large': slide += ' '*4194304
    z.writestr('ppt/slides/slide2.xml',slide)
sys.stdout.buffer.write(out.getvalue())`;

test('PPTX 按关系排序，提取表格、图片和备注，忽略孤立幻灯片及外部关系，限制解压', requires('defusedxml'), async t => {
  const { save, read } = setup(t, '复习.pptx');
  save(fixture(slides, 'normal'));
  const result = await read();
  assert.equal(result.pageCount, 2, JSON.stringify(result));
  assert.equal(result.pages[0].title, '第一讲');
  assert.match(result.text, /甲\n乙/);
  assert.deepEqual(result.pages[0].tables, [{ rows: 1, columns: 2 }]);
  assert.equal(result.pages[1].images, 1);
  assert.match(result.notes, /课堂提示/);
  assert.doesNotMatch(JSON.stringify(result), /SECRET/);
  save(fixture(slides, 'dtd'));
  assert.deepEqual((await read()).diagnostics, ['invalid-document']);
  save(fixture(slides, 'large'));
  assert.deepEqual((await read()).diagnostics, ['archive-limit']);
});

test('旧版 PPT 按当前持久化目录和幻灯片列表读取，忽略未引用的历史记录', requires('olefile'), async t => {
  const { save, read } = setup(t, '复习.ppt');
  // Two regular streams in an in-memory CFB file, each padded to 4096 bytes.
  save(fixture(String.raw`
from struct import pack, pack_into
import sys
def rec(kind, data, flags=0): return pack('<HHI', flags, kind, len(data))+data
def ref(num, text): return rec(1011,pack('<5I',num,0,1,256+num,0))+rec(4000,text.encode('utf-16le'))
doc = rec(1000,rec(4080,ref(3,'甲')+ref(2,'乙'),15),15)
first = rec(1006,rec(4008,b'End'),15)
second = rec(1006,b'',15)
body = doc+first+second+rec(4008,b'SECRET')
directory = rec(6002,pack('<4I',3<<20|1,0,len(doc),len(doc)+len(first)))
edit = rec(4085,pack('<7I',0,0,0,len(body),1,4,0))
current = rec(4086,pack('<5I',20,0xe391c05f,len(body)+len(directory),0,0))
header = bytearray(512)
header[:8] = bytes.fromhex('d0cf11e0a1b11ae1')
pack_into('<5H',header,24,62,3,65534,9,6)
pack_into('<9i',header,40,0,1,1,0,4096,-2,0,-2,0)
header[76:] = pack('<109i',0,*([-1]*108))
fat = pack('<128i',-3,-2,*range(3,10),-2,*range(11,18),-2,*([-1]*110))
def entry(name, kind, start, right=-1, child=-1):
    name = (name+'\0').encode('utf-16le')
    return pack('<64sHBBiii36xiQ',name,len(name),kind,1,-1,right,child,start,4096 if kind==2 else 0)
entries = entry('Root Entry',5,-2,child=1)+entry('Current User',2,2,right=2)+entry('PowerPoint Document',2,10)
sys.stdout.buffer.write(header+fat+entries.ljust(512,b'\0')+current.ljust(4096,b'\0')+(body+directory+edit).ljust(4096,b'\0'))`));
  const result = await read();
  assert.equal(result.pageCount, 2, JSON.stringify(result));
  assert.deepEqual(result.pages.map(p => p.title), ['甲', '乙']);
  assert.match(result.pages[1].text, /End/);
  assert.doesNotMatch(JSON.stringify(result), /SECRET/);
});
