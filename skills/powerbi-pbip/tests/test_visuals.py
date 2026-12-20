import unittest

from scripts.pbip.visuals import filters_payload, make_projection, visual_json


INDEX = {
    ("T", "Year"): ("column", "int64"),
    ("T", "Price"): ("column", "double"),
    ("T", "Amount"): ("column", "decimal"),
    ("T", "Region"): ("column", "string"),
    ("T", "Total"): ("measure", None),
    ("T", "Calendar"): ("hierarchy", None),
}


def render(kind, **options):
    return visual_json({"name": "v1", "type": kind, **options}, 0, INDEX)


def projections(node, role="Values"):
    return node["visual"]["query"]["queryState"][role]["projections"]


class ProjectionTests(unittest.TestCase):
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
