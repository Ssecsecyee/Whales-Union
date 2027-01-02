"""Regression coverage for the static Mathematica notebook interchange subset."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from notebook import Cell
from wolfram_notebook import MAX_BYTES, ImportReport, MathematicaSizeLimit, encode_nb, read_nb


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
        cells, report = self.read(data.encode())
        self.assertEqual([(cell.kind, cell.text) for cell in cells], [
            ("text", '한글 "quoted"'), ("math", "D[(x)^(3),x]"), ("math", "(1)/(2)*Sqrt[x]"),
        ])
        self.assertEqual(cells[1].mathematica_outputs, ["(x)^(2)"])
        self.assertEqual(report, ImportReport(1, 1, 0))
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
        cells, report = self.read(data.encode())
        self.assertEqual([cell.mathematica_outputs for cell in cells],
                         [["(3)/(2)", "확인 완료"], ["5"], []])
        self.assertEqual(report, ImportReport(6, 8, 5))
        self.assertEqual([cell.mathematica_hidden_outputs for cell in cells], [1, 0, 0])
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
        result, report = self.read(data)
        self.assertEqual(result[:3], texts[:3])
        self.assertEqual(result[3].text, "Plot[sin(x),{x,-2,3}]")
        self.assertEqual(report, ImportReport(0, 0, 0))

    def test_editing_one_note_preserves_opaque_outputs_and_group_structure(self):
        source = ('(* raw *)\r\nNotebook[{Cell["old", "Text", CellID->4],\r\n'
                  'Cell[CellGroupData[{Cell[BoxData["f[x]"],"Input"],'
                  'Cell[BoxData[GraphicsBox[LineBox[{{0,0},{1,1}}]]],"Output"],'
                  'Cell[BoxData[DynamicBox[unavailable[x]]],"Output"]},Closed]],'
                  'Cell[BoxData[unrecognized[1]],"Custom"]},WindowSize->{500,300}]')
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "utf-16-be"):
            with self.subTest(encoding=encoding):
                bom = b"\xfe\xff" if encoding == "utf-16-be" else b""
                original = bom + source.encode(encoding)
                cells, report = self.read(original)
                self.assertEqual(encode_nb(cells, original=report.original), original)
                cells[0].text = '새 "설명"'
                expected = source.replace('"old"', '"새 \\"설명\\""')
                data = encode_nb(cells, original=report.original)
                self.assertEqual(data, bom + expected.encode(encoding))
                restored, stats = self.read(data)
                self.assertEqual(len(restored[1].mathematica_graphics), 1)
                self.assertEqual(stats.skipped_outputs, 1)
                self.assertFalse(restored[1].mathematica_stale)

    def test_updated_formula_marks_origin_output_stale_and_preserves_other_outputs(self):
        data = b'Notebook[{Cell[BoxData["1+1"],"Input"],Cell[BoxData["2"],"Output"],Cell["x","Input"],Cell["x","Output"]}]'
        cells, report = self.read(data)
        cells[0].text = "2+2"
        changed = encode_nb(cells, original=report.original)
        restored, _ = self.read(changed)
        self.assertEqual([cell.mathematica_stale for cell in restored], [True, False])
        self.assertEqual([cell.mathematica_outputs for cell in restored], [["2"], ["x"]])
        self.assertTrue(changed.endswith(b'Cell[BoxData["2"],"Output"],Cell["x","Input"],Cell["x","Output"]}]'))
        restored[0].text = "3+3"
        self.assertEqual(encode_nb(restored, original=changed).count(b"Previous output"), 1)

    def test_edited_structure_or_missing_source_refuses_lossy_export(self):
        cells, report = self.read(b'Notebook[{Cell["a","Input"],Cell["1","Output"],Cell["b","Input"]}]')
        for changed in (cells[::-1], cells[:1], cells + [Cell(text="x")], []):
            with self.assertRaises(ValueError):
                encode_nb(changed, original=report.original)
        with self.assertRaises(ValueError):
            encode_nb(cells)

    def test_source_splicing_refuses_protected_or_annotated_edits(self):
        cases = (
            (b'Notebook[{Cell[BoxData[RowBox[{"x",(* keep me *)"+","y"}]],"Input"]}]', "내부 주석"),
            (b'Notebook[{Cell[BoxData["x"],"Input",Editable -> False]}]', "편집 제한"),
            (b'Notebook[{Cell[BoxData["x"],"Input"]},Editable->False]', "편집 제한"),
            (b'Notebook[{Cell[CellGroupData[{Cell[BoxData["x"],"Input"]},Open],Editable->False]}]', "편집 제한"),
        )
        for source, error in cases:
            with self.subTest(source=source):
                cells, report = self.read(source)
                self.assertEqual(encode_nb(cells, original=report.original), source)
                cells[0].text = "z"
                with self.assertRaisesRegex(ValueError, error):
                    encode_nb(cells, original=report.original)

    def test_textdata_string_preserves_wrapper_and_mixed_format_edits_are_blocked(self):
        source = b'Notebook[{Cell[TextData["title"],"Text"],Cell[TextData[{"a",StyleBox["b",Bold]}],"Text"]}]'
        cells, report = self.read(source)
        cells[0].text = "changed"
        self.assertEqual(encode_nb(cells, original=report.original), source.replace(b'title', b'changed'))
        cells[1].text = "changed too"
        with self.assertRaisesRegex(ValueError, "wun"):
            encode_nb(cells, original=report.original)

    def test_reads_text_styles_and_inline_math_without_evaluating_boxes(self):
        data = b'''Notebook[{
          Cell[TextData["Plain"],"Text"],
          Cell[TextData[{"See ",StyleBox["this",Bold],
            ButtonBox[" link",ButtonFunction:>Run["ignored"]]," ",
            Cell[BoxData[FormBox[FractionBox["1","2"],TraditionalForm]]],
            DynamicBox[Run["ignored"]]}],"Text"]
        }]'''
        cells, report = self.read(data)
        self.assertEqual([cell.text for cell in cells], ["Plain", "See this link (1)/(2)[…]"])
        self.assertEqual(report, ImportReport(0, 0, 0))

    def test_reports_input_size_limit(self):
        size = MAX_BYTES + 100
        with self.assertRaises(MathematicaSizeLimit) as error:
            self.read(b" " * size)
        self.assertEqual(error.exception.size, size)
        self.assertEqual(error.exception.limit, MAX_BYTES)

    def test_static_line_graphics_preserve_order_without_importing_active_or_encoded_boxes(self):
        data = b'''Notebook[{
          Cell[BoxData["x"],"Input"],
          Cell[BoxData[GraphicsBox[{RGBColor[1,0,0],LineBox[{{0,0},{1.0`,2*^0}}]}]],"Output"],
          Cell[BoxData["5"],"Output"],
          Cell[BoxData[Graphics3DBox[LineBox[{{0,0,0},{1,2,3}}]]],"Output"],
          Cell[BoxData[GraphicsBox[LineBox[CompressedData["unread"]]]],"Output"],
          Cell[BoxData[GraphicsBox[{LineBox[{{0,0},{1,1}}],DynamicBox[Run["ignored"]]}]],"Output"]
        }]'''
        cells, report = self.read(data)
        (cell,) = cells
        self.assertEqual(report, ImportReport(2, 5, 2))
        self.assertEqual(cell.mathematica_outputs, ["5"])
        self.assertEqual(cell.mathematica_hidden_outputs, 2)
        planar, spatial = cell.mathematica_graphics
        self.assertEqual((planar.output_index, spatial.output_index), (0, 2))
        self.assertEqual(planar.lines, (((0, 0), (1, 2)),))
        self.assertEqual(spatial.lines, (((0, 0, 0), (1, 2, 3)),))
        self.assertFalse(cell.has_saved_result)

    def test_saved_multilines_keep_disconnected_paths_and_reject_invalid_geometry(self):
        data = b'''Notebook[{
          Cell["unknown[x]","Input"],
          Cell[BoxData[GraphicsBox[LineBox[{{{0,0},{1,1}},{{2,0},{3,1}}}]]],"Output"],
          Cell[BoxData[Graphics3DBox[Line3DBox[{{{0,0,0},{0,1,2}},{{3,0,1},{3,1,2}}}]]],"Output"],
          Cell[BoxData[GraphicsBox[LineBox[{{{0,1},{1,1}},{{2,3}}}]]],"Output"],
          Cell[BoxData[Graphics3DBox[Line3DBox[{{0,0,0},{1,2,DynamicBox[x]}}]]],"Output"],
          Cell[BoxData[GraphicsBox[Line3DBox[{{0,0},{1,1}}]]],"Output"]
        }]'''
        (cell,), report = self.read(data)
        self.assertEqual(report, ImportReport(3, 5, 3))
        planar, spatial = cell.mathematica_graphics
        self.assertEqual(planar.lines, (((0, 0), (1, 1)), ((2, 0), (3, 1))))
        self.assertEqual(spatial.lines, (((0, 0, 0), (0, 1, 2)), ((3, 0, 1), (3, 1, 2))))
        self.assertFalse(cell.has_saved_result)

    def test_static_multiline_respects_combined_point_and_line_budgets(self):
        from saved_graphic import MAX_SAVED_LINES, MAX_SAVED_POINTS

        for geometry in (",".join(["{{0,0},{1,1}}"] * (MAX_SAVED_LINES + 1)),
                         ",".join(["{" + ",".join(["{0,0}"] * (MAX_SAVED_POINTS // 2 + 1)) + "}"] * 2)):
            data = 'Notebook[{Cell["x","Input"],Cell[BoxData[GraphicsBox[LineBox[{' + geometry + '}]]],"Output"]}]'
            (cell,), report = self.read(data.encode())
            self.assertEqual(report.skipped_outputs, 1)
            self.assertFalse(cell.mathematica_graphics)

    def test_utf16_and_malformed_documents(self):
        data = 'Notebook[{Cell["한글", "Text"]}]'.encode("utf-16")
        self.assertEqual(self.read(data)[0][0].text, "한글")
        for raw in (b"\xff", b"Notebook[{}", b'Notebook[{Cell["x","Output"]}]',
                    b'Notebook[{Cell["x","Input"]}]; Run["anything"]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.read(raw)
