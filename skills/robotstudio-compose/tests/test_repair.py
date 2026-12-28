import json
import math
import os
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch as mock_patch
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import repair
import station
from compile_plan import digest


IDENTITY = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
TURN = [(0, 1, 0), (-1, 0, 0), (0, 0, 1)]
ROLL = [(1, 0, 0), (0, 0, 1), (0, -1, 0)]
NESTED = 'Stations/原站.rsstn'
MODULE = 'Backups/VC/RAPID/TASK1/PROGMOD/Cycle.mod'


def matrix(xyz, axes=IDENTITY):
    rows = []
    for name, row in zip('XYZT', [*axes, xyz]):
        cols = ''.join(f"<{key} Value = '{v}' />" for key, v in zip('XYZW', [*row, int(name == 'T')]))
        rows.append(f'<Row{name}>{cols}</Row{name}>')
    return '<Transform>'+''.join(rows)+'</Transform>'


def document(extra='', axes=TURN, local=IDENTITY):
    text = f'''<?xml version="1.0" encoding="utf-8"?>
<PIMDocument xmlns="urn:abb-robotics-pim" xmlns:v="urn:vendor" DocumentType="Station" SaveVersion="6.8.8148.134">
<Objects>
 <Station ID="1"><IOConnections><Element><SourceObjectName Value="VC"/><SourceSignal Value="do1"/>
 <TargetObjectName Value="monitor"/><TargetSignal Value="in1"/></Element></IOConnections></Station>
 <AssemblyRoot ID="2"><Parent ID="1"/><Instances><ObjectRef ID="3"/></Instances></AssemblyRoot>
 <Assembly ID="3"><Name Value="group"/><Parent ID="2"/>{matrix((4, 3, 2), axes)}
 <Instances><ObjectRef ID="42"/><ObjectRef ID="43"/></Instances></Assembly>
 <PartDef ID="41"><Parent ID="2"/></PartDef>
 <ComponentInstance ID="42"><Name Value="铭牌"/><UniqueId Value="plate-A"/><Parent ID="3" DocID="-1"/>
 <ComponentType Value="Part"/><Definition DocID="-1" ID="41"/>{matrix((1, 2, 3), local)}</ComponentInstance>
 <Part ID="43"><Name Value="铭牌"/><Parent ID="3"/>{matrix((1, 2, 3))}</Part>
 <IRC5Controller ID="7"><Name Value="VC"/><UniqueId Value="vc-1"/></IRC5Controller>
 <ControllerSimulationConfiguration ID="8"><ControllerId Value="vc-1"/><AutoStartProgram Value="true"/></ControllerSimulationConfiguration>
 <TaskSimulationConfiguration ID="9"><Parent ID="8"/><_taskName Value="T_ROB1"/><_entryPoint Value="main"/><_active Value="true"/></TaskSimulationConfiguration>
 <TaskSimulationConfiguration ID="10"><Parent ID="8"/><_taskName Value="T_ROB2"/><_entryPoint Value="main2"/></TaskSimulationConfiguration>
 <!-- <ComponentInstance ID="42">{matrix((1, 2, 3))}</ComponentInstance> -->
 <v:Unknown ID="15" v:data="a &amp; b"><![CDATA[<X Value = '1' />]]></v:Unknown>
 {extra}
</Objects></PIMDocument>'''
    return text.replace('\n', '\r\n').encode('utf-8-sig')


def fixture(path, xml=None):
    inner = BytesIO()
    with ZipFile(inner, 'w', compression=ZIP_DEFLATED) as z:
        z.comment = b'original station'
        z.writestr('Streams/unknown.bin', b'\0\xff\x10\x01')
        z.writestr('PIM.xml', xml or document())
        z.writestr('Preview.png', b'unchanged')
    if path.suffix == '.rsstn':
        path.write_bytes(inner.getvalue())
    else:
        with ZipFile(path, 'w', compression=ZIP_DEFLATED) as z:
            z.comment = b'original package'
            z.writestr(NESTED, inner.getvalue())
            z.writestr(MODULE, b'MODULE Cycle\r\nPROC main()\r\nENDPROC\r\nENDMODULE')
            z.writestr('Backups/VC/SYSPAR/EIO.cfg', b'-Name "do1" -SignalType "DO"')
            z.writestr('Systems/VC/INTERNAL/cache.bin', b'\xab\xcd')


def pose(key='42', frame='world', role='visual', **values):
    return dict(id=key, role=role, frame=frame, **values)


def request(source, *ops, sha=None):
    path = source.parent/'changes.json'
    path.write_text(json.dumps(dict(source_sha256=sha or digest(source), poses=ops)), encoding='utf-8')
    return path


