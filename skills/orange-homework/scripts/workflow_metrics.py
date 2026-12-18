"""从 Orange Test & Score 的实际学习器、预测和上游数据导出可复核指标。"""
import csv
import hashlib
import math
from pathlib import Path

import numpy as np
import Orange
from Orange.evaluation import AUC
from Orange.modelling.base import Fitter
from Orange.widgets.data.owcsvimport import OWCSVFileImport
from Orange.widgets.evaluate.owtestandscore import OWTestAndScore
from sklearn.metrics import confusion_matrix, matthews_corrcoef, r2_score


def _evaluations(model, manager, node, widget):
    # 合并后的 Evaluation Results 不保留学习器对象，必须在各输入槽匹配。
    sources = {}
    for link in model.find_links(sink_node=node):
        if link.sink_channel.id == 'learner':
            learner, = manager.link_contents(link).values()
            title = link.source_node.title
            if not title or title in sources.values() or id(learner) in sources:
                raise ValueError(f'ambiguous learner: {title}')
            sources[id(learner)] = title
    results = {}
    for slot in widget.learners.values():
        title = sources.pop(id(slot.learner), None)
        if not title:
            raise ValueError('incomplete Test & Score learner results')
        if slot.results is None or not slot.results.success:
            raise ValueError(f'{title}: missing or failed evaluation')
        result = slot.results.value
        if len(result.predicted) != 1 or (result.learners and result.learners[0] is not slot.learner):
            raise ValueError(f'{title}: inconsistent evaluation learner')
        if not results:
            first = result
        elif (result.domain != first.domain or not np.array_equal(result.actual, first.actual)
              or not np.array_equal(result.row_indices, first.row_indices)
              or not np.array_equal(result.folds, first.folds)):
            raise ValueError(f'{title}: inconsistent evaluation data')
        results[title] = slot.learner, result
    if not results or sources:
        raise ValueError('incomplete Test & Score learner results')
    return results


