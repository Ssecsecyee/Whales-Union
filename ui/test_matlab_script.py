"""MATLAB script conversion checks for the v0.4.0 interchange subset."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from matlab_script import encode_m, read_m
from notebook import Cell


class MatlabScriptTests(TestCase):
    def read(self, source):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "input.m"
            path.write_text(source, encoding="utf-8")
            return read_m(path)[0]

    def test_import_comments_assignments_and_two_graph_shapes(self):
        cells = self.read("% 메모\na = 2+3;\nfplot(@(x) a.*sin(x), [0 2*pi]);\n"
                          "fsurf(@(x,y) x.^2+y.^2, [-2 2 -1 1]);\n")
        self.assertEqual(cells[0], Cell(kind="text", text="메모"))
        self.assertEqual(cells[1].text, "a=(2+3)")
        self.assertEqual(cells[2].text, "Plot[(a*Sin[x]),{x,0,(2*Pi)}]")
        self.assertEqual(cells[3].text, "Plot3D[((x^2)+(y^2)),{x,(-2),2},{y,(-1),1}]")
        self.assertTrue(all(cell.output is None and not cell.plot_ready for cell in cells))

    def test_export_vectorizes_anonymous_functions(self):
        cells = [Cell(kind="text", text="한글\n설명"), Cell(text="a=2"),
                 Cell(text="Plot[a*Sin[x],{x,0,2*Pi}]"),
                 Cell(text="Plot3D[x^2+y^2,{x,-2,2},{y,-1,1}]")]
        exported = encode_m(cells).decode()
        self.assertIn("fplot(@(x) (a.*sin(x)), [0,(2*pi)]);", exported)
        self.assertIn("fsurf(@(x,y) ((x.^2)+(y.^2)), [(-2),2,(-1),1]);", exported)
        self.assertEqual([cell.text for cell in self.read(exported)[:2]], ["한글", "설명"])
        self.assertTrue(self.read(exported)[-1].text.startswith("Plot3D["))

    def test_rejects_unsupported_source_without_running_or_partial_conversion(self):
        for source in ('a=2;\nsystem("echo invalid");', "a=2;\nif a > 2\nx=1;\nend",
                       "a=2;\nA=[1 2; 3 4];", "a=2;\nx=1; y=2;", "a=2;\n%{"):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "2줄"):
                self.read(source)
        with self.assertRaisesRegex(ValueError, "셀 2"):
            encode_m([Cell(text="x=1"), Cell(text="D[x^2,x]")])
