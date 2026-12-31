"""Notebook-local session regression tests using the actual C ABI."""

import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bindings" / "python"))
from whales_union import Engine, Operation

from notebook import Cell, encode, load
from plot import PlotData, PlotGroup, PlotStyle
from session import HistoryEntry, NotebookSession


@unittest.skipUnless(os.environ.get("WHALES_UNION_LIBRARY"), "Set WHALES_UNION_LIBRARY for native checks")
class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine()

    def setUp(self):
        self.session = NotebookSession(self.engine)

    def evaluate(self, source, **fields):
        return self.session.evaluate(Cell(text=source, **fields))

    def result(self, source, expected, **fields):
        output = self.evaluate(source, **fields)
        self.assertEqual(output.status, "OK", output.error)
        self.assertEqual(output.expression, expected)
        return output

    def test_exact_variables_and_reassignment(self):
        self.result("a=5", "5")
        self.result("a^2", "25")
        self.result("a=a/3", "5/3")
        self.result("a^2", "25/9")
        self.result("b=a", "5/3")
        self.result("a=10", "10")
        self.result("b", "5/3")

    def test_solve_rules_can_be_selected_reused_and_verified(self):
        self.result("Solve[x^2==2,x,Reals]", "{{x->-sqrt(2)}, {x->sqrt(2)}}")
        self.result("x /. Out[1][[2]]", "sqrt(2)")
        self.result("(x^2 == 2) /. Out[1][[2]]", "True")
        self.result("ReplaceAll[x^2==3,Part[Out[1],-1]]", "False")
        self.result("s=Solve[t^2==4,t]", "{{t->-2}, {t->2}}")
        self.result("Part[s,1,1,2]+1", "-1")
        self.result("s[[2]][[1]][[2]]+3", "5")
        self.result("t^4 /. s", "{16, 16}")
        self.result("t^2 /. {t->3,t->4}", "9")
        for source in ("s[[0]]", "s[[3]]", "t /. s[[1,1,2]]", "Part[s,1.5]"):
            with self.subTest(source=source):
                self.assertEqual(self.evaluate(source).status, "INVALID_REQUEST")
        self.result("s=7", "7")
        self.result("s+1", "8")

    def test_solve_rule_lists_distinguish_empty_universal_and_multiple_roots(self):
        for source, status, display in (
            ("Solve[x^2==-1,x,Reals]", "NO_REAL_ROOTS", "{}"),
            ("Solve[x==x,x,Reals]", "ALL_REAL_NUMBERS", "{{}}"),
            ("Solve[(x-1)^2==0,x,Reals]", "OK", "{{x->1}, {x->1}}"),
        ):
            output = self.evaluate(source)
            self.assertEqual((output.status, output.expression), (status, display))
        self.assertEqual(self.evaluate("Out[1][[1]]").status, "INVALID_REQUEST")
        self.result("x /. Out[2][[1]]", "x")
        self.result("x /. Out[3][[-1]]", "1")
        self.result("Part[Solve[x^2==1,x],2,1,2]", "1")

    def test_higher_derivatives_preserve_domain_and_accept_zero(self):
        self.result("D[x^4,{x,3}]", "24*x")
        self.result("D[Sin[x],{x,4}]", "sin(x)")
        self.result("D[x^4,{x,0}]", "x^4")
        self.result("D[x,{x,12}]", "0")
        self.result("D[x^2,{x,1}]", "2*x")
        self.assertIn("x > 0", self.result("D[Log[x],{x,2}]", "-1/x^2").conditions)
        for source in ("D[x,{x,-1}]", "D[x,{x,13}]", "D[x,{x,2/3}]", "D[x,{x,y}]"):
            with self.subTest(source=source):
                self.assertEqual(self.evaluate(source).status, "INVALID_REQUEST")

    def test_solve_and_higher_derivative_source_replays_after_document_round_trip(self):
        cells = [Cell(text=source) for source in (
            "s=Solve[x^2==4,x]", "x /. s[[2]]", "D[x^4,{x,3}]", "(x^2==4) /. Out[1][[2]]",
        )]
        for cell in cells:
            cell.output = self.session.evaluate(cell)
            self.assertEqual(cell.output.status, "OK", cell.output.error)
        expected = [cell.output.expression for cell in cells]
        with TemporaryDirectory() as directory:
            document = Path(directory) / "solve.wun"
            document.write_bytes(encode(cells))
            restored = load(document)
            self.assertEqual([cell.output.expression for cell in restored], expected)
            self.session.reset()
            self.assertEqual([self.session.evaluate(cell).expression for cell in restored], expected)

    def test_identifier_boundaries_and_precedence(self):
        self.result("a=2+3", "5")
        self.result("ab=7", "7")
        self.result("a_1=9", "9")
        self.result("2a+ab+a_1", "26")
        self.result("ab-a", "2")
        self.result("a=-2/3", "-2/3")
        self.result("a^2", "4/9")
        self.result("a ab", "-14/3")

    def test_function_definition_calculation_and_derivative(self):
        self.result("f(x)=x^2+3*x+2", "2 + 3*x + x^2")
        self.result("f(5)", "42")
        self.result("f[5]", "42")
        self.result("D[f[x],x]", "3 + 2*x")
        self.result("f[1+2]", "20")
        self.result("f[-2]", "0")
        self.result("f[f[0]]", "12")

    def test_parameters_are_lexical_and_globals_are_resolved_at_call(self):
        self.result("x=100", "100")
        self.result("a=3", "3")
        self.result("f(x)=x^2+a", "3 + x^2")
        self.result("f[2]", "7")
        self.result("a=7", "7")
        self.result("f[2]", "11")
        self.result("D[f[x],x]", "2*x")
        self.result("x", "100")
        self.result("g(t)=t+x", "100 + t")
        self.result("f[x]", "10007")
        self.result("D[g[x],x]", "1")

    def test_multiple_formals_and_simultaneous_substitution(self):
        self.result("f[x_,y_]:=x-2*y", "x - 2*y")
        self.result("f[3,4]", "-5")
        self.result("f[y,x]", "-2*x + y")
        self.result("g(t)=f[t,t+1]", "-2 - t")
        self.result("g[5]", "-7")

    def test_elementary_functions_and_domain_validation(self):
        self.result("g(t)=sin(t)", "sin(t)")
        self.result("g[Pi/2]", "1")
        self.result("D[g[t],t]", "cos(t)")
        self.result("r(t)=1/t", "t^(-1)")
        self.assertNotEqual(self.evaluate("r[0]").status, "OK")
        self.result("r[2]", "1/2")
        output = self.result("b=1/t", "t^(-1)")
        self.assertTrue(output.conditions)
        self.assertIsNone(self.session.history[-1].expression)

    def test_default_cells_evaluate_elementary_real_expressions(self):
        for source, expected in (
            ("Sin[Pi/2]", "1"), ("Cos[π]", "-1"), ("Sin[π/6]", "1/2"),
            ("Log[1]+Exp[0]", "1"), ("Sqrt[2]^2", "2"),
        ):
            with self.subTest(source=source):
                cell = Cell(text=source)
                before = encode([cell])
                output = self.session.evaluate(cell)
                self.assertEqual(output.status, "OK", output.error)
                self.assertEqual(output.expression, expected)
                self.assertEqual(encode([cell]), before)
        self.assertTrue(self.result("(x+1)^2", "1 + 2*x + x^2").steps)
        self.result("Sin[Pi/2]", "1")
        root = self.result("Sqrt[t]", "sqrt(t)")
        self.assertEqual(root.conditions, ["t > 0"])
        self.assertNotEqual(self.evaluate("1/t").status, "OK")
        reciprocal = self.result("1/t", "t^(-1)", operation=Operation.NORMALIZE_CALCULUS.name)
        self.assertEqual(reciprocal.conditions, ["t != 0"])
        self.assertIsNone(self.session.history[-1].expression)
        self.assertEqual(self.evaluate("%").status, "INVALID_REQUEST")
        self.result("Out[7]", "1")
        self.result("Sin[t]", "sin(t)", operation=Operation.NORMALIZE_CALCULUS.name)

    def test_pi_tokens_and_implicit_products_preserve_exact_semantics(self):
        self.result("D[Sin[π*x],x]", "pi*cos(x*pi)")
        self.result("Integrate[Cos[x],{x,0,π/2}]", "1")
        self.result("2π", "2*pi")
        self.result("(1+2)π", "3*pi")
        self.result("Sin[2π]", "0")
        self.result("2x+(x+1)x", "3*x + x^2")
        self.result("1/2x", "(1/2)*x")
        self.result("a=π/2", "(1/2)*pi")
        self.result("Sin[a]", "1")
        self.result("piano=5", "5")
        self.result("2piano+Sin[π/2]", "11")
        self.result("πx", "x*pi")
        self.result("piano π", "5*pi")
        self.result("2 3", "6")
        for source in ("2.5x", "1e-3", "1.2.3", "π=3", "foo(x)"):
            with self.subTest(source=source):
                self.assertNotEqual(self.evaluate(source).status, "OK")

    def test_multivariate_definitions_calls_and_history(self):
        self.result("a=5", "5")
        self.result("f[x_,y_]:=2x+3y+a", "5 + 2*x + 3*y")
        self.result("f[2,3]", "18")
        self.result("f[Out[1],%]", "69")
        self.result("f[Cos[π],Sin[π/2]]", "6")
        self.result("g[x_,y_]:=π*x+y", "y + x*pi")
        self.result("g[2,3]", "3 + 2*pi")
        self.result("a=7", "7")
        self.result("f[2,3]", "20")
        self.assertNotEqual(self.evaluate("f[x_,y_]:=Sin[x]+y").status, "OK")
        self.result("f[2,3]", "20")

    def test_elementary_errors_do_not_become_algebraic_symbols(self):
        self.result("a=7", "7")
        for source in ("Sin", "Out", "Sin[]", "Sin[1,2]", "Unknown[1]",
                       "Sqrt[-1]", "Log[-1]", "Tan[π/2]", "1/(t-t)",
                       "Sin[x]+y", "x^x", "0^0", "Expand[Sin[x]]"):
            with self.subTest(source=source):
                output = self.evaluate(source)
                self.assertNotEqual(output.status, "OK")
                self.assertEqual(self.session.history[-1], HistoryEntry("error"))
        self.assertEqual(self.evaluate("%").status, "INVALID_REQUEST")
        self.result("Out[1]", "7")
        self.assertNotEqual(self.evaluate("Sin[π/2]", operation=Operation.EXPAND.name).status, "OK")

    def test_graphs_normalize_products_and_pi_without_losing_scope(self):
        self.result("x=3", "3")
        self.result("a=2", "2")
        self.result("f[u_,v_]:=2u+3v+a", "2 + 2*u + 3*v")
        line = self.evaluate("Plot[2x+Sin[π*x],{x,-2π,2x}]")
        np.testing.assert_allclose(line.x[[0, -1]], [-2*np.pi, 6])
        np.testing.assert_allclose(line.y, 2*line.x + np.sin(np.pi*line.x))
        surface = self.evaluate("Plot3D[f[x,y]+2x+.5x,{x,-π,π},{y,0,Out[2]}]")
        np.testing.assert_allclose(surface.z, 4.5*surface.x + 3*surface.y + 2)
        curve = self.evaluate("ParametricPlot[{2t,Sin[π*t]},{t,0,2π}]")
        np.testing.assert_allclose(curve.x, 2*np.linspace(0, 2*np.pi, 1201))
        np.testing.assert_allclose(curve.y, np.sin(np.pi*curve.x/2))
        self.result("x", "3")
        self.assertEqual(self.session.history[-2], HistoryEntry("plot"))

    def test_p1a_equations_and_styled_basic_plots(self):
        self.result("a=1", "1")
        self.result("f[x_,y_]:=2 x+y", "2*x + y")
        for source, fields in (("Solve[x^2==1,x]", {}), ("Solve[x^2==a,x]", {}),
                               ("x^2==a", {"operation": Operation.SOLVE.name})):
            with self.subTest(source=source):
                solved = self.evaluate(source, **fields)
                self.assertEqual(solved.status, "OK", solved.error)
                self.assertEqual(solved.roots, ["-1", "1"])
        for source in ("Solve[x===1,x]", "Solve[x==1==2,x]", "Solve[x==,x]", "x==1"):
            with self.subTest(source=source):
                self.assertNotEqual(self.evaluate(source).status, "OK")
        line = self.evaluate("Plot[2x,{x,0,1}]")
        np.testing.assert_allclose(line.y, 2*line.x)
        axes_off = self.evaluate("Plot[Sin[x],{x,0,Pi},Axes->False]")
        self.assertFalse(axes_off.style.axes)
        np.testing.assert_allclose(axes_off.y, np.sin(axes_off.x))
        styled = Cell(text='Plot[Sin[x],{x,0,Pi},Axes->False,LineColor->"red"]')
        before = encode([styled])
        graph = self.session.evaluate(styled)
        self.assertEqual(graph.style, PlotStyle(axes=False, line_color="red"))
        np.testing.assert_allclose(graph.y, np.sin(graph.x))
        self.assertEqual(encode([styled]), before)
        surface = self.evaluate('Plot3D[f[u,v],{u,0,a},{v,0,2a},ColorMap->"plasma",ColorBar->True]')
        self.assertEqual(surface.axis_names, ("u", "v", "z"))
        self.assertEqual(surface.style, PlotStyle(colormap="plasma", colorbar=True))
        np.testing.assert_allclose(surface.z, 2*surface.x + surface.y)
        self.assertEqual(self.session.history[-1], HistoryEntry("plot"))

    def test_plot_commands_and_axes_shadow_globals(self):
        self.result("x=100", "100")
        self.result("a=3", "3")
        self.result("f(x)=x^2+a*x+2", "2 + 3*x + x^2")
        graph = self.evaluate("Plot[f[x],{x,-a,a}]")
        self.assertEqual(tuple(graph.x[[0, -1]]), (-3.0, 3.0))
        np.testing.assert_allclose(graph.y, graph.x**2 + 3*graph.x + 2)
        self.result("g(x,y)=x^2+y", "y + x^2")
        surface = self.evaluate("Plot3D[g[x,y],{y,-a,a},{x,-1,1}]")
        self.assertEqual(surface.z.shape, (65, 65))
        np.testing.assert_allclose(surface.z, surface.y**2 + surface.x)

    def test_legacy_plot_cell_and_numeric_bound(self):
        self.result("a=2/3", "2/3")
        self.result("f(x)=a*x", "(2/3)*x")
        graph = self.evaluate("f(x)+1e-3", kind="plot2d", lower="-a", upper="a")
        np.testing.assert_allclose(graph.y, (2/3)*graph.x + 1e-3)

    def test_multicurve_plot_resolves_functions_ranges_and_local_axis(self):
        self.result("t=2", "2")
        self.result("f(u)=u^2", "u^2")
        self.result("g(u)=2u", "2*u")
        for options in ("", ",PlotLegends->Automatic"):
            with self.subTest(options=options):
                source = Cell(text=f"Plot[{{f[t],g[t]+Out[1]}},{{t,-t,Out[1]}}{options}]")
                before = encode([source])
                plot = self.session.evaluate(source)
                self.assertEqual(plot.axis_names, ("t", "y", "z"))
                self.assertEqual(tuple(plot.x[[0, -1]]), (-2, 2))
                self.assertEqual(len(plot.curves), 2)
                np.testing.assert_allclose(plot.curves[0], plot.x**2)
                np.testing.assert_allclose(plot.curves[1], 2*plot.x + 2)
                self.assertEqual(plot.style.legends == "Automatic", bool(options))
                self.assertEqual(encode([source]), before)
        self.result("t", "2")

    def test_graph_group_samples_mixed_graphs_with_one_history_entry(self):
        self.result("a=2", "2")
        self.result("f(t)=a*t", "2*t")
        plots = ('{Plot[f[u],{u,0,Out[1]}],'
                 'Plot[{f[v],v^2},{v,0,Out[1]},Axes->False],'
                 'ParametricPlot3D[{Cos[t],Sin[t],f[t]},{t,0,a}]}')
        for source in (plots, f"GraphicsRow[{plots}]"):
            with self.subTest(source=source):
                cell = Cell(text=source)
                before = encode([cell])
                history = self.session.history
                group = self.session.evaluate(cell)
                self.assertIsInstance(group, PlotGroup)
                self.assertEqual(group.layout, "row")
                line, curves, helix = group.plots
                self.assertEqual(line.axis_names, ("u", "y", "z"))
                self.assertEqual(curves.axis_names, ("v", "y", "z"))
                self.assertFalse(curves.style.axes)
                np.testing.assert_allclose(line.y, 2*line.x)
                np.testing.assert_allclose(curves.curves[1], curves.x**2)
                np.testing.assert_allclose(helix.x, np.cos(helix.z/2))
                self.assertEqual(self.session.history, (*history, HistoryEntry("plot")))
                self.assertEqual(encode([cell]), before)
        self.assertEqual(self.evaluate("Out[3]").status, "INVALID_REQUEST")
        self.assertEqual(self.evaluate("%").status, "INVALID_REQUEST")
        self.result("Out[1]", "2")

    def test_graph_group_error_is_atomic_and_identifies_invalid_graph(self):
        self.result("a=2", "2")
        self.result("f(t)=a*t", "2*t")
        valid = "Plot[f[t],{t,0,a}]"
        for source, diagnostic in (
            (f"{{{valid},Plot[Out[3],{{x,0,1}}]}}", "2번째"),
            (f"{{{valid},a=99}}", "그래프 명령만"),
            (f"{{{valid},Expand[(a+1)^2]}}", "그래프 명령만"),
            (f"{{{valid},GraphicsRow[{{{valid},{valid}}}]}}", "그래프 명령만"),
            (f"{{{valid},Plot[a=99,{{t,0,1}}]}}", "2번째"),
            (f"{{{valid},Plot[1/0,{{x,0,1}}]}}", "2번째"),
            (f"{{{valid}}}", "2~"),
            ("GraphicsRow=3", "예약어"),
        ):
            with self.subTest(source=source):
                history = self.session.history
                output = self.evaluate(source)
                self.assertEqual(output.status, "INVALID_REQUEST", output.error)
                self.assertIn(diagnostic, output.error)
                self.assertEqual(self.session.history, (*history, HistoryEntry("error")))
        self.assertEqual(self.evaluate("%").status, "INVALID_REQUEST")
        self.result("Out[1]", "2")
        self.result("f[3]", "6")

    def test_spatial_lists_share_local_variables_and_compose_in_a_row(self):
        self.result("a=2", "2")
        self.result("t=7", "7")
        self.result("f(u)=u^2", "u^2")
        curves = "ParametricPlot3D[{{t,t,f[t]},{-t,t,a+t}},{t,0,a}]"
        surfaces = "Plot3D[{x+y,x-y},{x,-1,1},{y,-1,1}]"
        graph = self.evaluate(curves)
        self.assertEqual(len(graph.layers), 1)
        self.assertAlmostEqual(graph.x[-1], 2)
        np.testing.assert_allclose(graph.layers[0].x, -graph.x)
        np.testing.assert_allclose(graph.layers[0].z, 2 + graph.x)
        self.assertNotEqual(graph.style.line_color, graph.layers[0].style.line_color)
        self.assertEqual(self.session.history[-1], HistoryEntry("plot"))
        row = self.evaluate(f"GraphicsRow[{{Plot[t,{{t,0,1}}],Show[{surfaces},{curves},PlotRange->All]}}]")
        self.assertIsInstance(row, PlotGroup)
        combined = row.plots[1]
        self.assertEqual([layer.plot_kind for layer in combined.layers],
                         ["plot3d", "parametric3d", "parametric3d"])
        np.testing.assert_allclose(combined.layers[0].z, combined.x - combined.y)
        self.result("t", "7")

    def test_reject_malformed_3d_lists_and_excess_composite_layers(self):
        surface = "Plot3D[{x,y,x+y},{x,0,1},{y,0,1}]"
        extra = "Plot3D[x*y,{x,0,1},{y,0,1}]"
        self.assertEqual(len(self.evaluate(f"Show[{surface},{surface}]").layers), 5)
        for source in (
            "ParametricPlot3D[{{t,t,t},t},{t,0,1}]",
            "ParametricPlot3D[{{t,t},{t,t,t}},{t,0,1}]",
            "ParametricPlot3D[{{t,t,t},{t,t,1/0}},{t,0,1}]",
            "Plot3D[{x,y,x,y,x,y,x},{x,0,1},{y,0,1}]",
            "Plot3D[{x,y,unknown[x]},{x,0,1},{y,0,1}]",
            f"Show[{surface},{surface},{extra}]",
            f"GraphicsRow[{{Show[{surface},{surface}],{extra}}}]",
        ):
            with self.subTest(source=source):
                self.assertEqual(self.evaluate(source).status, "INVALID_REQUEST")
                self.assertEqual(self.session.history[-1], HistoryEntry("error"))

    def test_show_layers_graphs_of_the_same_dimension_in_one_evaluation(self):
        self.result("a=2", "2")
        line = "Plot[a*x,{x,0,1}]"
        surface = "Plot3D[x+y,{x,0,1},{y,0,1}]"
        curve = "ParametricPlot3D[{t,t,a*t},{t,0,1},PlotStyle->Red]"
        output = self.evaluate(f"Show[{{{surface},{curve}}}, PlotRange -> All]")
        self.assertIsInstance(output, PlotData)
        self.assertTrue(output.spatial and output.show_all)
        self.assertEqual(len(output.layers), 1)
        np.testing.assert_allclose(output.layers[0].z, 2 * output.layers[0].x)
        grouped = self.evaluate(f"GraphicsRow[{{{line},Show[{surface},{curve}]}}]")
        self.assertEqual(tuple(plot.spatial for plot in grouped.plots), (False, True))
        self.assertEqual(self.session.history[-2:], (HistoryEntry("plot"), HistoryEntry("plot")))
        self.assertEqual(self.evaluate(f"Show[{line},{surface}]").status, "INVALID_REQUEST")
        self.assertEqual(self.evaluate(f"Show[{line},PlotRange->Automatic]").status, "INVALID_REQUEST")
        self.assertEqual(self.evaluate("Show[Plot[x,{x,0,1}],Out[2]]").status, "INVALID_REQUEST")

    def test_parametric_plot_local_axis_and_literal_options(self):
        self.result("t=3", "3")
        self.result("blue=99", "99")
        self.result("True=0", "0")
        self.result("LineWidth=8", "8")
        self.result("f(q)=2q", "2*q")
        self.result("g(q)=q^2", "q^2")
        source = Cell(text=(
            'ParametricPlot[{f[t+1],g[t]},{t,0,t},LineColor->"blue",'
            'LineWidth->2.25,Axes->True,Grid->False]'
        ))
        before = encode([source])
        graph = self.session.evaluate(source)
        self.assertEqual(graph.plot_kind, "parametric2d")
        self.assertEqual(graph.style, PlotStyle(line_width=2.25, grid=False))
        parameter = np.linspace(0, 3, 1201)
        np.testing.assert_allclose(graph.x, 2*(parameter + 1))
        np.testing.assert_allclose(graph.y, parameter**2)
        self.assertEqual(encode([source]), before)
        self.assertEqual(self.session.history[-1], HistoryEntry("plot"))
        # The same native function syntax also works in the scalar plot.
        scalar_plot = self.evaluate("Plot[f[t],{t,0,t}]")
        np.testing.assert_allclose(scalar_plot.y, 2*scalar_plot.x)

    def test_parametric_plot_3d_nested_arguments_and_history_bounds(self):
        self.result("a=4", "4")
        self.result("f(x,y)=x+y", "x + y")
        self.result("g(t)=t^2", "t^2")
        graph = self.evaluate(
            'ParametricPlot3D[{f[t,1e-3],g[f[t,2]],Cos[t]},{t,-a/2,Out[1]},'
            'LineColor->"red",LineStyle->"dotted",LineWidth->.75]'
        )
        self.assertEqual(graph.plot_kind, "parametric3d")
        self.assertEqual(graph.style, PlotStyle(line_color="red", line_style="dotted", line_width=.75))
        parameter = np.linspace(-2, 4, 1201)
        np.testing.assert_allclose(graph.x, parameter + 1e-3)
        np.testing.assert_allclose(graph.y, (parameter + 2)**2)
        np.testing.assert_allclose(graph.z, np.cos(parameter))
        self.assertEqual(self.session.history[-1], HistoryEntry("plot"))
        self.assertEqual(self.evaluate("%").status, "INVALID_REQUEST")
        self.result("Out[1]", "4")
        self.assertNotEqual(self.evaluate("Out[4]").status, "OK")

    def test_density_and_contour_axes_bounds_functions_and_options(self):
        self.result("u=2", "2")
        self.result("v=3", "3")
        self.result("a=5", "5")
        self.result("f(x,y)=a*x+y^2", "5*x + y^2")
        for command, kind, options, style in (
            ("DensityPlot", "density", 'ColorMap->"plasma",ColorBar->True,Axes->False',
             PlotStyle(colormap="plasma", colorbar=True, axes=False)),
            ("ContourPlot", "contour", 'ColorMap->"magma",Levels->16,LineStyle->"dashed",LineWidth->2.5',
             PlotStyle(colormap="magma", levels=16, line_style="dashed", line_width=2.5)),
        ):
            with self.subTest(command=command):
                graph = self.evaluate(f"{command}[f[u,v],{{v,-v,v}},{{u,0,u}},{options}]")
                self.assertEqual(graph.plot_kind, kind)
                self.assertEqual(graph.axis_names, ("v", "u", "z"))
                self.assertEqual(graph.style, style)
                self.assertEqual(graph.z.shape, (65, 65))
                self.assertEqual((graph.x.min(), graph.x.max()), (-3, 3))
                self.assertEqual((graph.y.min(), graph.y.max()), (0, 2))
                np.testing.assert_allclose(graph.z, 5*graph.y + graph.x**2)
                self.assertEqual(self.session.history[-1], HistoryEntry("plot"))

    def test_advanced_graph_failures_are_logged_and_recoverable(self):
        self.result("a=2", "2")
        self.result("f(x)=x^2", "x^2")
        invalid = (
            "ParametricPlot[f[t],{t,0,a}]", "ParametricPlot[{f[t]},{t,0,a}]",
            "ParametricPlot3D[{t,t},{t,0,a}]", "ParametricPlot[{f[t],t},{t,0,1/0}]",
            "ParametricPlot[{f[t],t},{t,0,t}]", "ParametricPlot[{t,f[t,a]},{t,0,a}]",
            "DensityPlot[f[x],{x,0,a},{x,0,a}]", "DensityPlot[f[x],{x,0,a}]",
            "ContourPlot[x+y,{x,0,a},{y,0,a},Levels->a]",
            'ParametricPlot[{t,t},{t,0,a},LineColor->"unknown"]',
            "ContourPlot[x+y,{x,0,a},{y,0,a},Axes->True,Axes->False]",
            "DensityPlot[Sqrt[-1],{x,0,a},{y,0,a}]",
            "ParametricPlot[{t,__import__('os')},{t,0,a}]", "ListPlot[{a,1}]",
            "ParametricPlot=2", "ContourPlot(x)=x",
        )
        for source in invalid:
            with self.subTest(source=source):
                output = self.evaluate(source)
                self.assertEqual(output.status, "INVALID_REQUEST", output.error)
                self.assertEqual(self.session.history[-1], HistoryEntry("error"))
        self.result("a", "2")
        graph = self.evaluate("ParametricPlot[{t,f[t]},{t,0,a}]")
        np.testing.assert_allclose(graph.y, graph.x**2)

    def test_advanced_graph_ordered_replay_preserves_source_and_samples(self):
        inputs = [Cell(text=text) for text in (
            "a=2", "f(t)=a*t", "ParametricPlot[{t,f[t]},{t,0,a}]",
            "a=3", "ContourPlot[f[x]+y,{x,0,a},{y,0,Out[1]},Levels->8]",
        )]
        before = encode(inputs)
        first = [self.session.evaluate(cell) for cell in inputs]
        history = self.session.history
        self.session.reset()
        replay = [self.session.evaluate(cell) for cell in inputs]
        self.assertEqual(self.session.history, history)
        self.assertEqual(encode(inputs), before)
        for index in (2, 4):
            self.assertEqual(replay[index].plot_kind, first[index].plot_kind)
            self.assertEqual(replay[index].style, first[index].style)
            np.testing.assert_array_equal(replay[index].x, first[index].x)
            np.testing.assert_array_equal(replay[index].y, first[index].y)
        np.testing.assert_array_equal(replay[4].z, first[4].z)

    def test_history_indices_text_plot_error_and_snapshot(self):
        self.result("a=5", "5")
        self.result("a^2", "25")
        self.assertIsNone(self.evaluate("text", kind="text"))
        self.result("f(x)=x+1", "1 + x")
        self.evaluate("Plot[f[x],{x,0,1}]")
        self.assertNotEqual(self.evaluate("f[1,2]").status, "OK")
        self.result("Out[2]+1", "26")
        self.result("a=100", "100")
        self.result("Out[2]", "25")
        self.assertEqual(self.session.history[:6], (
            HistoryEntry("math", "5"), HistoryEntry("math", "25"),
            HistoryEntry("function"), HistoryEntry("plot"), HistoryEntry("error"),
            HistoryEntry("math", "26"),
        ))
        for index in (0, 3, 4, 5, 999):
            with self.subTest(index=index):
                self.assertNotEqual(self.evaluate(f"Out[{index}]").status, "OK")

    def test_previous_output_never_skips_an_unusable_attempt(self):
        for source, reason in (
            ("Plot[x,{x,0,1}]", "그래프"),
            ("{Plot[x,{x,0,1}],Plot[2x,{x,0,1}]}", "그래프"),
            ("f[x_]:=x+1", "함수 정의"),
            ("1/0", "실패"),
            ("Sqrt[t]", "조건"),
            ("Solve[x^2=1,x]", "해집합"),
            ("Solve[x^2=-1,x]", "해집합"),
        ):
            with self.subTest(source=source):
                self.session.reset()
                self.result("a=5", "5")
                self.evaluate(source)
                self.assertIsNone(self.evaluate("note", kind="text"))
                for reference in ("%", "Out[-2]", "Out[2]"):
                    failure = self.evaluate(reference)
                    self.assertEqual(failure.status, "INVALID_REQUEST")
                    self.assertIn(reason, failure.error)
                    self.assertEqual(self.session.history[-1], HistoryEntry("error"))
                self.assertIn("실패", self.evaluate("%").error)
                self.result("Out[1]", "5")
                self.result("%+1", "6")

    def test_relative_indices_count_attempts_before_the_current_cell(self):
        self.result("a=5", "5")
        self.result("a=7", "7")
        self.result("Out[-2]+Out[-1]+%", "19")
        self.result("Out[-3]", "5")
        self.result("a=Out[-2]", "19")
        self.assertEqual(self.evaluate("a=Out[-6]").status, "INVALID_REQUEST")
        self.assertEqual(self.evaluate("Out[-1]").status, "INVALID_REQUEST")
        self.result("a", "19")
        for invalid in ("Out[0]", "Out[-0]", "Out[-999]", "Out[-1.0]", "Out[-1+2]",
                        "Out[--1]", "Out[+1]", "Out[-1234567890123]", "Out(-1)"):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.evaluate(invalid).status, "INVALID_REQUEST")
        self.session.reset()
        self.assertEqual(self.evaluate("Out[-1]").status, "INVALID_REQUEST")
        self.result("5", "5")
        self.result("Out[-1]", "5")

    def test_relative_replay_preserves_failed_attempts_and_scalar_snapshots(self):
        inputs = [Cell(text=source) for source in (
            "a=2", "a^2", "a=1/0", "%", "a+Out[-3]", "Plot[Out[-1]*x,{x,0,1}]", "%",
        )]
        for _ in range(2):
            self.session.reset()
            results = [self.session.evaluate(cell) for cell in inputs]
            self.assertEqual(results[3].status, "INVALID_REQUEST")
            self.assertEqual(results[4].expression, "6")
            np.testing.assert_allclose(results[5].y, 6*results[5].x)
            self.assertEqual(results[6].status, "INVALID_REQUEST")
            self.assertEqual(self.session.history, (
                HistoryEntry("math", "2"), HistoryEntry("math", "4"),
                HistoryEntry("error"), HistoryEntry("error"), HistoryEntry("math", "6"),
                HistoryEntry("plot"), HistoryEntry("error"),
            ))

    def test_history_preserves_symbolic_snapshot(self):
        self.result("x^2", "x^2")
        self.result("x=3", "3")
        self.result("Out[1]+1", "1 + x^2")
        self.result("x^2", "9")

    def test_saved_function_derivative_and_result_plot_replay(self):
        cells = [Cell(text=source) for source in (
            "f[x_]:=x^3", "D[f[x],x]", "Plot[Out[2],{x,-2,2}]", "f[4]",
        )]
        cells[0].output = self.session.evaluate(cells[0])
        self.assertEqual(cells[0].output.status, "OK", cells[0].output.error)
        cells[1].output = self.session.evaluate(cells[1])
        self.assertEqual(cells[1].output.status, "OK", cells[1].output.error)
        self.assertEqual(cells[1].output.expression, "3*x^2")
        plot = self.session.evaluate(cells[2])
        self.assertIsInstance(plot, PlotData)
        self.assertEqual(tuple(plot.x[[0, -1]]), (-2, 2))
        np.testing.assert_allclose(plot.y, 3*plot.x**2)
        cells[2].plot_ready = True
        expected_history = (
            HistoryEntry("function"), HistoryEntry("math", "3*x^2"), HistoryEntry("plot"),
        )
        self.assertEqual(self.session.history, expected_history)

        with TemporaryDirectory() as directory:
            path = Path(directory) / "derivative-plot.wun"
            saved = encode(cells)
            path.write_bytes(saved)
            reopened = load(path)
            self.assertEqual(reopened, cells)
            self.assertFalse(reopened[-1].has_saved_result)

        fresh_session = NotebookSession(self.engine)
        self.assertEqual(fresh_session.history, ())
        for session in (fresh_session, self.session):
            with self.subTest(session=session):
                session.reset()
                restored = [session.evaluate(cell) for cell in reopened if cell.has_saved_result]
                self.assertEqual(restored[:2], [cell.output for cell in cells[:2]])
                np.testing.assert_array_equal(restored[2].x, plot.x)
                np.testing.assert_array_equal(restored[2].y, plot.y)
                self.assertEqual(session.history, expected_history)
                self.assertEqual(encode(reopened), saved)
                self.assertEqual(session.evaluate(reopened[-1]).expression, "64")

    def test_failed_reference_chain_is_explicit_and_session_local(self):
        self.result("f[x_]:=x^3", "x^3")
        self.result("D[f[x],x]", "3*x^2")
        isolated = NotebookSession(self.engine)
        for source in ("D[f[x],x]", "Plot[Out[2],{x,-2,2}]"):
            with self.subTest(source=source):
                failure = isolated.evaluate(Cell(text=source))
                self.assertEqual(failure.status, "INVALID_REQUEST")
                self.assertTrue(failure.error)
        self.assertEqual(isolated.history, (HistoryEntry("error"), HistoryEntry("error")))
        # The failed differentiation occupies precisely the attempted Out[2].
        isolated.reset()
        isolated.evaluate(Cell(text="f[x_]:=x^3"))
        failure = isolated.evaluate(Cell(text="D[f[x,x],x]"))
        self.assertEqual(failure.status, "INVALID_REQUEST")
        self.assertTrue(failure.error)
        failure = isolated.evaluate(Cell(text="Plot[Out[2],{x,-2,2}]"))
        self.assertEqual(failure.status, "INVALID_REQUEST")
        self.assertTrue(failure.error)
        self.assertEqual(isolated.history, (
            HistoryEntry("function"), HistoryEntry("error"), HistoryEntry("error"),
        ))
        self.assertEqual(isolated.evaluate(Cell(text="f[4]")).expression, "64")
        self.result("Out[2]", "3*x^2")

    def test_failed_definitions_leave_previous_value_and_function(self):
        self.result("a=5", "5")
        for source in ("a=1/0", "a=", "a==2", "a=2;3", "a=__import__(os)"):
            with self.subTest(source=source):
                self.assertNotEqual(self.evaluate(source).status, "OK")
                self.result("a", "5")
        self.result("f(x)=x+1", "1 + x")
        for source in ("f(x)=f[x]", "f(x)=1/0", "f(x,x)=x", "f(x)=g[x]", "f(x)=x+"):
            with self.subTest(source=source):
                self.assertNotEqual(self.evaluate(source).status, "OK")
                self.result("f[2]", "3")

    def test_indirect_cycles_and_excessive_nesting(self):
        self.result("f(x)=x+1", "1 + x")
        self.result("g(x)=f[x]+1", "2 + x")
        self.assertNotEqual(self.evaluate("f(x)=g[x]").status, "OK")
        self.result("g[2]", "4")
        self.assertNotEqual(self.evaluate("f["*40 + "1" + "]"*40).status, "OK")
        self.result("f[2]", "3")
        self.assertNotEqual(self.evaluate("b=b+1").status, "OK")
        self.result("a=b+1", "1 + b")
        self.assertNotEqual(self.evaluate("b=a+1").status, "OK")

    def test_reserved_names_and_bad_syntax(self):
        for source in (
            "Pi=3", "D=2", "sin=5", "Out=4", "f[x]:=x", "f()=1",
            "f(x)=x[1]", "f(x)=x* *x", "f(x)=x^", "Out[1,2]", "Out[1+2]", "%",
            "Plot[__import__(os),{x,0,1}]", "Plot[x,{x,0,1/0}]",
        ):
            with self.subTest(source=source):
                self.assertNotEqual(self.evaluate(source).status, "OK")

    def test_existing_operation_and_source_cell_are_preserved(self):
        self.result("a=4", "4")
        source = Cell(text="x^2=a", operation=Operation.SOLVE.name)
        before = encode([source])
        solved = self.session.evaluate(source)
        self.assertEqual(solved.status, "OK", solved.error)
        self.assertEqual(set(solved.roots), {"-2", "2"})
        self.assertEqual(encode([source]), before)
        self.assertIsNone(self.session.history[-1].expression)
        self.result("Integrate[a*x,{x,0,2}]", "8")
        self.result("a*x", "2*x^2", operation=Operation.INTEGRATE.name)

    def test_factor_and_solve_command_registry_and_variable_scope(self):
        self.result("a=4", "4")
        self.result("x=100", "100")
        self.result("t=200", "200")
        self.result("f(q)=q^2-a", "-4 + q^2")
        for source, expected in (("Factor[f[x]]", "-4 + x^2"),
                                 ("Factor[f[t],t]", "-4 + t^2")):
            with self.subTest(source=source):
                factor = self.evaluate(source)
                self.assertEqual(factor.status, "OK", factor.error)
                expanded = self.engine.execute(Operation.EXPAND, factor.expression)
                self.assertEqual(expanded.expression, expected)
        solved = self.evaluate("Solve[f[t]=0,t]")
        self.assertEqual(solved.status, "OK", solved.error)
        self.assertEqual(set(solved.roots), {"-2", "2"})
        self.assertIsNone(self.session.history[-1].expression)
        self.result("t", "200")
        for source in ("Factor[]", "Factor[x,x,1]", "Solve[x]", "Solve[x=1,Pi]",
                       "Factor=5", "Solve=5"):
            with self.subTest(source=source):
                self.assertNotEqual(self.evaluate(source).status, "OK")

    def test_independent_session_reset_and_replay(self):
        inputs = [Cell(text=source) for source in ("a=5", "f(x)=a*x", "f[2]", "%+1")]
        before = encode(inputs)
        first = [self.session.evaluate(cell) for cell in inputs]
        other = NotebookSession(self.engine)
        self.assertEqual(other.history, ())
        self.assertEqual(other.evaluate(Cell(text="a")).expression, "a")
        self.session.reset()
        self.assertEqual(self.session.history, ())
        self.assertEqual([self.session.evaluate(cell) for cell in inputs], first)
        self.assertEqual(encode(inputs), before)

    def test_native_engine_is_loaded_lazily_and_reused(self):
        loads = []

        def create_engine():
            loads.append(True)
            return self.engine

        session = NotebookSession(engine_factory=create_engine)
        self.assertIsNone(session.evaluate(Cell(kind="text", text="note")))
        plot = session.evaluate(Cell(text="ParametricPlot[{t,t^2},{t,0,1}]"))
        np.testing.assert_allclose(plot.y, plot.x**2)
        self.assertEqual(loads, [])
        self.assertEqual(session.evaluate(Cell(text="a=5")).expression, "5")
        session.reset()
        self.assertEqual(session.evaluate(Cell(text="a")).expression, "a")
        self.assertEqual(loads, [True])


if __name__ == "__main__":
    unittest.main()
