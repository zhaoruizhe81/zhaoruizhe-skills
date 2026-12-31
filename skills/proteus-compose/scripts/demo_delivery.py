"""Build once, then reopen and check a two-controller Proteus delivery."""

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unicodedata
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proteus_compose.ihex import _decode_record
from proteus_compose.injection import _read
from proteus_compose.instruments import keys, read_json, require
from proteus_compose.pipeline import dump


ROLES = {'master': '主控', 'slave': '从控'}
REPORTS = ('report.docx', 'report.pdf')
CHUNK = 512 * 1024


def sha(path):
    result = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda: f.read(CHUNK), b''):
            result.update(data)
    return result.hexdigest()


def text(value, field):
    require(isinstance(value, str) and value.strip(), f'{field} 不能为空')
    return value.strip()


def member(name):
    for part in text(name, '包内路径').split('/'):
        require(part and not part.endswith((' ', '.')) and not re.search(r'[\\:*?"<>|\x00-\x1f]', part)
                and not re.fullmatch(r'(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', part),
                f'无效包内路径 {name}')
    require(name == name.strip(), f'无效包内路径 {name}')
    return name


@dataclass
class Page:
    label: str
    title: str
    body: str
    picture: str = ''
    caption: str = ''
    rows: tuple = ()


@dataclass
class Plan:
    files: dict
    project: str
    video: str
    bindings: dict
    pages: list

    def reports(self):
        return [*REPORTS, *(f'figures/{i:02}.png' for i, p in enumerate(self.pages, 1) if p.picture)]


