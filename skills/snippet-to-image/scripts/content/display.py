"""Display-column operations shared by graphical and character-cell tables."""
from wcwidth import iter_graphemes, wcswidth


def cell_lines(value, tab_size, limit):
    if value is None:
        return ['(NULL)']
    lines = []
    for line in value.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        if not limit and '\t' not in line:
            lines.append(line)
            continue
        parts, column = [], 0
        for glyph in iter_graphemes(line):
            width = tab_size - column % tab_size if glyph == '\t' else max(0, wcswidth(glyph))
            if limit and column and column + width > limit:
                lines.append(''.join(parts))
                parts, column = [], 0
                if glyph == '\t':
                    width = tab_size
            parts.append(' ' * width if glyph == '\t' else glyph)
            column += width
        lines.append(''.join(parts))
    return lines
