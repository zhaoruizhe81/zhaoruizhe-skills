"""Offline fixtures exercise the D05 handoff, never launching an installed tool."""

from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import demo_build as demo


def binaries(name):
    # Tiny, equivalent ARM ELF and Intel HEX loads, with the actual node banner.
    base, entry = 0x08000000, 0x08000009
    flash = struct.pack('<II', 0x20010000, entry) + b'\xfe\xe7' + name.upper().encode() + b' READY UART\r\n\0'
    record = struct.pack('>BHB', len(flash), 0, 0) + flash
    raw = b':020000040800F2\n:' + (record + bytes([-sum(record) & 255])).hex().encode() + b'\n:00000001FF\n'
    header = struct.pack('<16sHHIIIIIHHHHHH', b'\x7fELF\1\1\1', 2, 40, 1, entry, 52, 0, 0, 52, 32, 1, 0, 0, 0)
    segment = struct.pack('<8I', 1, 84, base, base, len(flash), len(flash), 5, 4)
    return raw, header + segment + flash


def build_log(name):
    oled = 'compiling oled.c...\n' if name == 'Master' else ''
    return (f"*** Using Compiler 'V5.05 update 1 (build 106)'\nRebuild target '{name}'\n"
            f'assembling start.s...\ncompiling node.c...\n{oled}linking...\nFromELF: creating hex file...\n'
            f'"{name}\\{name}.axf" - 0 Error(s), 0 Warning(s).\n')


class DemoBuildTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.a, self.b = self.root / 'A', self.root / 'B'
        self.uv4 = self.root / 'UV4.exe'

    def native(self, cmd, cwd, console):
        if '-q' in cmd:
            script = cmd[-1].read_text(encoding='ascii')
            folder = cmd[-1].parent
            name = folder.name
            self.assertIn(f'config load {folder / name}.ioc\nproject generate noFirmwareDownload', script)
            (folder / 'Src').mkdir()
            (folder / 'Src/main.c').write_text(
                'SYSCLKSource = RCC_SYSCLKSOURCE_HSI; AHBCLKDivider = RCC_SYSCLK_DIV1; '
                'APB1CLKDivider = RCC_HCLK_DIV1; APB2CLKDivider = RCC_HCLK_DIV1; '
                'htim3.Init.Prescaler = 15; htim3.Init.Period = 999; '
                'huart1.Init.BaudRate = 115200; huart2.Init.BaudRate = 9600;')
            _, project = demo.paths(folder.parent, name)
            project.parent.mkdir()
            original = demo.paths(demo.SOURCE, name)[1].read_text()
            project.write_text(original.replace('node.c', 'main.c').replace('16000000', '25000000')
                               .replace('STM32F401xC,NODE=', 'USE_HAL_DRIVER,'))
            console.write_text('CubeMX fixture\n')
            return
        _, rebuild, project, target, name, output, log = cmd
        self.assertEqual((rebuild, target, output), ('-r', '-t', '-o'))
        self.assertEqual(project, cwd / f'{name}.uvprojx')
        self.assertEqual(list((cwd / name).iterdir()), [])
        self.assertFalse((cwd.parent / 'Src').exists())
        self.assertFalse((cwd.parents[1] / 'App/host.c').exists())
        demo.wire.check_project(project, name)
        log.write_text(build_log(name))
        fw, axf = binaries(name)
        (cwd / name / f'{name}.hex').write_bytes(fw)
        (cwd / name / f'{name}.axf').write_bytes(axf)

    def test_repository_and_project_mutations(self):
        report = demo.inspect(demo.SOURCE)
        self.assertEqual(len(report['inputsLF']), 10)
        self.assertEqual(report['boards']['Master']['pins']['PB14'], 'OLED_SDA')
        self.assertNotIn('PB14', report['boards']['Slave']['pins'])
        ioc, project = demo.paths(demo.SOURCE, 'Master')
        for path, old, new in [(ioc, 'PA0-WKUP.Signal=GPIO_Output', 'PA0-WKUP.Signal=GPIO_Input'),
                               (ioc, 'APB1Freq_Value=16000000', 'APB1Freq_Value=8000000'),
                               (ioc, 'PB6.Signal=USART1_TX', 'PB6.Signal=USART1_RX'),
                               (ioc, 'OLED_SDA', 'OLED_SCL'), (ioc, 'TIM3.Period=999', 'TIM3.Period=99'),
                               (project, 'CLOCK(16000000)', 'CLOCK(25000000)'), (project, 'NODE=1', 'NODE=2'),
                               (project, 'oled.c', 'main.c'), (project, 'link.sct', 'other.sct'),
                               (project, r'App\node.c', r'Src\node.c')]:
            with self.subTest(old=old):
                copy = self.root / path.name
                copy.write_text(path.read_text().replace(old, new))
                with self.assertRaises(ValueError):
                    (demo.wire.check_ioc if path == ioc else demo.wire.check_project)(copy, 'Master')

    def test_independent_clean_rebuilds_and_compact_review(self):
        with patch.object(demo, 'run', side_effect=self.native):
            first = demo.build(self.a, self.uv4, self.root / 'STM32CubeMX.exe')
            second = demo.build(self.b, self.uv4)
            with self.assertRaises(FileExistsError):
                demo.build(self.a, self.uv4)
        self.assertEqual(first['targets']['U1']['compiled'], ['start.s', 'node.c', 'oled.c'])
        self.assertEqual(second['targets']['U2']['compiled'], ['start.s', 'node.c'])
        shutil.rmtree(self.a / 'work')
        self.assertEqual(demo.review(self.a), first)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(demo.main(['--review', str(self.a), '--compare', str(self.b)]), 0)
            self.assertEqual(demo.main(['--review', str(self.b), '--compare', str(self.b)]), 1)
        (self.a / 'Slave-cube.log').write_text('changed')
        with self.assertRaises(ValueError):
            demo.review(self.a)

    def test_actual_register_setup_and_stale_tree(self):
        source = self.root / 'other source'
        for relative in demo.inspect(demo.SOURCE)['inputsLF']:
            clone = source / relative
            clone.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(demo.SOURCE / relative, clone)
        objects = demo.paths(source, 'Master')[1].parent / 'Master'
        objects.mkdir()
        (objects / 'Master.hex').write_bytes(b'stale')
        with patch.object(demo, 'run', side_effect=self.native):
            demo.build(self.a, self.uv4, source=source)
        self.assertEqual((objects / 'Master.hex').read_bytes(), b'stale')
        node = source / 'App/node.c'
        node.write_text(node.read_text(encoding='utf-8').replace('HOST(8)=1667;', 'HOST(8)=139; /* HOST(8)=1667; */'),
                        encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'node.c register'):
            demo.review(self.a, source)

    def test_logs_require_the_exact_compiled_set_and_zero_diagnostics(self):
        path = self.root / 'log'
        for old, new in [("target 'Master'", "target 'Slave'"), ('compiling oled.c...', ''),
                         ('linking...', 'compiling main.c...\nlinking...'), ('0 Error', '10 Error'),
                         ('0 Warning', '1 Warning'), ('V5.', 'V6.'), ('assembling', 'compiling')]:
            with self.subTest(new=new):
                path.write_text(build_log('Master').replace(old, new))
                with self.assertRaises(ValueError):
                    demo.read_log(path, 'Master')

    def test_reused_or_swapped_images_and_changed_receipt(self):
        with patch.object(demo, 'run', side_effect=self.native):
            report = demo.build(self.a, self.uv4)
        master, slave = self.a / 'Master.hex', self.a / 'Slave.hex'
        fw = master.read_bytes()
        master.write_bytes(slave.read_bytes())
        with self.assertRaisesRegex(ValueError, 'identity'):
            demo.review(self.a)
        master.write_bytes(fw.replace(b'\n', b'\r\n'))
        with self.assertRaisesRegex(ValueError, 'bindings'):
            demo.review(self.a)
        master.write_bytes(fw)
        report['targets']['U1']['program'] = 'Slave.hex'
        (self.a / 'build.json').write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'bindings'):
            demo.review(self.a)

    def test_failed_second_target_does_not_publish_first(self):
        def mismatch(cmd, cwd, console):
            self.native(cmd, cwd, console)
            if cmd[4] == 'Slave':
                (cwd / 'Slave/Slave.axf').write_bytes(binaries('Master')[1])

        with patch.object(demo, 'run', side_effect=mismatch), self.assertRaisesRegex(ValueError, 'AXF/HEX'):
            demo.build(self.a, self.uv4)
        self.assertFalse(list(self.a.glob('*.hex')))
        self.assertFalse((self.a / 'build.json').exists())
        self.assertTrue((self.a / 'Slave-build.log').is_file())

    def test_native_sheet_program_and_adjacent_hash(self):
        # The existing dual-axis fixture has the same U1/U2 PROGRAM and HSI binding.
        original = demo.ROOT / 'examples/dual/Dual.pdsprj'
        board = self.root / original.name
        shutil.copyfile(original, board)
        with patch.object(demo, 'run', side_effect=self.native):
            rows = demo.build(self.a, self.uv4)['targets']
        for row in rows.values():
            shutil.copyfile(self.a / row['program'], self.root / row['program'])
        demo.check_binding(board, rows)
        with self.assertRaisesRegex(ValueError, 'PROGRAM'):
            demo.check_binding(board, {'U1': rows['U2'], 'U2': rows['U1']})
        shutil.copyfile(self.root / 'Master.hex', self.root / 'Slave.hex')
        with self.assertRaisesRegex(ValueError, 'U2 firmware digest'):
            demo.check_binding(board, rows)
