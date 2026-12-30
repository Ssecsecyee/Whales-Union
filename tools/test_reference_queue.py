"""Regression checks for the offline WU-09 review queue."""

import json
import unittest
from unittest.mock import patch

import reference_queue as queue
from wolfram_reference import OPTION_PAGES, review_index


class ReferenceQueueTests(unittest.TestCase):
    def setUp(self):
        self.items = queue.inventory(queue.ROOT / "ui")
        self.records = json.loads(queue.LEDGER.read_text(encoding="utf-8"))

    def test_every_catalog_label_and_style_has_one_owner(self):
        labels = [label for row in review_index() for label in row["wu_catalog"]]
        keys = [key for scope in self.items.values() for key in scope]
        self.assertCountEqual([k for k in keys if k not in ("LINE_COLORS", "LEGEND_VALUES")],
                              labels + list(OPTION_PAGES))
        self.assertEqual(set(self.items["Out"]), {"%", "Out"})
        self.assertIn("LineWidth", self.items["PlotStyle"])
        self.assertEqual(self.items["PlotLegends"]["PlotLegends"][-1], ["plot2d"])

    def test_baseline_reuses_reviewed_scope_without_network(self):
        with patch("socket.socket") as socket:
            work = list(queue.plan(self.items, self.records, ["%", "Out", "Plot"]))
            socket.assert_not_called()
        self.assertEqual(work, [])

    def test_changed_option_applies_to_one_reference_even_with_multiple_aliases(self):
        self.items["PlotStyle"]["LineWidth"][-1].append("plot3d")
        tasks = list(queue.plan(self.items, self.records, ["PlotStyle", "PlotStyle.html"]))
        self.assertEqual([(t["symbol"], t["reason"]) for t in tasks], [("PlotStyle", "scope")])

    def test_duplicate_candidates_and_shared_pages(self):
        inputs = ["Out", "%", "Reduce", queue.BASE + "Reduce.html#examples",
                  "Reduce.html?view=all", "Solve", "SetDelayed", "Function definition"]
        tasks = list(queue.plan(self.items, self.records, inputs))
        self.assertEqual([(t["symbol"], t["reason"]) for t in tasks], [("Reduce", "new")])
        self.assertEqual(tasks[0]["scope"], {})

    def test_extension_of_a_reviewed_symbol_is_not_skipped_or_marked_as_supported(self):
        forms = [("D", "D[expr,x]"), ("D", "D[expr,{x,n},{y,m}]"), ("D", "D[expr,{x,n},{y,m}]")]
        work = list(queue.plan(self.items, self.records, forms=forms))
        self.assertEqual(len(work), 1)
        self.assertEqual(work[0]["forms"], ["D[expr,{x,n},{y,m}]"])
        self.assertEqual(work[0]["reason"], "form")
        self.records["D"]["extra_forms"] = work[0]["forms"]
        self.assertEqual(list(queue.plan(self.items, self.records, forms=forms)), [])
        self.assertEqual(self.items["D"], self.records["D"]["scope"])

    def test_changed_forms_versions_and_unreviewed_content(self):
        self.items["Out"]["%"] = ["%%", "%%+1"]
        self.items["NewMethod"] = {"NewMethod": ["NewMethod[x]", "NewMethod[1]"]}
        self.records["D"]["summary"] = ""
        del self.items["Cos"]
        tasks = queue.plan(self.items, self.records, changed=["Plot", "Plot"])
        self.assertEqual({t["symbol"]: t["reason"] for t in tasks}, {
            "Cos": "removed", "D": "incomplete", "NewMethod": "implemented",
            "Out": "scope", "Plot": "recheck",
        })
        versioned = list(queue.plan({"Out": self.items["Out"]}, {"Out": self.records["Out"]},
                                    version="11.3"))
        self.assertEqual(versioned[0]["reason"], "version")
        self.assertEqual(self.records["Out"]["version"], "current")

    def test_reject_unrelated_sources(self):
        for value in ("https://example.org/Solve.html", "../Solve", "Out[2]", "Plot/../D"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                queue.symbol(value)


if __name__ == "__main__":
    unittest.main()
