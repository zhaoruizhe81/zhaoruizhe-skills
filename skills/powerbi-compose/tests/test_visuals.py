import unittest

from scripts.pbip.visuals import filters_payload, make_projection, visual_json


INDEX = {
    ("T", "Year"): ("column", "int64"),
    ("T", "Price"): ("column", "double"),
    ("T", "Amount"): ("column", "decimal"),
    ("T", "Date"): ("column", "dateTime"),
    ("T", "Region"): ("column", "string"),
    ("T", "Total"): ("measure", None),
    ("T", "Calendar"): ("hierarchy", None),
}


def render(kind, **options):
    return visual_json({"name": "v1", "type": kind, **options}, 0, INDEX)


def projections(node, role="Values"):
    return node["visual"]["query"]["queryState"][role]["projections"]


class ProjectionTests(unittest.TestCase):
    def test_minimum_roles_distinguish_missing_values_from_disallowed_roles(self):
        for kind in ('card', 'card_new', 'table', 'matrix', 'slicer'):
            options = {'rows': 'T[Region]'} if kind == 'matrix' else {}
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, '必需角色 Values'):
                render(kind, **options)
        for kind in ('column_chart', 'bar', 'stacked_column', 'clusteredBarChart', 'line'):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, '缺少数值角色 Y'):
                render(kind, category='T[Year]')
        for kind in ('textbox', 'shape'):
            self.assertNotIn('query', render(kind)['visual'])

    def test_table_activates_every_value_including_aggregates_and_measures(self):
        for kind in ("table", "table_visual", "tableEx"):
            with self.subTest(kind=kind):
                items = projections(render(kind, values=["T[Region]", "T[Price]", "T[Total]"],
                                           values_qrefs=["Region", "Price", "Total"]))
                self.assertEqual([list(p["field"]) for p in items], [["Column"], ["Aggregation"], ["Measure"]])
                for item in items:
                    self.assertIs(item.get("active"), True)

    def test_other_values_roles_keep_aggregate_and_measure_defaults(self):
        for kind in ("matrix", "card", "card_new", "treemap"):
            for ref in ("T[Price]", "T[Total]"):
                with self.subTest(kind=kind, ref=ref):
                    self.assertNotIn("active", projections(render(kind, values=ref))[0])

    def test_none_disables_only_implicit_sum(self):
        for col in ("Year", "Price", "Amount"):
            with self.subTest(col=col):
                ref = f"T[{col}]"
                default = projections(render("table", values=ref))[0]
                self.assertEqual(default["field"]["Aggregation"]["Function"], 0)
                self.assertEqual(default["queryRef"], f"Sum(T.{col})")
                plain = projections(render("table", values=ref, agg="none"))[0]
                self.assertEqual(plain["field"]["Column"]["Property"], col)
                self.assertEqual(plain["queryRef"], f"T.{col}")

    def test_chart_aggregation_leaves_category_and_measure_intact(self):
        chart = render("line", category="T[Year]", y_field=["T[Price]", "T[Total]"], agg="avg")
        self.assertIn("Column", projections(chart, "Category")[0]["field"])
        price, total = projections(chart, "Y")
        self.assertEqual(price["queryRef"], "Avg(T.Price)")
        self.assertIn("Measure", total["field"])

    def test_numeric_slicer_is_a_plain_column(self):
        for node in (render("slicer", values="T[Year]"),
                     render("slicer_visual", field="T[Year]", agg="none", field_qrefs=["T.Year"])):
            item = projections(node)[0]
            self.assertEqual(item["field"], {"Column": {
                "Expression": {"SourceRef": {"Entity": "T"}}, "Property": "Year"}})
            self.assertEqual(item["queryRef"], "T.Year")

    def test_slicer_rejects_aggregation_and_non_columns(self):
        for options in ({"values": "T[Year]", "agg": "sum", "values_qrefs": ["T.Year"]},
                        {"field": "T[Region]", "agg": "count"},
                        {"field": "T[Year]", "agg": "bogus"},
                        {"values": ["T[Region]", "T[Total]"]}, {"values": "T[Calendar]"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                render("slicer", **options)

    def test_bad_bindings_raise_value_error(self):
        for kind, options in (("unknown", {}), ("card", {}), ("card", {"rows": "T[Year]"}),
                              ("table", {"values": "T[Price]", "agg": "bogus"}),
                              ("line", {"category": "T[Region]", "y_field": []}),
                              ("textbox", {"field": "T[Year]"})):
            with self.subTest(kind=kind, options=options), self.assertRaises(ValueError):
                render(kind, **options)
        for ref in (None, 42, "", "T[Year", "T[Year]]", "T[Missing]"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                make_projection(ref, None, True, INDEX)
        with self.assertRaises(ValueError):
            make_projection("T[Year]", "sum", False, INDEX)

    def test_qrefs_override_names_without_replacing_fields(self):
        node = render("matrix", columns=["T[Year]", "T[Region]"],
                      columns_qrefs=["Custom.Date.Year", "Alias.Area"], values="T[Total]")
        items = projections(node, "Columns")
        self.assertEqual([i["queryRef"] for i in items], ["Custom.Date.Year", "Alias.Area"])
        self.assertEqual([i["nativeQueryRef"] for i in items], ["Year", "Area"])
        self.assertEqual([i["field"]["Column"]["Property"] for i in items], ["Year", "Region"])

    def test_qrefs_require_one_nonblank_string_per_projection(self):
        for override in (None, "ab", [], ["a"], ["a", "b", "c"], ["a", ""],
                         ["a", "  "], ["a", None], ["a", 3]):
            with self.subTest(override=override), self.assertRaisesRegex(ValueError, "values_qrefs"):
                render("table", values=["T[Year]", "T[Region]"], values_qrefs=override)
        with self.assertRaisesRegex(ValueError, "columns_qrefs"):
            render("matrix", values="T[Total]", columns_qrefs=["T.Year"])

    def test_title_size_uses_numeric_literal(self):
        for node, expected in ((render("textbox", title="Title"), "20D"),
                               (render("card", title="Title", titleSize=13.5, values="T[Total]"), "13.5D")):
            props = node["visual"]["visualContainerObjects"]["title"][0]["properties"]
            self.assertEqual(props["fontSize"]["expr"]["Literal"]["Value"], expected)
            self.assertEqual(props["text"]["expr"]["Literal"]["Value"], "'Title'")


class FormattingTests(unittest.TestCase):
    def test_card_category_label_defaults_and_overrides(self):
        for opts, expected in (({}, "true"), ({"title": "Total"}, "false"),
                               ({"showCategoryLabel": False}, "false"),
                               ({"title": "Total", "showCategoryLabel": True}, "true")):
            with self.subTest(opts=opts):
                obj = render("card", values="T[Total]", **opts)["visual"]["objects"]
                show = obj["categoryLabels"][0]["properties"]["show"]
                self.assertEqual(show["expr"]["Literal"]["Value"], expected)
        with self.assertRaisesRegex(ValueError, "showCategoryLabel"):
            render("card", values="T[Total]", showCategoryLabel="false")

    def test_card_sizes_follow_available_space_and_explicit_options(self):
        title = "所选最新年份资产负债率"

        def sizes(w, h, **opts):
            vis = render("card", values="T[Total]", w=w, h=h, title=title, **opts)["visual"]
            props = vis["visualContainerObjects"]["title"][0]["properties"]
            self.assertEqual(props["text"]["expr"]["Literal"]["Value"], f"'{title}'")
            label = vis["objects"]["labels"][0]["properties"]
            return tuple(float(p["fontSize"]["expr"]["Literal"]["Value"][:-1]) for p in (props, label))

        wide_title, wide_value = sizes(380, 112)
        narrow_title, narrow_value = sizes(200, 105)
        self.assertLess(narrow_title, wide_title)
        self.assertLess(narrow_value, wide_value)
        self.assertLess(sizes(380, 80)[1], wide_value)
        self.assertLess(sizes(200, 105, titleSize=16)[1], narrow_value)
        self.assertEqual(sizes(200, 105, titleSize=13.5, fontSize=24.5), (13.5, 24.5))

    def test_card_formatting_is_scoped_to_classic_cards(self):
        self.assertNotIn("objects", render("card_new", values="T[Total]", title="Total")["visual"])
        for kind in ("table", "matrix"):
            obj = render(kind, values="T[Total]", fontSize=15)["visual"]["objects"]
            self.assertEqual(set(obj), {"values", "columnHeaders", "rowHeaders"})

    def test_textbox_color_is_independent_of_container_title(self):
        vis = render("textbox", text="Sales", color="#FFFFFF", title="Header", titleColor="#CCCCCC")["visual"]
        runs = vis["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"]
        self.assertEqual(runs[0]["textStyle"]["color"], "#FFFFFF")
        title = vis["visualContainerObjects"]["title"][0]["properties"]
        self.assertEqual(title["fontColor"]["solid"]["color"]["expr"]["Literal"]["Value"], "'#CCCCCC'")


class AxisTests(unittest.TestCase):
    @staticmethod
    def axes(kind, **options):
        visual = render(kind, **options)["visual"]
        return {axis: {key: value["expr"]["Literal"]["Value"]
                       for key, value in entries[0]["properties"].items()}
                for axis, entries in visual.get("objects", {}).items()}

    def test_year_range_and_value_format_use_pbir_axis_properties(self):
        for kind in ("line", "area_chart", "column", "clustered_column", "stacked_column",
                     "ribbon", "combo", "stackedcombo"):
            with self.subTest(kind=kind):
                axes = self.axes(kind, category="T[Year]", category_qrefs=["Custom.Name"],
                                 y_field=["T[Price]", "T[Total]"],
                                 xAxis={"type": "continuous", "start": 2006, "end": 2021,
                                        "showTitle": False, "fontSize": 10},
                                 yAxis={"start": 0, "end": 20.5, "showTitle": True, "fontSize": 9.5})
                self.assertEqual(axes, {
                    "categoryAxis": {"axisType": "'Scalar'", "start": "2006D", "end": "2021D",
                                     "showAxisTitle": "false", "fontSize": "10D"},
                    "valueAxis": {"start": "0D", "end": "20.5D", "showAxisTitle": "true", "fontSize": "9.5D"},
                })

    def test_auto_bounds_omit_literals_and_explicit_bounds_imply_continuous(self):
        for opts in ({}, {"xAxis": {}, "yAxis": {"start": None, "end": "auto"}}):
            self.assertNotIn("objects", render("line", category="T[Year]", y_field="T[Total]", **opts)["visual"])
        axes = self.axes("line", category="T[Date]", y_field="T[Total]",
                         xAxis={"type": "continuous", "start": "auto", "end": None},
                         yAxis={"type": "continuous", "start": -1.5})
        self.assertEqual(axes, {"categoryAxis": {"axisType": "'Scalar'"}, "valueAxis": {"start": "-1.5D"}})
        axes = self.axes("area", category="T[Amount]", y_field="T[Total]", xAxis={"end": 0})
        self.assertEqual(axes, {"categoryAxis": {"axisType": "'Scalar'", "end": "0D"}})

    def test_horizontal_bar_axes_follow_display_orientation(self):
        for kind in ("bar", "clustered_bar_chart", "stacked_bar"):
            with self.subTest(kind=kind):
                axes = self.axes(kind, category="T[Region]", value="T[Price]", xAxis={"start": 0},
                                 yAxis={"type": "categorical", "fontSize": 6})
                self.assertEqual(axes, {"valueAxis": {"start": "0D"},
                                        "categoryAxis": {"axisType": "'Categorical'", "fontSize": "6D"}})

    def test_axis_roles_and_aggregation_result_types(self):
        axes = self.axes("scatter", x_field="T[Price]", y_field="T[Total]",
                         xAxis={"start": 0}, yAxis={"end": 100})
        self.assertEqual(axes, {"categoryAxis": {"axisType": "'Scalar'", "start": "0D"},
                                "valueAxis": {"end": "100D"}})
        axes = self.axes("waterfall", category="T[Region]", y_field="T[Region]", agg="count",
                         xAxis={"type": "categorical", "showTitle": False}, yAxis={"fontSize": 45})
        self.assertEqual(axes, {"categoryAxis": {"showAxisTitle": "false"}, "valueAxis": {"fontSize": "45D"}})

    def test_reject_invalid_options_with_axis_name(self):
        for opts in (None, [], "continuous", {"type": None}, {"type": "log"}, {"showTitle": 0},
                     {"start": True}, {"end": "2020"}, {"start": float("nan")}, {"end": float("inf")},
                     {"start": 10**400}, {"start": 0, "end": 0}, {"start": 1, "end": -1},
                     {"type": "categorical", "start": 0}, {"fontSize": False}, {"fontSize": "10"},
                     {"fontSize": 5}, {"fontSize": 46}, {"fontSize": None}):
            with self.subTest(opts=opts), self.assertRaisesRegex(ValueError, "xAxis"):
                render("line", category="T[Year]", y_field="T[Total]", xAxis=opts)
        with self.assertRaisesRegex(ValueError, "yAxis.*showTtile"):
            render("line", y_field="T[Price]", yAxis={"showTtile": True})

    def test_reject_incompatible_fields_and_charts(self):
        for category in ("T[Region]", "T[Calendar]", "T[Total]", ["T[Year]", "T[Amount]"]):
            with self.subTest(category=category), self.assertRaisesRegex(ValueError, "xAxis"):
                render("line", category=category, y_field="T[Total]", xAxis={"type": "continuous"})
        for kind, opts in (("line", {"y_field": "T[Total]", "xAxis": {"showTitle": True}}),
                           ("line", {"category": "T[Year]", "yAxis": {"start": 0}}),
                           ("area", {"category": "T[Date]", "xAxis": {"end": 2021}}),
                           ("column", {"y_field": "T[Total]", "yAxis": {"type": "categorical"}}),
                           ("column", {"y_field": ["T[Total]", "T[Region]"], "yAxis": {"end": 100}}),
                           ("bar", {"category": "T[Region]", "yAxis": {"start": 0}}),
                           ("waterfall", {"category": "T[Year]", "xAxis": {"type": "continuous"}}),
                           ("scatter", {"x_field": "T[Region]", "xAxis": {"start": 0}}),
                           ("pie", {"category": "T[Region]", "xAxis": {"type": "categorical"}}),
                           ("card", {"values": "T[Total]", "yAxis": {"fontSize": 9}}),
                           ("textbox", {"xAxis": {}})):
            with self.subTest(kind=kind, opts=opts), self.assertRaisesRegex(ValueError, "[xy]Axis"):
                render(kind, **opts)


class FilterTests(unittest.TestCase):
    def test_literal_types_and_two_argument_api(self):
        filters = [{"field": "T[Region]", "values": [True, False, None, 0, 2.5, "O'Neil", "null"]}]
        payload = filters_payload(filters, "v1")
        node = render("table", values="T[Year]", filters=filters)
        self.assertEqual(node["filterConfig"]["filters"], payload)
        rows = payload[0]["filter"]["Where"][0]["Condition"]["In"]["Values"]
        self.assertEqual([row[0]["Literal"]["Value"] for row in rows],
                         ["true", "false", "null", "0L", "2.5D", "'O''Neil'", "'null'"])

    def test_indexed_filters_require_existing_columns(self):
        for ref in ("T[Missing]", "T[Total]", "T[Calendar]"):
            filters = [{"field": ref, "values": None}]
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                filters_payload(filters, "page", idx=INDEX)
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                render("card", values="T[Total]", filters=filters)
        with self.assertRaises(ValueError):
            filters_payload([{"field": "T[Year]", "values": 2026}], "page", idx={})
