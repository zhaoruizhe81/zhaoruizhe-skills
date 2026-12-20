import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from usecase_diagram import ArrowHead, Diagram, Edge, Point, load_diagram, prepare_scene, render_svg, write_png
from usecase_diagram.png import _trim_whitespace
from usecase_diagram.router import Route
from usecase_diagram.scene import Label, Scene

try:
    from PIL import Image, ImageChops
except ImportError:
    Image = None


ROOT = Path(__file__).resolve().parents[1]


def crossing_scene():
    # Deliberately cross the first label with a later route to test paint order.
    routes = [
        Route(Edge("a", "b", arrow=ArrowHead.FILLED), [Point(10, 50), Point(190, 50)]),
        Route(Edge("c", "d"), [Point(75, 30), Point(75, 95)]),
        Route(Edge("e", "f", arrow=ArrowHead.TRIANGLE), [Point(10, 80), Point(190, 80)]),
    ]
    return Scene(
        diagram=Diagram({}, [], width=200, height=100), routes=routes,
        labels=[Label("A&B", Point(100, 50), 70, 20), None, None],
        title=Label("<Title>", Point(100, 15), 80, 20), theme="thesis", report={},
    )


class SvgTests(unittest.TestCase):
    def test_svg_without_site_packages_embeds_relative_icon(self):
        code = """
import sys
from pathlib import Path
from usecase_diagram import load_diagram, render_svg
diagram = load_diagram({'actors': [{'id': 'a', 'icon': 'admin_icon.png'}]})
svg = render_svg(diagram, base_dir=Path('examples'))
assert 'data:image/png;base64,' in svg
assert 'PIL' not in sys.modules
"""
        subprocess.run([sys.executable, "-B", "-S", "-c", code], cwd=ROOT, check=True)

    def test_scene_controls_title_masks_theme_and_arrows(self):
        svg = render_svg(Diagram({}, []), scene=crossing_scene())
        root = ET.fromstring(svg)
        self.assertEqual(root.get("viewBox"), "0 0 200 100")
        self.assertIn("Songti SC", root.get("font-family"))
        self.assertLess(svg.rindex("<polyline"), svg.index('class="edge-label"'))
        mask = root.find('.//{*}rect[@class="edge-label-mask"]')
        self.assertEqual([mask.get(k) for k in ("x", "y", "width", "height")], ["65", "40", "70", "20"])
        label, title = root.findall(".//{*}text")
        self.assertEqual((label.text, title.text, title.get("font-size")), ("A&B", "<Title>", "16"))
        self.assertEqual((title.get("x"), title.get("y"), title.get("text-anchor")), ("100", "15", "middle"))
        self.assertEqual(root.find(".//{*}polyline").get("marker-end"), "url(#filledArrow)")
        self.assertEqual(root.find('.//{*}marker[@id="filledArrow"]/{*}path').get("fill"), "#111")

    def test_frame_actor_and_multiline_text_positions(self):
        diagram = load_diagram({
            "actors": [{"id": "a"}], "boundaries": [{"id": "s", "shape": "frame"}],
            "usecases": [{"id": "b", "boundary": "s", "label": "Line one\nLine two"}],
        })
        scene = prepare_scene(diagram)
        root = ET.fromstring(render_svg(diagram, scene=scene))
        frame = root.find('.//{*}g[@data-id="s"]')
        self.assertIsNotNone(frame.find('{*}path[@class="boundary-frame-tab"]'))
        self.assertAlmostEqual(float(frame.find("{*}text").get("y")), scene.diagram.node("s").y + 13, places=2)
        self.assertEqual(len(root.findall('.//{*}g[@data-id="a"]/{*}line')), 4)
        text = root.find('.//{*}g[@data-id="b"]/{*}text')
        self.assertEqual(text.get("dominant-baseline"), "middle")
        self.assertEqual([span.text for span in text], ["Line one", "Line two"])
        self.assertAlmostEqual(sum(float(span.get("y")) for span in text) / 2,
                               scene.diagram.node("b").bbox().center.y, places=2)