class Repair(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name)/'old.rsstn'
        self.out = Path(tmp.name)/'new.rsstn'
        fixture(self.src)

    def test_preview_world_xyz_and_exact_xml(self):
        sha = digest(self.src)
        changes = request(self.src, pose('@42', uid='plate-A', xyz_mm=[2000, 5000, 5000]))
        preview = repair.patch(self.src, changes)
        self.assertTrue(preview['ok'], preview)
        self.assertEqual(preview['status'], 'preview')
        self.assertFalse(self.out.exists())
        row = preview['poses'][0]
        self.assertEqual(row['before']['world']['xyz_mm'], [2000, 4000, 5000])
        self.assertEqual(row['after']['parent']['xyz_mm'], [2000, 2000, 3000])
        self.assertEqual(row['fields'], ['Transform/RowT/X'])
        result = repair.patch(self.src, changes, self.out)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['status'], 'patched')
        self.assertEqual(result['poses'], preview['poses'])
        self.assertEqual(result['sha256'], digest(self.out))
        self.assertEqual(sha, digest(self.src))
        self.assertEqual(result['readback']['changed_values'], 1)
        with ZipFile(self.out) as z:
            token = b"<RowT><X Value = '1'"
            self.assertEqual(z.read('PIM.xml'), document().replace(token, b"<RowT><X Value = '2.0'", 1))
            self.assertEqual(z.comment, b'original station')
        with self.assertRaises(FileExistsError):
            repair.patch(self.src, changes, self.out)
        with self.assertRaises(FileExistsError):
            repair.patch(self.src, changes, self.src)
        self.assertEqual(sha, digest(self.src))

    def test_package_yaw_only_and_parent_pose(self):
        src, out = self.src.with_suffix('.rspag'), self.out.with_suffix('.rspag')
        fixture(src)
        before = station.inspect(src)
        ops = [pose(yaw_deg=-45), pose('43', 'parent', xyz_mm=[100, 250, 10], yaw_deg=90)]
        result = repair.patch(src, request(src, *ops), out)
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['recomputed'])
        self.assertEqual(result['readback']['unchanged_members'], 5)
        self.assertIn(MODULE, result['dependencies']['programs'])
        self.assertFalse(any('RowT' in key for key in result['poses'][0]['fields']))
        after = station.inspect(out)
        self.assertEqual(digest(src), before['sha256'])
        self.assertEqual(after['backups'], before['backups'])
        for field in ('controllers', 'tasks', 'wires'):
            self.assertTrue(station.one(before)[field])
            self.assertEqual(station.one(before)[field], station.one(after)[field])
        first, second = (station.find(station.one(after), key) for key in ('@42', '@43'))
        self.assertAlmostEqual(first['yaw'], -45)
        self.assertEqual(first['local'][3], [1, 2, 3, 1])
        self.assertEqual(second['xyz'], [3750, 3100, 2010])
        self.assertAlmostEqual(abs(second['yaw']), 180)

    def test_tilted_parent(self):
        fixture(self.src, document(axes=ROLL))
        op = pose(xyz_mm=[4125, 2750, 2350], yaw_deg=45)
        result = repair.patch(self.src, request(self.src, op), self.out)
        self.assertTrue(result['ok'], result)
        item = station.find(station.one(station.inspect(self.out)), '@42')
        self.assertEqual(item['xyz'], op['xyz_mm'])
        self.assertAlmostEqual(item['yaw'], 45)
        self.assertAlmostEqual(item['local'][0][2], -math.sqrt(.5))
        self.assertEqual(item['world'][1], [0, 0, 1, 0])

    def test_nested_axes(self):
        parent = f'<Assembly ID="17"><Parent ID="2"/>{matrix((0, 0, 1), ROLL)}</Assembly>'
        data = document(parent).replace(b'<ObjectRef ID="3"', b'<ObjectRef ID="17"')
        data = data.replace(b'Value="group"/><Parent ID="2"', b'Value="group"/><Parent ID="17"')
        fixture(self.src, data)
        op = pose(xyz_mm=[3000, -6000, 4000])
        result = repair.patch(self.src, request(self.src, op), self.out)
        self.assertTrue(result['ok'], result)
        row = result['poses'][0]
        self.assertEqual(row['before']['world']['xyz_mm'], [2000, -5000, 5000])
        self.assertEqual(row['after']['parent']['xyz_mm'], [0, 1000, 4000])
        self.assertIsNone(row['after']['world']['yaw_deg'])
        self.assertEqual(row['after']['world']['xyz_mm'], op['xyz_mm'])

    def test_fail_closed_and_atomic(self):
        tests = [
            (document(), pose('99', yaw_deg=2), '不存在'),
            (document(), pose(uid='wrong', yaw_deg=2), 'uid'),
            (document(), pose(yaw_deg=90), '未改变'),
            (document(), pose(role='tool', yaw_deg=2), 'TCP'),
            (document(), pose(role='base', yaw_deg=2), '逆解'),
            (document(), pose(role='surface', yaw_deg=2), '工作面'),
            (document(), pose('3', yaw_deg=2), '子级'),
            (document('<Attachment ID="30"><TargetObject ID="42"/></Attachment>'), pose(yaw_deg=2), 'Attachment'),
            (document('<Attachment ID="30"><TargetObject ID="3"/></Attachment>'), pose(yaw_deg=2), 'Attachment'),
            (document().replace(b'<ComponentType', b'<UnknownSource ID="77"/><ComponentType'), pose(yaw_deg=2), 'UnknownSource'),
            (document().replace(b'<ObjectRef ID="42"/>', b''), pose(yaw_deg=2), '父装配'),
            (document().replace(b'<ComponentType', b'<PhysicsMotionControl Value="1"/><ComponentType'), pose(yaw_deg=2), '运动'),
            (document().replace(b'<Definition DocID="-1"', b'<Definition DocID="5"'), pose(yaw_deg=2), '外部库'),
            (document('<Unknown ID="30"><Ref ID="42"/></Unknown>'), pose(yaw_deg=2), 'Unknown'),
            (document('<Binding ID="30" TargetObject="42"/>'), pose(yaw_deg=2), 'Binding'),
            (document('<Unknown ID="30"><ObjectRef>@42</ObjectRef></Unknown>'), pose(yaw_deg=2), 'ObjectRef'),
            (document('<Unknown ID="30"><TargetObjectName Value="铭牌"/></Unknown>'), pose(yaw_deg=2), 'TargetObjectName'),
            (document('<SmartComponentDef ID="30"><CodeBehindLocation Value="logic.dll"/></SmartComponentDef>'), pose(yaw_deg=2), 'logic.dll'),
            (document('<SmartComponentInstance ID="30"><Definition DocID="1" ID="31"/></SmartComponentInstance>'), pose(yaw_deg=2), 'SmartComponent'),
            (document().replace(b'ID="3" DocID="-1"', b'ID="99"'), pose(yaw_deg=2), '父级'),
            (document().replace(b'ID="3" DocID="-1"', b'ID="3" DocID="8"'), pose(yaw_deg=2), '跨文档'),
            (document().replace(b'ID="3" DocID="-1"', b'ID="42"'), pose(yaw_deg=2), '循环'),
            (document().replace(b'6.8.8148.134', b'7.0'), pose(yaw_deg=2), '6.08'),
            (document(axes=[(-1, 0, 0), *IDENTITY[1:]]), pose(yaw_deg=2), '镜像'),
            (document(local=[(2, 0, 0), *IDENTITY[1:]]), pose(yaw_deg=2), '缩放'),
            (document(local=[(0, 0, 1), (0, 1, 0), (-1, 0, 0)]), pose(yaw_deg=2), '垂直'),
        ]
        for xml, op, reason in tests:
            with self.subTest(reason=reason):
                fixture(self.src, xml)
                original = digest(self.src)
                result = repair.patch(self.src, request(self.src, pose('43', yaw_deg=170), op), self.out)
                self.assertFalse(result['ok'], result)
                self.assertIn(reason, ' '.join(result['blockers']))
                self.assertEqual(digest(self.src), original)
                self.assertFalse(self.out.exists())

    def test_request_and_scope(self):
        op = pose(yaw_deg=45)
        changes = request(self.src, op, sha='0'*64)
        self.assertIn('源指纹', repair.patch(self.src, changes, self.out)['blockers'][0])
        for ops in [[], [op, pose('@42', xyz_mm=[1, 2, 3])], [pose()], [pose(yaw_deg=True)],
                    [pose(xyz_mm=[1, 2])], [pose(yaw_deg=float('nan'))], [pose('铭牌', yaw_deg=45)],
                    [pose(frame='local', yaw_deg=45)], [dict(op, force=True)]]:
            with self.subTest(ops=ops), self.assertRaises(ValueError):
                repair.patch(self.src, request(self.src, *ops), self.out)
        self.assertFalse(self.out.exists())
        with ZipFile(self.src, 'a') as z:
            z.writestr('../bad', b'')
        with self.assertRaisesRegex(ValueError, 'ZIP'):
            repair.patch(self.src, request(self.src, op), self.out)
        src = self.src.with_suffix('.rspag')
        fixture(src)
        with ZipFile(src, 'a') as z:
            z.writestr('second.rsstn', b'')
        with self.assertRaisesRegex(ValueError, '一个'):
            repair.patch(src, request(src, op))

    def test_program_literal_and_missing_role(self):
        src, out = self.src.with_suffix('.rspag'), self.out.with_suffix('.rspag')
        fixture(src)
        op = dict(id='42', frame='world', yaw_deg=0)
        missing = repair.patch(src, request(src, op), out)
        self.assertIn('用途', missing['blockers'][0])
        with ZipFile(src, 'a') as z:
            z.writestr('Backups/VC/RAPID/TASK2/Other.mod', b'PROC test()\n TPWrite "PLATE-A";\n ENDPROC')
        result = repair.patch(src, request(src, pose(yaw_deg=0)), out)
        self.assertIn('Other.mod', ' '.join(result['blockers']))
        self.assertFalse(out.exists())

    def test_readback_rejects_unplanned_changes(self):
        src, out = self.src.with_suffix('.rspag'), self.out.with_suffix('.rspag')
        fixture(src)
        original = digest(src)
        changes = request(src, pose(yaw_deg=0))
        write = repair._write

        def corrupt(archives, dest, data):
            if kind == 'module':
                buffer = BytesIO()
                write(archives, buffer, data)
                with ZipFile(buffer) as z:
                    repair._copy(z, dest, MODULE, b'changed')
            else:
                write(archives, dest, data.replace(b'a &amp; b', b'x &amp; y'))

        for kind, detail in [('unknown', '允许集'), ('module', MODULE)]:
            with self.subTest(kind=kind), mock_patch.object(repair, '_write', corrupt):
                result = repair.patch(src, changes, out)
                self.assertFalse(result['ok'])
                self.assertIn(detail, result['blockers'][0])
                self.assertTrue(result['poses'][0]['after'])
                self.assertFalse(out.exists())
                self.assertEqual(digest(src), original)

    def test_source_changed_between_preview_and_publish(self):
        changes = request(self.src, pose(yaw_deg=0))
        with mock_patch.object(repair, 'digest', side_effect=[digest(self.src), '0'*64]):
            result = repair.patch(self.src, changes, self.out)
        self.assertIn('原件指纹变化', result['blockers'][0])
        self.assertFalse(self.out.exists())


