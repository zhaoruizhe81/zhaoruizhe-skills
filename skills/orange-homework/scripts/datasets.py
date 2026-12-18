"""将一个本地表规范为与 .ows 同目录的 data.csv。"""
import csv
import math
import shutil
from collections import Counter
from pathlib import Path


def builtin(name, target, dst):
    import Orange
    from Orange.data import Table

    path = Path(Orange.__file__).parent / 'datasets' / (name + '.tab')
    data = Table(str(path))
    var = data.domain.class_var
    with dst.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow([a.name for a in data.domain.attributes] + ([target] if target else []))
        for x, y in zip(data.X, data.Y, strict=True):
            label = var.values[int(y)] if var.is_discrete else y
            writer.writerow([*x, label] if target else x)


def prepare_csv(cfg, dst):
    target = cfg.get('target')
    task = cfg['task']
    if cfg['dataset'].startswith('builtin:'):
        builtin(cfg['dataset'].split(':', 1)[1], target, dst)
    else:
        shutil.copyfile(cfg['dataset'], dst)
    impute = any(n['type'].split('.')[-1].casefold() in ('impute', 'owimpute')
                 for n in cfg.get('nodes', []))
    counts = Counter()
    with dst.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        if (len(header) < 2 or len(set(header)) != len(header)
                or any(not x or x.strip() != x for x in header)):
            raise ValueError('CSV 至少需要两列，表头须唯一、非空且无首尾空格')
        if target and target not in header:
            raise ValueError(f'CSV 缺少目标列 {target!r}')
        index = header.index(target) if target else None
        for n, row in enumerate(reader, 2):
            if len(row) != len(header):
                raise ValueError(f'CSV 第 {n} 行列数与表头不符')
            if target and (not row[index].strip() or row[index].strip() != row[index]):
                raise ValueError(f'CSV 第 {n} 行目标值为空或含首尾空格')
            counts[row[index] if task == 'classification' else None] += 1
            for col, val in enumerate(row):
                if (col == index and task != 'regression') or (impute and col != index and val == ''):
                    continue
                try:
                    if not math.isfinite(float(val)):
                        raise ValueError
                except ValueError as exc:
                    raise ValueError(f'CSV 第 {n} 行 {header[col]} 需要有限数值') from exc
    if not counts:
        raise ValueError('CSV 缺少数据行')
    if task == 'classification' and (len(counts) < 2 or min(counts.values()) < cfg['folds']):
        raise ValueError('至少两个类别，每类样本数须达到 folds')
    if task == 'regression' and counts[None] < cfg['folds']:
        raise ValueError('回归样本数须达到 folds')
    return counts
