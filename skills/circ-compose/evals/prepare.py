"""Prepare independent input fixtures and a digest of the skill under evaluation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

SKILL = Path(__file__).resolve().parents[1]


def fingerprint(root=SKILL):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}


def prepare(work):
    work.mkdir(parents=True, exist_ok=False)
    inputs = work / 'inputs'
    inputs.mkdir()
    (work / 'skill.json').write_text(json.dumps(fingerprint(), indent=2))
    tasks = json.loads((SKILL / 'evals/evals.json').read_text())['evals']
    for task in tasks[4:]:
        directory = work / f'eval-{task["id"]}'
        (directory / 'with_skill/outputs').mkdir(parents=True)
        (directory / 'eval_metadata.json').write_text(json.dumps({
            'eval_id': task['id'], 'prompt': task['prompt'], 'assertions': [task['expected_output']]
        }, ensure_ascii=False, indent=2))
    cell = {'inputs': {'D': 1, 'Mask': 1}, 'outputs': {'Z': {'width': 1, 'from': 'mix.out'}},
            'instances': [{'id': 'mix', 'type': 'XOR', 'in': {'in0': 'D', 'in1': 'Mask'}}]}
    with TemporaryDirectory() as tmp:
        manifest = Path(tmp) / 'input.json'
        for name, second in [('pair', 'Y'), ('fault', 'X')]:
            top = {'inputs': {'X': 1, 'Y': 1, 'M': 1},
                   'outputs': {k: {'width': 1, 'from': f'u{k}.Z'} for k in 'LR'},
                   'instances': [{'id': f'u{k}', 'circuit': 'Slice', 'in': {'D': d, 'Mask': 'M'}}
                                 for k, d in [('L', 'X'), ('R', second)]]}
            manifest.write_text(json.dumps({'design': {'kind': 'circuit', 'main': 'Pair',
                                                       'circuits': {'Pair': top, 'Slice': cell}}}))
            subprocess.run([sys.executable, '-B', SKILL / 'scripts/circq', 'compose', manifest,
                            '-o', inputs / f'{name}.circ'], check=True, stdout=subprocess.DEVNULL)
    # Deliberately mismatched header, never represented as an actual older release's output.
    tree = ET.parse(inputs / 'pair.circ')
    tree.getroot().set('source', '3.8.0')
    tree.write(inputs / 'other-version.circ', encoding='utf-8', xml_declaration=True)
    (work / 'inputs.json').write_text(json.dumps(fingerprint(inputs), indent=2))


if __name__ == '__main__':
    prepare(Path(sys.argv[1]))
