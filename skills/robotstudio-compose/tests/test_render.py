"""Focused replay checks. No RobotStudio installation or network is needed."""

import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from robotics import render


def mixed_cell():
    from robotics import audit, engine, model

    objects = {
        'partA': dict(kind='item', pose=[9.4, 1.6, 0.5, 0], size=[0.4, 0.29, 0.24]),
        'Station_A': dict(kind='fixture', pose=[9.4, 1.55, 0.19, 0], size=[1.48, 1.05, 0.38]),
        'Station_B': dict(kind='fixture', pose=[8.1, 3.0, 0.265, 0], size=[0.8, 0.8, 0.53]),
        'F02': dict(kind='fixture', pose=[9.56, 4.4, 0.13, 0.1], size=[2.5, 0.65, 0.26]),
        'rack_05': dict(kind='box', pose=[3.4, 2, 0.5, 0], size=[1.6, 2.5, 1]),
        'tank': dict(kind='cylinder', pose=[1.6, 4.4, 0.55, 0], size=[1.0, 1.0, 1.1]),
        'fork': dict(
            kind='obstacle',
            size=[0.68, 0.68, 1],
            pose=[5.3, 6, 0.5, 0.2],
            motion=[[0, 5.3, 6], [3, 5.3, 5.5], [10, 5.3, 5.2]],
        ),
    }
    robots = dict(
        AGV_A=dict(kind='mobile', pose=[1, 1, 0], speed=1.5, radius=0.32),
        Coater_B=dict(kind='gantry', pose=[9, 5, 0], reach=2.7, speed=2.2),
        Arm_C=dict(kind='arm', pose=[8.1, 1.6, 0], height=1.1, links=[1, 1], tcp=[9.4, 1.6, 0.5]),
    )
    panel = dict(
        origin=[7.8, 6.4, 0.3], u=[1, 0, 0], v=[0, 0, 1], size=[2.4, 1.2], holes=[[0.5, 0.3, 0.6, 0.4]]
    )
    tasks = dict(
        route=dict(robot='AGV_A', steps=[dict(op='navigate', goal=[6.1, 3.0, 0])]),
        coat=dict(robot='Coater_B', start=1.0, steps=[dict(op='scan', surface='panel', width=0.39)]),
        move=dict(
            robot='Arm_C',
            steps=[
                dict(op='grip', item='partA'),
                dict(op='move', to=[9.4, 1.6, 0.8]),
                dict(op='arc', via=[9.45, 2.2, 0.8], to=[8.1, 3.0, 0.8]),
                dict(op='move', to=[8.1, 3.0, 0.65]),
                dict(op='release', item='partA'),
            ],
        ),
    )
    p = model.normalize(
        dict(
            version=2,
            title='产线协作  /  物料转运与开孔面扫描',
            dt=0.1,
            scene=dict(size=[12, 7], objects=objects),
            robots=robots,
            surfaces=dict(panel=panel),
            tasks=tasks,
            checks=[dict(kind='coverage', id='pass', surface='panel', minimum=0.92)],
        )
    )
    trace = engine.simulate(p)
    return p, trace, audit.assess(p, trace)


class Timing(unittest.TestCase):
    def test_lazy_video_dependencies(self):
        subprocess.run(
            [sys.executable, '-B', '-S', '-c', 'from robotics import render, draw'],
            check=True,
            cwd=Path(__file__).resolve().parents[1] / 'scripts',
        )

    def test_clock_and_endpoints(self):
        frames = [{'t': t} for t in (0.0, 0.2, 0.4, 0.6, 0.79)]
        self.assertEqual(list(render._timeline(frames, 4, 1)), [0, 1, 2, 3, 4])
        self.assertEqual(list(render._timeline(frames[:-1], 10, 2.0)), [0, 1, 2, 3])
        self.assertEqual(list(render._timeline(frames, 1, 20.0)), [0, 4])
        self.assertEqual(list(render._timeline(frames[:1], 10, 0.75)), [0])
        self.assertEqual(list(render._timeline(frames[:2], 10, 1)), [0, 0, 1])

    def test_invalid_parameters(self):
        for fps, speed in ((True, 1), (0, 1), (2.3, 1), (12, 0), (6, math.inf), (1, math.nan)):
            with self.assertRaisesRegex(ValueError, 'video'):
                list(render._timeline([dict(t=0)], fps, speed))
        for times in ([], [1], [0, 0], [0, math.nan], [0, 3, 2]):
            with self.assertRaisesRegex(ValueError, 'frames'):
                list(render._timeline([dict(t=t) for t in times], 12, 2))


