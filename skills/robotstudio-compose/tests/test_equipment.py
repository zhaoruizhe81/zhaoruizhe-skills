import json
import math
import os
import struct
import sys
import unittest
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from robotics.equipment import extract
from robotics.library import index

LIBRARY = os.getenv('RSQ_TEST_LIBRARY')
INTEGRATION = os.getenv('RSQ_TEST_INTEGRATION')


def archive(files):
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as z:
        for name, value in files.items():
            z.writestr(name, value)
    return buffer.getvalue()


def pose(tag='Transform', rows=((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))):
    body = ''
    for row, values in zip('XYZT', rows):
        fields = ''.join(f'<{c} Value="{v}"/>' for c, v in zip('XYZW', values))
        body += f'<Row{row}>{fields}</Row{row}>'
    return f'<{tag}>{body}</{tag}>'


def matrix(tag, rows):
    values = ''.join(f'<Double Value="{v}"/>' for col in zip(*rows) for v in col)
    return (f'<{tag}><NumRows Value="{len(rows)}"/><NumCols Value="{len(rows[0])}"/>'
            f'<MatrixElements>{values}</MatrixElements></{tag}>')


def library():
    # Independent test device: one revolute and one linear axis, permuted and scaled constraints.
    dh = ''.join(f'''<Element><IsRevoluteJoint Value="{flag}"/><DHParameters><Element>
        <NextJoint Value="{nxt}"/><Link Value="{link}"/><Twist Value="0"/><Length Value="0.5"/>
        <Rotation Value="0"/><Offset Value="0"/></Element></DHParameters></Element>'''
                 for flag, nxt, link in [('true', 1, 1), ('false', -1, 2)])
    tcp = pose('OffsetTransform', ((-1, 0, 0, 0), (0, -1, 0, 0), (0, 0, 1, 0), (0.01, 0.03, 0.2, 1)))
    links = ''.join(f'''<MechanismLinkInstance ID="{i}"><Name Value="L{i}"/><Parent ID="3"/>
        <Definition ID="11" DocID="-1"/>{pose()}</MechanismLinkInstance>''' for i in [4, 5, 6])
    return f'''<PIMDocument DocumentType="ComponentLibrary" Version="5" xmlns="urn:abb-robotics-pim">
    <RootObject ID="1"/><Objects>
    <ComponentLibrary ID="1"><RootComponent ID="3"/></ComponentLibrary>
    <AssemblyRoot ID="2"/>
    <MechanismInstance ID="3"><Name Value="Slide"/><Parent ID="2"/>{pose()}
      <Definition ID="7" DocID="-1"/><NumJoints Value="2"/><NumTransforms Value="3"/>
      <JointValues><Double Value="0.2"/><Double Value="0.1"/></JointValues>
      <ChildInstances><ObjectRef ID="4"/><ObjectRef ID="5"/><ObjectRef ID="6"/></ChildInstances>
    </MechanismInstance>{links}<PartDef ID="11"/>
    <MechanismDef ID="7"><ModelName Value="Bench"/><ForwardKinematics ID="8"/>
      <UsingCustomFwdKin Value="false"/><ModelToolData><Element><Name Value="Head"/>
      <LinkIndex Value="2"/>{tcp}</Element></ModelToolData></MechanismDef>
    <ForwardKinematicsDH ID="8"><Parent ID="7"/><NumActiveKJoints Value="2"/>
      <NumJoints Value="2"/><NumLinks Value="3"/><JointInfos>{dh}</JointInfos>
      <BaseJoints><Integer Value="0"/></BaseJoints><KinematicBaseFrames>{pose('Element')}</KinematicBaseFrames>
      {matrix('JointDependency', [[1, 0], [0, 1]])}
      {matrix('JointLimitsMatrix', [[0, 2], [-1, 0], [0, -2], [2, 0], [1, 1]])}
      {matrix('JointLimitsVector', [[4], [1], [3], [8], [5]])}
    </ForwardKinematicsDH></Objects></PIMDocument>'''


def triangle():
    bounds = (0, 0, 0, 25, 30, 0)
    header = struct.pack('<ii144xii', 21, 1, -1, 1)
    group = struct.pack('<i6fi', 1, *bounds, 1)
    vertices = struct.pack('<i6f12xi9f', 1, *bounds, 3, 0, 0, 0, 25, 0, 0, 0, 30, 0)
    indices = struct.pack('<11i20x', 0, 0, 1, 0, 4, 1, 3, 3, 0, 1, 2)
    return header + group * 2 + vertices + indices


