import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.dom import minidom

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from merge_pins import check, main, merge
sys.path.pop(0)


def pin(n, direction='type="output"', width=8, x=200, y=None):
    key, value = direction.split('=') if direction else ('', '')
    marker = f'<a val={value} name="{key}"/>' if direction else ''
    size = f'<a name="width" val="{width}"/>' if width is not None else ''
    return (f'<comp name="Pin" loc="({x},{100 + 40 * int(n) if y is None else y})" lib="7">'
            f'{marker}<!--pin {n}-->{size}<a val="Dout{n}" name="label"/></comp>')


def circuit(body, name='main'):
    return f'<circuit name="{name}">{body}</circuit>'


def project(*circuits):
    return ('<?xml version="1.0"?><!--before--><project source="3.9.0">'
            '<lib desc="#Wiring" name="7"/><lib desc="#Gates" name="0"/>'
            '<main name="main"/><?keep this?>' + ''.join(circuits) + '</project><!--after-->')


def attrs(comp):
    return {a.getAttribute('name'): a.getAttribute('val') for a in comp.getElementsByTagName('a')}


PINS = pin(2) + pin(1) + pin(3) + pin(0, 'output="true"')
ARGS = ('Dout', 4, 'DOUT')


class MergeTests(unittest.TestCase):
    def test_unordered_mixed_outputs_preserve_xml_and_wires(self):
        wire = '<wire from="(100,100)" to="(200,100)"/>'
        other = circuit('<comp name="Pin" loc="(10,20)"/><a name="foo">a &amp; b</a>', 'other')
        text = project(other, circuit(wire + '<!--bus--><?comp keep?>' + PINS))
        result = merge(text, *ARGS, 8, 80)
        check(result, *ARGS)
        for fragment in (wire, other, '<!--before-->', '<!--after-->', '<!--bus-->',
                         '<!--pin 0-->', '<?keep this?>', '<?comp keep?>', '<main name="main"/>'):
            self.assertIn(fragment, result)
        scope = minidom.parseString(result).getElementsByTagName('circuit')[1]
        comps = scope.getElementsByTagName('comp')
        self.assertEqual(len(comps), 5)
        self.assertEqual(len(scope.getElementsByTagName('wire')), 2)
        self.assertEqual({c.getAttribute('loc') for c in comps[:-1]},
                         {'(200,100)', '(200,140)', '(200,180)', '(200,220)'})
        for comp in comps[:-1]:
            self.assertEqual(comp.getAttribute('name'), 'Tunnel')
            self.assertEqual(comp.getAttribute('lib'), '7')
            self.assertEqual(attrs(comp), dict(label='DOUT', width='8',
                             facing='south' if comp.getAttribute('loc') == '(200,100)' else 'west'))
        self.assertEqual(comps[-1].getAttribute('loc'), '(280,100)')
        self.assertEqual(attrs(comps[-1])['output'], 'true')
        self.assertEqual(attrs(comps[-1])['label'], 'Dout')

    def test_negative_offset_one_bit_and_escaped_label(self):
        args = ('Dout', 2, 'bus&<"')
        text = project(circuit(pin(0, width=None) + pin(1, width=None) + '<wire from="(200,100)" to="(300,100)"/>'))
        result = merge(text, *args, 1, -80)
        check(result, *args)
        anchor, other, output = minidom.parseString(result).getElementsByTagName('comp')
        self.assertEqual(attrs(anchor), dict(label=args[2], width='1', facing='south'))
        self.assertEqual(attrs(other), dict(label=args[2], width='1', facing='east'))
        self.assertEqual(output.getAttribute('loc'), '(120,100)')
        self.assertEqual(attrs(output)['facing'], 'east')
        self.assertEqual(attrs(output)['labelloc'], 'west')

    def test_scope_and_ambiguity(self):
        other = circuit(PINS, 'other')
        text = project(other, circuit(PINS))
        for extra in (other, circuit(pin(1), 'partial')):
            with self.assertRaisesRegex(SystemExit, 'ambiguous'):
                merge(project(extra, circuit(PINS)), *ARGS, 8, 80)
        with self.assertRaises(SystemExit):
            merge(text, *ARGS, 8, 80, circuit='missing')
        result = merge(text, *ARGS, 8, 80, circuit='main')
        self.assertIn(other, result)
        check(result, *ARGS, circuit='main')
        with self.assertRaises(SystemExit):
            check(result, *ARGS, circuit='other')
        both = merge(result, *ARGS, 8, 80, circuit='other')
        with self.assertRaisesRegex(SystemExit, 'ambiguous'):
            check(both, *ARGS)
        check(both, *ARGS, circuit='other')

    def test_all_parent_sites_are_required_and_library_names_are_ignored(self):
        mem = circuit(pin(0) + pin(1), 'Mem')
        same_name = '<comp lib="0" name="Mem" loc="(1,2)"/>'
        top = circuit(same_name + '<comp name="Mem" loc="(400,80)"/>'
                      '<comp name="Mem" loc="(400,160)"/>', 'Top')
        other = circuit('<comp name="Mem" loc="(500,40)"/>', 'Other')
        args = ('Dout', 2, 'DOUT', 8, 80)
        text = project(top, mem, other)
        for plan in (None, {}, {('Top', '(400,80)'): lambda *_: self.fail('partial edit')}):
            with self.subTest(plan=plan), self.assertRaises(SystemExit) as caught:
                merge(text, *args, circuit='Mem', reconnect=plan)
            for fragment in ('Mem', 'Top at (400,80)', 'Top at (400,160)', 'Other at (500,40)'):
                self.assertIn(fragment, str(caught.exception))
            self.assertNotIn('(1,2)', str(caught.exception))
        self.assertIn(same_name, merge(project(circuit(same_name), mem), *args))

    def test_explicit_parent_edit_runs_on_copy_and_must_change_wiring(self):
        top = circuit('<comp name="Mem" loc="(400,80)"/>'
                      '<wire from="(400,80)" to="(600,80)"/>'
                      '<wire from="(400,100)" to="(600,100)"/>', 'Top')
        text = project(top, circuit(pin(0) + pin(1), 'Mem'))
        args = (text, 'Dout', 2, 'DOUT', 8, 80)
        site = ('Top', '(400,80)')
        with self.assertRaisesRegex(SystemExit, 'unchanged'):
            merge(*args, reconnect={site: lambda *_: None})

        def reroute(parent, instance):
            self.assertEqual(instance.getAttribute('loc'), site[1])
            parent.getElementsByTagName('wire')[1].setAttribute('from', '(600,80)')

        result = merge(*args, reconnect={site: reroute})
        self.assertIn('from="(600,80)" to="(600,100)"', result)
        check(result, 'Dout', 2, 'DOUT', circuit='Mem')

    def test_invalid_sources(self):
        conflict = pin(0).replace('<!--pin 0-->', '<a name="output" val="false"/>')
        for bad in (pin(0, ''), pin(0, 'output="false"'), pin(0, 'type="input"'), conflict,
                    pin(0, width=None), pin(0, width=4), pin(0, width='bad'), pin(0, y=140),
                    pin(0) + pin('00'), pin(0) + pin(1), pin(2), '',
                    pin(0).replace('lib="7"', 'lib="0"'), pin(0).replace('(200,100)', 'bad'),
                    pin(0) + '<comp lib="7" name="Tunnel" loc="(10,10)"><a name="label" val="DOUT"/></comp>',
                    pin(0) + pin(2).replace('Dout2', 'Dout')):
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                merge(project(circuit(bad + pin(1))), 'Dout', 2, 'DOUT', 8, 80)
        with self.assertRaises(SystemExit):
            merge('<project>', *ARGS, 8, 80)

    def test_invalid_options(self):
        for args in (('', 4, 'DOUT', 8, 80), ('Dout', 4, '', 8, 80), ('Dout', 4, 'Dout', 8, 80),
                     ('Dout', 0, 'DOUT', 8, 80), (*ARGS, 0, 80), (*ARGS, 8, 0), (*ARGS, 8, 15)):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                merge(project(circuit(PINS)), *args)

    def test_offset_collisions(self):
        for offset, obstacle in ((80, '<comp name="chip" loc="(280,100)"/>'),
                                 (-80, '<comp name="chip" loc="(160,100)"/>'),
                                 (80, '<wire from="(240,80)" to="(240,120)"/>'),
                                 (80, '<wire from="(300,100)" to="(280,100)"/>'),
                                 (-80, '<wire from="(200,100)" to="(180,100)"/>')):
            with self.subTest(obstacle=obstacle), self.assertRaises(SystemExit):
                merge(project(circuit(PINS + obstacle)), *ARGS, 8, offset)

    def test_check_rejects_tampered_bus(self):
        result = merge(project(circuit(PINS)), *ARGS, 8, 80)
        for old, new in (('val="8"', 'val="1"'), ('val="true"', 'val="false"'),
                         ('from="(200,100)"', 'from="(190,100)"'), ('</circuit>', pin(1) + '</circuit>')):
            with self.subTest(old=old), self.assertRaises(SystemExit):
                check(result.replace(old, new, 1), *ARGS)

    def test_cli_checks_before_writing(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            src, out = Path(tmp) / 'in.circ', Path(tmp) / 'out.circ'
            text = project(circuit(PINS), circuit(PINS, 'other'))
            src.write_text(text, encoding='utf-8')
            args = [str(src), '--circuit', 'main', '--out', str(out)]
            self.assertEqual(main(args), 0)
            check(out.read_text(encoding='utf-8'), *ARGS, circuit='main')
            self.assertEqual(src.read_text(encoding='utf-8'), text)
            with self.assertRaisesRegex(SystemExit, 'choose a new output'):
                main(args)
            bad = project(circuit(PINS + '<comp name="chip" loc="(280,100)"/>'))
            for dest in (src, out):
                dest.write_text(bad, encoding='utf-8')
            for invocation in (args, [*args[:3], '--in-place']):
                with self.assertRaises(SystemExit):
                    main(invocation)
            for dest in (src, out):
                self.assertEqual(dest.read_text(encoding='utf-8'), bad)
