import { execFile } from 'node:child_process';
import { constants } from 'node:fs';
import { lstat, open } from 'node:fs/promises';
import { extname, join, resolve } from 'node:path';

const MiB = 1024 ** 2;
class MaterialError extends Error {}
function check(condition, code = 'invalid-manifest') {
  if (!condition) throw new MaterialError(code);
}

// Only read the file named by readLesson. Never enumerate a shared chapter directory.
async function readLocal(dir, name, limit, bytes) {
  check((await lstat(dir)).isDirectory(), 'unsafe-path');
  const file = join(dir, name);
  const info = await lstat(file);
  check(info.isFile() && info.nlink === 1, 'unsafe-path');
  const handle = await open(file, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const stat = await handle.stat();
    check(stat.isFile() && stat.nlink === 1 && stat.ino === info.ino && stat.dev === info.dev, 'unsafe-path');
    check(stat.size <= limit, 'too-large');
    check(bytes === undefined || stat.size === bytes, 'size-mismatch');
    const data = Buffer.alloc(stat.size);
    for (let offset = 0; offset < data.length;) {
      const { bytesRead } = await handle.read(data, offset, data.length - offset, offset);
      check(bytesRead, 'size-mismatch');
      offset += bytesRead;
    }
    check((await handle.stat()).size === data.length, 'size-mismatch');
    return data;
  } finally {
    await handle.close();
  }
}

async function document(task, directory) {
  const root = resolve(directory);
  const raw = await readLocal(root, `content-${task.id}.json`, MiB);
  const manifest = JSON.parse(raw.toString('utf8'));
  check(manifest?.id === task.id && manifest.type === task.type && Array.isArray(manifest.materials));
  const [item] = manifest.materials;
  check(manifest.materials.length, 'preview-only');
  check(manifest.materials.length === 1 && item && typeof item === 'object');
  check(!item.error, 'download-failed');
  const { name, path, bytes } = item;
  const dir = join(root, 'materials');
  check(typeof name === 'string' && !/[\\/:\p{Cc}]/u.test(name) && !['', '.', '..'].includes(name)
    && path === join(dir, name), 'unsafe-path');
  const format = extname(name).slice(1).toLowerCase();
  check(task.type === 'pdf' ? format === 'pdf' : ['ppt', 'pptx'].includes(format), 'format-mismatch');
  check(Number.isSafeInteger(bytes) && bytes >= 0);
  const data = await readLocal(dir, name, 64 * MiB, bytes);
  const magic = { pdf: '255044462d', ppt: 'd0cf11e0a1b11ae1', pptx: '504b0304' }[format];
  check(data.subarray(0, magic.length / 2).toString('hex') === magic, 'format-mismatch');
  return { format, data };
}