@unittest.skipIf(Image is None, "PNG tests require Pillow")
class PngTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name) / "render.png"

    def test_scene_masks_crossings_and_fills_only_solid_arrowheads(self):
        write_png(Diagram({}, []), self.output, scene=crossing_scene(), scale=3, trim_whitespace=False)
        with Image.open(self.output) as image:
            self.assertEqual(image.size, (600, 300))
            self.assertEqual(image.getpixel((225, 150)), (255, 255, 255))
            self.assertEqual(image.getpixel((225, 108)), (17, 17, 17))
            self.assertEqual(image.getpixel((552, 155)), (17, 17, 17))
            self.assertEqual(image.getpixel((552, 245)), (255, 255, 255))
            title_ink = ImageChops.invert(image.crop((0, 0, 600, 85))).getbbox()
            self.assertAlmostEqual((title_ink[1] + title_ink[3]) / 2, 45, delta=2)

    def test_diagonal_label_tracks_nonuniform_scaling(self):
        scene = crossing_scene()
        scene.title = None
        scene.routes = [Route(Edge("a", "b"), [Point(99, 49), Point(101, 51)])]
        scene.labels = [Label("HHHHHHHH", Point(100, 50), 110, 20, angle=45)]
        write_png(scene.diagram, self.output, scene=scene, output_width=800, output_height=200,
                  trim_whitespace=False)
        with Image.open(self.output) as image:
            # A 45° baseline maps to a 1:2 slope when x scales twice as much as y.
            left = ImageChops.invert(image.crop((0, 0, 400, 200))).getbbox()
            right = ImageChops.invert(image.crop((400, 0, 800, 200))).getbbox()
            dx = 400 + (right[0] + right[2] - left[0] - left[2]) / 2
            dy = (right[1] + right[3] - left[1] - left[3]) / 2
            self.assertAlmostEqual(dy / dx, 0.5, delta=0.08)

    def test_png_actor_and_frame(self):
        diagram = load_diagram({
            "actors": [{"id": "a", "x": 20, "y": 45}],
            "boundaries": [{"id": "s", "shape": "frame", "x": 150, "y": 20, "label": "System"}],
        })
        scene = prepare_scene(diagram)
        write_png(diagram, self.output, scene=scene, scale=2, trim_whitespace=False)
        with Image.open(self.output) as image:
            actor = scene.diagram.node("a").bbox()
            frame = scene.diagram.node("s").bbox()
            arm = round((actor.center.x + 15) * 2), round((actor.top + 40) * 2)
            self.assertEqual(image.getpixel(arm), (17, 17, 17))
            x, y = round(frame.x * 2), round(frame.y * 2)
            self.assertEqual(image.getpixel((x + 24, y + 52)), (17, 17, 17))
            ink = ImageChops.invert(image.crop((x + 8, y + 4, x + 125, y + 48))).getbbox()
            self.assertAlmostEqual(4 + (ink[1] + ink[3]) / 2, 26, delta=2)

    def test_trim_across_strips_preserves_nearly_white_pixels(self):
        image = Image.new("RGB", (1000, 1020), "white")
        self.assertIs(_trim_whitespace(image), image)
        image.putpixel((15, 5), (255, 255, 254))
        image.putpixel((25, 1010), (254, 255, 255))
        self.assertEqual(_trim_whitespace(image, padding=2).size, (15, 1010))

    def test_trim_then_resize_preserves_requested_dimensions(self):
        diagram = load_diagram({"actors": [{"id": "a", "icon": "admin_icon.png"}],
                                "usecases": [{"id": "b"}], "edges": [{"source": "a", "target": "b"}]})
        for width, height in [(480, None), (None, 240), (480, 240)]:
            with self.subTest(width=width, height=height):
                write_png(diagram, self.output, base_dir=ROOT / "examples", output_width=width, output_height=height)
                with Image.open(self.output) as image:
                    self.assertEqual(image.size, (width or image.width, height or image.height))

    def test_invalid_dimensions_fail_before_saving_including_after_trim(self):
        scene = crossing_scene()
        for options in [{"scale": float("nan")}, {"scale": float("inf")}, {"scale": 1e308},
                        {"scale": 1e-20}, {"scale": 10**1000}, {"output_height": 0}, {"output_width": 10**1000},
                        {"output_width": 10000, "output_height": 10000}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                write_png(scene.diagram, self.output, scene=scene, **options)
        scene.diagram.width = scene.diagram.height = 4000
        scene.title = None
        scene.routes = [Route(Edge("a", "b"), [Point(100, 50), Point(100, 3950)])]
        scene.labels = [None]
        with self.assertRaises(ValueError):
            write_png(scene.diagram, self.output, scene=scene, output_width=600)
        self.assertFalse(self.output.exists())
