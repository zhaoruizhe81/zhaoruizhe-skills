import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proteus_compose import toolchain
from scripts.build_mdk import parser


_DEVICE = 'STM32F401CCU6'
_VARIANT = 'systick-fixture'
_EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'toolchain' / 'mdk'


def hex_image(*variants):
    def row(address, kind, data):
        record = struct.pack('>BHB', len(data), address, kind) + data
        return b':' + (record + bytes([-sum(record) % 256])).hex().upper().encode('ascii')

    image = struct.pack('<II', 0x20010000, 0x08000009) + b'\xfe\xe7'
    for variant in variants:
        image += b'PROTEUS_VARIANT=' + variant.encode('ascii') + b'\x00'
    return b'\n'.join([row(0, 4, b'\x08\x00'), *[row(i, 0, image[i:i + 16])
                       for i in range(0, len(image), 16)], row(0, 1, b'')]) + b'\n'


class ToolchainTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name).resolve()
        self.source = self.root / '中文 源码'
        shutil.copytree(_EXAMPLE, self.source)
        self.project = self.source / 'Fixture.uvprojx'
        self.scratch = self.root / 'scratch'
        self.scratch.mkdir()
        self.tool = self.root / 'UV4.exe'
        self.tool.touch()
        self.cube = self.root / 'STM32CubeMX.exe'
        self.cube.touch()
        self.java = self.root / 'jre' / 'bin' / 'java.exe'
        self.java.parent.mkdir(parents=True)
        self.java.touch()
        disk = patch.object(toolchain.shutil, 'disk_usage', return_value=SimpleNamespace(free=1 << 40))
        disk.start()
        self.addCleanup(disk.stop)

    def run_command(self, *args):
        return toolchain.execute(parser().parse_args([str(arg) for arg in args]))

    def mdk(self, out, variant=_VARIANT):
        return self.run_command('mdk', '--uv4', self.tool, '--source-root', self.source,
                                '--project', self.project, '--target', 'SysTick', '--device', _DEVICE,
                                '--scratch', self.scratch, '--variant', variant, '-o', out)

    def fake_mdk(self, argv, _cwd, _work, _out, _phase, _timeout, report, native_log):
        self.assertEqual(argv[1], '-r')
        project = Path(argv[2])
        self.assertTrue(project.is_relative_to(self.scratch))
        self.assertNotIn('FreeRTOS', project.read_text())
        self.assertFalse((project.parent / 'Objects' / 'fixture.hex').exists())
        self.assertFalse((project.parent / 'n5-objects' / 'fixture.hex').exists())
        native_log.write_text('fixture.axf - 0 Error(s), 1 Warning(s).')
        report['process'] = {'returnCode': 1}
        (project.parent / 'n5-objects' / 'fixture.hex').write_bytes(hex_image(_VARIANT))
        return 1

    def test_fresh_mdk_build_and_verify_unicode_paths(self):
        out = self.root / '中文 输出'
        project_bytes = self.project.read_bytes()
        previous = self.source / 'Objects' / 'fixture.hex'
        previous.parent.mkdir()
        previous.write_bytes(hex_image('old'))
        with patch.object(toolchain, '_run', side_effect=self.fake_mdk):
            report = self.mdk(out)
        self.assertEqual(report['exitCode'], 0, report)
        self.assertEqual(report['buildSummary'], {'errors': 0, 'warnings': 1})
        self.assertEqual(self.project.read_bytes(), project_bytes)
        self.assertEqual(previous.read_bytes(), hex_image('old'))
        self.assertFalse(list(self.scratch.iterdir()))
        with self.assertRaises(FileExistsError):
            self.mdk(out)
        receipt = out / toolchain.REPORT
        firmware = out / 'firmware.hex'
        report = self.run_command('verify', '--firmware', firmware, '--identity', receipt,
                                  '--variant', _VARIANT, '--device', _DEVICE, '-o', self.root / 'verify')
        self.assertEqual(report['exitCode'], 0, report)
        firmware.write_bytes(hex_image('freertos-fixture'))
        report = self.run_command('verify', '--firmware', firmware, '--identity', receipt,
                                  '--variant', _VARIANT, '--device', _DEVICE, '-o', self.root / 'wrong')
        self.assertEqual(report['exitCode'], 1)
        self.assertIn('SHA-256', report['reason'])

    def test_old_hex_cannot_satisfy_no_new_artifact(self):
        old = self.source / 'n5-objects' / 'fixture.hex'
        old.parent.mkdir()
        old.write_bytes(hex_image(_VARIANT))

        def no_output(_argv, _cwd, _work, _out, _phase, _timeout, _report, log):
            log.write_text('fixture.axf - 0 Error(s), 0 Warning(s).')
            return 0

        out = self.root / 'stale'
        with patch.object(toolchain, '_run', side_effect=no_output):
            report = self.mdk(out)
        self.assertEqual((report['exitCode'], report['stage']), (1, 'mdk-output'))
        self.assertEqual(report['artifacts'], {})
        self.assertFalse((out / 'firmware.hex').exists())
        self.assertEqual(old.read_bytes(), hex_image(_VARIANT))

    def test_false_success_and_wrong_variant_fail(self):
        def bad_log(*args):
            self.fake_mdk(*args)
            args[-1].write_text('fixture.axf - 1 Error(s), 0 Warning(s).')
            return 0

        with patch.object(toolchain, '_run', side_effect=bad_log):
            report = self.mdk(self.root / 'errors')
        self.assertEqual(report['exitCode'], 2)
        self.assertEqual(report['artifacts'], {})
        with patch.object(toolchain, '_run', side_effect=self.fake_mdk):
            report = self.mdk(self.root / 'variant', 'freertos-fixture')
        self.assertEqual((report['exitCode'], report['stage']), (1, 'firmware-identity'))
        for variants in ((), ('freertos-fixture',), (_VARIANT, 'freertos-fixture')):
            with self.assertRaisesRegex(ValueError, '变体'):
                toolchain.identify_firmware(hex_image(*variants), _DEVICE, _VARIANT)
        with self.assertRaisesRegex(ValueError, '校验和'):
            toolchain.identify_firmware(hex_image(_VARIANT).replace(b'00000001FF', b'00000001FE'),
                                        _DEVICE, _VARIANT)

    def test_reject_mdk_hook_traversal_and_output_in_source(self):
        original = self.project.read_text()
        cases = [original.replace('<CreateExecutable>', '<UserProg1Name>external.cmd</UserProg1Name><CreateExecutable>', 1),
                 original.replace('.\\startup.s', '..\\outside.s'),
                 original.replace('--entry=Reset_Handler', '--via=external.cmd')]
        for index, text in enumerate(cases):
            with self.subTest(index=index):
                self.project.write_text(text)
                with patch.object(toolchain, '_run') as native:
                    report = self.mdk(self.root / f'invalid-{index}')
                native.assert_not_called()
                self.assertEqual((report['exitCode'], report['stage']), (1, 'mdk-input'))
        with self.assertRaises(ValueError):
            self.mdk(self.source / 'nested')
        self.assertFalse((self.source / 'nested').exists())

    def test_prepare_requires_matching_publication_and_exact_firmware(self):
        build = self.root / 'build'
        with patch.object(toolchain, '_run', side_effect=self.fake_mdk):
            self.assertEqual(self.mdk(build)['exitCode'], 0)
        project = self.root / '交接.pdsprj'
        project.write_bytes(b'fixture project bytes')
        receipt = self.root / 'compose.json'
        firmware = build / 'firmware.hex'
        self.assertTrue(firmware.is_file())
        hashes = {path.name: toolchain._sha(path.read_bytes()) for path in (project, firmware)}
        declaration = dict(command='compose', exitCode=0, artifacts=hashes,
                           checks={'publish': {'status': 'pass'}, 'readback': {'status': 'pass'}},
                           inputs={'firmware': hashes[firmware.name]})
        receipt.write_text(json.dumps(declaration))

        def prepare(name):
            return self.run_command('prepare', '--project', project, '--receipt', receipt,
                                    '--firmware', firmware, '--identity', build / toolchain.REPORT,
                                    '--variant', _VARIANT, '--device', _DEVICE, '-o', self.root / name)

        report = prepare('运行')
        self.assertEqual(report['exitCode'], 0, report)
        self.assertEqual(report['runProject'], 'run/交接.pdsprj')
        for path in (project, firmware):
            self.assertEqual((self.root / '运行' / 'run' / path.name).read_bytes(), path.read_bytes())
        project.write_bytes(b'changed project')
        report = prepare('rejected')
        self.assertEqual((report['exitCode'], report['stage']), (1, 'project-binding'))
        self.assertFalse((self.root / 'rejected' / 'run').exists())

    def test_cubemx_copies_configuration_and_validates_fresh_outputs(self):
        ioc = self.root / '输入 配置.ioc'
        original = b'Mcu.Name=STM32F401CCUx\nMcu.CPN=STM32F401CCU6\n'
        ioc.write_bytes(original)

        def fake_cube(argv, _cwd, work, _out, _phase, _timeout, _report):
            self.assertEqual(argv[-2], '-q')
            self.assertEqual((work / 'input.ioc').read_bytes(), original)
            script = Path(argv[-1]).read_text()
            self.assertNotIn(str(ioc), script)
            self.assertIn('project generate noFirmwareDownload', script)
            generated = work / 'Fixture'
            (generated / 'MDK-ARM').mkdir(parents=True)
            (generated / 'Fixture.ioc').write_bytes(original)
            (generated / 'MDK-ARM' / 'Fixture.uvprojx').write_bytes(self.project.read_bytes())
            shutil.copyfile(self.source / 'startup.s', generated / 'MDK-ARM' / 'startup.s')
            shutil.copyfile(self.source / 'flash.sct', generated / 'MDK-ARM' / 'flash.sct')
            (generated / 'main.c').write_text('int main(void) { return 0; }')
            return 0

        def generate(name):
            return self.run_command('cubemx', '--cubemx', self.cube, '--ioc', ioc, '--name', 'Fixture',
                                    '--scratch', self.scratch, '-o', self.root / name)

        with patch.object(toolchain, '_run', side_effect=fake_cube):
            report = generate('generated')
        self.assertEqual(report['exitCode'], 0, report)
        self.assertEqual(ioc.read_bytes(), original)
        with patch.object(toolchain, '_run', return_value=0):
            report = generate('missing')
        self.assertEqual((report['exitCode'], report['stage']), (1, 'cubemx-output'))
        ioc.write_bytes(original + b'ProjectManager.UAScriptAfterPath=external.cmd\n')
        with patch.object(toolchain, '_run') as native:
            report = generate('unsafe')
        native.assert_not_called()
        self.assertEqual((report['exitCode'], report['stage']), (1, 'cubemx-input'))

    def test_cubemx_rebases_its_own_duplicate_absolute_paths(self):
        project = self.source / 'MDK-ARM' / 'Generated.uvprojx'
        project.parent.mkdir()
        prefix = self.source.as_posix()
        files = f'<Files><File><FilePath>../{prefix}/startup.s</FilePath></File></Files>'
        project.write_text('<Project><Targets><Target><Groups>'
                           f'<Group><GroupName>Application/User</GroupName>{files}</Group>'
                           f'<Group><GroupName>Application/User/{prefix}</GroupName>{files}</Group>'
                           '</Groups></Target></Targets></Project>', encoding='utf-8')
        self.assertEqual(toolchain._relocate_cube_project(project, self.source), (2, 1))
        text = project.read_text(encoding='utf-8')
        self.assertNotIn(prefix, text)
        self.assertEqual(text.count('<FilePath>../startup.s</FilePath>'), 1)

    def test_real_subprocess_timeout_retains_log_and_status(self):
        work = self.root / 'process'
        work.mkdir()
        report = {}
        with self.assertRaisesRegex(toolchain.ToolError, '超时'):
            toolchain._run([sys.executable, '-u', '-c', 'import time; print("started"); time.sleep(10)'],
                           work, work, self.root, 'timeout-test', 1.5, report)
        self.assertTrue(report['process']['timedOut'])
        self.assertIsNotNone(report['process']['returnCode'])
        self.assertIn(b'started', (self.root / 'timeout-test.console.log').read_bytes())
