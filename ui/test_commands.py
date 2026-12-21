"""Notebook command parsing and execution through the existing backends."""

import math
import os
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bindings" / "python"))
from whales_union import Engine, Operation

from commands import parse_command
from notebook import Cell, encode
from plot import sample_plot


class CommandTests(unittest.TestCase):
    def test_ordinary_input_uses_the_existing_path(self):
        for source in (" (x+1)^2 ", "sin(x)", "D + Plot", "Expand(x)"):
            with self.subTest(source=source):
                self.assertIsNone(parse_command(source))

    def test_calculation_request_fields(self):
        cases = (
            ("Expand[(x+1)^2]", Operation.EXPAND, "(x+1)^2", "x", "0", "1"),
            ("Factor[x^2-1]", Operation.FACTOR, "x^2-1", "x", "0", "1"),
            ("Factor[t^2-1,t]", Operation.FACTOR, "t^2-1", "t", "0", "1"),
            ("Solve[t^2=1,t]", Operation.SOLVE, "t^2=1", "t", "0", "1"),
            (" D [ Exp[Sin (t)], t ] ", Operation.DIFFERENTIATE, "exp(sin(t))", "t", "0", "1"),
            ("Integrate[x, x]", Operation.INTEGRATE, "x", "x", "0", "1"),
            ("D[t_1^2,t_1]", Operation.DIFFERENTIATE, "t_1^2", "t_1", "0", "1"),
            ("Integrate[Sin[x],{x,0,Pi}]", Operation.DEFINITE_INTEGRAL, "sin(x)", "x", "0", "pi"),
            ("Integrate[1,{t,-Pi/2,Sqrt[2]}]", Operation.DEFINITE_INTEGRAL,
             "1", "t", "-pi/2", "sqrt(2)"),
        )
        for source, operation, text, variable, lower, upper in cases:
            with self.subTest(source=source):
                self.assertEqual(parse_command(source), Cell(
                    text=text, operation=operation.name, variable=variable, lower=lower, upper=upper,
                ))

    def test_plot_commands_sample_existing_grids(self):
        line = sample_plot(parse_command("Plot[Sin[x],{x,-Pi,Pi}]"))
        self.assertEqual(line.x.shape, (1201,))
        self.assertEqual(tuple(line.x[[0, -1]]), (-math.pi, math.pi))
        np.testing.assert_allclose(line.y, np.sin(line.x))

        line = sample_plot(parse_command("Plot[Cos[x],{x,-Pi/2,2*Pi}]"))
        self.assertEqual(tuple(line.x[[0, -1]]), (-math.pi / 2, 2 * math.pi))
        np.testing.assert_allclose(line.y, np.cos(line.x))

        surface = sample_plot(parse_command("Plot3D[Sin[x]*Cos[y],{x,-3,3},{y,-3,3}]"))
        self.assertEqual(surface.z.shape, (65, 65))
        np.testing.assert_allclose(surface.z, np.sin(surface.x) * np.cos(surface.y))

    def test_plot_axis_renaming_is_simultaneous_and_token_based(self):
        cell = parse_command("Plot3D[ArcTan[y]+2*x+1e-3,{y,-1,1},{x,0,2}]")
        self.assertEqual(cell.text, "atan(x)+2*y+1e-3")
        surface = sample_plot(cell)
        np.testing.assert_allclose(surface.z, np.arctan(surface.x) + 2 * surface.y + 1e-3)
        line = sample_plot(parse_command("Plot[Sin[time]+Pi,{time,-1,1}]"))
        np.testing.assert_allclose(line.y, np.sin(line.x) + math.pi)

    def test_transient_request_leaves_document_source_unchanged(self):
        source = Cell(text="Plot[Sin[x],{x,-Pi,Pi}]")
        original = encode([source])
        sample_plot(parse_command(source.text))
        self.assertEqual(encode([source]), original)

    def test_rejects_invalid_command_arguments(self):
        cases = (
            "Expand[]", "Expand[x, y]", "Expand[(x+1]]", "Expand[x] 2", "Expand[x];",
            "D[x]", "D[x,]", "D[x, 1]", "D[x, Sin]", "D[x, Pi]", "D[x, x, 2]",
            "D[Sin[x), x]", "D[Sin[x,y],x]", "D[Sin[],x]", "D[Unknown[x],x]", "D[x[0],x]", "D[x\0,x]",
            "Integrate[x,{x,0}]", "Integrate[x,{x,0,1,2}]", "Integrate[x,{x,0,}]",
            "Integrate[x,{x,0,1} extra]", "Plot[x,x]", "Plot[x,{x,2,1}]",
            "Plot[x,{x,nan,1}]", "Plot[x,{x,0,1e13}]", "Plot[x,{x,0,1e-15}]",
            "Plot[x,{x,0,x+1}]", "Plot[x,{x,0,1/0}]", "Plot[x,{x,0,Sqrt[-1]}]",
            "Plot[x,{x,0,__import__('os')}]",
            "Plot[x,{t,-1,1}]", "Plot[e,{e,0,1}]", "Plot3D[x,{x,0,1}]",
            "Plot3D[x,{x,0,1},{x,0,1}]", "Plot[x,{x,0,1},{y,0,1}]",
            "F[x_,y_]", "DensityPlot[x,{x,0,1},{y,0,1}]",
            "Factor[x,x,1]", "Factor[x,Pi]", "Solve[x]", "Solve[x=1,Sin]",
        )
        for source in cases:
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse_command(source)

    @unittest.skipUnless(os.environ.get("WHALES_UNION_LIBRARY"), "Set WHALES_UNION_LIBRARY for native checks")
    def test_calculation_commands_execute_with_native_engine(self):
        engine = Engine()
        cases = (
            ("Expand[(x+1)^2]", "1 + 2*x + x^2"),
            ("D[Sin[x],x]", "cos(x)"),
            ("D[t_1^2,t_1]", "2*t_1"),
            ("Integrate[Cos[x],x]", "sin(x)"),
            ("Integrate[Sin[x],{x,0,Pi}]", "2"),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                output = parse_command(source).evaluate(engine)
                self.assertEqual(output.status, "OK", output.error)
                self.assertEqual(output.expression, expected)

        for source, expected in (("Factor[x^2-1]", "-1 + x^2"),
                                 ("Factor[t^2-1,t]", "-1 + t^2")):
            factor = parse_command(source).evaluate(engine)
            self.assertEqual(factor.status, "OK", factor.error)
            expanded = engine.execute(Operation.EXPAND, factor.expression)
            self.assertEqual(expanded.expression, expected)
        solve = parse_command("Solve[t^2=1,t]").evaluate(engine)
        self.assertEqual(solve.status, "OK", solve.error)
        self.assertEqual(solve.roots, ["-1", "1"])
        invalid = parse_command("Solve[x^2==1,x]").evaluate(engine)
        self.assertNotEqual(invalid.status, "OK")
        self.assertTrue(invalid.error)


if __name__ == "__main__":
    unittest.main()