def package():
    xml = f'''<PIMDocument DocumentType="Station"><RootObject ID="1"/>
    <ReferencedDocuments><DocRef ID="1" Location="%ABBLIBRARY%/Robots/Unlisted.rslib"/></ReferencedDocuments>
    <Objects><Station ID="1"/><AssemblyRoot ID="2"/>
    <MechanismInstance ID="3"><Parent ID="2"/><Name Value="Test"/>{pose()}
    <Definition DocID="1" ID="22"/><NumJoints Value="2"/><NumTransforms Value="1"/>
    <JointValues><Double Value="0.1"/><Double Value="0.2"/></JointValues>
    <ChildInstances><ObjectRef ID="4"/></ChildInstances><CalibFrames><Element/></CalibFrames>
    </MechanismInstance><MechanismLinkInstance ID="4"><Parent ID="3"/>{pose()}
    <Definition DocID="1" ID="23"/></MechanismLinkInstance>
    <IRC5Controller ID="5"><RAPIDData ID="6"/><SystemPath Value="Systems/Bench"/>
    <MechanicalUnits><ObjectRef ID="8"/></MechanicalUnits></IRC5Controller>
    <RAPIDData ID="6"/><RAPIDTask ID="7"><Parent ID="6"/><Name Value="T_ROB1"/></RAPIDTask>
    <MechanicalUnit ID="8"><Name Value="ROB_1"/><Parent ID="5"/><Mechanism ID="3"/>
    <NumJoints Value="2"/><JointIndex><Integer Value="1"/><Integer Value="0"/></JointIndex></MechanicalUnit>
    <IRC5ControllerRoot ID="9"><MechUnitToTask><Element><Key ID="8"/><Value ID="7"/>
    </Element></MechUnitToTask></IRC5ControllerRoot></Objects></PIMDocument>'''
    return {
        'Stations/test.rsstn': archive({'PIM.xml': xml}),
        'Backups/Bench/SYSPAR/MOC.cfg': '''ROBOT:
        -name "ROB_1" -use_robot_type "Other" -use_joint_0 "B" -use_joint_1 "A"
        #
        ARM:
        -name "A" -upper_joint_bound_max 99 -upper_joint_bound 2 -lower_joint_bound -1
        -name "B" -upper_joint_bound 4 -lower_joint_bound -3''',
        'Backups/Bench/BACKINFO/backinfo.txt': '>>TASK1: (T_ROB1,,)\nPROGMOD/Test.mod @\n>>EOF:',
        'Backups/Bench/RAPID/TASK1/PROGMOD/Test.mod': '''MODULE Test
        ! PERS tooldata ignored := bad;
        PERS tooldata tHand := [TRUE,[[4,5,6],[1,0,0,0]],[1,[0,0,0],[1,0,0,0],0,0,0]];
        ENDMODULE''',
    }


