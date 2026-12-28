"""Geometry checks on real 6.08 stations and in-memory changes to their ZIP members."""

import importlib.util
import json
import os
import re
import struct
import sys
import unittest
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import station

RECORDS = os.environ.get('RSQ_TEST_ASSEMBLY')
NUMPY = importlib.util.find_spec('numpy') is not None
if NUMPY:
    from robotics.assembly import matrix, pose
    from robotics.assembly_station import verify_geometry


def _unzip(file):
    with ZipFile(file) as z:
        return {name: z.read(name) for name in z.namelist()}


def _zip(files):
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buffer.getvalue()


def _place(node, transform):
    for row, values in zip('XYZT', transform.T):
        for col, value in zip('XYZW', values):
            node.find('Transform/Row' + row + '/' + col).set('Value', str(value))


class StationCopy:
    def __init__(self, case):
        (self.path,) = (Path(RECORDS) / case).glob('*.rspag')
        self.outer = _unzip(self.path)
        (self.key,) = (name for name in self.outer if name.endswith('.rsstn'))
        self.files = _unzip(BytesIO(self.outer[self.key]))
        self.root = station.xml(self.files['PIM.xml'])
        self.root.set('xmlns', 'urn:abb-robotics-pim')
        (asset,) = (
            a for a in self.root.findall('Objects/Asset') if station.val(a, 'Name') == 'recipe.json'
        )
        blob = station.val(asset, 'Blob', 'StreamID')
        self.recipe = json.loads(self.files[f'Streams/{blob}.BlobStream.bin'])

    def part(self, name):
        (instance,) = (
            e
            for e in self.root.find('Objects')
            if station.val(e, 'Name') == name and e.tag in ('ComponentInstance', 'MechanismLinkInstance')
        )
        key = station.val(instance, 'Definition', 'ID')
        return self.root.find(f'Objects/PartDef[@ID="{key}"]')

    def stream(self, name, field):
        key = station.val(self.part(name), field, 'StreamID')
        (member,) = (s for s in self.files if s.startswith('Streams/' + key + '.'))
        return member

    def check(self, recipe=None):
        files = {**self.files, 'PIM.xml': ET.tostring(self.root, encoding='utf-8')}
        package = _zip({**self.outer, self.key: _zip(files)})
        return verify_geometry(BytesIO(package), recipe if recipe is not None else self.recipe)


@unittest.skipUnless(NUMPY, '需要 NumPy')
class InvalidPackage(unittest.TestCase):
    def test_invalid_archives_raise_value_error(self):
        for data in (
            b'',
            _zip({}),
            _zip({'Stations/Arm.rsstn': b'invalid'}),
            _zip({'Stations/Arm.rsstn': _zip({'PIM.xml': b'<bad>'})}),
            _zip({'Stations/Arm.rsstn': b'', 'Stations/Second.rsstn': b''}),
        ):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                verify_geometry(BytesIO(data), {'name': 'Arm'})


