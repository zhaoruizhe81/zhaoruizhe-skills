"""从 YAML/JSON 生成、校验并运行 Orange 工作流。"""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

if __package__:
    from . import workflow_spec
    from .datasets import prepare_csv
else:
    import workflow_spec
    from datasets import prepare_csv

SCRIPTS = Path(__file__).resolve().parent
SUPERVISED = ('classification', 'regression')


def load_config(path):
    raw = workflow_spec.load_config(path)
    workflow_spec.normalize(raw)
    cfg = workflow_spec.DEFAULTS | raw
    workflow_spec.text(cfg.get('dataset'), 'dataset')
    task = cfg['task']
    if cfg.get('target') is None:
        cfg.pop('target', None)
    # folds 只允许用于评价器。由生成器按注册表核对组件，兼容其名称和类名。
    local_folds = [n['params']['folds'] for n in cfg.get('nodes', []) if 'folds' in n.get('params', {})]
    if local_folds:
        if len(local_folds) != 1:
            raise ValueError('流水线只支持一个交叉验证评价器')
        cfg['folds'] = local_folds[0]
        workflow_spec.normalize(cfg)
    if cfg['dataset'].startswith('builtin:'):
        if cfg['dataset'] not in ('builtin:iris', 'builtin:housing'):
            raise ValueError('内置数据可选 builtin:iris 或 builtin:housing')
        if cfg.get('target') and (task == 'regression') != (cfg['dataset'] == 'builtin:housing'):
            raise ValueError('内置数据的目标类型与任务不符')
    else:
        file = (path.parent / cfg['dataset']).resolve(strict=True)
        if not file.is_file() or file.suffix.lower() != '.csv':
            raise ValueError('dataset 需要 CSV 文件')
        cfg['dataset'] = str(file)
    return cfg


def run(script, *args, timeout=120):
    command = [sys.executable, '-B', SCRIPTS / script, *map(str, args)]
    try:
        proc = subprocess.run(command, timeout=timeout, capture_output=True, text=True,
                              env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen'})
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f'{script} 超过 {timeout} 秒') from exc
    if proc.returncode:
        raise RuntimeError(f'{script} 退出码 {proc.returncode}\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}')
    return proc.stdout


def doctor(timeout=120):
    return json.loads(run('diagnostics.py', timeout=timeout))


def checks(cfg, workflow, counts):
    gate = [workflow, '--registry', '--task', cfg['task']]
    render = ['--ows', workflow, '--out', workflow.with_name('workflow.png')]
    expected = []
    if 'target' in cfg:
        gate.extend(['--target', cfg['target']])
    if 'nodes' not in cfg:
        gate.extend(['--strict-classification', '--n-estimators', cfg['n_estimators'],
                     '--max-depth', cfg['max_depth']])
    if cfg['task'] in SUPERVISED:
        # 从全部模型节点取得预期集合，漏连的学习器仍须参加验收。
        nodes = ET.parse(workflow).findall('nodes/node')
        expected = [n.get('title') for n in nodes if n.get('qualified_name', '').startswith('Orange.widgets.model.')]
        if not expected or not all(expected) or len(set(expected)) != len(expected):
            raise ValueError('评价需要至少一个模型，模型标题须非空且唯一')
        if 'nodes' not in cfg and set(expected) != {'Tree', 'Random Forest'}:
            raise ValueError('经典分类预设模型缺失')
        gate.extend(['--folds', cfg['folds']])
        render.extend(['--metrics', workflow.with_name('metrics.json'), '--expect-target', cfg['target'],
                       '--expect-rows', sum(counts.values()), '--expect-csv', workflow.with_name('data.csv')])
        for title in expected:
            gate.extend(['--expect-model', title])
            render.extend(['--expect-model', title])
    return gate, render, expected


def verify_metrics(path, cfg, counts, expected):
    data = json.loads(path.read_text(encoding='utf-8'))
    if data['task'] != cfg['task'] or set(data['model_scores']) != set(expected):
        raise ValueError('评价类型或工作流模型清单不符')
    if data['evaluation']['folds'] != cfg['folds']:
        raise ValueError('实际交叉验证折数与配置不符')
    if cfg['task'] == 'classification':
        for title in expected:
            matrix = data['confusion_matrices'][title]
            actual = dict(zip(data['classes'], map(sum, matrix), strict=True))
            if counts != actual:
                raise ValueError(f'{title} 混淆矩阵行合计与源数据不符 {actual} / {counts}')


def build(config, dest, *, timeout=120, widgets=None):
    cfg = load_config(config)
    if dest.exists() or dest.is_symlink():
        raise ValueError(f'输出目录已存在，请指定新路径 {dest}')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.orange-') as tmp:
        stage = Path(tmp) / 'workflow'
        stage.mkdir()
        counts = prepare_csv(cfg, stage / 'data.csv')
        settings = Path(tmp) / 'config.json'
        settings.write_text(json.dumps(cfg, ensure_ascii=False, allow_nan=False), encoding='utf-8')
        workflow = stage / 'main.ows'
        run('gen_workflow.py', '--config', settings, '--out', workflow, timeout=timeout)
        gate, render, expected = checks(cfg, workflow, counts)
        run('gate_ows.py', *gate, timeout=timeout)
        deadline = ['--deadline-ms', timeout * 1000]
        status = json.loads(run('render_workflow.py', *render, *deadline, '--json', timeout=timeout))
        if not status['ok']:
            raise ValueError(status.get('error', '工作流运行失败'))
        if expected:
            verify_metrics(stage / 'metrics.json', cfg, counts, expected)
        if widgets is not None:
            titles = [arg for title in widgets for arg in ('--widget', title)]
            run('export_widgets.py', '--ows', workflow, '--out', stage / 'widgets', *titles,
                *deadline, timeout=timeout)
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        stage.rename(dest)
    return dict(out=str(dest), task=cfg['task'], rows=sum(counts.values()), models=expected,
                warnings=status.get('warnings', []))


class PipelineParser(argparse.ArgumentParser):
    def error(self, message):
        if '--json' in sys.argv[1:]:
            print(json.dumps(dict(ok=False, error=message), ensure_ascii=False))
            self.exit(2)
        super().error(message)


def main():
    parser = PipelineParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--doctor', action='store_true')
    mode.add_argument('--config', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--timeout', type=int, default=120, help='每个子进程的最长秒数')
    parser.add_argument('--json', action='store_true')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--export-widgets', action='store_true')
    group.add_argument('--widget', action='append', help='按节点标题导出，可重复')
    args = parser.parse_args()
    if args.timeout <= 0 or (args.config and not args.out):
        parser.error('配置模式需要 --out，--timeout 应为正整数')
    try:
        if args.doctor:
            result = doctor(args.timeout)
        else:
            result = build(args.config.resolve(), args.out.absolute(), timeout=args.timeout,
                           widgets=[] if args.export_widgets else args.widget)
    except (OSError, ValueError, KeyError, TypeError, csv.Error, RuntimeError, ImportError, ET.ParseError) as exc:
        if args.json:
            print(json.dumps(dict(ok=False, error=str(exc)), ensure_ascii=False))
        else:
            print(f'FAIL {exc}', file=sys.stderr)
        return 1
    if args.json or args.doctor:
        print(json.dumps(dict(ok=True, **result), ensure_ascii=False, indent=None if args.json else 2))
    else:
        for warning in result['warnings']:
            print('WARN', warning, file=sys.stderr)
        print('PASS', args.out / 'main.ows')
    return 0


if __name__ == '__main__':
    sys.exit(main())
