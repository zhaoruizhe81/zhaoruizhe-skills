"""Bind process profiles to a fresh v4 experiment and its measured physical steps."""

import hashlib
import json
from pathlib import Path

from planning import require, unique

from . import coupled
from .assembly import _fields
from .project import encode, file_digest, put, sha
from .quality_models import processes
from .workcell import _dependency


def _inputs(plan):
    source = plan.read_bytes()
    raw = coupled._json(source)
    _fields(raw, '工艺质量', 'version coupled processes')
    require(type(raw['version']) is int and raw['version'] == 1, '工艺质量需要 version=1')
    files = {'source.json': source}
    originals = {plan: sha(source)}

    def pinned(ref):
        _fields(ref, '引用', 'path sha256')
        require(isinstance(ref['path'], str), '引用路径须为字符串')
        path = _dependency(plan.parent, ref['path'])
        data = path.read_bytes()
        require(sha(data) == ref['sha256'], f'引用指纹不符 {path.name}')
        originals[path] = ref['sha256']
        return path.parent, data

    plant = raw['coupled']
    require(isinstance(plant, dict), 'coupled 须为 v4 工程或引用')
    if 'path' in plant:
        root, data = pinned(plant)
        plant = coupled._json(data)
    else:
        root = plan.parent
        # Keep the declaration order of controller tasks when extracting an embedded project.
        data = json.dumps(plant, allow_nan=False, ensure_ascii=False, separators=(',', ':')).encode()
    files['inputs/plan.json'] = data
    experiment = coupled.Experiment(plant, root)
    for key, digest in experiment.dependencies.items():
        path = _dependency(root, key)
        data = path.read_bytes()
        require(sha(data) == digest, f'闭环依赖已变化 {key}')
        files['inputs/' + key] = data
        originals[path] = digest
    specs = raw['processes']
    require(isinstance(specs, list) and 1 <= len(specs) <= 16, '需要 1 至 16 道工艺')
    for i, spec in enumerate(specs):
        require(isinstance(spec, dict), '工艺须为对象')
        if isinstance(spec.get('segments'), dict):
            _, data = pinned(spec['segments'])
            files[f'segments-{i}.json'] = data
            spec['segments'] = json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique)
            encode(spec['segments'])
    return experiment, processes(specs, experiment), files, originals


def _inventory(directory, files):
    # coupled.audit verifies the exact contents of its own flat subdirectory.
    expected = {Path(key) for key in files} | {Path('history.jsonl'), Path('fields.json'),
                                             Path('result.json'), Path('manifest.json')}
    folders = {parent for file in expected for parent in file.parents} | {Path('coupled')}
    for folder in sorted(folders):
        path = directory / folder
        require(path.is_dir() and not path.is_symlink(), f'工艺档案目录缺失或为符号链接 {folder}')
        if folder == Path('coupled'):
            require((path / 'steps.jsonl').is_file(), '缺少物理步记录')
            continue
        entries = {p.relative_to(directory) for p in path.iterdir()}
        require(entries == {p for p in expected | folders if p != folder and p.parent == folder},
                f'工艺档案缺件或多件 {folder}')
        for entry in entries & expected:
            file = directory / entry
            require(file.is_file() and not file.is_symlink(), f'仅接受普通文件 {entry}')


def _measure(directory, proof, models, replay):
    trace, history = hashlib.sha256(), hashlib.sha256()
    with (directory / 'coupled/steps.jsonl').open('rb') as steps, \
            (directory / 'history.jsonl').open('rb' if replay else 'xb') as stream:
        for step, line in enumerate(steps):
            trace.update(line)
            state = json.loads(line)['state']
            require(state['t'] == step * proof['dt'], '物理步时钟不符')
            for model in models:
                values = model.observe(step, state)
                if values is None:
                    continue
                row = encode(dict(step=step, t=state['t'], process=model.id, **values)) + b'\n'
                if replay:
                    require(stream.read(len(row)) == row, f'工艺记录不符 {model.id} 第 {step} 步')
                else:
                    stream.write(row)
                history.update(row)
        if replay:
            require(not stream.read(1), '工艺记录多余')
    require(trace.hexdigest() == proof['trace'] and step == proof['steps'], '物理步记录变化')
    return history.hexdigest()


def _process(plan, directory, replay):
    directory = Path(directory)
    experiment, models, inputs, originals = _inputs(Path(plan))
    if replay:
        _inventory(directory, inputs)
    else:
        directory.mkdir(parents=True, exist_ok=False)
    hashes = {}

    def evidence(key, data):
        path = directory / key
        if replay:
            require(path.stat().st_size == len(data) and path.read_bytes() == data, f'工艺复验不符 {key}')
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            put(path, data)
        hashes[key] = sha(data)

    for key, blob in inputs.items():
        evidence(key, blob)
    proof = coupled._process(directory / 'inputs/plan.json', directory / 'coupled', replay,
                             prepared=experiment)
    require(proof['fingerprint'] == hashes['inputs/plan.json'], '闭环规划变化')
    hashes['coupled/manifest.json'] = file_digest(directory / 'coupled/manifest.json')
    hashes['history.jsonl'] = _measure(directory, proof, models, replay)
    results, fields = [], {}
    for model in models:
        summary, fields[model.id] = model.finish()
        results.append(summary)
    failure = proof['first_unmet'] or next((r['first_unmet'] for r in results if not r['ok']), None)
    ok = proof['ok'] and failure is None
    result = dict(ok=ok, status='verified' if ok else 'failed', backend='mujoco',
                  fingerprint=hashes['source.json'], coupled_fingerprint=proof['fingerprint'],
                  coupled_ok=proof['ok'], checks=proof['checks'], first_unmet=failure,
                  steps=proof['steps'], dt=proof['dt'], duration=proof['duration'],
                  trace=proof['trace'], processes=results)
    for path, digest in originals.items():
        require(file_digest(path) == digest, f'工艺原件已变化 {path.name}')
    evidence('fields.json', encode(fields))
    evidence('result.json', encode(result))
    evidence('manifest.json', encode(dict(version=1, files=hashes)))
    return dict(result, reproduced=True) if replay else result


def run(plan: Path, out: Path) -> dict:
    return _process(plan, out, False)


def audit(plan: Path, directory: Path) -> dict:
    return _process(plan, directory, True)