class Equipment(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'sample.rslib'

    def read(self, xml, extra=None):
        self.path.write_bytes(archive({'PIM.xml': xml, **(extra or {})}))
        return extract(self.path)

    def test_matrix_columns_and_joint_types(self):
        r = self.read(library())
        self.assertTrue(r['ok'])
        self.assertFalse(r['calibrated'])
        self.assertEqual(json.loads(json.dumps(r, allow_nan=False)), r)
        self.assertEqual(r['sha256'], sha256(self.path.read_bytes()).hexdigest())
        self.assertIn('geometry', r['missing'])
        m, = r['mechanisms']
        self.assertEqual(m['name'], 'Slide')
        self.assertEqual(m['model'], 'Bench')
        self.assertEqual([(j['type'], j['unit'], j['limits']) for j in m['joints']],
                         [('revolute', 'rad', [-1, 4]), ('prismatic', 'm', [-1.5, 2])])
        self.assertEqual(m['kinematics']['coupled_limits'], [dict(coefficients=[1, 1], upper=5)])
        self.assertTrue(any('coupled' in issue for issue in r['missing']))
        self.assertEqual(r['tools'][0]['xyz_mm'], [10, 30, 200])
        self.assertEqual(r['tools'][0]['quat'], [0, 0, 0, 1])
        changed = self.read(library().replace('Value="8"', 'Value="14"'))
        self.assertNotEqual(changed['sha256'], r['sha256'])
        self.assertEqual(changed['mechanisms'][0]['joints'][0]['limits'], [-1, 7])

    def test_directory_index_retains_errors_and_relative_paths(self):
        self.read(library())
        folder = self.path.parent / 'Robots'
        folder.mkdir()
        (folder / 'sample.rslib').write_bytes(self.path.read_bytes())
        (folder / 'bad.RSLIB').write_bytes(b'invalid')
        result = index(self.path.parent)
        self.assertFalse(result['ok'])
        self.assertEqual([r['path'] for r in result['entries']], ['Robots/sample.rslib','sample.rslib'])
        self.assertEqual(result['errors'][0]['path'], 'Robots/bad.RSLIB')
        self.assertEqual(result['files'], 3)
        (folder / 'bad.RSLIB').unlink()
        self.assertTrue(index(self.path.parent)['ok'])

    def test_damaged_references_limits_and_frames(self):
        for pattern, replacement in [
            ('ID="11"/>', 'ID="3"/>'), ('ForwardKinematics ID="8"', 'ForwardKinematics ID="99"'),
            ('NextJoint Value="1"', 'NextJoint Value="0"'), ('Length Value="0.5"', 'Length Value="nan"'),
            ('NumRows Value="5"', 'NumRows Value="6"'), ('Value="8"', 'Value="-8"'),
            ('LinkIndex Value="2"', 'LinkIndex Value="3"'), ('X Value="-1"', 'X Value="-2"'),
        ]:
            with self.subTest(field=pattern), self.assertRaises(ValueError):
                self.assertIn(pattern, library())
                self.read(library().replace(pattern, replacement, 1))

    def test_bounds_verified_from_vertices(self):
        xml = library().replace('<PartDef ID="11"/>', '<PartDef ID="11"><GfxData StreamID="1"/></PartDef>')
        path = 'Streams/1.GfxDataStream.gfx'
        data = triangle()
        g, = self.read(xml, {path: data})['geometry']
        self.assertEqual(g['size_mm'], [25, 30, 0])
        self.assertEqual(g['instances'], ['4', '5', '6'])
        self.assertEqual(g['triangles'], 1)
        with self.assertRaises(ValueError):
            self.read(xml)
        for offset, value in [(176, 24), (280, 26), (332, 25), (344, 3), (264, 2**30)]:
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                bad = bytearray(data)
                struct.pack_into('<i', bad, offset, value)
                self.read(xml, {path: bad})

    def test_backup_mapping_and_missing_evidence(self):
        path = self.path.with_suffix('.rspag')
        files = package()
        path.write_bytes(archive(files))
        r = extract(path)
        self.assertFalse(r['calibrated'])
        self.assertFalse(r['calibration_evidence'][0]['verified'])
        self.assertEqual(r['references'][0]['asset'], 'Robots/Unlisted')
        self.assertEqual([(j['name'], j['limits'], j['unit']) for j in r['mechanisms'][0]['joints']],
                         [('A', [-1, 2], None), ('B', [-3, 4], None)])
        self.assertEqual([t['xyz_mm'] for t in r['tools']], [[4, 5, 6]])
        path.write_bytes(archive({'Stations/test.rsstn': files['Stations/test.rsstn']}))
        partial = extract(path)
        self.assertFalse(partial['tools'])
        self.assertTrue(all(j['limits'] is None for j in partial['mechanisms'][0]['joints']))
        self.assertTrue(any('MOC.cfg' in m for m in partial['missing']))

    def test_bad_motion_and_tool_data(self):
        path = self.path.with_suffix('.rspag')
        moc = 'Backups/Bench/SYSPAR/MOC.cfg'
        mod = 'Backups/Bench/RAPID/TASK1/PROGMOD/Test.mod'
        for name, field, replacement in [
            (moc, '-use_joint_0 "B"', '-use_joint_0 "A"'),
            (moc, '-upper_joint_bound 4', '-upper_joint_bound -4'),
            (moc, '-lower_joint_bound -3', '-lower_joint_bound nan'),
            (mod, '4,5,6', '4,5,1E500'), (mod, '[1,0,0,0]', '[0,0,0,0]'),
            (mod, '0,0,0]];', '0,0,0]]'),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                files = package()
                files[name] = files[name].replace(field, replacement, 1)
                path.write_bytes(archive(files))
                extract(path)

    def test_zip_paths_crc_xml_and_nested_station(self):
        link = ZipInfo('link')
        link.external_attr = 0o120777 << 16
        for name in ['../outside', 'pim.XML', '/absolute', 'folder\\..\\x', link]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.read(library(), {name: 'PIM.xml'})
        for xml in ['<pim>', '<!DOCTYPE PIMDocument>' + library(), '<Objects/>']:
            with self.assertRaises(ValueError):
                self.read(xml)
        data = archive({'PIM.xml': library(), 'extra': 'unused'})
        central = data.rindex(b'PK\x01\x02')
        for offset, value in [(16, 0), (24, 97 * 1024**2)]:
            corrupt = bytearray(data)
            struct.pack_into('<I', corrupt, central + offset, value)
            self.path.write_bytes(corrupt)
            with self.assertRaises(ValueError):
                extract(self.path)
        self.path = self.path.with_suffix('.rspag')
        for broken in [b'broken', archive({'a.rsstn': b'broken'}), archive({'a.rsstn': data}),
                       archive({'a.rsstn': data, 'b.rsstn': data}), archive({'a.rsstn': archive({link: 'x'})})]:
            self.path.write_bytes(broken)
            with self.assertRaises(ValueError):
                extract(self.path)

    def test_symlink_nonfile_and_input_limit(self):
        self.read(library())
        with self.path.open('wb') as f:
            f.truncate(96 * 1024**2 + 1)
        with self.assertRaisesRegex(ValueError, '96 MiB'):
            extract(self.path)
        with self.assertRaises(ValueError):
            extract(self.path.parent)
        link = self.path.with_name('alias.rslib')
        try:
            link.symlink_to(self.path)
        except OSError as exc:
            if getattr(exc, 'winerror', None) != 1314:
                raise
            self.skipTest(str(exc))
        with self.assertRaisesRegex(ValueError, '符号链接'):
            extract(link)


ROBOTS = {
    'IRB120_3_58__01': (
        7, 290, [374, 0, 630],
        [(-165, 165), (-110, 110), (-90, 70), (-160, 160), (-120, 120), (-400, 400)],
    ),
    'IRB1200_5_90_STD_02': (
        7, 399.1, [533, 0, 889.1],
        [(-170, 170), (-100, 130), (-200, 70), (-270, 270), (-130, 130), (-400, 400)],
    ),
    'IRB2600_12_165_C_01': (
        11, 445, [1030, 0, 1260],
        [(-180, 180), (-95, 155), (-180, 75), (-400, 400), (-120, 120), (-400, 400)],
    ),
    'IRB6700_200_260__04': (
        12, 780, [1662.5, 0, 2105],
        [(-170, 170), (-65, 85), (-180, 70), (-300, 300), (-130, 130), (-360, 360)],
    ),
}


class NativeEquipment(unittest.TestCase):
    def inventory(self, path):
        result = extract(path)
        self.assertTrue(result['ok'])
        self.assertEqual(result['sha256'], sha256(path.read_bytes()).hexdigest())
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertFalse(result['calibrated'])
        self.assertEqual(result['calibration_evidence'], [])
        self.assertTrue(all(g['triangles'] > 0 and g['instances'] for g in result['geometry']))
        return result

    @unittest.skipUnless(LIBRARY, '设置 RSQ_TEST_LIBRARY 读取 ABB 库件')
    def test_four_robots(self):
        for model, (parts, height, flange, limits) in ROBOTS.items():
            with self.subTest(robot=model):
                r = self.inventory(Path(LIBRARY, 'Robots', model + '.rslib'))
                self.assertEqual(len(r['geometry']), parts)
                m, = r['mechanisms']
                self.assertEqual(m['name'], model)
                self.assertEqual(len(m['joints']), 6)
                self.assertAlmostEqual(m['home'][4], math.pi / 6)
                self.assertLess(math.dist(m['flanges'][0]['xyz_mm'], flange), 1e-8)
                for axis, pair in zip(m['joints'], limits):
                    self.assertEqual((axis['type'], axis['unit']), ('revolute', 'rad'))
                    self.assertLess(math.dist(axis['limits'], list(map(math.radians, pair))), 1e-12)
                kin = m['kinematics']
                self.assertAlmostEqual(kin['base_frames_m'][0][3][2] * 1000, height)
                self.assertEqual(len(kin['joints']), 8 if model.startswith('IRB6700') else 6)
                if model.startswith('IRB6700'):
                    self.assertEqual(kin['joints'][3]['dh'][0]['offset_m'], 1.1425)
                    self.assertTrue(all(j['formula'] for j in kin['joints'][6:]))
                    self.assertEqual(len(kin['joints'][0]['dh']), 2)
                    self.assertEqual(kin['joints'][1]['dependency'], [0, 1, 0, 0, 0, 0])

    @unittest.skipUnless(LIBRARY, '设置 RSQ_TEST_LIBRARY 读取喷枪与输送机')
    def test_gun_and_conveyor(self):
        gun = self.inventory(Path(LIBRARY, 'Tools/ECCO_70AS__03.rslib'))
        self.assertEqual(gun['mechanisms'][0]['joints'], [])
        self.assertEqual([t['xyz_mm'] for t in gun['tools']],
                         [[59, 0, 204], [232, 0, 304], [275, 0, 329], [319, 0, 354]])
        for tool in gun['tools']:
            self.assertLess(math.dist(tool['quat'], [math.sqrt(3)/2, 0, 0.5, 0]), 1e-12)
        belt = self.inventory(Path(LIBRARY, 'Equipment/Conveyor Guide 400.rslib'))
        self.assertEqual((belt['mechanisms'], belt['tools']), ([], []))
        box, = belt['geometry']
        self.assertEqual((box['bodies'], box['vertices'], box['triangles']), (63, 8074, 8036))
        self.assertLess(math.dist(box['size_mm'], [3033, 590, 945]), 1e-8)

    @unittest.skipUnless(INTEGRATION, '设置 RSQ_TEST_INTEGRATION 读取工作站及控制器备份')
    def test_controller_task_and_moc_binding(self):
        for folder, package in [('one', 'SingleMove'), ('two', 'ShortRun'), ('shared', 'SharedCell')]:
            with self.subTest(package=package):
                r = self.inventory(Path(INTEGRATION, folder, package + '.rspag'))
                robots = {m['name']: m for m in r['mechanisms'] if m['joints']}
                tools = {t['name']: t for t in r['tools']}
                self.assertEqual(set(robots), {'picker'} if folder == 'one' else {'picker', 'sprayer'})
                self.assertEqual(tools['tSuction']['xyz_mm'], [0, 0, 180])
                grip = next(c['id'] for c in r['components'] if c['name'] == 'grip')
                box = next(g for g in r['geometry'] if grip in g['instances'])
                self.assertEqual(box['size_mm'], [450, 300, 180])
                for name, m in robots.items():
                    tool = tools['tSuction' if name == 'picker' else 'tSpray']
                    self.assertEqual((tool['mechanism'], tool['controller'], tool['task']),
                                     (m['id'], m['controller'], m['task']))
                    self.assertIn('uncalib', m['calibration_ref'])
                    self.assertEqual(m['robotware'], ['6.08.0134'])
                    self.assertNotIn('kinematics', m)
                    self.assertEqual(len(m['joints']), 6)
                    for joint, pair in zip(m['joints'], ROBOTS[Path(m['model']).stem][-1]):
                        self.assertLess(math.dist(joint['limits'], list(map(math.radians, pair))), 1e-5)
                        self.assertIn('/SYSPAR/MOC.cfg#ARM/', joint['source'])
                if folder != 'one':
                    spray = robots['sprayer']
                    self.assertEqual(spray['xyz_mm'], [350, 950, 255])
                    self.assertEqual(tools['tSpray']['xyz_mm'], [59, 0, 204])
                    self.assertEqual((spray['controller'], spray['unit'], spray['task']),
                                     ('SharedVC', 'ROB_2', 'T_ROB2') if folder == 'shared'
                                     else ('PaintVC', 'ROB_1', 'T_ROB1'))
                    self.assertEqual(spray['joints'][5]['limits'], [-6.98132, 6.98132])
                    if folder == 'shared':
                        self.assertEqual(spray['base_frame_m'][3], [4.5445, 0.966, 0.255, 1])

    @unittest.skipUnless(LIBRARY and INTEGRATION, '同时设置库目录和工作站目录')
    def test_package_matches_library_revisions(self):
        r = self.inventory(Path(INTEGRATION, 'two/ShortRun.rspag'))
        self.assertEqual(len(r['references']), 4)
        for ref in r['references']:
            asset = self.inventory(Path(LIBRARY, ref['path'].removeprefix('%ABBLIBRARY%/')))
            self.assertEqual(asset['guid'], ref['guid'])
            for m in r['mechanisms']:
                if m['document'] == ref['id']:
                    model, = asset['mechanisms']
                    self.assertEqual(m['definition'], model['definition'])
                    for j, native in zip(m['joints'], model['joints']):
                        self.assertLess(math.dist(j['limits'], native['limits']), 1e-5)
            if asset['tools']:
                tcp = next(t for t in r['tools'] if t['name'] == 'tSpray')
                self.assertEqual(asset['tools'][0]['xyz_mm'], tcp['xyz_mm'])
                self.assertLess(math.dist(asset['tools'][0]['quat'], tcp['quat']), 1e-8)
