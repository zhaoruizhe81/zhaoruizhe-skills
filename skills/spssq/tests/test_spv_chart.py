import json
import struct
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile

from spssq.errors import AppError
from spssq.spv import inspect_spv
from spssq.spv_chart import read_bars, read_series, write_chart
from spssq.spv_write import write_spv

TREE = "http://xml.spss.com/spss/viewer/viewer-tree"
GRAPH = "http://xml.spss.com/spss/viewer/viewer-graph"
TABLE = "http://xml.spss.com/spss/viewer/viewer-table"
VIZ = "http://www.ibm.com/software/analytics/spss/xml/visualization"
SIMPLE = {"title": "数量", "labels": ["一区"], "values": [7]}
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
GRAPH_KINDS = ("grouped_bar", "stacked_bar", "pie", "histogram", "multi_line")


def example(name):
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


class ChartTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "报表" / "条形图.spv"

    def replace_member(self, suffix, transform):
        with ZipFile(self.path) as z:
            content = {key: z.read(key) for key in z.namelist()}
        (member,) = [key for key in content if key.endswith(suffix)]
        changed = transform(content[member])
        self.assertNotEqual(changed, content[member])
        content[member] = changed
        with ZipFile(self.path, "w") as z:
            for key, value in content.items():
                z.writestr(key, value)

    def test_invalid_code_mapping(self):
        write_chart(SIMPLE, self.path)
        with self.assertRaises(AppError):
            read_bars(self.path, -1)
        self.replace_member("chartData.bin", lambda data: data[:-8] + struct.pack("<d", 2))
        with self.assertRaisesRegex(AppError, "编码"):
            read_bars(self.path, 2)

    def read_chart(self, spec):
        result = json.loads(json.dumps(write_chart(spec, self.path), allow_nan=False))
        self.assertEqual(result["path"], str(self.path))
        self.assertEqual(result["type"], spec.get("kind", "bar"))
        if "labels" in spec:
            self.assertEqual(result["categories"], len(spec["labels"]))
            if "series" in spec:
                self.assertEqual(result["series"], len(spec["series"]))
        elif result["type"] == "histogram":
            self.assertEqual(result["points"], len(spec["values"]))
        else:
            self.assertEqual(result["points"], len(spec["x"]))
        with ZipFile(self.path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("META-INF/MANIFEST.MF"), b"allowPivoting=true")
            heading = fromstring(archive.read("outputViewer0000000000_heading.xml"))
            self.assertEqual(heading.tag, f"{{{TREE}}}heading")
            container = heading.find(f"{{{TREE}}}heading/{{{TREE}}}container")
            self.assertEqual(container.findtext(f"{{{TREE}}}label"), spec["title"])
            graph = container.find(f"{{{GRAPH}}}graph")
            self.assertEqual(graph.get("editor"), "ChartEditor")
            source = graph.get("ViZmlSource")
            self.assertEqual(int(source) - 1, int(graph.get("VDPId")))
            xml = graph.findtext(f"{{{TABLE}}}path")
            binary = graph.findtext(f"{{{TABLE}}}dataPath")
            self.assertTrue(xml.endswith(f"_{source}_chart.xml"))
            self.assertEqual(binary, xml.removesuffix(".xml") + "Data.bin")
            self.assertEqual(len(archive.namelist()), 4)
            chart = fromstring(archive.read(xml))
            self.assertEqual(chart.tag, f"{{{VIZ}}}visualization")
            return chart, archive.read(binary)

    def check_ids(self, chart):
        ids = [e.get("id") for e in chart.iter() if "id" in e.attrib]
        self.assertEqual(len(ids), len(set(ids)))
        refs = {
            "style",
            "cellStyle",
            "textFrameStyle",
            "markStyle",
            "tickFrameStyle",
            "domain",
            "target",
            "title1",
            "styleCycleRepository",
            "source",
            "variable",
            "ref",
            "legend1",
            "clusterVariable",
            "styleCycle",
            "tickTextStyle",
        }
        for node in chart.iter():
            for key in refs & node.attrib.keys():
                self.assertIn(node.get(key), ids)

    def check_references(self, chart, spec, mark):
        self.check_ids(chart)
        style = chart.find(f"{{*}}style/{{*}}style[@id='{mark.get('style')}']")
        self.assertEqual(style.get("color"), spec["color"])
        captions = chart.findall(".//{*}axis/{*}label/{*}text")
        self.assertEqual([node.text for node in captions], [spec["x_label"], spec["y_label"]])

    def test_example_style_and_references(self):
        spec = dict(example("chart"), color="#7E299A")
        chart, _ = self.read_chart(spec)
        self.check_references(chart, spec, chart.find("{*}graph/{*}interval"))

    def test_graph_layouts_and_data(self):
        for kind in GRAPH_KINDS:
            with self.subTest(kind=kind):
                self.path = self.path.with_name(kind + ".spv")
                spec = example("charts/" + kind)
                chart, raw = self.read_chart(spec)
                self.check_ids(chart)
                expected = {k: v for k, v in spec.items() if k != "title"}
                self.assertEqual(read_series(self.path, 2), dict(expected, index=2))
                with self.assertRaises(AppError):
                    read_bars(self.path, 2)
                n, columns = struct.unpack_from("<II", raw, 8)
                data = {}
                for i in range(columns):
                    name, *values = struct.unpack_from(f"<288s{n}d", raw, 88 + i * (288 + 8 * n))
                    data[name.rstrip(b"\0")] = values
                graph = chart.find("{*}graph")
                mark = graph.find("{*}line" if kind == "multi_line" else "{*}interval")
                if kind == "histogram":
                    self.assertEqual(data, {b"$WEIGHT": [1] * 60, b"V4": spec["values"]})
                    self.assertIsNotNone(mark.find("{*}binStatistic"))
                    self.assertEqual(mark.find("{*}summaryStatistic").get("method"), "count")
                    self.assertIsNone(mark.find("{*}y"))
                    continue
                style = mark.find("{*}styleBy")
                legend = chart.find("{*}container/{*}legend")
                self.assertEqual(legend.find("{*}legendTarget").get("target"), style.get("id"))
                if kind == "pie":
                    self.assertIsNotNone(graph.find("{*}coordinates/{*}polarTransform"))
                    self.assertEqual(mark.get("positionModifier"), "stack")
                    self.assertEqual(style.get("variable"), "variable4")
                    self.assertEqual(mark.find("{*}x").get("variable"), "variable5")
                    self.assertEqual(data, {b"$COUNT": [18, 20, 22], b"V4": [1, 2, 3]})
                    continue
                grouped = kind == "grouped_bar"
                dimension = graph.find("{*}coordinates/{*}dimension")
                self.assertEqual(dimension.get("clusterVariable"), "variable4" if grouped else None)
                self.assertEqual(
                    mark.get("positionModifier"), "stack" if kind == "stacked_bar" else None
                )
                self.assertEqual(style.get("variable"), "variable8" if grouped else "variable7")
                self.assertEqual(
                    mark.find("{*}x").get("variable"), "variable8" if grouped else "variable4"
                )
                self.assertEqual(data[b"V4"], [1, 1, 2, 2, 3, 3])
                self.assertEqual(data[b"V8" if grouped else b"V7"], [1, 2, 1, 2, 1, 2])
                if kind != "multi_line":
                    self.assertEqual(data[b"$COUNT"], [6, 12, 11, 9, 13, 9])

    def test_graph_types_in_report(self):
        report = example("charts/grouped-table")
        report["charts"] = [example("charts/" + k) for k in GRAPH_KINDS]
        write_spv(report, self.path)
        inventory = inspect_spv(self.path)
        charts = [i for i in inventory["items"] if i["kind"] == "chart"]
        for item, spec in zip(charts, report["charts"], strict=True):
            result = read_series(self.path, item["index"])
            self.assertEqual(result["kind"], spec["kind"])
            self.assertEqual(result.get("values"), spec.get("values"))
            self.assertEqual(result.get("series"), spec.get("series"))

    def test_graph_reference_if_available(self):
        source = EXAMPLES.parent / "runs/stat06/chart-types/output.spv"
        if not source.is_file():
            self.skipTest("本机没有 IBM GRAPH 参考文件")
        charts = [i for i in inspect_spv(source)["items"] if i["kind"] == "chart"]
        for item, kind in zip(charts, GRAPH_KINDS, strict=True):
            result = read_series(source, item["index"])
            expected = example("charts/" + kind)
            for key in ("kind", "labels", "series", "values"):
                self.assertEqual(result.get(key), expected.get(key))

    @unittest.skipUnless(find_spec("pyreadstat"), "需要 pyreadstat 读取示例 SAV")
    def test_ibm_group_and_legend_match_independent_sav_cells(self):
        from spssq.data import _read_sav

        folder = EXAMPLES.parent / "runs/stat06/chart-types"
        source = folder / "output.spv"
        if not source.is_file():
            self.skipTest("本机没有 IBM GRAPH 参考文件")
        # The value labels are defined by the submitted SPS, not stored in input.sav.
        self.assertEqual(
            (folder / "analysis.sps").read_text(encoding="utf-8-sig").splitlines()[0],
            "VALUE LABELS group 1 '第一组' 2 '第二组' 3 '第三组' /binary 1 '甲' 2 '乙'.",
        )
        data, _ = _read_sav(folder / "input.sav", usecols=["group", "binary", "score"])
        cells = {(group, binary): [] for group in (1, 2, 3) for binary in (1, 2)}
        for group, binary, score in zip(data["group"], data["binary"], data["score"], strict=True):
            cells[group, binary].append(score)
        for item in inspect_spv(source)["items"]:
            if item["kind"] != "chart":
                continue
            chart = read_series(source, item["index"])
            if "series" not in chart:
                continue
            self.assertEqual((chart["x_label"], chart["legend_label"]), ("group", "binary"))
            self.assertEqual(chart["labels"], ["第一组", "第二组", "第三组"])
            self.assertEqual([s["name"] for s in chart["series"]], ["甲", "乙"])
            for binary, series in enumerate(chart["series"], 1):
                for group, actual in enumerate(series["values"], 1):
                    values = cells[group, binary]
                    if chart["kind"] == "multi_line":
                        self.assertAlmostEqual(actual, sum(values) / len(values), places=12)
                    else:
                        self.assertEqual(actual, len(values))

    def test_group_axis_legend_and_style_binding(self):
        for i, (old, new) in enumerate(
            (
                (">组别</text>", ">类型</text>"),
                (">类型</text>", ">组别</text>"),
                (">人数</text>", ">百分比</text>"),
                ('legend1="frame_legend_1"', 'legend1="other"'),
                ('styleCycle="styleCycleDefault"', 'styleCycle="missing"'),
                ('styleCycle="styleCycleDefault"', 'styleCycle="styleCycleRepository"'),
                ('statistic="numberOfCases"', 'statistic="meanOfValues"'),
                ('domain="domain7"', 'domain="unused"'),
                ('id="legendContainer"', 'id="styleBy1"'),
                ("<legend ", '<legend visible="false" '),
                ("<legendTarget ", '<legendTarget target="other"/><legendTarget '),
                ("<styleBy ", '<styleBy visible="false" '),
                ('variable="variable8"', 'variable="variable4"'),
                ('to="甲"', 'to="丙"'),
                ('to="乙"', 'to="甲"'),
                ('shortLabel="类型"', 'shortLabel="组别"'),
            )
        ):
            with self.subTest(old=old):
                self.path = self.path.with_name(f"group-{i}.spv")
                write_chart(example("charts/grouped_bar"), self.path)
                self.replace_member(
                    "chart.xml", lambda b, a=old, z=new: b.replace(a.encode(), z.encode(), 1)
                )
                with self.assertRaises(AppError):
                    read_series(self.path, 2)

    def test_bar_captions_come_from_axes_even_when_source_names_are_unchanged(self):
        write_chart(dict(SIMPLE, title="group", x_label="group", y_label="Frequency"), self.path)
        original = read_bars(self.path, 2, frequency=True)
        self.assertEqual((original["x_source"], original["y_source"]), ("group", "Frequency"))
        self.replace_member(
            "chart.xml",
            lambda b: b.replace(b">group</text>", b">id</text>", 1).replace(
                b">Frequency</text>", b">Percent</text>"
            ),
        )
        series = read_series(self.path, 2)
        self.assertEqual((series["x_label"], series["y_label"]), ("id", "Percent"))
        self.assertEqual(read_bars(self.path, 2)["x_label"], "id")

    def test_transparent_bar_and_text_styles_are_not_visible_evidence(self):
        for i, (old, new) in enumerate(
            (
                ('color="#167D89"', 'color="transparent"'),
                ('color="#167D89"', 'color="#1192E800"'),
                ('color="#167D89"', 'color="rgba(17,146,232,0.0)"'),
                ('id="element_bar_1s"', 'id="element_bar_1s" opacity="0%"'),
                ('id="element_bar_1s"', 'id="element_bar_1s" fill-opacity="0"'),
                ('id="element_bar_1s"', 'id="element_bar_1s" alpha="0"'),
                ('width="90%"', 'width="0%"'),
                ('size="75%"', 'size="0.0"'),
                ('id="frame_data_1s"', 'id="frame_data_1s" opacity="0"'),
                ("<interval ", '<interval transparency="100%" '),
                ("<interval ", '<interval color="transparent" '),
                ('style="titleText"', 'style="titleFrame"'),
                ('style="ticksText"', 'style="ticksFrame"'),
                ('style="axisText"', 'style="axisFrame"'),
            )
        ):
            with self.subTest(new=new):
                self.path = self.path.with_name(f"bar-{i}.spv")
                write_chart(SIMPLE, self.path)
                self.replace_member(
                    "chart.xml", lambda b, a=old, z=new: b.replace(a.encode(), z.encode(), 1)
                )
                for frequency in (False, True):
                    with self.assertRaises(AppError) as caught:
                        read_bars(self.path, 2, frequency=frequency)
                    self.assertEqual(caught.exception.code, 5)

    def test_visible_fill_allows_transparent_outline_and_hidden_tick_marks(self):
        write_chart(SIMPLE, self.path)
        self.replace_member(
            "chart.xml",
            lambda b: b.replace(b'color2="black"', b'color2="transparent" opacity="0.75"', 1).replace(
                b'color="#167D89"', b'color="rgb(255,0,0)"', 1
            ),
        )
        self.assertEqual(read_bars(self.path, 2, frequency=True)["values"], [7])

    def test_grouped_bar_checks_referenced_cycle_not_unused_palette(self):
        write_chart(example("charts/grouped_bar"), self.path)
        self.replace_member(
            "chart.xml",
            lambda b: b.replace(
                b'id="styleCycleRepository"', b'id="styleCycleRepository" visible="false"'
            ).replace(b'color="#506AB3"', b'color="transparent"', 1),
        )
        self.assertEqual(read_series(self.path, 2)["kind"], "grouped_bar")
        self.replace_member(
            "chart.xml", lambda b: b.replace(b'color="#D48C39"', b'color="transparent"', 1)
        )
        with self.assertRaisesRegex(AppError, "透明"):
            read_series(self.path, 2)

    def test_invalid_graph_inputs(self):
        one = dict(name="甲", values=[1])
        grouped = dict(title="分组", kind="grouped_bar", labels=["组"])
        cases = [
            dict(SIMPLE, kind="pie", values=[0]),
            dict(SIMPLE, kind="pie", values=[-1]),
            dict(title="直方图", kind="histogram", values=[1, 1]),
            dict(title="直方图", kind="histogram", values=[1, None]),
            dict(grouped, series=[one]),
            dict(grouped, series=[one, one]),
            dict(grouped, series=[one, dict(name="乙", values=[2, 3])]),
            dict(grouped, series=[one, dict(name="乙", values=[-1])]),
            dict(grouped, series=[one, dict(name="乙", values=[2], extra=1)]),
            dict(grouped, series=[one, dict(name="乙", values=[2])], kind="multi_line"),
            dict(grouped, series=[one, dict(name="乙", values=[2])], legend_label=" "),
            dict(grouped, labels=["组"] * 50001, series=[one, one]),
        ]
        for i, spec in enumerate(cases):
            with self.subTest(i=i), self.assertRaises(AppError) as caught:
                write_chart(spec, self.path)
            self.assertEqual(caught.exception.code, 2)
            self.assertFalse(self.path.exists())

    def test_damaged_graph_maps_and_weights(self):
        for i, (kind, suffix, transform) in enumerate(
            [
                ("grouped_bar", "chartData.bin", lambda b: b[:-8] + struct.pack("<d", 1)),
                ("grouped_bar", "chart.xml", lambda b: b.replace(b'clusterVariable="variable4"', b"")),
                ("stacked_bar", "chart.xml", lambda b: b.replace(b'positionModifier="stack"', b"")),
                ("pie", "chart.xml", lambda b: b.replace(b'target="styleBy1"', b'target="wrong"')),
                ("multi_line", "chart.xml", lambda b: b.replace(b'from="2"', b'from="1"')),
                ("histogram", "chartData.bin", lambda b: b[:376] + struct.pack("<d", 2) + b[384:]),
                ("histogram", "chart.xml", lambda b: b.replace(b'method="count"', b'method="mean"')),
            ]
        ):
            with self.subTest(i=i):
                self.path = self.path.with_name(f"{i}.spv")
                write_chart(example("charts/" + kind), self.path)
                self.replace_member(suffix, transform)
                with self.assertRaises(AppError) as caught:
                    read_series(self.path, 2)
                self.assertEqual(caught.exception.code, 5)

    def test_native_numeric_axes_and_data(self):
        for kind, tag in (("line", "line"), ("scatter", "point")):
            with self.subTest(kind=kind):
                self.path = self.path.with_name(f"{kind}.spv")
                spec = example(kind)
                chart, raw = self.read_chart(spec)
                mark = chart.find(f"{{*}}graph/{{*}}{tag}")
                self.check_references(chart, spec, mark)
                self.assertEqual(chart.findtext("{*}labelFrame/{*}label/{*}text"), spec["title"])
                self.assertIsNone(chart.find(".//{*}relabel"))
                self.assertIsNone(chart.find(".//{*}range"))
                n = len(spec["x"])
                self.assertEqual(len(raw), 88 + 3 * (288 + 8 * n))
                self.assertEqual(struct.unpack_from("<5I", raw), (0x1B000, len(raw), n, 3, 88))
                for i, (name, values) in enumerate(
                    ((b"$CASENUM", range(1, n + 1)), (b"V4", spec["x"]), (b"V5", spec["y"]))
                ):
                    offset = 88 + i * (288 + 8 * n)
                    self.assertEqual(raw[offset : offset + 288].rstrip(b"\0"), name)
                    self.assertEqual(struct.unpack_from(f"<{n}d", raw, offset + 288), tuple(values))
                dimensions = chart.findall("{*}graph/{*}coordinates/{*}dimension")
                for axis, name, dimension in zip("xy", ("V4", "V5"), dimensions, strict=True):
                    var = chart.find(f"{{*}}sourceVariable[@sourceName='{name}']")
                    self.assertEqual(var.get("categorical"), "false")
                    self.assertEqual(mark.find(f"{{*}}{axis}").get("variable"), var.get("id"))
                    domain = chart.find(f"{{*}}intervalDomain[@id='{dimension.get('domain')}']")
                    self.assertEqual(domain.find("{*}variableReference").get("ref"), var.get("id"))

    def test_continuous_line_preserves_uneven_x(self):
        spec = dict(kind="line", title="温差", x=[-5.125, -3.5, 0, 20.25], y=[-1, 0.25, 0.25, -2])
        write_chart(spec, self.path)
        self.assertEqual(
            read_series(self.path, 2),
            dict(index=2, kind="line", x_label="X", y_label="Y", x=spec["x"], y=spec["y"]),
        )

    def test_ggraph_implicit_domains_and_reversed_columns(self):
        # GGRAPH stores named columns in source order, independent of axis order.
        write_chart(example("line"), self.path)
        xml = b"""<visualization version="3.0" name="GGRAPH">
            <userSource id="ds"/>
            <sourceVariable id="id" source="ds" sourceName="id" shortLabel="id" categorical="false"/>
            <sourceVariable id="group" source="ds" sourceName="group" shortLabel="group" categorical="false"/>
            <sourceVariable id="case" source="ds" sourceName="$CASENUM" categorical="false"/>
            <graph><coordinates><dimension/><dimension/></coordinates>
            <line><x variable="id"/><y variable="group"/></line></graph>
        </visualization>"""
        x, y = [1, 2, 3, 4, 5], [1, 1, 2, 2, 2]
        raw = struct.pack("<5I68s", 0x1B000, 1072, 5, 3, 88, b"ds")
        for name, values in ((b"$CASENUM", x), (b"group", y), (b"id", x)):
            raw += struct.pack("<288s5d", name, *values)
        self.replace_member("chart.xml", lambda _: xml)
        self.replace_member("chartData.bin", lambda _: raw)
        self.assertEqual(
            read_series(self.path, 2),
            dict(index=2, kind="line", x_label="id", y_label="group", x=x, y=y),
        )

    def test_single_point_and_invalid_indices(self):
        write_chart(dict(kind="scatter", title="点", x=[-0.5], y=[0]), self.path)
        self.assertEqual(read_series(self.path, 2)["x"], [-0.5])
        for index in (-1, 0, 1, 3, "2", 2.0, True):
            with self.subTest(index=index), self.assertRaises(AppError):
                read_series(self.path, index)

    def test_damaged_numeric_chart(self):
        cases = [
            ("chartData.bin", lambda d: d[:-8] + struct.pack("<d", float("nan"))),
            ("chartData.bin", lambda d: d.replace(b"V5\0", b"V4\0")),
            ("chartData.bin", lambda d: d[:8] + struct.pack("<I", 0) + d[12:]),
            ("chart.xml", lambda d: d.replace(b'sourceName="V4"', b'sourceName="V9"')),
            ("chart.xml", lambda d: d.replace(b"source0", b"other")),
            ("chart.xml", lambda d: d.replace(b'variable="variable4"', b'variable="variable5"')),
            ("chart.xml", lambda d: d.replace(b'ref="variable5"', b'ref="variable4"')),
            ("chart.xml", lambda d: d.replace(b"</graph>", b"<point /></graph>")),
        ]
        for i, (suffix, transform) in enumerate(cases):
            with self.subTest(case=i):
                self.path = self.path.with_name(f"{i}.spv")
                write_chart(example("scatter"), self.path)
                self.replace_member(suffix, transform)
                with self.assertRaises(AppError) as error:
                    read_series(self.path, 2)
                self.assertEqual(error.exception.code, 5)

    def test_categorical_line_preserves_labels(self):
        # IBM GRAPH /LINE(SIMPLE) uses V4 category codes and $COUNT for means.
        write_chart(dict(title="均值", labels=["10", "40"], values=[1.5, 4]), self.path)
        self.replace_member(
            "chart.xml",
            lambda d: (
                d.replace(b"<interval ", b"<line ")
                .replace(b"</interval>", b"</line>")
                .replace(b"numberOfCases", b"meanOfValues")
            ),
        )
        result = read_series(self.path, 2)
        self.assertEqual(result["kind"], "line")
        self.assertEqual(result["labels"], ["10", "40"])
        self.assertEqual(result["values"], [1.5, 4])
        self.assertNotIn("x", result)
        with self.assertRaises(AppError):
            read_bars(self.path, 2)

    def test_mixed_report_and_legacy_bars(self):
        report = example("report")
        report["charts"] += [example("line"), example("scatter"), dict(SIMPLE, kind="bar")]
        write_spv(report, self.path)
        charts = [item for item in inspect_spv(self.path)["items"] if item["kind"] == "chart"]
        for chart, spec in zip(charts, report["charts"], strict=True):
            index = chart["index"]
            series = read_series(self.path, index)
            self.assertEqual(series["index"], index)
            self.assertEqual(series["kind"], spec.get("kind", "bar"))
            if series["kind"] == "bar":
                legacy = dict(
                    index=index,
                    x_label=spec.get("x_label", "类别"),
                    labels=spec["labels"],
                    values=spec["values"],
                )
                self.assertEqual(read_bars(self.path, index), legacy)
                self.assertEqual(series, dict(legacy, kind="bar", y_label=spec.get("y_label", "数值")))
            else:
                for key in ("x", "y", "x_label", "y_label"):
                    self.assertEqual(series[key], spec[key])
                with self.assertRaises(AppError) as error:
                    read_bars(self.path, index)
                self.assertEqual(error.exception.code, 5)

    def test_invalid_numeric_specs(self):
        bad = [
            {"x": [], "y": []},
            {"y": [1]},
            {"x": "12"},
            {"y": None},
            {"labels": ["甲", "乙"]},
            {"values": [3, 4]},
            {"kind": "bar"},
            {"kind": None},
            {"kind": []},
            {"kind": "pie"},
            {"kind": "line", "x": [0], "y": [1]},
            {"kind": "line", "x": [1, 1]},
            {"kind": "line", "x": [3, 1]},
        ]
        for key in ("x", "y"):
            bad += [{key: [0, v]} for v in (True, -1e999, float("nan"), None, "3", 2**53 + 1, 10**400)]
        for changes in bad:
            with self.subTest(changes=changes):
                spec = dict(kind="scatter", title="图", x=[1, 2], y=[3, 4]) | changes
                with self.assertRaises(AppError) as error:
                    write_chart(spec, self.path)
                self.assertEqual(error.exception.code, 2)
                self.assertFalse(self.path.exists())

    def test_numeric_columns_and_chinese_labels(self):
        for n in (1, 2, 6, 13, 257):
            with self.subTest(n=n):
                self.path = self.path.with_name(f"{n}.spv")
                spec = {
                    "title": '本期 <甲> & "乙"',
                    "labels": [f'区域 "{i}" <&>' for i in range(n)],
                    "values": [i * 2.125 for i in range(n)],
                }
                chart, data = self.read_chart(spec)
                self.assertEqual(chart.findtext("{*}labelFrame/{*}label/{*}text"), spec["title"])
                self.assertEqual(len(data), 664 + 16 * n)
                self.assertEqual(struct.unpack_from("<5I", data), (0x1B000, len(data), n, 2, 88))
                source_id = data[20:88].split(b"\0")[0].decode("ascii")
                self.assertEqual(chart.find("{*}userSource").get("id"), source_id)
                columns = {}
                for offset in (88, 376 + 8 * n):
                    key = data[offset : offset + 288].split(b"\0")[0].decode("ascii")
                    columns[key] = struct.unpack_from(f"<{n}d", data, offset + 288)
                self.assertEqual(list(columns), ["$COUNT", "V4"])
                variables = {e.get("id"): e for e in chart.findall("{*}sourceVariable")}
                for direction, name in (("x", "V4"), ("y", "$COUNT")):
                    axis = chart.find(f"{{*}}graph/{{*}}interval/{{*}}{direction}")
                    variable = variables[axis.get("variable")]
                    self.assertEqual(variable.get("source"), source_id)
                    self.assertEqual(variable.get("sourceName"), name)
                self.assertEqual(columns["$COUNT"], tuple(spec["values"]))
                self.assertEqual(columns["V4"], tuple(range(1, n + 1)))
                labels = chart.findall("{*}sourceVariable[@categorical='true']/{*}format/{*}relabel")
                self.assertEqual(
                    [(e.get("from"), e.get("to")) for e in labels],
                    [(str(i), text) for i, text in enumerate(spec["labels"], 1)],
                )

    def test_existing_output_is_preserved(self):
        write_chart(SIMPLE, self.path)
        original = self.path.read_bytes()
        with self.assertRaises(FileExistsError):
            write_chart(dict(SIMPLE, values=[8]), self.path)
        self.assertEqual(self.path.read_bytes(), original)

    def test_encoded_xml_and_aggregate_node_budgets(self):
        for count, label in ((25000, "甲"), (1, "&" * 850000)):
            spec = dict(title="超限", labels=[label] * count, values=[1] * count)
            with self.subTest(count=count), self.assertRaises(AppError) as caught:
                write_chart(spec, self.path)
            self.assertEqual(caught.exception.code, 2)
            self.assertFalse(self.path.exists())
        chart = dict(title="合并图", labels=[str(i) for i in range(13000)], values=[1] * 13000)
        write_chart(chart, self.path)
        self.assertEqual(len(read_series(self.path, 2)["labels"]), 13000)
        report = example("report")
        report["charts"] = [chart, chart]
        other = self.path.with_name("合并.spv")
        with self.assertRaisesRegex(ValueError, "XML 结构超限"):
            write_spv(report, other)
        self.assertFalse(other.exists())

    def test_bad_spec_creates_nothing(self):
        cases = [
            None,
            {},
            [],
            {"title": ""},
            {"labels": [], "values": []},
            {"labels": [" "]},
            {"labels": "甲"},
            {"labels": ["甲", "乙"]},
            {"labels": [None]},
            {"values": "2"},
            {"color": "red"},
            {"x_label": "a\x00"},
            {"y_label": "\ud800"},
            {"unknown": True},
        ]
        cases += [
            {"values": [v]} for v in (True, -1, 1e999, float("nan"), None, "3", 2**53 + 1, 10**400)
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                spec = SIMPLE | changes if isinstance(changes, dict) and changes else changes
                with self.assertRaises(AppError) as error:
                    write_chart(spec, self.path)
                self.assertEqual(error.exception.code, 2)
                self.assertFalse(self.path.exists())