@unittest.skipUnless(RECORDS and NUMPY, '需要 RSQ_TEST_ASSEMBLY 和 NumPy')
class NativeGeometry(unittest.TestCase):
    def test_three_original_packages(self):
        for case in ('gauge', 'sector', 'strip'):
            with self.subTest(case=case):
                real = StationCopy(case)
                data = verify_geometry(real.path, real.recipe)
                self.assertTrue(data['ok'])
                json.dumps(data, allow_nan=False)
                spec = real.recipe['assembly']
                self.assertEqual(len(data['obstacles']), len(real.recipe['obstacles']))
                self.assertEqual(len(data['links']), len(real.recipe['names']) + 1)
                self.assertEqual({j['name'] for j in data['joints']}, set(real.recipe['names']))
                self.assertEqual({f['name'] for f in data['flanges']}, set(spec['tools']))
                self.assertEqual(
                    sum(len(link['solids']) for link in data['links']),
                    sum(len(link['shapes']) for link in spec['links']),
                )
                for shape, measured in zip(real.recipe['obstacles'], data['obstacles']):
                    self.assertEqual(measured['kind'], shape['kind'])
                    self.assertEqual(measured['size'], shape['size'])
                    self.assertEqual(measured['pose'], shape['pose'])

    def test_gate_translation_without_changing_recipe_or_driver(self):
        copy = StationCopy('strip')
        row = copy.root.find('Objects/ComponentInstance/Transform/RowT')
        for dim, value in zip('XYZ', (-0.215, -0.235, 0.11)):
            row.find(dim).set('Value', str(value))
        with self.assertRaisesRegex(ValueError, 'RSQ_Obstacle_1.*世界位姿'):
            copy.check()

    def test_full_rotation_about_unchanged_center(self):
        copy = StationCopy('strip')
        # Rotate around the existing centre, so a position-only comparison cannot detect it.
        recipe = deepcopy(copy.recipe)
        shape = recipe['obstacles'][0]
        original = matrix(shape['pose'])
        moved = matrix([*shape['pose'][:3], 0.32, -0.11, 1.07])
        instance = moved.copy()
        instance[:3, 3] -= moved[:3, :3] @ original[:3, 3]
        _place(copy.root.find('Objects/ComponentInstance'), instance)
        with self.assertRaisesRegex(ValueError, '世界位姿'):
            copy.check()
        shape['pose'] = pose(moved)
        actual = copy.check(recipe)['obstacles'][0]
        for read, target in zip(actual['pose'], shape['pose']):
            self.assertAlmostEqual(read, target, places=9)

    def test_second_obstacle_with_tilted_cylinder(self):
        # Synthetic geometry-only fixture. Reuse a real cylindrical body and its mesh,
        # clearing the two link labels as the builder does for a static obstacle.
        copy, donor = StationCopy('strip'), StationCopy('gauge')
        objects = copy.root.find('Objects')
        obstacle = deepcopy(objects.find('ComponentInstance'))
        part = deepcopy(copy.part('RSQ_Obstacle_1'))
        for key, node, field in (('9100', part, 'Definitions'), ('9101', obstacle, 'Instances')):
            node.set('ID', key)
            objects.append(node)
            ET.SubElement(objects.find('AssemblyRoot/' + field), 'ObjectRef', ID=key, DocID='-1')
        objects.set('NextUnusedID', '9102')
        obstacle.find('Name').set('Value', 'RSQ_Obstacle_2')
        obstacle.find('Definition').set('ID', part.get('ID'))
        for field in ('GeoPart', 'GfxData'):
            path = donor.stream('Slide', field)
            part.find(field).attrib.update(donor.part('Slide').find(field).attrib)
            copy.files[path] = donor.files[path].replace(b'\x07\x07Slide_1', b'\x07\x00')
        transform = matrix([0.2, -0.3, 0.18, 0.65, -0.4, 0.7])
        _place(obstacle, transform)
        target = pose(transform @ matrix([0.38, 0, 0.45, 0, 0, 0]))
        copy.recipe['obstacles'].append({'kind': 'cylinder', 'pose': target, 'size': [0.016, 0.4]})
        evidence = copy.check()['obstacles']
        self.assertEqual([s['kind'] for s in evidence], ['box', 'cylinder'])
        self.assertEqual(evidence[1]['size'], [0.016, 0.4])
        copy.recipe['obstacles'][1]['size'][0] *= 2
        with self.assertRaisesRegex(ValueError, 'RSQ_Obstacle_2.*尺寸'):
            copy.check()

    def test_extra_missing_and_unlinked_obstacles(self):
        for action in (
            'add',
            'remove',
            'unlink',
            'reparent',
            'alias',
            'name',
            'external',
            'hidden',
            'disabled',
        ):
            copy = StationCopy('strip')
            objects = copy.root.find('Objects')
            node = objects.find('ComponentInstance')
            refs = objects.find('AssemblyRoot/Instances')
            ref = refs.find(f'ObjectRef[@ID="{node.get("ID")}"]')
            if action == 'add':
                extra = deepcopy(node)
                extra.set('ID', '9001')
                extra.find('Name').set('Value', 'Other')
                objects.append(extra)
                ET.SubElement(refs, 'ObjectRef', ID='9001', DocID='-1')
            if action == 'remove':
                objects.remove(node)
            if action == 'unlink':
                refs.remove(ref)
            if action == 'reparent':
                node.find('Parent').set('ID', objects.find('MechanismInstance').get('ID'))
            if action == 'alias':
                node.find('Definition').set('ID', copy.part('Y').get('ID'))
            if action == 'name':
                node.find('Name').set('Value', 'Moved')
            if action == 'external':
                node.find('Definition').set('DocID', '1')
            if action == 'hidden':
                node.find('UIVisible').set('Value', 'false')
            if action == 'disabled':
                node.find('Detectable').set('Value', 'false')
            with self.subTest(action=action), self.assertRaises(ValueError):
                copy.check()

    def test_mismatched_size_kind_and_geometry_stream(self):
        for name in ('RSQ_Obstacle_1', 'Z', 'base'):
            for change in ('size', 'shape', 'point', 'missing-gfx', 'other-mesh', 'missing-sab'):
                copy = StationCopy('strip')
                sab = copy.stream(name, 'GeoPart')
                gfx = copy.stream(name, 'GfxData')
                data = bytearray(copy.files[sab])
                if change == 'size':
                    offset = re.search(rb'abb_primitive_size%\d+\x14', data).end()
                    struct.pack_into('<d', data, offset, 0.84)
                if change == 'shape':
                    offset = re.search(rb'abb_primitive_type%\d+\x04', data).end()
                    struct.pack_into('<i', data, offset, 3 - struct.unpack_from('<i', data, offset)[0])
                if change == 'point':
                    offset = data.index(b'\x13', data.index(b'point%')) + 1
                    struct.pack_into('<d', data, offset, 1.42)
                copy.files[sab] = bytes(data)
                if change == 'missing-gfx':
                    del copy.files[gfx]
                if change == 'missing-sab':
                    del copy.files[sab]
                if change == 'other-mesh':
                    copy.files[gfx] = copy.files[copy.stream('Y', 'GfxData')]
                with self.subTest(name=name, change=change), self.assertRaises(ValueError):
                    copy.check()

    def test_sab_boundaries_with_unchanged_points_and_mesh(self):
        for name, marker in (
            ('RSQ_Obstacle_1', b'straight%'),
            ('Z', b'ellipse%'),
            ('RSQ_Obstacle_1', b'vertex%'),
        ):
            copy = StationCopy('strip')
            path = copy.stream(name, 'GeoPart')
            data = bytearray(copy.files[path])
            start = data.index(marker) + len(marker) + 4
            if marker == b'vertex%':
                # Redirect only the point reference to the adjacent point record.
                ref = start + 5 * 5
                self.assertEqual(data[ref], 12)
                (point,) = struct.unpack_from('<i', data, ref + 1)
                struct.pack_into('<i', data, ref + 1, point + 1)
            else:
                offset = data.index(b'\x13', start) + 1
                struct.pack_into('<d', data, offset, 0.915)
            copy.files[path] = bytes(data)
            with self.subTest(name=name, marker=marker), self.assertRaisesRegex(ValueError, 'SAB'):
                copy.check()

    def test_kinematics_and_flange_edits(self):
        changes = [
            ('Station/Name', 'Unrelated'),
            ('AssemblyRoot/Transform/RowT/Z', '0.1'),
            ('MechanismInstance/Transform/RowT/X', '0.4'),
            ('MechanismInstance/Transform/RowX/X', 'NaN'),
            ('MechanismInstance/JointValues/Double', '0.12'),
            ('MechanismInstance/HomePos/Double', '0.12'),
            ('MechanismInstance/Attributes/Attribute/Value/String', '[0]'),
            ('MechanismDef/ModelName', 'Other'),
            ('MechanismDef/ModelBaseFrame/RowT/Z', '-0.01'),
            ('MechanismDef/Flanges/Element/LinkIndex', '0'),
            ('MechanismDef/Flanges/Element/OffsetTransform/RowT/X', '0.59'),
            ('Frame/Transform/RowT/Y', '1'),
            ('MechanismLinkInstance/Transform/RowT/Z', '0.1'),
            ('MechanismLinkInstance/CorrectionTransform/RowT/Z', '0.1'),
            ('ForwardKinematicsDH/JointLimitsVector/MatrixElements/Double', '0.99'),
            ('ForwardKinematicsDH/JointDependency/MatrixElements/Double', '0.9'),
            ('ForwardKinematicsDH/KinematicBaseFrames/Element/RowT/X', '0.1'),
            ('ForwardKinematicsDH/JointInfos/Element/IsRevoluteJoint', 'false'),
            ('ForwardKinematicsDH/JointInfos/Element/DHParameters/Element/Twist', '0.12'),
            ('ForwardKinematicsDH/JointInfos/Element/DHParameters/Element/Link', '2'),
            ('ForwardKinematicsDH/JointInfos/Element/DHParameters/Element/NextJoint', '-1'),
        ]
        for field, replacement in changes:
            copy = StationCopy('sector')
            node = copy.root.find('Objects/' + field)
            self.assertNotEqual(node.get('Value'), replacement)
            node.set('Value', replacement)
            with self.subTest(field=field), self.assertRaises(ValueError):
                copy.check()

    def test_independent_recipe_changes(self):
        copy = StationCopy('strip')
        for field in ('size', 'kind', 'count', 'axis', 'origin', 'limit', 'tool', 'body'):
            recipe = deepcopy(copy.recipe)
            link = recipe['assembly']['links'][1]
            if field == 'size':
                recipe['obstacles'][0]['size'][1] += 0.01
            if field == 'kind':
                recipe['obstacles'][0].update(kind='cylinder', size=[0.05, 0.26])
            if field == 'count':
                recipe['obstacles'].clear()
            if field == 'axis':
                link['axis'] = [0, 1, 0]
            if field == 'origin':
                link['origin'][1] += 0.01
            if field == 'limit':
                link['limits'][1] += 0.01
            if field == 'tool':
                recipe['assembly']['tools']['Probe']['pose'][3] += 0.2
            if field == 'body':
                link['shapes'][0]['size'][0] += 0.01
            with self.subTest(field=field), self.assertRaises(ValueError):
                copy.check(recipe)
