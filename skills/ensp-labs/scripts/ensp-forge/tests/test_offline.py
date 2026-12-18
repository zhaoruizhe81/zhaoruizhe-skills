import io
import json
import xml.etree.ElementTree as ET
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from struct import unpack_from
from zipfile import ZipFile

from ensp_forge.cli import main
from ensp_forge.compiler.efz import encode_efz
from ensp_forge.compiler.project import build
from ensp_forge.compiler.startup import compile_startup, pack_startup
from ensp_forge.lib.serializer import stable_dev_id
from ensp_forge.spec.loader import load
from tools.extract_efz import scan

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/offline_smoke.json'


class OfflineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(list(map(str, args)))

    def test_gui_reference(self):
        path = ROOT.parents[1] / 'evidence/zip-probe/cold.efz'
        if not path.exists():
            self.skipTest('独立工具包未附 GUI 样本')
        data = path.read_bytes()
        self.assertEqual(encode_efz(data[3948:4147]), data)

    def test_alignment_and_flash_size(self):
        for size in (191, 192, 193, 4096, 4097, 8192, 8193):
            raw = b'PK\x03\x04' + bytes(size-4)
            image = encode_efz(raw)
            shift = unpack_from('<I', image, 8)[0] - 80
            self.assertEqual(unpack_from('<I', image, 0x1ac + shift)[0], size)
            length = unpack_from('<I', image, 3944 + shift)[0]
            self.assertEqual(length, (size + 15) & ~15)
            self.assertEqual(image[3948+shift:3948+shift+size], raw)
            self.assertEqual(unpack_from('<I', image, len(image)-4)[0] + length + 0x9000, 32 << 20)
        with self.assertRaises(ValueError):
            encode_efz(b'PK\x03\x04' + bytes(2 << 20))

    def test_offline_project(self):
        self.assertEqual(self.cli('build', PLAN, '--offline', '-o', self.root), 0)
        plan = load(PLAN)
        for d in plan.devices:
            folder = self.root / stable_dev_id(plan.name, d.name)
            if d.model == 'PC':
                self.assertFalse(folder.exists())
                continue
            expected = compile_startup(plan, d)
            if d.model == 'S5700':
                image = folder / 'flash.efz'
                cfg, = scan(image)['candidates']
                self.assertEqual(cfg['sysname'], d.name)
                self.assertEqual(image.read_bytes(), encode_efz(pack_startup(expected)))
            else:
                with ZipFile(folder / 'vrpcfg.zip') as z:
                    self.assertEqual(z.read('vrpcfg.cfg'), expected)
        self.assertEqual(self.cli('build', PLAN, '--offline', '-o', self.root), 4)

    def test_invalid_bootmode_and_unsupported_models(self):
        self.assertEqual(self.cli('build', PLAN, '--offline', '--bootmode', '1', '-o', self.root), 4)
        raw = json.loads((ROOT / 'examples/models_smoke.json').read_text())
        raw['devices'].append(dict(name='Other', model='CE6800', site='LAB'))
        path = self.root / 'unsupported.json'
        path.write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError, '不支持'):
            build(load(path), self.root / 'out', offline=True)
        path.unlink()
        self.assertFalse(list(self.root.iterdir()))

    def test_extended_models(self):
        for name, count in [('models_smoke', 7), ('a1_chain_restaurant', 14)]:
            root = self.root / name
            plan = load(ROOT / f'examples/{name}.json')
            build(plan, root, offline=True)
            self.assertEqual(sum(f.name in ('PC.xml','flash.efz','vrpcfg.zip') for f in root.glob('*/*')), count)
            for dev in plan.devices:
                folder = root / stable_dev_id(plan.name, dev.name)
                if dev.model == 'Server':
                    card = ET.parse(folder / 'PC.xml').find('FrameCfg/NetCardNode')
                    self.assertEqual(card.findtext('ipaddr'), dev.terminal.ip.split('/')[0])
                elif dev.model in ('S3700','S5700'):
                    self.assertEqual(scan(folder / 'flash.efz')['candidates'][0]['sysname'], dev.name)
                elif dev.model.startswith('AR') or dev.model == 'AC6005':
                    with ZipFile(folder / 'vrpcfg.zip') as z:
                        self.assertEqual(z.read('vrpcfg.cfg'), compile_startup(plan, dev))

    def test_lint_cli(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['lint', str(self.root / 'missing.json'), '--json']), 2)
        self.assertFalse(json.loads(out.getvalue())['network_checked'])
        for path, code in [(PLAN, 3), (ROOT / 'examples/a1_chain_restaurant.json', 0)]:
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(['lint', str(path), '--strict', '--json']), code)
            report = json.loads(out.getvalue())
            self.assertTrue(report['network_checked'])
            self.assertEqual(report['ok'], code == 0)

    def test_cfg_input(self):
        src, dst = self.root / 'boot.cfg', self.root / 'flash.efz'
        src.write_bytes(b'system-view\nsysname Lab\n#\nreturn\n')
        self.assertEqual(self.cli('efz', src, '-o', dst), 2)
        self.assertFalse(dst.exists())
        src.write_bytes(b'#\nsysname Lab\n#\nreturn\n')
        self.assertEqual(self.cli('efz', src, '-o', dst), 0)
        self.assertEqual(scan(dst)['candidates'][0]['sysname'], 'Lab')
        self.assertEqual(self.cli('efz', src, '-o', dst), 2)
        original = dst.read_bytes()
        src.write_bytes(b'#\nsysname Updated\n#\nreturn\n')
        new = self.root / 'updated.efz'
        self.assertEqual(self.cli('efz', src, '--base', dst, '-o', new), 0)
        self.assertEqual(scan(new)['candidates'][0]['sysname'], 'Updated')
        self.assertEqual(self.cli('efz', src, '--base', dst, '-o', dst), 2)
        self.assertEqual(dst.read_bytes(), original)