def _parameter(value):
    if isinstance(value, (np.generic, np.ndarray)):
        return _parameter(value.tolist())
    if isinstance(value, dict):
        return {str(k): _parameter(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_parameter(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if value is None or isinstance(value, (str, float, int, bool)):
        return value
    return str(value)


def _settings(widget, result):
    mode = widget.resampling
    names = {widget.KFold: 'cross_validation', widget.FeatureFold: 'feature_fold',
             widget.LeaveOneOut: 'leave_one_out', widget.ShuffleSplit: 'shuffle_split',
             widget.TestOnTrain: 'test_on_train', widget.TestOnTest: 'test_on_test'}
    settings = dict(method=names[mode], folds=len(result.folds), resampling=mode)
    if mode == widget.KFold:
        # Orange 3.41 对连续目标或最小类不足 k 个样本的情况取消分层。
        stratified = bool(widget.cv_stratified and result.domain.has_discrete_class)
        if stratified:
            stratified = min(np.unique(result.actual, return_counts=True)[1]) >= len(result.folds)
        settings.update(stratified=bool(stratified), random_state=42)
    elif mode == widget.ShuffleSplit:
        settings.update(stratified=bool(widget.shuffle_stratified and result.domain.has_discrete_class),
                        train_size=widget.SampleSizes[widget.sample_size] / 100, random_state=42)
    elif mode == widget.FeatureFold:
        settings['feature'] = widget.fold_feature.name
    if result.domain.has_discrete_class:
        settings.update(average='weighted', zero_division=0, auc='Orange.evaluation.AUC')
    return settings


def _csv_sources(model, manager, node, channel):
    # 只沿评价数据回溯，排除学习器、可视化分支及未参与评价的 CSV。
    pending = [link for link in model.find_links(sink_node=node) if link.sink_channel.id == channel]
    seen = set()
    while pending:
        link = pending.pop()
        source = link.source_node
        if id(source) in seen:
            continue
        seen.add(id(source))
        widget = model.widget_for_node(source)
        if isinstance(widget, OWCSVFileImport):
            table, = manager.link_contents(link).values()
            yield Path(widget.current_item().path()), table
        else:
            pending.extend(model.find_links(sink_node=source))


def _verify_csv(path, table, result):
    target = result.domain.class_var
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        variables = table.domain.variables
        if (target.name not in header or header != [v.name for v in variables]
                or len(set(header)) != len(header) or table.domain.metas):
            raise ValueError('CSV columns or target differ from imported data')
        columns = []
        for var in variables:
            categorical = var.name == target.name and target.is_discrete
            if not (var.is_discrete if categorical else var.is_continuous and not var.is_time):
                raise ValueError(f'CSV column {var.name!r}: unexpected imported type')
            columns.append(table.get_column(var))
        count = 0
        for count, row in enumerate(reader, 1):
            if count > len(table) or len(row) != len(header):
                raise ValueError(f'CSV row {count}: unexpected number of rows or columns')
            for var, column, text in zip(variables, columns, row):
                value = column[count - 1]
                if text == '':
                    valid = var.name != target.name and np.isnan(value)
                elif var.is_discrete:
                    valid = (value in range(len(var.values)) and var.values[int(value)] == text)
                else:
                    try:
                        expected = float(text)
                    except ValueError:
                        valid = False
                    else:
                        valid = math.isfinite(expected) and math.isclose(value, expected, rel_tol=1e-12)
                if not valid:
                    raise ValueError(f'CSV row {count}, column {var.name!r}: value mismatch')
        if count != len(table):
            raise ValueError(f'CSV rows: expected {count}, got {len(table)}')
    # 预处理允许改变特征列，评价目标仍须来自原始目标列。
    original = table.domain[target.name]
    y = table.get_column(original)
    if target.is_discrete:
        if set(original.values) != set(target.values):
            raise ValueError('CSV target classes differ from evaluation')
        y = np.array([target.values.index(v) for v in original.values])[y.astype(int)]
    if len(result.data) != len(table) or not np.array_equal(y[result.row_indices], result.actual):
        raise ValueError('CSV target values differ from evaluation')


def _csv_digest(model, manager, node, widget, result, args):
    expected = getattr(args, 'expect_csv', None)
    channel = 'test_data' if widget.resampling == widget.TestOnTest else 'train_data'
    sources = list(_csv_sources(model, manager, node, channel))
    if len(sources) != 1:
        if expected is not None:
            raise ValueError('expected exactly one upstream CSV File Import')
        return None
    path, table = sources[0]
    if not path.is_absolute():
        path = args.ows.resolve().parent / path
    if expected is not None:
        _verify_csv(expected, table, result)
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _classification(result, undefined, prefix, details=None):
    actual = np.atleast_1d(result.actual)
    predicted = np.atleast_1d(result.predicted[0])
    classes = result.domain.class_var.values
    labels = list(range(len(classes)))
    if not len(actual) or not set(actual).union(predicted).issubset(labels):
        raise ValueError(f'{prefix}: missing or invalid class values')
    matrix = confusion_matrix(actual, predicted, labels=labels)
    support, counts, tp = matrix.sum(axis=1), matrix.sum(axis=0), matrix.diagonal()
    scores = dict(CA=float(tp.sum() / len(actual)))
    if details is not None:
        details['confusion_matrices'][prefix] = matrix.tolist()
        per_class = details['per_class'][prefix] = {
            name: dict(support=int(n), predicted=int(p)) for name, n, p in zip(classes, support, counts)}
    for key, num, denom in [('Precision', tp, counts), ('Recall', tp, support),
                            ('F1', 2 * tp, support + counts)]:
        values = np.divide(num, denom, out=np.zeros(len(classes)), where=denom != 0)
        scores[key] = float(np.average(values, weights=support))
        if details is not None:
            for name, value, total in zip(classes, values, denom):
                per_class[name][key] = float(value) if total else None
                if not total:
                    undefined[f'{prefix}.per_class.{name}.{key}'] = '分母为零，加权汇总时按 0 计'
    scores['weighted_F1'] = scores['F1']
    if np.count_nonzero(support) < 2 or np.count_nonzero(counts) < 2:
        undefined[f'{prefix}.MCC'] = '实际或预测类别只有一种'
        scores['MCC'] = None
    else:
        scores['MCC'] = float(matthews_corrcoef(actual, predicted))
    if np.count_nonzero(support) < 2:
        undefined[f'{prefix}.AUC'] = '实际类别只有一种'
        scores['AUC'] = None
    elif result.probabilities is None or not np.isfinite(result.probabilities).all():
        undefined[f'{prefix}.AUC'] = '缺少有效预测概率'
        scores['AUC'] = None
    else:
        scores['AUC'] = float(AUC(result)[0])
    return scores


def _regression(result, undefined, prefix):
    actual = np.atleast_1d(result.actual)
    predicted = np.atleast_1d(result.predicted[0])
    if not len(actual) or not np.isfinite(actual).all() or not np.isfinite(predicted).all():
        raise ValueError(f'{prefix}: missing or invalid regression values')
    with np.errstate(over='ignore', invalid='ignore'):
        errors = np.abs(actual - predicted)
        mse = float(np.mean(errors ** 2))
        scores = dict(MAE=float(errors.mean()), MSE=mse, RMSE=math.sqrt(mse))
        if np.all(actual == actual[0]):
            undefined[f'{prefix}.R2'] = '目标值没有变化或只有一个样本'
            scores['R2'] = None
        else:
            scores['R2'] = float(r2_score(actual, predicted, force_finite=False))
        if np.any(actual == 0):
            undefined[f'{prefix}.MAPE'] = '实际值包含零'
            scores['MAPE'] = None
        else:
            scores['MAPE'] = float(np.mean(errors / np.abs(actual)) * 100)
    return scores


def _scores(result, undefined, prefix, details=None):
    if result.domain.has_discrete_class:
        scores = _classification(result, undefined, prefix, details)
    else:
        scores = _regression(result, undefined, prefix)
    for key, value in scores.items():
        if value is not None and not math.isfinite(value):
            scores[key] = None
            undefined[f'{prefix}.{key}'] = '计算结果非有限值'
    return scores


def evaluation_metrics(model, manager, args) -> dict:
    nodes = [n for n in model.nodes if isinstance(model.widget_for_node(n), OWTestAndScore)]
    if len(nodes) != 1:
        raise ValueError('expected exactly one Test & Score node')
    node, = nodes
    widget = model.widget_for_node(node)
    results = _evaluations(model, manager, node, widget)
    first_title = next(iter(results))
    first = results[first_title][1]
    target = first.domain.class_var
    if target is None or not (target.is_discrete or target.is_continuous):
        raise ValueError('expected one classification or regression target')
    for key, value, expected in [('target', target.name, args.expect_target),
                                 ('rows', len(first.actual), args.expect_rows)]:
        if expected is not None and value != expected:
            raise ValueError(f'{key}: expected {expected!r}, got {value!r}')
    expected = getattr(args, 'expect_model', None)
    if expected is not None and sorted(expected) != sorted(results):
        raise ValueError(f'models: expected {expected!r}, got {list(results)!r}')

    features = [dict(name=v.name, type='discrete' if v.is_discrete else
                     'time' if v.is_time else 'continuous') for v in first.domain.attributes]
    dataset = dict(rows=len(first.data), features=features, feature_count=len(features),
                   target_type='discrete' if target.is_discrete else 'continuous')
    digest = _csv_digest(model, manager, node, widget, first, args)
    metrics = dict(task='classification' if target.is_discrete else 'regression',
                   target=target.name, rows=len(first.actual), dataset=dataset,
                   orange_version=Orange.__version__, csv_sha256=digest,
                   evaluation=_settings(widget, first), model_params={}, model_scores={},
                   fold_scores={}, undefined={})
    if target.is_discrete:
        metrics.update(classes=list(target.values), confusion_model=first_title,
                       confusion_matrices={}, per_class={})
    for title, (learner, result) in results.items():
        if isinstance(learner, Fitter):
            learner = learner.get_learner(result.domain)
        metrics['model_params'][title] = _parameter(getattr(learner, 'params', {}))
        metrics['model_scores'][title] = _scores(result, metrics['undefined'], title, metrics)
        folds = metrics['fold_scores'][title] = []
        for index in range(len(result.folds)):
            fold = result.get_fold(index)
            scores = _scores(fold, metrics['undefined'], f'{title}.fold.{index + 1}')
            folds.append(dict(fold=index + 1, rows=int(np.size(fold.actual)), **scores))
    if target.is_discrete:
        metrics['confusion_matrix'] = metrics['confusion_matrices'][first_title]
        dataset['class_counts'] = dict(zip(target.values, map(sum, metrics['confusion_matrix'])))
    else:
        dataset.update(target_min=float(np.min(first.actual)), target_max=float(np.max(first.actual)))
    return metrics