def check_build(record, ref, binding, sources):
    row = record['targets'][ref]
    require(all(row[k] == v for k, v in binding.items()), f'{ref} 与清洁构建记录不符')
    require(Counter(row['compiled']) == Counter(p.name for p in sources), f'{ref} 实际编译单元不符')
    for src in sources:
        digest = hashlib.sha256(src.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
        require(any(Path(name).name == src.name and value == digest for name, value in record['inputsLF'].items()),
                f'{ref} 源码与构建记录不符 {src.name}')


def plan(spec, out):
    data = read_json(spec)
    keys(data, {'title', 'steps', 'schematic', 'project', 'sources', 'video', *ROLES},
         {'summary', 'extras', 'build_record'}, 'spec')
    files = {}
    reserved = {'manifest.json', 'report.pdf', 'report.docx', 'figures', 'project', 'video', 'sources', 'originals'}

    def path(value):
        src = spec.parent / text(value, '路径')
        require(src.exists() and not src.is_symlink(), f'缺文件或输入为链接 {src}')
        return src.resolve()

    def add(name, src):
        require(src.is_file() and not src.is_symlink(), f'需要普通文件 {src}')
        require(name not in files, f'包内路径重复 {name}')
        files[member(name)] = src
        return name

    project, video = path(data['project']), path(data['video'])
    require(project.suffix.lower() == '.pdsprj', '工程应为 .pdsprj')
    project_name = add('project/' + project.name, project)
    video_name = add('video/' + video.name, video)
    if 'build_record' in data:
        build = path(data['build_record'])
        add('sources/build.json', build)
        record = read_json(build)
    bindings, rows = {}, []
    keys(data['sources'], set(ROLES), set(), 'sources')
    for role, label in ROLES.items():
        node = data[role]
        keys(node, {'ref', 'file', 'sha256'}, set(), role)
        ref = text(node['ref'], role + '.ref')
        fw = path(node['file'])
        expected = text(node['sha256'], role + '.sha256').lower()
        require(fw.suffix.lower() == '.hex' and re.fullmatch('[a-f0-9]{64}', expected), f'{role} HEX 或摘要无效')
        require(ref not in bindings, f'位号重复 {ref}')
        bindings[ref] = dict(program=fw.name, sha256=expected)
        add('project/' + fw.name, fw)
        sources = data['sources'][role]
        require(isinstance(sources, list) and sources, f'{role} 缺少编译输入')
        paths = [path(v) for v in sources]
        if 'build_record' in data:
            check_build(record, ref, bindings[ref], paths)
        base = Path(os.path.commonpath([p.parent for p in paths]))
        for src in paths:
            require(src.stat().st_size > 0, f'空源码 {src}')
            name = add(f'sources/{role}/' + src.relative_to(base).as_posix(), src)
            rows.append((label, name, sha(src)[:16]))
    require(len({b['sha256'] for b in bindings.values()}) == 2, '主从固件摘要相同')

    def picture(i, value):
        src = path(value)
        ext = src.suffix.lower()
        require(ext in ('.png', '.jpg', '.jpeg'), f'需要 PNG 或 JPEG 原图 {src}')
        return add(f'originals/{i:02}{ext}', src)

    steps = data['steps']
    require(isinstance(steps, list) and steps, '缺实测步骤')
    summary = data.get('summary') or f'工程文件 {project.name}　·　实测步骤 {len(steps)} 项'
    pages = [Page('工程总览', text(data['title'], 'title'), text(summary, 'summary'),
                  picture(1, data['schematic']), '图 01　完整电路图')]
    for i, step in enumerate(steps, 1):
        keys(step, {'title', 'text', 'image', 'caption'}, set(), f'steps[{i - 1}]')
        pages.append(Page(f'实测记录　/　{i:02}', text(step['title'], 'title'), text(step['text'], 'text'),
                          picture(i + 1, step['image']), f'图 {i + 1:02}　' + text(step['caption'], 'caption')))
    firmware = '\n'.join(f'{label}　{ref}　{item["program"]}　{item["sha256"]}'
                         for label, (ref, item) in zip(ROLES.values(), bindings.items()))
    for i in range(0, len(rows), 8):
        pages.append(Page(f'附录　/　{i // 8 + 1:02}', '固件绑定与编译输入', firmware,
                          rows=tuple(rows[i:i + 8])))

    extras = data.get('extras', {})
    require(isinstance(extras, dict), 'extras 应为包内路径到文件或目录的映射')
    for dest, value in extras.items():
        require(member(dest).split('/')[0].casefold() not in reserved, f'交付路径已保留 {dest}')
        src = path(value)
        if src.is_dir():
            require(not out.resolve().is_relative_to(src), f'输出目录位于附加目录中 {src}')
            before = len(files)
            for item in sorted(src.rglob('*')):
                require(not item.is_symlink(), f'附加目录含链接 {item}')
                if not item.is_dir():
                    add(dest + '/' + item.relative_to(src).as_posix(), item)
            require(len(files) > before, f'空交付目录 {src}')
        else:
            add(dest, src)
    names = {unicodedata.normalize('NFC', name).casefold() for name in files}
    require(len(names) == len(files), '包内路径大小写或 Unicode 冲突')
    for name in names:
        require(not any(p.as_posix() in names for p in Path(name).parents), f'文件与目录冲突 {name}')
    return Plan(files, project_name, video_name, bindings, pages)


def check_project(project, bindings, *, unpacked):
    sheet, _ = _read(project)
    found = sheet['firmware']
    expected = {ref: item['program'] for ref, item in bindings.items()}
    require(len(found) == 2 and {row['ref']: row['program'] for row in found} == expected,
            f'工程 PROGRAM 与主从位号不符，应为 {expected}')
    if unpacked:
        for row in found:
            require(row['status'] == 'present' and row['sha256'] == bindings[row['ref']]['sha256'],
                    f'工程引用固件缺失或摘要不符 {row["ref"]} {row["program"]}')
    return found


def check_hex(path):
    data = False
    lines = path.read_bytes().splitlines()
    for i, line in enumerate(lines, 1):
        kind, _, payload = _decode_record(line, f'{path.name} 第 {i} 行')
        require((kind == 1) == (i == len(lines)), f'{path.name} EOF 缺失或提前')
        if kind == 0 and payload:
            data = True
    require(data, f'{path.name} 缺少固件数据')


def run(*cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    require(result.returncode == 0, f'{cmd[0]} 失败 {result.stderr[-1200:]} {result.stdout[-300:]}')
    return result.stdout


def check_video(path):
    info = json.loads(run('ffprobe', '-v', 'error', '-select_streams', 'V:0', '-show_entries',
                          'stream=codec_name,width,height,duration:format=duration', '-of', 'json', path))
    require(info.get('streams'), '视频没有动态画面流')
    stream = info['streams'][0]
    duration = float(stream.get('duration') or info['format'].get('duration', 0))
    require(math.isfinite(duration) and duration > 0 and min(stream['width'], stream['height']) > 0,
            '视频时长或分辨率无效')
    log = run('ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-progress', 'pipe:1', '-i', path,
              '-map', '0:V:0', '-map', '0:a?', '-fps_mode', 'passthrough', '-f', 'null', '-')
    frames = re.findall(r'^frame=\s*(\d+)', log, re.M)
    require(frames and int(frames[-1]) > 1 and 'progress=end' in log, '视频未完整解码')
    return dict(stream, duration=duration, decodedFrames=int(frames[-1]))


def write_word(job, out):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
    from PIL import Image

    doc = Document()
    doc.core_properties.title = job.pages[0].title
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Cm(29.7), Cm(21)
    section.top_margin = section.bottom_margin = Cm(1.55)
    section.left_margin = section.right_margin = Cm(1.95)
    section.footer_distance = Cm(.7)
    ink, teal, gray = '142E46', '007974', '496276'

    def line(p, content, size, color=ink, bold=False, after=5, latin='Arial', cjk='微软雅黑'):
        fmt = p.paragraph_format
        fmt.space_before, fmt.space_after, fmt.line_spacing = Pt(0), Pt(after), 1.15
        r = p.add_run(content)
        r.bold = bold
        r.font.name, r.font.size, r.font.color.rgb = latin, Pt(size), RGBColor.from_string(color)
        fonts = r._element.rPr.rFonts
        fonts.set(qn('w:eastAsia'), cjk)
        fonts.set(qn('w:cs'), latin)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    line(footer, '仿真实测报告　　/　　第 ', 9, gray, after=0)
    field = OxmlElement('w:fldSimple')
    field.set(qn('w:instr'), 'PAGE')
    footer._p.append(field)
    line(footer, f' 页　共 {len(job.pages)} 页', 9, gray, after=0)
    for i, page in enumerate(job.pages):
        p = doc.add_paragraph()
        p.paragraph_format.page_break_before = bool(i)
        line(p, page.label, 10, teal, bold=True, after=3)
        line(doc.add_paragraph(), page.title, 20, bold=True, after=6)
        if page.picture:
            line(doc.add_paragraph(), page.body, 12, latin='Times New Roman', cjk='宋体', after=9)
            src = job.files[page.picture]
            with Image.open(src) as image:
                w, h = image.size
                image.verify()
            scale = min(25.6 / w, 11.8 / h)
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt = p.paragraph_format
            fmt.line_spacing, fmt.space_after, fmt.keep_with_next = 1.0, Pt(5), True
            p.add_run().add_picture(str(src), width=Cm(w * scale), height=Cm(h * scale))
            caption = doc.add_paragraph()
            caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
            line(caption, page.caption, 10, gray, after=0)
        else:
            line(doc.add_paragraph(), page.body, 10, gray, after=14, latin='Courier New')
            table = doc.add_table(rows=0, cols=3)
            table.autofit = False
            widths = (2.4, 17.4, 6)
            for column, width in zip(table.columns, widths):
                column.width = Cm(width)
            for j, values in enumerate((('目标', '编译输入文件', 'SHA-256 前 16 位'), *page.rows)):
                for k, (cell, value) in enumerate(zip(table.add_row().cells, values)):
                    cell.width = Cm(widths[k])
                    shade = OxmlElement('w:shd')
                    shade.set(qn('w:fill'), ink if not j else ('EAF3F5' if j % 2 else 'F7FAFC'))
                    cell._tc.get_or_add_tcPr().append(shade)
                    p = cell.paragraphs[0]
                    line(p, value, 10, ink if j else 'FFFFFF', bold=not j, after=6,
                         latin='Courier New' if j and k == 2 else 'Arial')
                    p.paragraph_format.space_before = Pt(6)
    doc.save(out / REPORTS[0])


def convert(out):
    with TemporaryDirectory(dir=out) as profile:
        options = 'pdf:writer_pdf_Export:{"UseLosslessCompression":{"type":"boolean","value":"true"},' \
                  '"ReduceImageResolution":{"type":"boolean","value":"false"}}'
        log = run('soffice', '-env:UserInstallation=' + Path(profile).resolve().as_uri(),
                  '--headless', '--convert-to', options, '--outdir', out, out / REPORTS[0])
        require((out / REPORTS[1]).is_file(), f'未得到 PDF {log}')


def check_word(job, root):
    from docx import Document
    from docx.oxml.ns import qn

    doc = Document(root / REPORTS[0])
    sections = [[]]
    for p in doc.paragraphs:
        if p.paragraph_format.page_break_before:
            sections.append([])
        sections[-1].append(p)
    require(len(sections) == len(job.pages), 'Word 分页不符')
    tables = iter(doc.tables)
    for i, (page, lines) in enumerate(zip(job.pages, sections), 1):
        expected = [page.label, page.title, page.body]
        if page.picture:
            expected.extend(['', page.caption])
        require([p.text for p in lines] == expected, f'Word 第 {i} 页文字或图注不符')
        images = [(j, node.get(qn('r:embed'))) for j, p in enumerate(lines) for node in p._p.xpath('.//a:blip')]
        if page.picture:
            require(len(images) == 1 and images[0][0] == 3, f'Word 第 {i} 页图文位置不符')
            image = doc.part.related_parts[images[0][1]].blob
            require(hashlib.sha256(image).hexdigest() == sha(root / page.picture), f'Word 第 {i} 页原图不符')
        else:
            table = next(tables, None)
            require(not images and table is not None and
                    tuple(tuple(c.text for c in r.cells) for r in table.rows[1:]) == page.rows,
                    f'Word 第 {i} 页附录不符')
    require(next(tables, None) is None, 'Word 有额外表格')


def compact(value):
    return ''.join(unicodedata.normalize('NFKC', value).split())


def check_pdf(job, root, out, *, export=False):
    import pymupdf as pdf
    from PIL import Image, ImageChops, ImageStat

    statuses = []
    (out / 'pages').mkdir()
    if export:
        (out / 'figures').mkdir()
    with pdf.open(root / REPORTS[1]) as doc:
        require(len(doc) == len(job.pages), f'PDF 应为 {len(job.pages)} 页，实际 {len(doc)} 页，请检查长文本换页')
        for i, (page, model) in enumerate(zip(doc, job.pages), 1):
            page.get_pixmap(dpi=110).save(str(out / f'pages/{i:02}.png'))
            blocks = sorted(page.get_text('blocks'), key=lambda b: (b[1], b[0]))
            footer = f'仿真实测报告/第{i}页共{len(doc)}页'
            content = compact(''.join(b[4] for b in blocks))
            expected = model.label + model.title + model.body + model.caption
            if model.rows:
                expected += '目标编译输入文件SHA-256前16位' + ''.join(''.join(r) for r in model.rows)
            require(content == compact(expected + footer), f'PDF 第 {i} 页文字、图注、附录或页码不符')
            require(all(page.rect.contains(pdf.Rect(b[:4])) for b in blocks), f'PDF 第 {i} 页文字越界')
            images = page.get_image_info()
            require(len(images) == int(bool(model.picture)), f'PDF 第 {i} 页图片数量不符')
            status = dict(page=i, title=model.title, text=True, sources=len(model.rows))
            if model.picture:
                box = pdf.Rect(images[0]['bbox'])
                below = [b for b in blocks if b[1] >= box.y1 and b[3] < page.rect.height - 35]
                require(page.rect.contains(box) and compact(''.join(b[4] for b in below)) == compact(model.caption),
                        f'PDF 第 {i} 页图注未在图下')
                # 对比实绘缩略图，可容忍页面光栅化时边缘的亚像素取整。
                rendered = page.get_pixmap(clip=box, dpi=96)
                thumb = Image.frombytes('RGB', (rendered.width, rendered.height), rendered.samples).resize((64, 64))
                original = job.files[model.picture] if export else root / model.picture
                with Image.open(original) as src:
                    require(abs((box.width / box.height) / (src.width / src.height) - 1) < .01,
                            f'PDF 第 {i} 页图片变形')
                    rgba = src.resize((64, 64)).convert('RGBA')
                    ref = Image.new('RGB', rgba.size, 'white')
                    ref.paste(rgba, mask=rgba.getchannel('A'))
                delta = max(ImageStat.Stat(ImageChops.difference(ref, thumb)).mean)
                require(delta < 8, f'PDF 第 {i} 页图片与原图不符，平均像素差 {delta:.2f}')
                status.update(caption=model.caption, pixelError=round(delta, 3))
                clip = pdf.Rect(38, box.y0 - 4, page.rect.width - 38, below[-1][3] + 8)
                figure = page.get_pixmap(clip=clip, dpi=144)
                target = root / f'figures/{i:02}.png'
                if export:
                    figure.save(str(target))
                else:
                    with Image.open(target) as actual:
                        require(actual.size == (figure.width, figure.height) and actual.tobytes() == figure.samples,
                                f'图 {i} 导出文件与 PDF 不符')
            statuses.append(status)
    return statuses


def copy_stream(src, dst):
    for data in iter(lambda: src.read(CHUNK), b''):
        start = time.monotonic()
        dst.write(data)
        wait = len(data) / 20_000_000 - (time.monotonic() - start)
        if wait > 0:
            time.sleep(wait)


def receipt(files):
    return {name: dict(bytes=src.stat().st_size, sha256=sha(src)) for name, src in files.items()}


def pack(archive, files):
    with ZipFile(archive, 'x') as z:
        for name, src in sorted(files.items()):
            info = ZipInfo.from_file(src, name)
            info.compress_type = ZIP_STORED if src.suffix.lower() in (
                '.png', '.jpg', '.jpeg', '.zip', '.docx', '.pdf', '.mp4', '.mkv', '.mov') else ZIP_DEFLATED
            with src.open('rb') as f, z.open(info, 'w') as dst:
                copy_stream(f, dst)


def unpack(archive, root, manifest):
    # 解压路径只来自外部核对的清单。逐项限制大小，避免覆盖与重复成员。
    expected = read_json(manifest)['files'] | receipt({'manifest.json': manifest})
    with ZipFile(archive) as z:
        names = z.namelist()
        require(len(names) == len(set(names)), 'ZIP 成员重复')
        require(set(names) == set(expected), f'ZIP 缺文件或多文件 {sorted(set(names) ^ set(expected))}')
        for info in z.infolist():
            name = member(info.filename)
            require(info.file_size == expected[name]['bytes'], f'ZIP 大小不符 {name}')
            require((info.external_attr >> 16) & 0o170000 != 0o120000, f'ZIP 含链接 {name}')
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as f, target.open('xb') as dst:
                copy_stream(f, dst)
            require(sha(target) == expected[name]['sha256'], f'ZIP 摘要不符 {name}')


def deliver(spec, out, archive=None, manifest=None):
    job = plan(spec, out)
    inputs = receipt(job.files)
    for ref, node in job.bindings.items():
        name = 'project/' + node['program']
        require(inputs[name]['sha256'] == node['sha256'],
                f'{ref} {node["program"]} 与构建摘要不符，检查旧版或主从互换')
        check_hex(job.files[name])
    if sys.platform == 'darwin' and sum(row['bytes'] for row in inputs.values()) > 100_000_000:
        usage = run('sysctl', 'vm.swapusage')
        used = re.search(r'used\s*=\s*([0-9.]+)M', usage)
        require(used and float(used[1]) <= 6144, f'交换空间占用过高或未知，请释放内存后重试 {usage}')
    out.mkdir(parents=True, exist_ok=False)
    building = archive is None
    if building:
        check_project(job.files[job.project], job.bindings, unpacked=False)
        write_word(job, out)
        convert(out)
        pages = check_pdf(job, out, out, export=True)
        reports = {name: out / name for name in job.reports()}
        manifest = out / 'manifest.json'
        dump(manifest, dict(files=inputs | receipt(reports), bindings=job.bindings))
        archive = out / 'delivery.zip.partial'
        pack(archive, job.files | reports | {'manifest.json': manifest})
    else:
        manifest = manifest or archive.with_name('manifest.json')
        control = read_json(manifest)
        require(control['bindings'] == job.bindings, '独立清单位号或固件摘要不符')
        require(set(control['files']) == set(inputs) | set(job.reports()), '独立清单缺文件或含额外成员')
        for name, row in inputs.items():
            require(control['files'][name] == row, f'原件与独立清单不符 {name}')
    with TemporaryDirectory(dir=out) as temp:
        root = Path(temp)
        unpack(archive, root, manifest)
        firmware = check_project(root / job.project, job.bindings, unpacked=True)
        check_word(job, root)
        if not building:
            pages = check_pdf(job, root, out)
        video = check_video(root / job.video)
    review = dict(archiveSha256=sha(archive), manifestSha256=sha(manifest), files=len(inputs) + len(job.reports()),
                  firmware=firmware, pages=pages, video=video, word=True, unpacked=True)
    if building:
        archive.rename(out / 'delivery.zip')
    dump(out / 'review.json', review)
    return review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for name in ('build', 'verify'):
        command = commands.add_parser(name)
        command.add_argument('spec', type=Path)
        if name == 'verify':
            command.add_argument('archive', type=Path)
            command.add_argument('--manifest', type=Path, help='独立保留的清单，默认为 ZIP 旁的 manifest.json')
        command.add_argument('-o', '--out', type=Path, required=True, help='全新输出目录')
    args = vars(parser.parse_args())
    args.pop('action')
    try:
        review = deliver(**args)
    except (ValueError, OSError, BadZipFile, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'交付检查失败　{exc}\n')
    print(f'{len(review["pages"])} 页，{review["files"]} 项，视频解码 {review["video"]["decodedFrames"]} 帧')
    print(args['out'] / 'review.json')


if __name__ == '__main__':
    main()
