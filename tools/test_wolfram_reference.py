"""Synthetic inputs only. Run python -B -m unittest discover -s tools -p test_wolfram_reference.py."""

from contextlib import redirect_stderr, redirect_stdout
import ast
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import wolfram_reference as ref


class ReferenceTest(unittest.TestCase):
    def run_cli(self, *args):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            status = ref.main(args)
        return status, output.getvalue()

    def test_index_coverage(self):
        # Inspect static names only. Never import the notebook or evaluate user input.
        ui = Path(__file__).resolve().parents[1] / "ui"
        catalog = ast.parse((ui / "help_catalog.py").read_text(encoding="utf-8-sig"))
        names = [node.args[0].value for node in ast.walk(catalog)
                 if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "CommandHelp"]
        commands = ast.parse((ui / "advanced_commands.py").read_text(encoding="utf-8-sig"))
        options = next(node.value.keys for node in commands.body if isinstance(node, ast.Assign)
                       and getattr(node.targets[0], "id", None) == "_STYLE_OPTIONS")
        with patch("socket.socket") as socket:
            status, output = self.run_cli("--index")
            socket.assert_not_called()
        self.assertEqual(status, 0)
        pages = json.loads(output)
        self.assertCountEqual(names, [label for page in pages for label in page["wu_catalog"]])
        self.assertEqual({key.value for key in options}, set(ref.OPTION_PAGES))
        self.assertEqual(len(pages), len({page["url"] for page in pages}))
        for page in pages:
            self.assertEqual(page["reference_status"], "pending")
            self.assertFalse(page["mathematica_verified"])
            self.assertEqual(page["wu_support"], "unverified")
        by_name = {page["name"]: page for page in pages}
        self.assertEqual(by_name["Out"]["wu_catalog"], ["%", "Out"])
        self.assertEqual(by_name["Set"]["wu_catalog"], ["Assignment"])
        self.assertEqual(by_name["SetDelayed"]["wu_catalog"], ["Function definition"])
        self.assertEqual(by_name["GraphicsRow"]["wu_catalog"], ["GraphicsRow"])
        self.assertEqual(by_name["Show"]["wu_catalog"], ["Show"])
        self.assertEqual(ref.OPTION_PAGES["PlotStyle"], ("PlotStyle", "Directive", "AbsoluteThickness"))
        for option, targets in ref.OPTION_PAGES.items():
            for target in targets:
                field = "wu_options" if option == target else "related_wu_options"
                self.assertIn(option, by_name[target][field])
        for alias in ("%", "Assignment", "Function definition", "Grid", "Levels", "asin", "ln"):
            self.assertNotIn(alias, by_name)
        for symbol in ("Out", "GraphicsRow", "Set", "SetDelayed", "Part", "ReplaceAll"):
            result = ref.review(symbol, [symbol + "[x,y]"], "manual")
            self.assertEqual(result["url"], by_name[symbol]["url"])

    def test_index_rejects_inputs(self):
        for args in (("D", "--index"), ("--index", "--version", "14"),
                     ("--index", "--form", "D[f,x]"), ("--html", "local.html")):
            with self.assertRaises(SystemExit) as error:
                self.run_cli(*args)
            self.assertEqual(error.exception.code, 2)

    def test_local_html(self):
        html = """
            <p>D[example]</p><script>D[example]</script>
            <p class="code"><a href="https://invalid.example/">D</a>[<i>f</i>, x]</p>
            <code class="usage">D[g,{x,n}]</code>
            <code class="usage">D[h,{y,m}]</code>
            <p>description</p>
        """
        with tempfile.TemporaryDirectory() as folder, patch("socket.socket") as socket:
            path = Path(folder) / "input.html"
            path.write_text(html, encoding="utf-8")
            status, output = self.run_cli("D", "--html", str(path), "--version", "14.1")
            socket.assert_not_called()
        self.assertEqual(status, 0)
        result = json.loads(output)
        self.assertEqual(result["url"], "https://reference.wolfram.com/language/ref/D.html")
        self.assertEqual(result["reference_version"], "14.1")
        self.assertEqual(result["source"], "local_html")
        self.assertEqual(result["wu_support"], "unverified")
        self.assertFalse(result["mathematica_verified"])
        self.assertEqual([s["arguments"] for s in result["signatures"]],
                         [["symbol", "symbol"], ["symbol", ["symbol", "symbol"]]])
        for fragment in ("example", "description", "D[", "input.html"):
            self.assertNotIn(fragment, output)

    def test_manual(self):
        status, output = self.run_cli("D", "--form", "D[f,{{x,y,...}}]")
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(output)["signatures"][0]["arguments"],
                         ["symbol", [["symbol", "symbol", "ellipsis"]]])
        self.assertEqual(ref.structure("PlotStyle", "PlotStyle"), {"kind": "option"})
        self.assertEqual(ref.structure("Blue", "Blue"), {"kind": "constant"})
        for name in ref.NAMES - ref.OPTIONS - ref.CONSTANTS:
            self.assertEqual(ref.structure(name, f"{name}[u]")["arguments"], ["symbol"])

    def test_invalid_inputs(self):
        for name in ("../D", "D?x", "https://other.example/", "D.html", "d"):
            with self.assertRaises(ValueError):
                ref.reference_url(name)
        for form in ("Plot[x]", "D[x,]", "D[x,{x,n]", "D[x],x]", "D[x] prose", "D[" + "x"*300 + "]"):
            self.assertEqual(self.run_cli("D", "--form", form), (1, ""))
        self.assertEqual(self.run_cli("D", "--form", "D[x]", "--version", "unknown"), (1, ""))
        with self.assertRaises(ValueError):
            ref.review("D", ["D[x]"] * (ref.MAX_FORMS + 1), "manual")

    def test_html_failures(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.html"
            for data in (b"", b"\xff", b"<p>D[x]</p>", b'<code class="usage">D[x]',
                         b'<p class="code">D[<img>]</p>', b"x" * (ref.MAX_BYTES + 1)):
                path.write_bytes(data)
                self.assertEqual(self.run_cli("D", "--html", str(path)), (1, ""))
        self.assertEqual(self.run_cli("D", "--html", str(path)), (1, ""))


if __name__ == "__main__":
    unittest.main()
