"""Notebook command parsing and execution through the existing backends."""

import math
import os
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bindings" / "python"))
from whales_union import Engine, Operation

from commands import normalize_expression, parse_command
from advanced_commands import parse_advanced_command
from notebook import Cell, encode
from plot import sample_plot, sample_plot_spec


class CommandTests(unittest.TestCase):
    def test_ordinary_input_uses_the_existing_path(self):
        for source in (" (x+1)^2 ", "sin(x)", "Sin[Pi/2]", "D + Plot", "Expand(x)"):
            with self.subTest(source=source):
                self.assertIsNone(parse_command(source))

    def test_calculation_request_fields(self):
        cases = (
            ("Expand[(x+1)^2]", Operation.EXPAND, "(x+1)^2", "x", "0", "1"),
            ("Factor[x^2-1]", Operation.FACTOR, "x^2-1", "x", "0", "1"),
            ("Factor[t^2-1,t]", Operation.FACTOR, "t^2-1", "t", "0", "1"),
            ("Solve[t^2=1,t]", Operation.SOLVE, "t^2=1", "t", "0", "1"),
            ("Solve[t^2==1,t]", Operation.SOLVE, "t^2=1", "t", "0", "1"),
            ("Solve[t^2==1,t, Reals ]", Operation.SOLVE, "t^2=1", "t", "0", "1"),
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

    def test_scalar_normalization_preserves_token_boundaries(self):
        cases = {
            "Sin[π/2]": "sin(pi/2)", "2x + x y": "2*x+x*y",
            "2Pi x + πx": "2*pi*x+pi*x", "2(x+1)(x-1)": "2*(x+1)*(x-1)",
            "alpha_1+xy+1e-3": "alpha_1+xy+1e-3",
            "Sin[Cos[x] + 2 x]": "sin(cos(x)+2*x)",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(normalize_expression(source), expected)
        for source in ("x[0]", "1.2.3", "foo(x)", "x=1", "{x,y}", "Sin[x,y]", "x\0", "__import__('os')"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                normalize_expression(source)

    def test_plain_and_styled_graphs_share_normalized_expressions(self):
        legacy = parse_command("Plot[2x + Sin[π x],{x,0,2π}]")
        self.assertEqual(legacy.text, "2*x+sin(pi*x)")
        line = sample_plot(legacy)
        np.testing.assert_allclose(line.y, 2*line.x + np.sin(np.pi*line.x))
        spec = parse_advanced_command('Plot[2t,{t,0,π},Axes->False,LineColor->"red"]')
        self.assertEqual(spec.expressions, ("2*t",))
        self.assertFalse(spec.style.axes)
        self.assertEqual(spec.style.line_color, "red")
        data = sample_plot_spec(spec)
        np.testing.assert_allclose(data.y, 2*data.x)
        self.assertEqual(data.axis_names[0], "t")
        surface = sample_plot_spec(parse_advanced_command(
            'Plot3D[2 u v,{u,0,1},{v,0,1},ColorMap->"plasma",ColorBar->True]'))
        np.testing.assert_allclose(surface.z, 2*surface.x*surface.y)
        self.assertEqual(surface.style.colormap, "plasma")
        self.assertTrue(surface.style.colorbar)
        self.assertIsNone(parse_advanced_command("Plot[x,{x,0,1}]"))
        for source in ('Plot[x,{x,0,1},ColorMap->"plasma"]',
                       'Plot3D[x*y,{x,0,1},{y,0,1},LineColor->"red"]',
                       "Plot[x,{x,0,1},Axes->False,Axes->True]"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse_advanced_command(source)

    def test_rejects_invalid_command_arguments(self):
        for domain in ("Complexes", "Integers", "Rationals", "reals", "Reals[1]", "1"):
            with self.subTest(domain=domain), self.assertRaisesRegex(ValueError, "Reals"):
                parse_command(f"Solve[x^2==1,x,{domain}]")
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
            "Solve[x===1,x]", "Solve[x==1==2,x]", "Solve[x==,x]",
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
        equal = parse_command("Solve[x^2==1,x]").evaluate(engine)
        self.assertEqual(equal.roots, ["-1", "1"])
        real = parse_command("Solve[x^2==1,x,Reals]").evaluate(engine)
        self.assertEqual(real, equal)
        empty = parse_command("Solve[x^2+1==0,x,Reals]").evaluate(engine)
        self.assertEqual(empty.status, "NO_REAL_ROOTS")
        normalized = engine.execute(Operation.NORMALIZE_CALCULUS, normalize_expression("Sin[π/2]"))
        self.assertEqual(normalized.expression, "1")
        derivative = parse_command("D[Sin[π x],x]").evaluate(engine)
        self.assertEqual(derivative.status, "OK", derivative.error)


if __name__ == "__main__":
    unittest.main()
