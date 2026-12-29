"""滚动读取虚拟网格，离线用每个视口的坐标重新核对覆盖范围。"""
import time


READ_GRID = '''grid => {
 const rows = [...grid.querySelectorAll('[role=row][aria-rowindex]')];
 const cells = rows.flatMap(r => [...r.querySelectorAll('[aria-colindex]')].map(c => {
   const text = (c.innerText || c.textContent || '').trim();
   const control = !!c.querySelector('input[type=checkbox]') || c.classList.contains('visually-hidden');
   const cut = !control && !!text && c.clientWidth > 0 && c.scrollWidth > c.clientWidth + 2;
   return [+r.getAttribute('aria-rowindex'), +c.getAttribute('aria-colindex'), text, cut];
 }));
 return {height:+grid.getAttribute('aria-rowcount'),width:+grid.getAttribute('aria-colcount'),cells};
}'''


def _merge(view, size, found):
    height, width = size
    if (type(height) is not int or type(width) is not int or height < 2 or width < 1 or
            height * width > 1_000_000 or (view['height'], view['width']) != size or not view['cells']):
        raise ValueError('网格行列数异常、超限或发生变化')
    here = set()
    for row, col, text, cut in view['cells']:
        if (type(row) is not int or type(col) is not int or not 1 <= row <= height or not 1 <= col <= width
                or type(cut) is not bool or not isinstance(text, str) or (row, col) in here):
            raise ValueError('网格坐标或单元格异常')
        here.add((row, col))
        if found.setdefault((row, col), text) != text:
            raise ValueError(f'滚动读数冲突 {row},{col}')
    return here


def verify_grid(data):
    views = data.get('views')
    if not isinstance(views, list) or not views:
        raise ValueError('缺少完整表格滚动记录')
    size = views[0]['height'], views[0]['width']
    found = {}
    for view in views:
        _merge(view, size, found)
        for row, col, text, cut in view['cells']:
            if cut:
                raise ValueError(f'单元格截断 {row},{col} {text[:60]}')
    if len(found) != size[0] * size[1]:
        raise ValueError(f'网格坐标缺失，已覆盖 {len(found)}/{size[0]*size[1]}')
    if data.get('cut'):
        raise ValueError('首帧存在单元格截断')
    if [c[2] for c in views[0]['cells']] != data['cells']:
        raise ValueError('滚动首帧与页面单元格不符')
    return found


def scan_grid(page, index):
    grid = page.locator('div.displayArea visual-container').nth(index).locator('[role=grid]')
    if grid.count() != 1:
        raise ValueError('找不到唯一的可滚动网格')
    grid.hover(timeout=4000)
    first = grid.evaluate(READ_GRID)
    size = first['height'], first['width']
    views, found = [first], {}
    _merge(first, size, found)
    deadline = time.monotonic() + 90

    def move(dx, dy):
        page.mouse.wheel(dx, dy)
        page.wait_for_timeout(250)
        return grid.evaluate(READ_GRID)

    # 固定表头和总计行会反复出现，不能按最后一行的编号判断结束。
    view = first
    try:
        for _ in range(300):
            if len(found) == size[0]*size[1] or time.monotonic() >= deadline:
                break
            cols = {c[1] for c in view['cells']}
            if len(cols) < size[1] and max(cols) < size[1]:
                view = move(100, 0)
            else:
                if len(cols) < size[1]:
                    move(-100000, 0)
                view = move(0, 100)
            if view == views[-1]:
                break
            _merge(view, size, found)
            views.append(view)
    finally:
        move(-100000, 0)
        if move(0, -100000) != first:
            raise ValueError('滚动后未恢复初始网格')
    return views