@unittest.skipUnless(os.getenv('RSQ_TEST_NATIVE'), '需要历史工作站')
class NativeRepair(unittest.TestCase):
    def test_native_archive_roundtrip(self):
        # These process stations have no known independent visual part. Test the
        # container separately with an empty allowlist and an unchanged PIM.
        for name in ('single/SingleMove', 'dual/TwoBatches', 'variant/ShortRun'):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                src = Path(os.environ['RSQ_TEST_NATIVE'])/(name+'.rspag')
                out = Path(tmp)/'roundtrip.rspag'
                with repair._open(src) as archives:
                    data = archives[2].read('PIM.xml')
                    layout = station.pim(station.xml(data))
                    repair._write(archives, out, data)
                    readback = repair._verify(archives, out, data, layout, {}, [])
                    self.assertEqual(readback['changed_values'], 0)
                    self.assertEqual(readback['unchanged_members'],
                                     len(archives[0].namelist()) + len(archives[2].namelist()) - 2)
                before, after = station.inspect(src), station.inspect(out)
                self.assertEqual(before['stations'], after['stations'])
                self.assertEqual(before['backups'], after['backups'])

    def test_native_dependencies(self):
        for name in ('single/SingleMove', 'dual/TwoBatches', 'variant/ShortRun'):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                original = Path(os.environ['RSQ_TEST_NATIVE'])/(name+'.rspag')
                src, out = Path(tmp)/'copy.rspag', Path(tmp)/'test.rspag'
                src.write_bytes(original.read_bytes())
                info = station.one(station.inspect(src))
                names = ['picker', 'grip', 'tray'] if name.startswith('single') else ['picker', 'grip', 'outfeed', 'left']
                ops = [pose(station.find(info, k)['id'], yaw_deg=37) for k in names]
                result = repair.patch(src, request(src, *ops), out)
                self.assertFalse(result['ok'])
                self.assertFalse(out.exists())
                self.assertEqual(digest(src), digest(original))
                self.assertTrue(all(p['blockers'] and p['after'] for p in result['poses']))
                self.assertIn('MechanicalUnit', ' '.join(result['poses'][0]['references']))
                self.assertIn('Attachment', ' '.join(result['poses'][1]['references']))
                self.assertIn('CellProcess.dll', ' '.join(result['poses'][-1]['blockers']))
                self.assertEqual(result['dependencies']['wires'], info['wires'])
                self.assertEqual(result['dependencies']['tasks'], info['tasks'])
