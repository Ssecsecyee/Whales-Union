"""Notebook-local session regression tests using the actual C ABI."""

import os
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bindings" / "python"))
from whales_union import Engine, Operation

from notebook import Cell, encode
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

    def test_identifier_boundaries_and_precedence(self):
        self.result("a=2+3", "5")
        self.result("ab=7", "7")
        self.result("a_1=9", "9")
        self.result("2a+ab+a_1", "26")
        self.result("ab-a", "2")
        self.result("a=-2/3", "-2/3")
        self.result("a^2", "4/9")
        self.assertNotEqual(self.evaluate("a ab").status, "OK")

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

    def test_history_indices_text_plot_error_and_snapshot(self):
        self.result("a=5", "5")
        self.result("a^2", "25")
        self.assertIsNone(self.evaluate("text", kind="text"))
        self.result("f(x)=x+1", "1 + x")
        self.evaluate("Plot[f[x],{x,0,1}]")
        self.assertNotEqual(self.evaluate("f[1,2]").status, "OK")
        self.result("%+1", "26")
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

    def test_history_preserves_symbolic_snapshot(self):
        self.result("x^2", "x^2")
        self.result("x=3", "3")
        self.result("Out[1]+1", "1 + x^2")
        self.result("x^2", "9")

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


if __name__ == "__main__":
    unittest.main()
