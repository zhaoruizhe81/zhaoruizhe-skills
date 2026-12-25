import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from proteus_compose.instruments import extend_expected_networks, load_plan, verify_instrument_sdf
from proteus_compose.pipeline import digest
from scripts.verify_instruments import load_profile, main


DEMO = Path(__file__).resolve().parents[1] / 'examples/instruments'


class InstrumentFiles(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def review(self, data, **options):
        path = self.tmp / 'test.sdf'
        path.write_text(data, encoding='ascii')
        return verify_instrument_sdf(path, self.plan, **options)

    def save_plan(self, data):
        path = self.tmp / 'test.json'
        path.write_text(json.dumps(data), encoding='ascii')
        return path


class InstrumentsTest(InstrumentFiles):
    def setUp(self):
        super().setUp()
        self.plan = load_plan(DEMO / 'demo.json')
        self.sdf = (DEMO / 'demo.sdf').read_text(encoding='ascii')

    def test_full_comparison_and_immutable_baseline(self):
        result = self.review(self.sdf, design='Demo.pdsprj')
        self.assertTrue(result['matched'], result)
        self.assertEqual((4, 6), (result['actualParts'], result['actualNets']))
        self.assertEqual('$IVIRTUAL TERMINAL#0003', result['instruments']['TERM'])
        parts, nets = self.plan.base
        extended_parts, extended_nets = extend_expected_networks(parts, nets, self.plan)
        self.assertEqual({'R1', 'U1'}, parts)
        self.assertEqual(3, len(nets))
        self.assertEqual({'R1', 'U1', 'SCOPE', 'TERM'}, extended_parts)
        self.assertIn(frozenset({('TERM', 'RTS'), ('TERM', 'CTS')}), extended_nets)
        self.assertIn(frozenset({('TERM', 'TXD')}), extended_nets)

    def test_with_external_expectations_and_inferred_identity(self):
        data = json.loads((DEMO / 'demo.json').read_text())
        del data['base']
        plan = load_plan(self.save_plan(data))
        parts, nets = self.plan.base
        renumbered = self.sdf.replace('#0003,', '#0103,').replace('EID=3,', 'EID=103,')
        path = self.tmp / 'renumbered.sdf'
        path.write_text(renumbered, encoding='ascii')
        result = verify_instrument_sdf(path, plan, parts=parts, nets=nets)
        self.assertTrue(result['matched'], result)
        self.assertEqual('$IVIRTUAL TERMINAL#0103', result['instruments']['TERM'])

    def test_wrong_channel_and_rail_report_both_sets(self):
        swapped = self.sdf.replace(',IP,A\n', ',IP,X\n').replace(',IP,B\n', ',IP,A\n').replace(',IP,X\n', ',IP,B\n')
        moved = swapped.replace('GND,4,CLASS=POWER\nGND,PR', '+5V,4,CLASS=POWER\n+5V,PR')
        result = self.review(moved)
        self.assertFalse(result['matched'])
        self.assertEqual(3, len(result['missingNets']))
        self.assertEqual(3, len(result['extraNets']))

    def test_wrong_configuration_type_and_unknown_part(self):
        replacements = {'BAUDRATE=9600': 'BAUDRATE=19200', ',PARITY=NONE': '', 'HORIZVAL=1.e-003': 'HORIZVAL=2.e-003',
                        ',IP,A': ',OP,A', 'R1,RES,1k,EID=2': 'R1,RES,1k,EID=2\nU2,DEMO,DEMO,EID=5',
                        '*PARTLIST,4': '*PARTLIST,5'}
        modified = self.sdf
        for old, new in replacements.items():
            modified = modified.replace(old, new)
        result = self.review(modified)
        self.assertFalse(result['matched'])
        self.assertEqual(['U2'], result['extraParts'])
        self.assertEqual(4, len(result['errors']))
        self.assertFalse(result['missingNets'] or result['extraNets'])

    def test_rejects_bad_design_counts_and_duplicate_endpoints(self):
        for sdf, design, message in (
            (self.sdf, 'Another.pdsprj', 'Design mismatch'),
            (self.sdf.replace('*PARTLIST,4', '*PARTLIST,5'), None, 'PARTLIST count'),
            (self.sdf.replace('*NETLIST,6', '*NETLIST,7'), None, 'NETLIST count'),
            (self.sdf.replace('GND,4,CLASS', 'GND,3,CLASS'), None, 'invalid SDF count'),
            (self.sdf.replace(',IP,B\n', ',IP,A\n'), None, 'duplicate SDF endpoint'),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.review(sdf, design=design)

    def test_rejects_misspelled_anchor_and_missing_declaration(self):
        for value, message in (('U1.TXX', 'is missing from baseline'), ('@LOCAL.LONELY', 'at least two pins')):
            data = json.loads((DEMO / 'demo.json').read_text())
            data['instruments'][0]['pins']['RXD'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, message):
                load_plan(self.save_plan(data))
        del data['instruments'][0]['pins']['TXD']
        with self.assertRaisesRegex(ValueError, 'missing or unknown fields'):
            load_plan(self.save_plan(data))

    def test_desktop_profile_binds_source_plan_and_coordinates(self):
        source = self.tmp / 'demo.pdsprj'
        source.write_bytes(b'calibration source')
        plan = DEMO / 'demo.json'
        data = dict(sourceSha256=digest(source), planSha256=digest(plan), windows={'main': [1200, 800]},
                    actions=[{'window': 'main', 'click': [200, 300]}, {'window': 'main', 'key': 'ESC'}])
        profile = self.save_plan(data)
        self.assertEqual(data, load_profile(profile, source, plan))
        data['actions'][0]['click'] = [1200, 300]
        with self.assertRaisesRegex(ValueError, 'click outside'):
            load_profile(self.save_plan(data), source, plan)
        source.write_bytes(b'a different source project')
        with self.assertRaisesRegex(ValueError, 'sourceSha256 mismatch'):
            load_profile(profile, source, plan)

    def test_cli_exit_codes(self):
        from contextlib import redirect_stdout
        from io import StringIO

        path = self.tmp / 'test.sdf'
        args = ['review', str(DEMO / 'demo.json'), str(path), '--design', 'Demo.pdsprj']
        for text, code in ((self.sdf, 0), (self.sdf.replace('BAUDRATE=9600', 'BAUDRATE=19200'), 1),
                           (self.sdf.replace('*NETLIST,6', '*NETLIST,7'), 2)):
            path.write_text(text, encoding='ascii')
            with self.subTest(code=code), redirect_stdout(StringIO()) as output:
                self.assertEqual(code, main(args))
                self.assertEqual(('pass', 'fail', 'error')[code], json.loads(output.getvalue())['status'])


# Proteus 8.17 instrument rows in a reduced two-wire circuit.
I2C_SDF = '''ISIS SCHEMATIC DESCRIPTION FORMAT 8.0
Design: f401-native.pdsprj
*PARTLIST,3
U1,MCU,,EID=1
OLED1,OLED,,EID=2
$II2C DEBUGGER#0017,"$II2C DEBUGGER",,AUTOLOAD=0,CLOCKFREQ=100000,EID=17,MODDLL=i2cdebug.dll,PACKAGE=NULL,STOPONEMPTY=1,WRAPLENGTH=64
*NETLIST,3
#00001,3
U1,IO,PB6
OLED1,IP,SCL
$II2C DEBUGGER#0017,IO,SCL
#00002,3
U1,IO,PB7
OLED1,IO,SDA
$II2C DEBUGGER#0017,IO,SDA
#00003,1
$II2C DEBUGGER#0017,IP,TRIG
'''


class I2CDebuggerTest(InstrumentFiles):
    def setUp(self):
        super().setUp()
        self.debugger = dict(ref='BUS', kind='i2cDebugger', config={},
                             pins=dict(SDA='U1.PB7', SCL='U1.PB6', TRIG=None))
        nets = [['U1.PB6', 'OLED1.SCL'], ['U1.PB7', 'OLED1.SDA']]
        self.data = dict(schemaVersion=1, instruments=[self.debugger], base=dict(parts=['U1', 'OLED1'], nets=nets))
        self.plan = load_plan(self.save_plan(self.data))

    def test_native_passive_debugger(self):
        result = self.review(I2C_SDF, design='f401-native.pdsprj')
        self.assertTrue(result['matched'], result)
        self.assertEqual({'BUS': '$II2C DEBUGGER#0017'}, result['instruments'])
        self.assertEqual((3, 3), (result['actualParts'], result['actualNets']))

    def test_normalized_sdf_ref_and_floating_trigger(self):
        self.debugger['sdfRef'] = ' $ii2c   Debugger #00af '
        self.plan = load_plan(self.save_plan(self.data))
        sdf = (I2C_SDF.replace('$II2C DEBUGGER#0017,', '" $ii2c  Debugger # 00af ",', 1)
               .replace('#0017,', '#00AF,').replace('"$II2C DEBUGGER"', '"$Ii2c  Debugger"')
               .replace('AUTOLOAD=0', 'autoload = 0,ADDRESS1="",ADDRESS2='))
        result = self.review(sdf)
        self.assertTrue(result['matched'], result)
        self.assertEqual({'BUS': '$II2C DEBUGGER#00AF'}, result['instruments'])
        self.data['instruments'].append(dict(self.debugger, ref='BUS2', sdfRef='$II2C DEBUGGER#00AF'))
        with self.assertRaisesRegex(ValueError, 'duplicate instrument sdfRef'):
            load_plan(self.save_plan(self.data))

    def test_requires_passive_config(self):
        for config in ({'ADDRESS1': '0x78'}, {'ADDRESS1': 0}, {'AUTOLOAD': True}, {'BAUDRATE': 9600}):
            self.debugger['config'] = config
            with self.subTest(config=config), self.assertRaisesRegex(ValueError, 'config'):
                load_plan(self.save_plan(self.data))

    def test_requires_two_distinct_bus_nets(self):
        for sda, scl in ((None, 'U1.PB6'), ('U1.PB7', None), ('U1.PB6', 'U1.PB6'),
                         ('U1.PB7', 'OLED1.SDA'), ('U1.PB6', 'U1.PB7')):
            self.debugger['pins'].update(SDA=sda, SCL=scl)
            with self.subTest(sda=sda, scl=scl), self.assertRaisesRegex(ValueError, 'SDA|SCL'):
                load_plan(self.save_plan(self.data))

    def test_external_baseline_detects_short_even_with_different_anchors(self):
        del self.data['base']
        plan = load_plan(self.save_plan(self.data))
        nets = {frozenset({('U1', 'PB6'), ('U1', 'PB7')})}
        with self.assertRaisesRegex(ValueError, 'SDA|SCL'):
            extend_expected_networks({'U1'}, nets, plan)

    def test_empty_config_still_enforces_passive_sdf(self):
        for replacement, key in (('AUTOLOAD=1,', 'AUTOLOAD'), ('', 'AUTOLOAD'),
                                 ('AUTOLOAD=0,address1 = "0x78",', 'ADDRESS1'),
                                 ('AUTOLOAD=0,ADDRESS1=0,', 'ADDRESS1'), ('AUTOLOAD=0,ADDRESS2=1,', 'ADDRESS2')):
            with self.subTest(replacement=replacement):
                result = self.review(I2C_SDF.replace('AUTOLOAD=0,', replacement))
                self.assertFalse(result['matched'])
                self.assertEqual(1, len(result['errors']), result)
                self.assertIn(f'BUS.{key}', result['errors'][0])

    def test_swapped_sda_scl_and_missing_trigger(self):
        swapped = (I2C_SDF.replace('#0017,IO,SDA', '#0017,IO,TMP').replace('#0017,IO,SCL', '#0017,IO,SDA')
                   .replace('#0017,IO,TMP', '#0017,IO,SCL'))
        result = self.review(swapped)
        self.assertFalse(result['matched'])
        self.assertEqual((2, 2), (len(result['missingNets']), len(result['extraNets'])))
        result = self.review(I2C_SDF.partition('#00003')[0].replace('*NETLIST,3', '*NETLIST,2'))
        self.assertFalse(result['matched'])
        self.assertEqual([[('BUS', 'TRIG')]], result['missingNets'])

    def test_wrong_debugger_model_and_pin_types(self):
        for old, new in (('i2cdebug.dll', 'VTERM.DLL'), ('"$II2C DEBUGGER"', '"$IVIRTUAL TERMINAL"'),
                         ('#0017,IO,SCL', '#0017,IP,SCL'), ('#0017,IO,SDA', '#0017,IP,SDA'),
                         ('#0017,IP,TRIG', '#0017,OP,TRIG')):
            with self.subTest(new=new):
                result = self.review(I2C_SDF.replace(old, new))
                self.assertFalse(result['matched'])
                self.assertEqual(1, len(result['errors']), result)
                self.assertFalse(result['missingNets'] or result['extraNets'])