// Fixed program, no document path or document text in argv. Never launch Office,
// unpack an archive to disk, resolve external relationships, or run PDF actions.
const parser = String.raw`
import sys, io, json, re, struct, posixpath
if sys.platform != 'win32':
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (12, 13))
    if sys.platform.startswith('linux'):
        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))

def fail(code='invalid-document'):
    print(json.dumps(dict(error=code)))
    sys.exit()

def require(ok, code='invalid-document'):
    if not ok:
        fail(code)

pages = []
remaining = 1000000
truncated = False

def clip(text, limit):
    global remaining, truncated
    text = re.sub(r'[\x00-\x08\x0e-\x1f\x7f]', '', text).strip()
    size = min(remaining, limit, len(text))
    remaining -= size
    truncated |= size < len(text)
    return text[:size]

def page(text, images, title='', tables=None, notes=''):
    text = clip(text, 50000)
    title = title.strip() or next(iter(text.splitlines()), '')
    pages.append(dict(number=len(pages)+1, title=title[:180], text=text, images=images,
                      tables=tables, notes=clip(notes, 10000)))

def pdf(data):
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    with pymupdf.open(stream=data, filetype='pdf') as doc:
        require(doc.is_pdf)
        require(not doc.needs_pass, 'encrypted')
        require(0 < doc.page_count <= 500, 'page-limit')
        for p in doc:
            page(p.get_text('text'), len(p.get_image_info()))
        require(len(pages) == doc.page_count)

def pptx(data):
    from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
    from defusedxml.ElementTree import fromstring
    end = data.rfind(b'PK\x05\x06', -65557)
    require(end >= 0 and end+22 <= len(data))
    count, size = struct.unpack_from('<HI', data, end+10)
    require(count <= 10000 and size <= 2*1024**2, 'archive-limit')
    archive = ZipFile(io.BytesIO(data))
    names = set(archive.namelist())
    require(len(names) == len(archive.infolist()) == count)
    budget = 32*1024**2

    def xml(name):
        nonlocal budget
        entry = archive.getinfo(name)
        require(not entry.flag_bits & 1, 'encrypted')
        require(entry.compress_type in (ZIP_STORED, ZIP_DEFLATED))
        require(entry.file_size <= min(budget, 4*1024**2), 'archive-limit')
        budget -= entry.file_size
        # Bound the decompressor even when the ZIP header understates the length.
        with archive.open(entry) as member:
            raw = member.read(entry.file_size+1)
        require(len(raw) == entry.file_size)
        root = fromstring(raw, forbid_dtd=True)
        stack = [(root, 1)]
        while stack:
            node, depth = stack.pop()
            require(depth <= 64, 'archive-limit')
            stack.extend((child, depth+1) for child in node)
        return root

    def relations(part, kind):
        base, file = posixpath.split(part)
        rels = base+'/_rels/'+file+'.rels'
        result = {}
        if rels in names:
            for rel in xml(rels):
                if rel.get('TargetMode', 'Internal') != 'Internal' or not rel.get('Type','').endswith('/'+kind):
                    continue
                target = posixpath.normpath(posixpath.join(base, rel.attrib['Target'])).lstrip('/')
                require(re.fullmatch('ppt/'+kind+'s/[^/]+[.]xml', target) and target in names)
                key = rel.attrib['Id']
                require(key not in result)
                result[key] = target
        return result

    def text(node):
        return '\n'.join(''.join(t.text or '' for t in p.iterfind('.//{*}t'))
                         for p in node.iterfind('.//{*}p')).strip()

    def role(shape):
        ph = shape.find('.//{*}ph')
        return ph.get('type') if ph is not None else None

    presentation = 'ppt/presentation.xml'
    ids = xml(presentation).findall('./{*}sldIdLst/{*}sldId')
    require(0 < len(ids) <= 500, 'page-limit')
    rels = relations(presentation, 'slide')
    seen = set()
    for item in ids:
        key = next(k for k in item.attrib if k.endswith('}id'))
        part = rels[item.attrib[key]]
        require(part not in seen)
        seen.add(part)
        slide = xml(part)
        require(slide.tag.endswith('}sld'))
        title = next((text(s) for s in slide.iterfind('.//{*}sp') if role(s) in ('title','ctrTitle')), '')
        tables = []
        for table in slide.iterfind('.//{*}tbl'):
            rows = table.findall('./{*}tr')
            tables.append(dict(rows=len(rows), columns=max((len(r.findall('./{*}tc')) for r in rows), default=0)))
            require(len(tables) <= 100, 'archive-limit')
        notes = []
        note_parts = relations(part, 'notesSlide')
        require(len(note_parts) <= 1)
        for target in note_parts.values():
            for shape in xml(target).iterfind('.//{*}sp'):
                if role(shape) in ('body', None):
                    notes.append(text(shape))
        page(text(slide), len(slide.findall('.//{*}pic')), title, tables, '\n'.join(notes))

# MS-PPT: follow the current edit's persist directory. Physical record order
# can include obsolete slides, masters and notes, and is not the slide order.
def ppt(data):
    import olefile
    with olefile.OleFileIO(io.BytesIO(data)) as ole:
        current = ole.openstream('Current User').read()
        stream = ole.openstream('PowerPoint Document').read()
    require(current[2:4] == b'\xf6\x0f')
    require(current[12:16] != b'\xdf\xc4\xd1\xf3', 'encrypted')
    def uint(offset):
        return struct.unpack_from('<I', stream, offset)[0]

    records = 0
    def record(pos, limit):
        nonlocal records
        records += 1
        require(records <= 500000, 'record-limit')
        flags, kind, size = struct.unpack_from('<HHI', stream, pos)
        end = pos + 8 + size
        require(end <= limit)
        return flags, kind, pos+8, end

    def children(pos, limit, deep=False, depth=0):
        require(depth <= 32, 'record-limit')
        while pos < limit:
            flags, kind, start, pos = record(pos, limit)
            yield flags, kind, start, pos
            if deep and (flags & 15 == 15 or kind == 0xf00d):
                yield from children(start, pos, True, depth+1)

    offset = struct.unpack_from('<I', current, 16)[0]
    persist, edits = {}, set()
    while offset:
        require(offset not in edits and len(edits) < 256)
        edits.add(offset)
        _, kind, start, end = record(offset, len(stream))
        require(kind == 4085 and end-start >= 28)
        if len(edits) == 1:
            document_id = uint(start+16)
        offset = uint(start+8)
        _, kind, pos, end = record(uint(start+12), len(stream))
        require(kind == 6002)
        while pos < end:
            entry = uint(pos)
            pos += 4
            count = entry >> 20
            require(count and pos+count*4 <= end and len(persist) < 100000, 'record-limit')
            for i in range(count):
                persist.setdefault((entry & 0xfffff)+i, uint(pos))
                pos += 4

    def container(key, expected):
        _, kind, start, end = record(persist[key], len(stream))
        require(kind == expected)
        return start, end

    def atom(kind, start, end):
        require(end-start <= 1024**2, 'record-limit')
        return stream[start:end].decode('utf-16le' if kind == 4000 else 'latin1').replace('\r','\n')

    lists = [(a,b) for flags,k,a,b in children(*container(document_id, 1000)) if k == 4080 and flags >> 4 == 0]
    require(len(lists) == 1)
    slides = {}
    for _, kind, a, b in children(*lists[0]):
        if kind == 1011:
            require(b-a >= 4 and uint(a) not in slides)
            require(len(slides) < 500, 'page-limit')
            lines = slides[uint(a)] = []
        elif kind in (4000, 4008):
            lines.append(atom(kind, a, b))
    for key, lines in slides.items():
        images = 0
        for flags, kind, a, b in children(*container(key, 1006), deep=True):
            if kind in (4000, 4008):
                lines.append(atom(kind, a, b))
            if kind == 0xf00b:  # OfficeArtFOPT, pib property
                stop = a + 6*(flags >> 4)
                require(stop <= b)
                images += any(struct.unpack_from('<H',stream,i)[0] & 0x3fff == 260 for i in range(a,stop,6))
        page('\n'.join(lines), images)

try:
    data = sys.stdin.buffer.read(64*1024**2+1)
    require(len(data) <= 64*1024**2, 'too-large')
    {'pdf':pdf, 'ppt':ppt, 'pptx':pptx}[sys.argv[1]](data)
    require(pages)
    print(json.dumps(dict(pages=pages, truncated=truncated), ensure_ascii=False))
except ImportError:
    fail('parser-unavailable')
except MemoryError:
    fail('parser-limit')
except Exception:
    fail()
`;

