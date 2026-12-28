"""Regression coverage for the static Mathematica notebook interchange subset."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from notebook import Cell
from wolfram_notebook import encode_nb, read_nb


class NotebookInterchangeTests(TestCase):
    def read(self, data):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.nb"
            path.write_bytes(data)
            return read_nb(path)

    def test_imports_grouped_input_and_plain_text_without_evaluating(self):
        data = r'''
(* Wolfram Notebook File (* nested note *) *)
Notebook[{
  Cell[TextData[{"한글", " \"quoted\""}], "Section"],
  Cell[CellGroupData[{
    Cell[BoxData[RowBox[{"D","[",RowBox[{SuperscriptBox["x","3"],",","x"}],"]"}]], "Input"],
    Cell[BoxData[SuperscriptBox["x","2"]], "Output"]
  }, Open]],
  Cell[BoxData[DynamicBox[Run["anything"]]], "Input", InitializationCell->True],
  Cell[BoxData[RowBox[{FractionBox["1","2"],"\[InvisibleTimes]",SqrtBox["x"]}]], "Code"]
}, WindowSize->{800,600}, NotebookEventActions:>{"WindowOpen":>Run["anything"]}]
'''
        cells, skipped = self.read(data.encode())
        self.assertEqual([(cell.kind, cell.text) for cell in cells], [
            ("text", '한글 "quoted"'), ("math", "D[(x)^(3),x]"), ("math", "(1)/(2)*Sqrt[x]"),
        ])
        self.assertEqual(cells[1].mathematica_outputs, ["(x)^(2)"])
        self.assertEqual(skipped, 1)
        self.assertTrue(all(cell.output is None and not cell.plot_ready for cell in cells))

    def test_saved_output_stays_with_its_input_group(self):
        data = r'''Notebook[{
          Cell[BoxData["orphan"],"Output"],
          Cell[CellGroupData[{
            Cell[BoxData["UnavailableMethod[x]"],"Input"],
            Cell[BoxData[FractionBox["3","2"]],"Output"],
            Cell[BoxData[GraphicsBox[{}]],"Output"],
            Cell[TextData[{"확인 ","완료"}],"Output"],
            Cell[BoxData[DynamicBox[Run["ignored"]]],"Input"],
            Cell[BoxData["unassociated"],"Output"]
          },Closed]],
          Cell[BoxData["outside"],"Output"],
          Cell[BoxData["2+3"],"Input"],
          Cell[BoxData["5"],"Output"],
          Cell["separator","Text"],
          Cell[BoxData["unassociated"],"Output"]
        }]'''
        cells, skipped = self.read(data.encode())
        self.assertEqual([cell.mathematica_outputs for cell in cells],
                         [["(3)/(2)", "확인 완료"], ["5"], []])
        self.assertEqual(skipped, 6)
        self.assertFalse(any(cell.has_saved_result for cell in cells))

    def test_round_trips_source_and_exports_legacy_graph_as_explicit_input(self):
        texts = [
            Cell(kind="text", text='안녕\\\n"그래프"'),
            Cell(text='f[x_]:=x^3'),
            Cell(text='DensityPlot[Sin[x*y],{x,-1,1},{y,-1,1},ColorMap->"plasma"]'),
            Cell(kind="plot2d", text="sin(x)", lower="-2", upper="3"),
        ]
        data = encode_nb(texts)
        self.assertTrue(data.startswith(b"Notebook[{"))
        result, skipped = self.read(data)
        self.assertEqual(result[:3], texts[:3])
        self.assertEqual(result[3].text, "Plot[sin(x),{x,-2,3}]")
        self.assertEqual(skipped, 0)

    def test_utf16_and_malformed_documents(self):
        data = 'Notebook[{Cell["한글", "Text"]}]'.encode("utf-16")
        self.assertEqual(self.read(data)[0][0].text, "한글")
        for raw in (b"\xff", b"Notebook[{}", b'Notebook[{Cell["x","Output"]}]',
                    b'Notebook[{Cell["x","Input"]}]; Run["anything"]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.read(raw)
