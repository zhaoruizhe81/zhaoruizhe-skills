import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.pbip.cli import COMMANDS
from scripts.pbip.visuals import AGG, ROLE_KEY, VTYPE


ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / name for name in ('AGENTS.md', 'SKILL.md', 'TODO.md')]
DOCS.extend(sorted((ROOT / 'references').glob('*.md')))
SKILL = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
SPEC = (ROOT / 'references/spec-reference.md').read_text(encoding='utf-8')


class DocumentationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def cli(self, script, *args, code=0):
        self.assertIn(script, ('scripts/pbipgen.py', 'scripts/check.py'))
        args = [ROOT / a if a.startswith('examples/') else a for a in args]
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', ROOT / script, *args],
                                cwd=self.work, capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_quickstart_and_wrong_spec(self):
        lines = [line.split() for block in re.findall(r'```sh\n(.*?)```', SKILL, re.S)
                 for line in block.splitlines() if line.strip()]
        self.assertEqual(len(lines), 3)
        for line in lines:
            self.assertEqual(line[:2], ['python3', '-B'])
        self.cli(*lines[0][2:])
        out = self.work / 'build/sales-quickstart'
        self.assertEqual({p.name for p in out.iterdir()}, {'SalesDemo.pbip', 'SalesDemo.Report',
                         'SalesDemo.SemanticModel', '.SalesDemo.pbipgen.json', 'run.json'})
        report = json.loads((out / 'run.json').read_bytes())
        self.assertEqual(report['mode'], 'offline')
        self.assertTrue(report['passed'])
        self.assertEqual(report['stages']['readback']['visuals'], 8)

        def snapshot():
            return {p: p.read_bytes() for p in out.rglob('*') if p.is_file()}

        before = snapshot()
        self.cli(*lines[1][2:])
        error = self.cli(*lines[2][2:], code=1)
        self.assertIn("项目名: 期望 'FinanceDemo'，实际 'SalesDemo'", error)
        self.assertNotIn('Traceback', error)
        self.assertEqual(snapshot(), before)

    def test_spec_example_is_self_contained(self):
        section = SPEC.split('## 最小可跑示例')[1]
        data = section.split('```json\n')[1].split('```')[0]
        (self.work / 'spec.json').write_text(data, encoding='utf-8')
        command = re.search(r'`python3 -B (scripts/pbipgen.py run [^`]+)`', section)
        self.cli(*command.group(1).split())
        result = json.loads((self.work / 'build/t1/run.json').read_bytes())
        self.assertEqual(result['stages']['readback']['visuals'], 1)
        self.cli('scripts/check.py', 'build/t1/T1.pbip', '--strict', '--spec', 'spec.json')

    def test_documented_names_match_visual_definitions(self):
        for heading, expected in [('类型别名', VTYPE), ('字段绑定', ROLE_KEY)]:
            section = SPEC.split('### ' + heading + '\n')[1].split('\n### ')[0]
            actual = {}
            for aliases, value in re.findall(r'^\| (`[^|]+) \| (\w+) \|', section, re.M):
                for key in re.findall(r'`([^`]+)`', aliases):
                    self.assertNotIn(key, actual)
                    actual[key] = value
            self.assertEqual(actual, expected)
        modes = SPEC.split('`agg` 作用于')[1].split('可选 ')[1].split('。')[0]
        self.assertEqual(set(re.findall(r'`([^`]+)`', modes)), set(AGG) | {'none'})

    def test_command_help_and_documented_options(self):
        root_help = self.cli('scripts/pbipgen.py', '--help')
        options = {}
        for name in COMMANDS:
            self.assertRegex(root_help, rf'(?m)^  {name}\s')
            help_text = self.cli('scripts/pbipgen.py', name, '--help')
            self.assertIn('pbipgen.py ' + name, help_text)
            options[name] = set(re.findall(r'--[\w-]+', help_text))
        for path in DOCS:
            for line in path.read_text(encoding='utf-8').splitlines():
                match = re.search(r'\bpython3? (?:-B )?scripts/pbipgen\.py (\w+)\b(.*)', line)
                if match:
                    name, args = match.groups()
                    self.assertIn(name, options, line)
                    self.assertLessEqual(set(re.findall(r'--[\w-]+', args)), options[name], line)

    def test_local_documentation_links(self):
        for path in DOCS:
            for link in re.findall(r'\]\(([^)\s]+)\)', path.read_text(encoding='utf-8')):
                if '://' in link:
                    continue
                file, _, anchor = link.partition('#')
                target = path.parent / file if file else path
                self.assertTrue(target.is_file(), f'{path.name} → {link}')
                if anchor:
                    text = target.read_text(encoding='utf-8')
                    self.assertTrue(f'<a id="{anchor}"></a>' in text or
                                    re.search(rf'(?m)^#+ {re.escape(anchor)}$', text),
                                    f'{path.name} → {link}')
