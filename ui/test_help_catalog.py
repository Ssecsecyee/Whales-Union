"""Offline help search and executable notebook example checks."""

import os
import sys
import unittest
from pathlib import Path
from unicodedata import normalize

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bindings" / "python"))
from whales_union import Engine

from advanced_commands import GRAPH_COMMANDS
from commands import COMMAND_ARITIES, FUNCTION_ALIASES
from help_catalog import CommandHelp, search_commands
from notebook import Cell, Output
from plot import PlotData, PlotGroup
from session import NotebookSession


class HelpSearchTests(unittest.TestCase):
    def test_empty_query_returns_complete_catalog(self):
        catalog = search_commands("")
        self.assertIsInstance(catalog, tuple)
        self.assertEqual(search_commands(" \t\n"), catalog)
        indexed = {entry.name: entry for entry in catalog}
        self.assertEqual(len(indexed), len(catalog))
        self.assertEqual(set(indexed), set(COMMAND_ARITIES) | set(GRAPH_COMMANDS) | {
            "GraphicsRow", "Show", "Assignment", "Function definition", "%", "Out", "Part", "ReplaceAll",
            "Sin", "Cos", "Tan", "Sqrt", "Exp", "Log", "Abs", "ArcSin", "ArcCos", "ArcTan",
        })
        self.assertTrue(all(isinstance(entry, CommandHelp) and entry.signature
                            and entry.summary_en and entry.summary_ko and entry.example for entry in catalog))
        for alias, canonical in FUNCTION_ALIASES.items():
            with self.subTest(alias=alias):
                self.assertEqual(FUNCTION_ALIASES[search_commands(alias)[0].name.casefold()], canonical)

    def test_search_in_both_languages(self):
        for query, expected in (("  iNtEgRaTe  ", "Integrate"), ("integral", "Integrate"),
                                (normalize("NFD", "정적분"), "Integrate"), ("2d 그래프", "Plot"),
                                ("매개변수 나선", "ParametricPlot3D"), ("결과 참조", "Out"),
                                ("no-such-command", None)):
            with self.subTest(query=query):
                results = search_commands(query)
                self.assertEqual(results[0].name if results else None, expected)
        self.assertIn("Plot", {entry.name for entry in search_commands("plotlegends")})


@unittest.skipUnless(os.environ.get("WHALES_UNION_LIBRARY"), "Set WHALES_UNION_LIBRARY for native checks")
class HelpExampleTests(unittest.TestCase):
    def test_every_example_runs_through_notebook_session(self):
        engine = Engine()
        expressions = {
            "Expand": "1 + 2*x + x^2", "D": "cos(x)", "Integrate": "2",
            "Sin": "1", "Cos": "-1", "Tan": "1", "Sqrt": "3", "Exp": "1",
            "Log": "1", "ArcSin": "0", "ArcCos": "0", "ArcTan": "0",
            "Assignment": "5", "%": "25", "Out": "25",
            "Part": "-1", "ReplaceAll": "True",
        }
        plots = {name: kind for name, (kind, _, _) in GRAPH_COMMANDS.items()}
        plots["Abs"] = "plot2d"
        for entry in search_commands(""):
            with self.subTest(command=entry.name):
                session = NotebookSession(engine)
                if entry.name in ("%", "Out"):
                    self.assertEqual(session.evaluate(Cell(text="2+3")).expression, "5")
                output = session.evaluate(Cell(text=entry.example))
                if entry.name in plots:
                    self.assertIsInstance(output, PlotData)
                    self.assertEqual(output.plot_kind, plots[entry.name])
                    self.assertTrue(np.isfinite(output.y).all())
                    if entry.name == "Plot":
                        self.assertEqual(output.style.legends, "Automatic")
                        sin, cos = output.curves
                        np.testing.assert_allclose(sin, np.sin(output.x))
                        np.testing.assert_allclose(cos, np.cos(output.x))
                    elif entry.name == "Abs":
                        np.testing.assert_allclose(output.y, np.abs(output.x))
                    continue
                if entry.name == "GraphicsRow":
                    self.assertIsInstance(output, PlotGroup)
                    self.assertEqual(tuple(plot.plot_kind for plot in output.plots), ("plot2d", "density"))
                    self.assertEqual(len(session.history), 1)
                    continue
                if entry.name == "Show":
                    self.assertIsInstance(output, PlotData)
                    self.assertEqual(output.plot_kind, "plot2d")
                    self.assertEqual(len(output.layers), 1)
                    self.assertTrue(output.show_all)
                    continue
                self.assertIsInstance(output, Output)
                self.assertEqual(output.status, "OK", output.error)
                if entry.name == "Solve":
                    self.assertEqual(output.roots, ["-1", "1"])
                elif entry.name == "Factor":
                    self.assertEqual(session.evaluate(Cell(text=f"Expand[{output.expression}]")).expression,
                                     "-1 + x^2")
                elif entry.name == "Function definition":
                    self.assertEqual(session.evaluate(Cell(text="D[f[x],x]")).expression, "2*x")
                    graph = session.evaluate(Cell(text="Plot[Out[2],{x,0,1}]"))
                    self.assertIsInstance(graph, PlotData)
                    np.testing.assert_allclose(graph.y, 2*graph.x)
                else:
                    self.assertEqual(output.expression, expressions[entry.name])
                    if entry.name == "Assignment":
                        self.assertEqual(session.evaluate(Cell(text="a^2")).expression, "25")


if __name__ == "__main__":
    unittest.main()
