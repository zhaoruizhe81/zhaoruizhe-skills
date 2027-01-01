"""Read numbered or unnumbered SubRip cues, or one untimed caption per line."""
import re


_TIME = re.compile(r'(\d{1,2}):([0-5]\d):([0-5]\d)[,.](\d{1,3})')


def _millis(value, index):
    match = _TIME.fullmatch(value.strip())
    if not match:
        raise ValueError(f'第 {index} 条 SRT 字幕的时间格式应为 00:00:00,000')
    h, m, s, fraction = match.groups()
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(fraction.ljust(3, '0'))


def cues(raw, *, srt=False):
    raw = raw.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n').strip()
    if not raw:
        return []
    if not srt and not re.search(r'(?m)^\s*\d{1,2}:\d\d:\d\d[,.]\d+\s*-->', raw):
        items = []
        for line in raw.splitlines():
            if line.strip():
                if len(items) >= 4096:
                    raise ValueError('剪映字幕超过 4096 条')
                items.append(dict(start=len(items) * 3, duration=3, text=line.strip()))
        return items
    items = []
    for i, block in enumerate(re.split(r'\n[ \t]*\n+', raw), 1):
        if i > 4096:
            raise ValueError('剪映字幕超过 4096 条')
        lines = block.strip().splitlines()
        if lines and lines[0].strip().isdigit():
            lines.pop(0)
        if len(lines) < 2 or lines[0].count('-->') != 1:
            raise ValueError(f'第 {i} 条 SRT 字幕缺少起止时间或正文')
        start, stop = (_millis(value, i) for value in lines[0].split('-->'))
        if stop <= start:
            raise ValueError(f'第 {i} 条 SRT 字幕的结束时间必须晚于开始时间')
        items.append(dict(start=start / 1000, duration=(stop - start) / 1000, text='\n'.join(lines[1:])))
    return items
