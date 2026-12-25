import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import catalog
import generic


def cell(label, kind, pins, **parameters):
    return {'id': label, 'type': kind, 'in': pins, **parameters}


def design(inputs, outputs, instances, **kwargs):
    pins = {pin: {'from': source, 'width': width} for pin, (source, width) in outputs.items()}
    top = dict(inputs=inputs, outputs=pins, instances=instances, **kwargs)
    return dict(kind='circuit', main='Top', circuits={'Top': top})


class CatalogTests(unittest.TestCase):
    def test_queries_without_site_packages(self):
        def query(*args):
            return subprocess.run([sys.executable, '-BS', ROOT / 'scripts/circq', *args],
                                  text=True, capture_output=True, timeout=15)

        result = query('components')
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = json.loads(result.stdout)['components']
        self.assertEqual(entries.keys(), generic.COMPONENTS.keys())
        for kind, entry in entries.items():
            self.assertEqual(entry, catalog.describe(kind))
            self.assertEqual(entry['version'], '3.9.0')
            self.assertEqual(entry['type'], kind)
            self.assertTrue(entry['inputs'] and entry['outputs'] and entry['semantics'])
            for param in entry['parameters'].values():
                self.assertTrue({'enum', 'maximum', 'maxItems'} & param.keys())
        self.assertEqual(entries['MUX']['parameters']['inputs']['enum'], [2, 4, 8, 16, 32])
        self.assertEqual(entries['Register']['parameters']['width']['default'], 1)
        self.assertEqual(entries['RAM']['ports']['oe'], 'p3')
        self.assertEqual(entries['ROM']['requiredParameters'], ['addressBits', 'contents'])
        self.assertEqual(json.loads(query('describe', 'Shifter').stdout), entries['Shifter'])
        bad = query('describe', 'Unknown')
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn('Unknown', bad.stderr)

    def test_expansion_and_defaults(self):
        def expand(kind, **params):
            return catalog.extra_instance(cell('u', kind, {}, **params), 'Top.u')

        self.assertEqual(expand('Decoder').outputs, {'out0': 1, 'out1': 1})
        self.assertEqual(len(expand('Decoder', selectBits=5).outputs), 32)
        self.assertEqual(expand('DFlipFlop').attrs['trigger'], 'rising')
        self.assertEqual(expand('Comparator').attrs, {'mode': 'unsigned', 'width': 1})
        for width, bits in [(1, 1), (2, 1), (3, 2), (8, 3), (9, 4), (64, 6)]:
            unit = expand('Shifter', width=width)
            self.assertEqual(unit.inputs, {'a': width, 'dist': bits})
            self.assertEqual(unit.attrs['shift'], 'll')
        self.assertEqual(expand('ROM', addressBits=16, contents=[1]).outputs, {'dout': 1})
        self.assertNotIn('contents', catalog.describe('ROM')['attrs'])

    def test_invalid_instances(self):
        for kind, params, error in [
            ('Decoder', {'selectBits': 6}, 'selectBits'), ('Decoder', {'selectBits': True}, 'selectBits'),
            ('Comparator', {'mode': 'signed'}, 'mode'), ('Comparator', {'width': 65}, 'width'),
            ('DFlipFlop', {'trigger': 'high'}, 'trigger'), ('DFlipFlop', {'width': 2}, 'unknown fields'),
            ('Shifter', {'shift': 'left'}, 'shift'), ('Shifter', {'width': 0}, 'width'),
            ('ROM', {'addressBits': 2}, 'contents'), ('ROM', {'contents': [0]}, 'addressBits'),
            ('ROM', {'addressBits': 1, 'contents': [0]}, 'addressBits'),
            *(('ROM', {'addressBits': 2, 'contents': values}, 'contents')
              for values in ([], [1] * 5, '01', [-1], [True], [2], [0, 0.5])),
        ]:
            with self.subTest(kind=kind, params=params), self.assertRaisesRegex(ValueError, 'Top.u.*' + error):
                generic.validate(design({}, {'Y': (0, 1)}, [cell('u', kind, {}, **params)]))

    def test_connections(self):
        for instance, source, error in [
            (cell('u', 'Shifter', dict(a=0, dist='S'), width=5), 'u.out', 'u.dist: width mismatch'),
            (cell('u', 'Decoder', dict(sel=0, en=1)), 'u.out2', 'unknown output port'),
            (cell('u', 'DFlipFlop', dict(d=1, clk=0, reset=0)), 'u.q', 'missing input ports.*preset'),
            (cell('u', 'ROM', dict(addr=0), addressBits=2, contents=[0]), 'u.p1', 'unknown output port'),
        ]:
            with self.subTest(instance=instance), self.assertRaisesRegex(ValueError, error):
                generic.validate(design({'S': 2}, {'Y': (source, 1)}, [instance]))

    def test_manifest_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest('optional jsonschema not installed')
        schema = json.loads((ROOT / 'schemas/manifest.schema.json').read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        units = [cell('ff', 'DFlipFlop', dict(d=0, clk=0, reset=0, preset=0), trigger='falling'),
                 cell('dec', 'Decoder', dict(sel=0, en=1), selectBits=2),
                 cell('cmp', 'Comparator', dict(a=1, b=0), mode='twosComplement'),
                 cell('sh', 'Shifter', dict(a=1, dist=0), width=2, shift='rr'),
                 cell('mem', 'ROM', dict(addr=0), addressBits=2, contents=[0, 1]),
                 cell('a', 'TriState', {'in': 'mem.dout', 'ctrl': 'dec.out0'}),
                 cell('b', 'TriStateNot', {'in': 'ff.q', 'ctrl': 'dec.out1'})]
        nets = {'bus': {'drivers': ['a.out', 'b.out']}, 'alias': 'bus'}
        spec = {'design': design({}, {'Y': ('alias', 1)}, units, nets=nets)}
        validator.validate(spec)
        generic.validate(spec['design'])
        for i, key, value in [(0, 'trigger', 'low'), (1, 'selectBits', 0), (2, 'mode', 'signed'),
                              (3, 'shift', 'x'), (4, 'contents', []), (4, 'contents', [False])]:
            original = units[i][key]
            units[i][key] = value
            self.assertFalse(validator.is_valid(spec), (key, value))
            units[i][key] = original
        for drivers in (['a.out'], ['a.out', 'a.out'], ['a.out', 'b.out[0]'], [0, 'b.out']):
            nets['bus']['drivers'] = drivers
            self.assertFalse(validator.is_valid(spec), drivers)


class NativeTests(unittest.TestCase):
    def compose(self, circuit, rows):
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / 'input.json'
            manifest.write_text(json.dumps({'design': circuit, 'steps': rows}), encoding='utf-8')
            proc = subprocess.run([sys.executable, '-B', ROOT / 'scripts/circq', 'compose', manifest,
                                   '-o', 'output.circ'], cwd=folder, text=True, capture_output=True, timeout=180)
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            report = json.loads(proc.stdout)
            self.assertEqual(report['native'], 'reopened')
            self.assertEqual(report['simulation'], 'passed')
            self.assertEqual(report['assertions'], sum(len(row['expect']) for row in rows))
            return report['circuits']['Top']['components']

    def test_decoder_and_rom(self):
        units = [cell('dec', 'Decoder', dict(sel='Addr', en='En'), selectBits=2),
                 cell('mem', 'ROM', dict(addr='Addr'), addressBits=2, width=64,
                      contents=[2**64 - 1, 0, 2**63 + 2])]
        outputs = {f'Y{i}': (f'dec.out{i}', 1) for i in range(4)}
        outputs['Data'] = ('mem.dout', 64)
        rows = []
        for addr, value in enumerate([2**64 - 1, 0, 2**63 + 2, 0]):
            for en in (0, 1):
                expected = {f'Y{i}': en if i == addr else 0 for i in range(4)}
                rows.append({'in': dict(Addr=addr, En=en), 'expect': dict(expected, Data=value)})
        parts = self.compose(design({'Addr': 2, 'En': 1}, outputs, units), rows)
        self.assertEqual((parts['Decoder'], parts['ROM']), (1, 1))

    def test_trigger_and_async_priority(self):
        pins = dict(d='D', clk='K', reset='R', preset='S')
        units = [cell('rise', 'DFlipFlop', pins), cell('fall', 'DFlipFlop', pins, trigger='falling')]
        outputs = {f'{name}{port}': (f'{name}.{port}', 1) for name in ('rise', 'fall') for port in ('q', 'nq')}
        rows = [{'in': dict(D=d, K=k, R=r, S=s), 'expect': dict(riseq=a, risenq=1-a, fallq=b, fallnq=1-b)}
                for d, k, r, s, a, b in [(1, 0, 1, 0, 0, 0), (1, 0, 0, 0, 0, 0), (1, 1, 0, 0, 1, 0),
                                         (1, 0, 0, 0, 1, 1), (0, 0, 1, 1, 0, 0), (0, 0, 0, 1, 1, 1)]]
        parts = self.compose(design(dict.fromkeys('DKRS', 1), outputs, units), rows)
        self.assertEqual(parts['D Flip-Flop'], 2)

    def test_signedness_and_all_shifts(self):
        units, outputs = [], {}
        for mode in ('ll', 'lr', 'ar', 'rl', 'rr'):
            units.append(cell(mode, 'Shifter', dict(a='A', dist='S'), width=4, shift=mode))
            outputs['Y' + mode] = (mode + '.out', 4)
        for name, config in [('u', {}), ('t', {'mode': 'twosComplement'})]:
            units.append(cell(name, 'Comparator', dict(a='A', b='B'), width=4, **config))
            for port in ('gt', 'eq', 'lt'):
                outputs[name + port] = (name + '.' + port, 1)
        rows = []
        for a in range(16):
            for b in range(16):
                s = b % 4
                signed = a if a < 8 else a - 16
                other = b if b < 8 else b - 16
                expected = dict(Yll=(a << s) & 15, Ylr=a >> s, Yar=(signed >> s) & 15,
                                Yrl=((a << s) | (a >> (4-s))) & 15, Yrr=((a >> s) | (a << (4-s))) & 15,
                                ugt=int(a > b), ueq=int(a == b), ult=int(a < b),
                                tgt=int(signed > other), teq=int(signed == other), tlt=int(signed < other))
                rows.append({'in': dict(A=a, B=b, S=s), 'expect': expected})
        parts = self.compose(design(dict(A=4, B=4, S=2), outputs, units), rows)
        self.assertEqual((parts['Shifter'], parts['Comparator']), (5, 2))