@unittest.skipUnless(find_spec('PIL') and find_spec('numpy'), '需要 Pillow 和 NumPy')
class Video(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from robotics import draw

        try:
            draw.Text()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        cls.plan, cls.trace, cls.result = mixed_cell()

    def test_surface_and_laser_orientation(self):
        from robotics.draw import _heatmap, _rays

        grid = dict(grid=[[-1, 0.5], [1.0, 0]], u_edges=[0, 0.25, 1])
        image, peak = _heatmap(grid, (16, 8), (1, 1))
        self.assertEqual(peak, 1)
        self.assertEqual(image.getpixel((3, 7)), (255, 255, 255))
        self.assertNotEqual(image.getpixel((4, 7)), (255, 255, 255))
        self.assertEqual(image.getpixel((0, 0)), (255, 189, 69))
        scan = dict(pose=[1, 2, math.pi / 2], angle_min=0, ranges=[2, 1, None, 0])
        points = list(_rays(scan))
        self.assertEqual(len(points), 2)
        self.assertAlmostEqual(points[0][2][1], 4.0)
        self.assertAlmostEqual(points[1][2][0], 0.0)

    def test_future_verdict_never_visible(self):
        from robotics.draw import Replay

        self.assertTrue(self.result['ok'], self.result['issues'])
        view = Replay(self.plan, self.trace, self.result, 2.0)
        hidden = Replay(self.plan, self.trace, dict(ok=False, surfaces={}), 2.0)
        for i in (0, len(self.trace['frames']) // 2):
            self.assertTrue(view.frame(i) == hidden.frame(i), f'第 {i} 帧提前显示了未来结果')
        last = len(self.trace['frames']) - 1
        box = (1020, 400, 1420, 720)
        self.assertTrue(view.frame(last).crop(box) != hidden.frame(last).crop(box), '末帧缺少热图')
        self.assertTrue(view.frame(0) == hidden.frame(0), '退回首帧后残留热图或轨迹')

    def test_dense_scene_and_long_names(self):
        from robotics import engine, model
        from robotics.draw import Replay

        robots = {
            f'long_robot_identifier_with_common_prefix_{i}': dict(
                kind='mobile', pose=[i % 4 + 0.5, i // 4 + 0.5, 0]
            )
            for i in range(12)
        }
        plan = model.normalize(
            dict(
                version=2,
                title='多设备并行复盘' * 30,
                dt=1,
                scene=dict(size=[4, 8]),
                robots=robots,
                tasks=dict(a=dict(steps=[dict(op='delay', seconds=12)])),
                checks=[dict(id='time', kind='duration', maximum=13)],
            )
        )
        initial = engine.initial(plan)
        trace = dict(frames=[dict(initial, t=t) for t in (0, 3, 6, 9, 12)])
        view = Replay(plan, trace, dict(ok=True), 1)
        device_list = (1020, 94, 1420, 380)
        pages = {view.frame(i).crop(device_list).tobytes() for i in range(4)}
        self.assertEqual(len(pages), 4)
        floor = view.floor
        origin = floor.xy((0, 0))
        self.assertEqual(floor.xy((1, 0))[0] - origin[0], origin[1] - floor.xy((0, 1))[1])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), '需要 ffmpeg 和 ffprobe')
    def test_encoded_first_and_last(self):
        import numpy as np
        from PIL import Image
        from robotics.draw import Replay

        self.assertTrue(self.result['ok'], self.result['issues'])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            meta = render.export(self.plan, self.trace, self.result, out, fps=4, speed=5.0)
            json.dumps(meta, allow_nan=False)
            video = out / 'run.mp4'
            probe = json.loads(
                subprocess.check_output(
                    [
                        'ffprobe',
                        '-v',
                        'error',
                        '-count_frames',
                        '-show_streams',
                        '-of',
                        'json',
                        str(video),
                    ]
                )
            )
            (stream,) = probe['streams']
            self.assertEqual((stream['codec_name'], stream['pix_fmt']), ('h264', 'yuv420p'))
            self.assertEqual([stream['width'], stream['height']], meta['size'])
            self.assertGreaterEqual(stream['width'], 1280)
            self.assertGreaterEqual(stream['height'], 720)
            self.assertEqual(int(stream['nb_read_frames']), meta['frames'])
            self.assertAlmostEqual(float(stream['duration']), meta['duration'], places=5)
            raw = video.read_bytes()
            self.assertLess(raw.index(b'moov'), raw.index(b'mdat'))
            view = Replay(self.plan, self.trace, self.result, 5.0)
            with Image.open(out / 'cover.png') as cover, Image.open(out / 'finish.png') as finish:
                self.assertTrue(cover.tobytes() != finish.tobytes(), '运动场景的封面与末帧相同')
                start = view.frame(0)
                self.assertTrue(
                    finish.tobytes() == view.frame(len(self.trace['frames']) - 1).tobytes(),
                    'finish.png 与最后一帧不一致',
                )
                for n, ref in ((0, start), (meta['frames'] - 1, finish)):
                    pixels = subprocess.check_output(
                        [
                            'ffmpeg',
                            '-v',
                            'error',
                            '-i',
                            str(video),
                            '-vf',
                            f'select=eq(n\\,{n})',
                            '-frames:v',
                            '1',
                            '-f',
                            'rawvideo',
                            '-pix_fmt',
                            'rgb24',
                            'pipe:1',
                        ]
                    )
                    decoded = np.frombuffer(pixels, dtype='uint8').reshape(ref.height, ref.width, 3)
                    difference = np.abs(decoded.astype('int16') - np.asarray(ref))
                    self.assertLess(difference.mean(), 4.0)
                    self.assertLess(difference[730:800, 100:1320].mean(), 5.0)
