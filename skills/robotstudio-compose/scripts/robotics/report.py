"""Chinese technical reports from recorded runs, including the observed laser map."""

import json
import math
import subprocess
import zipfile
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from .model import need


def map_image(nav):
    from PIL import Image, ImageDraw

    grid = nav['map']
    w, h = grid['width'], grid['height']
    image = Image.new('RGB', (w, h))
    colors = {-1: (190, 196, 201), 0: (247, 249, 250), 100: (30, 53, 71)}
    need(len(grid['data']) == w * h, '激光栅格大小不符')
    image.putdata([colors[c] for c in grid['data']])
    image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    scale = max(1, min(12, 1400 // max(w, h)))
    image = image.resize((w * scale, h * scale), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(image)

    def xy(x, y, *extra):
        return round(x / grid['resolution'] * scale), round((h - y / grid['resolution']) * scale)

    for k, col in [('odom', '#C16627'), ('pose', '#007973')]:
        points = [xy(*scan[k]) for scan in nav['scans']]
        if len(points) > 1:
            draw.line(points, col, width=max(2, scale // 2))
    out = BytesIO()
    image.save(out, 'PNG')
    out.seek(0)
    return out


def fmt(v):
    if isinstance(v, bool):
        return '是' if v else '否'
    if isinstance(v, float):
        return f'{v:.6g}'
    if isinstance(v, list):
        return ' / '.join(fmt(x) for x in v)
    if isinstance(v, dict):
        return '，'.join(f'{key} {fmt(val)}' for key, val in v.items())
    return str(v)


def document(p, tr, v, out, manifest, digest):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    doc.core_properties.title = p['title']
    doc.core_properties.author = 'RSQ'
    doc.core_properties.identifier = digest
    doc.core_properties.subject = manifest['plan']
    page = doc.sections[0]
    page.page_width = Cm(21)
    page.page_height = Cm(29.7)
    page.left_margin = page.right_margin = Cm(2.35)
    page.top_margin = page.bottom_margin = Cm(2.35)
    ink = '163246'
    teal = '006F70'

    def font(text, size=11, color=ink, bold=False):
        text.font.name = 'Arial' if bold else 'Times New Roman'
        text.font.size = Pt(size)
        text.font.bold = bold
        text.font.color.rgb = RGBColor.from_string(color)
        text._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), '微软雅黑' if bold else '宋体')

    normal = doc.styles['Normal']
    font(normal, 12)
    normal.paragraph_format.line_spacing = 1.28
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.widow_control = True
    font(page.header.paragraphs[0].add_run('RSQ     /     机器人系统设计与仿真复验'), 9, teal, True)
    foot = page.footer.paragraphs[0]
    foot.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    font(foot.add_run(f'记录 {digest[:12]}     /     '), 9)
    field = OxmlElement('w:fldSimple')
    field.set(qn('w:instr'), 'PAGE')
    foot._p.append(field)

    def paragraph(text):
        par = doc.add_paragraph(text)
        par.paragraph_format.first_line_indent = Pt(24)

    def heading(title, newpage=False):
        h = doc.add_paragraph(style='Heading 1')
        h.paragraph_format.page_break_before = newpage
        h.paragraph_format.space_before = Pt(9)
        h.paragraph_format.space_after = Pt(8)
        font(h.add_run(title), 16, teal, True)

    def figure(src, title, width=16):
        image = doc.add_picture(src, width=Cm(width))
        pic = doc.paragraphs[-1]
        pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pic.paragraph_format.keep_with_next = True
        if image.height > Cm(10):
            image.width = int(image.width * Cm(10) / image.height)
            image.height = Cm(10)
        caption = doc.add_paragraph()
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        font(caption.add_run(title), 10, teal)

    def table(header, rows, widths):
        grid = doc.add_table(rows=0, cols=len(header))
        grid.autofit = False
        for col, w in zip(grid.columns, widths):
            col.width = Cm(w)
        for i, values in enumerate([header, *rows]):
            row = grid.add_row()
            props = row._tr.get_or_add_trPr()
            props.append(OxmlElement('w:cantSplit'))
            if i == 0:
                props.append(OxmlElement('w:tblHeader'))
            for cell, value, w in zip(row.cells, values, widths):
                cell.width = Cm(w)
                bg = OxmlElement('w:shd')
                bg.set(qn('w:fill'), ink if not i else ('EDF4F4' if i % 2 else 'F8FAFB'))
                cell._tc.get_or_add_tcPr().append(bg)
                line = cell.paragraphs[0]
                line.paragraph_format.space_before = Pt(4)
                line.paragraph_format.space_after = Pt(4)
                font(line.add_run(str(value)), 10, 'FFFFFF' if not i else ink, not i)
        doc.add_paragraph().paragraph_format.space_after = Pt(0)

    def summary():
        title = doc.add_paragraph()
        font(title.add_run(p['title']), 22, ink, True)
        m = v['metrics']
        mode = '运动学与 MuJoCo 复算' if 'mujoco' in v else '运动学复算'
        font(
            doc.add_paragraph().add_run(
                f'{mode}   /   {m["devices"]} 台设备   /   {m["frames"]} 帧   /   {m["duration"]:g} 秒'
            ),
            11,
            teal,
            True,
        )
        figure(
            str(out / 'cover.png'), f'运行记录节选，仿真时刻 {manifest["media"]["cover_time"]:.2f} 秒'
        )
        heading('任务与仿真条件')
        paragraph(
            f'场地尺寸为 {fmt(p["scene"]["size"])} 米，净高 {p["scene"]["height"]:g} 米。'
            f'调度周期为 {p["dt"]:g} 秒，仿真种子为 {p["seed"]}。执行 {len(manifest["attempts"])} 轮，'
            f'通过 {len(v["checks"])} 项任务判据。记录含关节位置、工具状态、物料、信号和互斥资源。'
        )
        for item in p['assumptions']:
            paragraph(item)
        table(
            ['设备', '机构', '底座初始位姿（米、弧度）', '水平行程半径'],
            [
                [
                    rid,
                    {'mobile': '差速底盘', 'arm': '二连杆升降', 'gantry': '直角坐标'}[r['kind']],
                    fmt(r['pose']),
                    f'{r["reach"]:g} 米',
                ]
                for rid, r in p['robots'].items()
            ],
            [3, 3.2, 6.2, 3.6],
        )

    summary()
    for i, section in enumerate(p['notes']):
        heading(section['title'], not i)
        for line in section['text'].split('\n'):
            if line.strip():
                paragraph(line.strip())
    for nav in tr['navigation']:
        step = nav['step']
        m = v['navigation'][step]
        info = nav['metrics']
        heading(f'导航记录  /  {step}', True)
        figure(
            map_image(nav), '激光建图结果。深色为占用，灰色为未知，青色为校正后轨迹，橙色为里程计估计。'
        )
        table(
            ['观测项', '实测', '观测项', '实测'],
            [
                ['路线长度', f'{m["distance"]:.3f} 米', '扫描次数', m['scans']],
                [
                    '最大定位误差',
                    f'{1000 * m["max_error"]:.2f} 毫米',
                    '里程计最大误差',
                    f'{1000 * info["max_odom_error"]:.2f} 毫米',
                ],
                ['重新规划次数', info['replans'], '避障等待', f'{info["wait_s"]:.2f} 秒'],
            ],
            [4, 4, 4, 4],
        )
        paragraph(
            '误差按每次扫描的估计平面位置与同一仿真时刻的底盘位置求欧氏距离。静态先验用于全局规划，图中的占用栅格由模拟激光回波更新。误差反映给定初值、噪声与仿真场景下的表现。'
        )
    heading('结果与验收', True)
    figure(str(out / 'finish.png'), '任务末帧与最终状态')
    if v['surfaces']:
        table(
            ['工序', '有效面积', '覆盖率', '均匀度', '末端路程'],
            [
                [
                    k,
                    f'{r["area"]:.3f} m²',
                    f'{r["coverage"]:.2%}',
                    f'{r["uniformity"]:.2%}',
                    f'{r["path_m"]:.2f} 米',
                ]
                for k, r in v['surfaces'].items()
            ],
            [3.2] * 5,
        )
        paragraph(
            '覆盖率取扣除开口后有剂量的网格面积占比。均匀度取面积加权平均剂量的平方除以剂量平方的面积加权平均值。结果受网格尺寸和喷幅假设影响，不代表材料实际厚度。'
        )
    table(
        ['判据', '实测', '结果'],
        [[r['id'], fmt(r['actual']), '通过' if r['ok'] else '失败'] for r in v['checks']],
        [3.6, 10.4, 2],
    )
    for row in manifest['attempts'][:-1]:
        paragraph(
            f'第 {row["index"] + 1} 轮因 {row["first_unmet"]["detail"]} 未通过，记录保留在 pass-{row["index"]} 目录。'
        )
    if 'mujoco' in v:
        m = v['mujoco']
        paragraph(
            f'MuJoCo {m["version"]} 按给定速度积分 {m["steps"]} 个子步，记录到 {len(m["contacts"])} 处接触。末端位置与运动学轨迹最大差值为 {m["max_tcp_error"]:.3g} 米。模型只检查指定几何体之间的接触，不验证力矩、制动能力和结构强度。'
        )
    else:
        paragraph('运动学检查覆盖底座、末端和规划实体，未测试实体装置的受力、制动和结构强度。')
    doc.save(out / 'report.docx')


def verify_media(out, manifest, digest, p, tr, v):
    from PIL import Image, ImageChops, ImageStat

    from .draw import Replay
    from .render import _cover, _timeline

    media = manifest['media']
    fps, speed = media['fps'], media['speed']
    need(type(fps) is int and 1 <= fps <= 60 and 0.1 <= speed <= 100, '视频时钟参数错误')
    frames = tr['frames']
    count = math.ceil(Fraction(str(frames[-1]['t'])) * fps / Fraction(str(speed))) + 1
    cover = _cover(frames)
    need(
        count == media['frames']
        and media['cover_time'] == frames[cover]['t']
        and media['sim_duration'] == frames[-1]['t'],
        '成片时钟与原始仿真不符',
    )
    with zipfile.ZipFile(out / 'report.docx') as z:
        fields = ET.fromstring(z.read('docProps/core.xml'))
        need(
            fields.findtext('{http://purl.org/dc/elements/1.1/}identifier') == digest, '报告与轨迹不一致'
        )
        need(
            fields.findtext('{http://purl.org/dc/elements/1.1/}subject') == manifest['plan'],
            '报告与规划不一致',
        )
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ['cover.png', 'finish.png']:
                (folder / name).write_bytes((out / name).read_bytes())
            document(p, tr, v, folder, manifest, digest)
            with zipfile.ZipFile(folder / 'report.docx') as ref:
                expected = {key for key in ref.namelist() if key.startswith('word/')}
                need(
                    expected == {key for key in z.namelist() if key.startswith('word/')}
                    and all(ref.read(k) == z.read(k) for k in expected),
                    '报告正文、验收数据或配图与复算结果不符',
                )
    meta = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(out / 'run.mp4')],
        capture_output=True,
        check=True,
        timeout=60,
    )
    streams = json.loads(meta.stdout)['streams']
    need(len(streams) == 1 and streams[0]['codec_name'] == 'h264', '成片应为单视频流 H.264')
    video = streams[0]
    need(
        int(video['nb_frames']) == media['frames']
        and [video['width'], video['height']] == media['size']
        and Fraction(video['avg_frame_rate']) == fps
        and abs(float(video['duration']) - media['duration']) < 0.001
        and math.isclose(media['duration'], media['frames'] / media['fps']),
        '成片时长、分辨率或帧数有误',
    )
    # Compare sampled decoded frames to a new replay. Lossy H.264 needs a small luminance tolerance.
    view = Replay(p, tr, v, speed)
    need(list(view.size) == media['size'], '回放画布与成片不一致')
    samples = sorted({i * (count - 1) // 8 for i in range(9)})
    expected = [i for n, i in enumerate(_timeline(frames, fps, speed)) if n in samples]
    selection = '+'.join(f'eq(n\\,{n})' for n in samples)
    output = subprocess.run(
        [
            'ffmpeg',
            '-v',
            'error',
            '-nostdin',
            '-xerror',
            '-i',
            str(out / 'run.mp4'),
            '-vf',
            f'select={selection}',
            '-fps_mode',
            'passthrough',
            '-pix_fmt',
            'gray',
            '-f',
            'rawvideo',
            'pipe:1',
        ],
        capture_output=True,
        check=True,
        timeout=180,
    ).stdout
    size = math.prod(view.size)
    need(len(output) == size * len(expected), '成片解码帧数与时间轴不符')
    for i in sorted(set([cover, *expected])):
        image = view.frame(i)
        for index, name in ((cover, 'cover.png'), (len(frames) - 1, 'finish.png')):
            if i == index:
                with Image.open(out / name) as snap:
                    need(
                        snap.size == image.size and snap.convert('RGB').tobytes() == image.tobytes(),
                        f'{name} 与仿真帧不符',
                    )
        for j, key in enumerate(expected):
            if key == i:
                pic = Image.frombytes('L', view.size, output[j * size : (j + 1) * size])
                error = ImageChops.difference(pic, image.convert('L'))
                need(ImageStat.Stat(error).rms[0] < 6, f'视频第 {samples[j]} 帧与仿真不符')