function parse(format, data) {
  return new Promise((resolve, reject) => {
    const child = execFile('python3', ['-I', '-B', '-X', 'utf8', '-c', parser, format], {
      timeout: 15000, killSignal: 'SIGKILL', maxBuffer: 8 * MiB, cwd: '/', env: { PATH: process.env.PATH },
    }, (error, stdout) => {
      if (error) return reject(new MaterialError(error.code === 'ENOENT' ? 'parser-unavailable' : 'parser-limit'));
      try {
        const result = JSON.parse(stdout);
        if (result.error) reject(new MaterialError(result.error));
        else resolve(result);
      } catch { reject(new MaterialError('invalid-document')); }
    });
    // The parser may exit before consuming stdin, e.g. on a missing runtime.
    child.stdin.on('error', () => {});
    child.stdin.end(data);
  });
}

function resources(links) {
  const result = new Set();
  for (const value of Array.isArray(links) ? links.slice(0, 100) : []) {
    if (typeof value !== 'string' || value.length > 4096) continue;
    const url = URL.parse(value);
    if (url && /^https?:$/.test(url.protocol) && !url.username && !url.password) result.add(url.origin + url.pathname);
  }
  return [...result];
}

export async function extractMaterial(task, directory) {
  if (!/^[a-f0-9]{32}$/.test(task?.id) || !['pdf', 'ppt', 'article'].includes(task.type)) {
    throw Object.assign(new Error('请指定课件或图文任务'), { code: 'ARGS' });
  }
  const { id, type, title, content } = task;
  const links = resources(content?.links);
  const preview = typeof content?.text === 'string' ? content.text.slice(0, 4000).trim() : '';
  const diagnostics = [];
  let pages = [], format = type === 'article' ? type : null, truncated = false;
  if (type === 'article') {
    if (!preview) diagnostics.push('no-text');
    truncated = content?.text?.length >= 4000 || content?.links?.length > 100;
  } else {
    try {
      const file = await document(task, directory);
      format = file.format;
      ({ pages, truncated } = await parse(format, file.data));
    } catch (error) {
      diagnostics.push(error instanceof MaterialError ? error.message : error.code === 'ENOENT' ? 'missing-file' : 'invalid-manifest');
    }
  }
  const text = pages.length ? pages.map(p => p.text).join('\n\n').trim() : preview;
  const scanned = pages.length > 0 && !text && pages.some(p => p.images > 0);
  if (scanned) diagnostics.push('possible-scan');
  else if (pages.length && !text) diagnostics.push('no-text');
  else if (!truncated && pages.some(p => !p.text && p.images)) diagnostics.push('image-only-pages');
  if (truncated) diagnostics.push('truncated');
  const summary = text.replace(/\s+/g, ' ').slice(0, 360);
  const notes = pages.length ? pages.map(p => {
    const excerpt = p.notes ? [p.title, p.notes].filter(Boolean).join(' · ') : p.text.slice(0, 200);
    return `第${p.number}页 ${excerpt || (p.images ? '仅图片' : '无文字')}`;
  }).join('\n') : preview;
  return { id, type, title, format, pageCount: pages.length || null, pages, text, links, summary, notes,
    diagnostics, missing: type === 'article' ? !preview && !links.length : !pages.length, scanned, truncated };
}
