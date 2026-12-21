"""Integration tests for the public stdlib Python bridge and native kernel."""

from dataclasses import FrozenInstanceError
from concurrent.futures import ThreadPoolExecutor
import gc
from pathlib import Path
import sys
import tempfile
import unittest

# CTest runs from the build tree. Import the matching checkout's bridge.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bindings" / "python"))
from whales_union import Engine, Operation, Result, Status, Step


def compact(text: str) -> str:
    return "".join(text.split())


class KernelApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine(cls.library_path)

    def assert_success(self, result, expected, status=Status.OK):
        self.assertIsInstance(result, Result)
        self.assertIs(result.status, status)
        self.assertTrue(result.ok)
        self.assertEqual(compact(result.expression), compact(expected))
        self.assertEqual(result.error, "")
        self.assertIsInstance(result.steps, tuple)
        self.assertIsInstance(result.conditions, tuple)
        self.assertIsInstance(result.roots, tuple)
        for step in result.steps:
            self.assertIsInstance(step, Step)
            self.assertTrue(step.rule_id)
            self.assertTrue(step.before)
            self.assertTrue(step.after)
            self.assertIsInstance(step.variable, str)
        for text in result.conditions + result.roots:
            self.assertIsInstance(text, str)
            self.assertTrue(text)

    def assert_failure(self, result, status):
        self.assertIsInstance(result, Result)
        self.assertIs(result.status, status)
        self.assertFalse(result.ok)
        self.assertTrue(result.error)
        self.assertEqual(result.expression, "")
        self.assertEqual(result.steps, ())
        self.assertEqual(result.conditions, ())
        self.assertEqual(result.roots, ())
        self.assertEqual((result.primitive, result.lower_value, result.upper_value), ("", "", ""))

    def test_public_enums_and_ok_contract(self):
        self.assertEqual(
            {member.name: member.value for member in Operation},
            {
                "EXPAND": 1, "COLLECT": 2, "EXPAND_STEPS": 3, "FACTOR": 4,
                "SOLVE": 5, "NORMALIZE_CALCULUS": 6, "DIFFERENTIATE": 7,
                "DIFFERENTIATE_STEPS": 8, "INTEGRATE": 9, "DEFINITE_INTEGRAL": 10,
            },
        )
        self.assertEqual(
            {member.name: member.value for member in Status},
            {
                "OK": 0, "NO_REAL_ROOTS": 1, "ALL_REAL_NUMBERS": 2,
                "INVALID_REQUEST": 3, "ENGINE_ERROR": 4, "INTERNAL_ERROR": 5,
            },
        )
        for status in Status:
            with self.subTest(status=status):
                result = Result(status, "", "", (), (), (), "", "", "")
                self.assertEqual(result.ok, status.value in (0, 1, 2))

    def test_algebra_and_direct_calculus(self):
        cases = (
            (Operation.EXPAND, "(x+1)^2-x^2-2*x", "1", None, None),
            (Operation.COLLECT, "3*x*y+2*y*x", "5*x*y", "COLLECT_LIKE_TERMS", None),
            (Operation.EXPAND_STEPS, "(x+1)^2-(x^2+2*x+1)", "0", "EXPAND_EXPONENT", None),
            (Operation.FACTOR, "x^2+2*x+1", "(x+1)^2", "FACTOR_QUADRATIC", None),
            (Operation.NORMALIZE_CALCULUS, "sin(pi/2)+1", "2", None, None),
            (Operation.DIFFERENTIATE, "t^3", "3*t^2", None, "t"),
            (Operation.DIFFERENTIATE_STEPS, "t^2", "2*t", "DIFF_POWER", "t"),
            (Operation.INTEGRATE, "2*x", "x^2", "INT_SCALAR", "x"),
        )
        for operation, expression, expected, rule, variable in cases:
            with self.subTest(operation=operation):
                result = self.engine.execute(operation, expression, variable=variable)
                self.assert_success(result, expected)
                self.assertEqual(result.conditions, ())
                self.assertEqual(result.roots, ())
                self.assertEqual((result.primitive, result.lower_value, result.upper_value), ("", "", ""))
                if rule is None:
                    self.assertEqual(result.steps, ())
                else:
                    self.assertTrue(any(
                        step.rule_id == rule and step.variable == (variable or "")
                        for step in result.steps
                    ))

    def test_equation_statuses_and_roots(self):
        cases = (
            ("x^2=4", Status.OK, "x in {-2,2}", ("-2", "2")),
            ("x^2+1=0", Status.NO_REAL_ROOTS, "x in {}", ()),
            ("x+1=x+1", Status.ALL_REAL_NUMBERS, "x in R", ()),
        )
        for expression, status, expected, roots in cases:
            with self.subTest(status=status):
                result = self.engine.execute(Operation.SOLVE, expression)
                self.assert_success(result, expected, status)
                self.assertEqual(result.roots, roots)
                self.assertTrue(result.steps)
                self.assertEqual(result.expression, result.steps[-1].after)
                self.assertEqual(result.conditions, ())
                self.assertEqual((result.primitive, result.lower_value, result.upper_value), ("", "", ""))

    def test_conditions_and_calculus_step_mapping(self):
        normalized = self.engine.execute(Operation.NORMALIZE_CALCULUS, "x/x")
        self.assert_success(normalized, "1")
        self.assertIn("x!=0", tuple(map(compact, normalized.conditions)))
        self.assertEqual(normalized.steps, ())

        direct = self.engine.execute(Operation.DIFFERENTIATE, "log(abs(x))")
        self.assert_success(direct, "x^(-1)")
        self.assertIn("x!=0", tuple(map(compact, direct.conditions)))
        self.assertEqual(direct.steps, ())

        differentiated = self.engine.execute(Operation.DIFFERENTIATE_STEPS, "log(abs(t))", variable="t")
        self.assert_success(differentiated, "t^(-1)")
        self.assertIn("t!=0", tuple(map(compact, differentiated.conditions)))
        self.assertEqual(differentiated.steps[-1].rule_id, "DIFF_CHAIN")
        self.assertEqual(compact(differentiated.steps[-1].before), "log(abs(t))")
        self.assertEqual(compact(differentiated.steps[-1].after), compact(differentiated.expression))
        self.assertEqual(differentiated.steps[-1].variable, "t")

        integrated = self.engine.execute(Operation.INTEGRATE, "1/x")
        self.assert_success(integrated, "log(abs(x))")
        self.assertIn("x!=0", tuple(map(compact, integrated.conditions)))
        self.assertTrue(any(step.rule_id == "INT_RECIPROCAL" for step in integrated.steps))

    def test_definite_integral_and_bound_order(self):
        result = self.engine.execute(
            Operation.DEFINITE_INTEGRAL, "2*t", variable="t", lower="2", upper="0",
        )
        self.assert_success(result, "-4")
        self.assertEqual(compact(result.primitive), "t^2")
        self.assertEqual(result.lower_value, "4")
        self.assertEqual(result.upper_value, "0")
        self.assertEqual(result.steps[-1].rule_id, "INT_EVALUATE_BOUNDS")
        self.assertEqual(result.steps[-1].variable, "t")
        self.assertEqual(result.steps[-1].after, result.expression)
        self.assertEqual(result.roots, ())
        self.assertEqual(result.conditions, ())

    def test_native_invalid_requests_and_engine_errors(self):
        for kwargs in ({}, {"lower": "0"}, {"upper": "1"}):
            with self.subTest(kwargs=kwargs):
                self.assert_failure(
                    self.engine.execute(Operation.DEFINITE_INTEGRAL, "x", **kwargs),
                    Status.INVALID_REQUEST,
                )

        for operation, expression, kwargs in (
            (Operation.EXPAND, "1/0", {}),
            (Operation.SOLVE, "x=1=2", {}),
            (Operation.DIFFERENTIATE, "log(-1)", {}),
            (Operation.INTEGRATE, "exp(x^2)", {}),
            (Operation.DEFINITE_INTEGRAL, "1/x", {"lower": "-1", "upper": "1"}),
            (Operation.EXPAND, "한글", {}),
        ):
            with self.subTest(operation=operation, expression=expression):
                self.assert_failure(self.engine.execute(operation, expression, **kwargs), Status.ENGINE_ERROR)

    def test_invalid_python_arguments(self):
        with self.assertRaises(TypeError):
            self.engine.execute(1, "x")
        for expression in (None, 42, b"x"):
            with self.subTest(expression=expression), self.assertRaises(TypeError):
                self.engine.execute(Operation.EXPAND, expression)
        with self.assertRaises(ValueError):
            self.engine.execute(Operation.EXPAND, "x\0+1")
        for key in ("variable", "lower", "upper"):
            with self.subTest(key=key):
                with self.assertRaises(TypeError):
                    self.engine.execute(Operation.EXPAND, "x", **{key: 42})
                with self.assertRaises(ValueError):
                    self.engine.execute(Operation.EXPAND, "x", **{key: "x\0"})

    def test_unused_fields_and_default_variable(self):
        self.assert_success(
            self.engine.execute(
                Operation.EXPAND, "6*7", variable="not a variable",
                lower="invalid", upper="invalid",
            ),
            "42",
        )
        self.assert_success(self.engine.execute(Operation.DIFFERENTIATE, "x^2"), "2*x")

    def test_results_are_copied_and_immutable(self):
        engine = Engine(str(self.library_path))
        integral = engine.execute(Operation.INTEGRATE, "1/x")
        roots = engine.execute(Operation.SOLVE, "x^2=4")
        definite = engine.execute(Operation.DEFINITE_INTEGRAL, "2*x", lower="0", upper="2")
        self.assert_success(integral, "log(abs(x))")
        self.assert_success(roots, "x in {-2,2}")
        self.assert_success(definite, "4")
        saved_steps = integral.steps
        saved_conditions = integral.conditions
        saved_roots = roots.roots

        for _ in range(64):
            self.assert_success(engine.execute(Operation.EXPAND, "6*7"), "42")

        del engine
        gc.collect()
        self.assertEqual(integral.steps, saved_steps)
        self.assertEqual(integral.conditions, saved_conditions)
        self.assertEqual(roots.roots, saved_roots)
        self.assertEqual(saved_roots, ("-2", "2"))
        self.assertIn("x!=0", tuple(map(compact, saved_conditions)))
        self.assertEqual(saved_steps[-1].rule_id, "INT_RECIPROCAL")
        self.assertEqual(compact(saved_steps[-1].after), "log(abs(x))")
        self.assertEqual((compact(definite.primitive), definite.lower_value, definite.upper_value), ("x^2", "0", "4"))

        with self.assertRaises(FrozenInstanceError):
            integral.expression = "changed"
        with self.assertRaises(FrozenInstanceError):
            saved_steps[-1].after = "changed"

    def test_concurrent_calls(self):
        def calculate(coefficient):
            result = self.engine.execute(Operation.DIFFERENTIATE_STEPS, f"{coefficient}*x^2")
            return result, f"{2 * coefficient}*x"

        with ThreadPoolExecutor(max_workers=4) as pool:
            for result, expected in pool.map(calculate, range(1, 65)):
                self.assert_success(result, expected)

    def test_invalid_library_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            with self.assertRaises(FileNotFoundError):
                Engine(path / "missing_library")
            invalid = path / "invalid_library"
            invalid.write_text("not a native library", encoding="utf-8")
            with self.assertRaises(OSError):
                Engine(invalid)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python python_api_tests.py <built native library>")
    KernelApiTests.library_path = Path(sys.argv.pop(1)).resolve()
    unittest.main()
