import hashlib
import io
import json
import random
from struct import pack, unpack_from
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from ensp_forge.compiler.efz import encode_efz, from_config, update_efz
from ensp_forge.compiler.startup import pack_startup


SCRIPT = Path(__file__).resolve().parents[1] / 'tools' / 'extract_efz.py'
CFG = b'#\r\n sysname SW1\r\n#\r\nreturn\r\n'
SAMPLES = SCRIPT.parents[3] / 'evidence/zip-probe'
LARGE = CFG.replace(b'return', random.Random(17).randbytes(12288).hex().encode() + b'\r\nreturn')


def archive(cfg=CFG, length=None, compression=zipfile.ZIP_DEFLATED):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression) as z:
        z.writestr('vrpcfg.cfg', cfg)
    raw = stream.getvalue()
    if length is None:
        return raw
    with zipfile.ZipFile(stream, 'a') as z:
        z.comment = b'PK\x05\x06'.ljust(length - len(raw), b'x')
    return stream.getvalue()


class TestEFZ(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'flash.efz'
        self.out = self.root / 'result'

    def cli(self, *args, code=0):
        run = subprocess.run([sys.executable, '-B', SCRIPT, self.source, *args],
                             cwd=self.root, capture_output=True, encoding='utf-8')
        self.assertEqual(run.returncode, code, run.stderr)
        return run.stdout

    def test_exact_intervals_and_binary_export(self):
        second = b'\xef\xbb\xbfsysname SW2\n#\xff\n'
        data = (b'eNSP'.ljust(4860, b'\0') + archive(length=761)
                + b'PK\x03\x04'.ljust(23) + archive(second, 758) + b'tail')
        self.source.write_bytes(data)
        result = json.loads(self.cli('--json', '-o', self.out))
        self.assertEqual(result, json.loads((self.out / 'manifest.json').read_text('utf-8')))
        self.assertEqual(self.source.read_bytes(), data)
        self.assertIsNone(result['active'])
        items = result['candidates']
        self.assertEqual([(i['start'], i['end']) for i in items], [(4860, 5621), (5644, 6402)])
        self.assertEqual([i['sysname'] for i in items], ['SW1', 'SW2'])
        for item, cfg in zip(items, (CFG, second)):
            self.assertEqual((self.out / item['file']).read_bytes(), cfg)
            self.assertEqual(item['sha256'], hashlib.sha256(cfg).hexdigest())
            raw = data[item['start']:item['end']]
            self.assertEqual(item['zip_sha256'], hashlib.sha256(raw).hexdigest())

    def test_duplicates_survive_crc_failure_and_truncated_tail(self):
        bad = archive(compression=zipfile.ZIP_STORED).replace(b'SW1', b'SW0')
        self.source.write_bytes(b'eNSP' + bad + archive() * 2 + archive()[:-1])
        result = json.loads(self.cli('--json'))
        self.assertTrue(result['warnings'])
        self.assertEqual([i['sysname'] for i in result['candidates']], ['SW1', 'SW1'])
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_untrusted_names_never_become_paths(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as z:
            for name in ('../vrpcfg.cfg', '..\\vrpcfg.cfg', '/vrpcfg.cfg', 'C:/vrpcfg.cfg', 'other'):
                z.writestr(name, CFG)
            z.writestr('dir/VRPCFG.CFG', b'sysname ../../escape\n')
        self.source.write_bytes(b'eNSP' + stream.getvalue())
        text = self.cli('-o', self.out)
        self.assertIn('[4,', text)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ['candidate-001.cfg', 'manifest.json'])
        self.assertFalse((self.root / 'vrpcfg.cfg').exists())

    def test_existing_directory_and_input_protected(self):
        raw = b'eNSP' + archive()
        self.source.write_bytes(raw)
        self.out.mkdir()
        old = self.out / 'manifest.json'
        old.write_bytes(b'original')
        self.cli('-o', self.out, code=2)
        self.cli('-o', self.source, code=2)
        self.assertEqual(old.read_bytes(), b'original')
        self.assertEqual(self.source.read_bytes(), raw)
        self.assertEqual(list(self.out.iterdir()), [old])

    def test_no_candidates(self):
        self.source.write_bytes(b'eNSPPK\x05\x06')
        self.assertEqual(json.loads(self.cli('--json', code=1))['candidates'], [])

    def check_image(self, image, cfg):
        self.source.write_bytes(image)
        result = json.loads(self.cli('--json'))
        self.assertFalse(result['warnings'])
        item, = result['candidates']
        self.assertEqual(result['startup'], item['file'])
        self.assertEqual(item['sha256'], hashlib.sha256(cfg).hexdigest())
        self.assertEqual(item['zip_sha256'], hashlib.sha256(pack_startup(cfg)).hexdigest())

    def test_multiblock_roundtrip(self):
        self.assertGreater(len(pack_startup(LARGE)), 3 * 4096)
        image = from_config(LARGE)
        self.check_image(image, LARGE)
        self.assertEqual(update_efz(image, LARGE), image)
        small = update_efz(image, CFG)
        self.check_image(small, CFG)
        self.check_image(update_efz(small, LARGE), LARGE)

    @unittest.skipUnless(SAMPLES.is_dir(), '独立工具包未附 GUI 样本')
    def test_gui_images(self):
        for name in ('cold', 'FE3E'):
            original = (SAMPLES / f'{name}.efz').read_bytes()
            with zipfile.ZipFile(io.BytesIO(original[3948:4147])) as z:
                old_cfg = z.read('vrpcfg.cfg')
            self.assertEqual(update_efz(original, old_cfg), original)
            changed = update_efz(original, CFG)
            self.check_image(changed, CFG)
            self.assertEqual(update_efz(changed, old_cfg), original)
            large = update_efz(original, LARGE)
            self.check_image(large, LARGE)
            if name == 'FE3E':
                self.assertIn(original[-792:-8], large)
        with self.assertRaises(ValueError):
            update_efz((SAMPLES / '160A.efz').read_bytes(), CFG)

    def test_reject_unsafe_updates(self):
        image = from_config(CFG)
        broken = bytearray(image)
        broken[3948 + 44] ^= 1
        for data in (b'', image[1:], image[:-1], image + b'!', bytes(broken),
                     image.replace(b'rr.dat\0' + b'\xff'*4, b'vrpcfg.zip\0'),
                     image.replace(b'flash:/vrpcfg.zip', b'flash:/custom.zip'),
                     image.replace(b'eNSP', b'XNSP')):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                update_efz(data, CFG)
        with self.assertRaises(ValueError):
            update_efz(image, b'system-view\nsysname foo\nquit\nsave')

    def test_native_links_and_damaged_chain(self):
        raw = pack_startup(LARGE)
        image = encode_efz(raw)
        # GUI 导入 9742 字节 ZIP 实测的第 8、9 项。
        self.assertEqual(image[76:92], bytes.fromhex('ffffff3f090000ff0800003f0a0000ff'))
        for pos in (76, 80, 84, 88):
            damaged = bytearray(image)
            damaged[pos] ^= 1
            with self.assertRaises(ValueError):
                update_efz(bytes(damaged), CFG)

    def test_split_payload(self):
        raw = pack_startup(LARGE)
        image = encode_efz(raw)
        start = image.index(raw)
        length, = unpack_from('<I', image, start-4)
        split = (image[:start-4] + pack('<I', 4096) + raw[:4096] + b'\xff'*4
                 + pack('<QI', 0, length-4096) + image[start+4096:])
        self.check_image(split, LARGE)
        self.check_image(update_efz(split, CFG), CFG)

    def test_extra_member_and_untracked_data_are_protected(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as z:
            z.writestr('vrpcfg.cfg', CFG)
            z.writestr('extra.txt', b'keep')
        with self.assertRaises(ValueError):
            update_efz(encode_efz(stream.getvalue()), LARGE)
        image = from_config(CFG)
        index = image.index(pack_startup(CFG)) + len(pack_startup(CFG))
        with self.assertRaises(ValueError):
            update_efz(image[:index] + b'!' + image[index+1:], LARGE)
