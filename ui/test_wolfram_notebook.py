"""Regression coverage for the static Mathematica notebook interchange subset."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from notebook import Cell, encode, load
from saved_graphic import SavedGraphic, saved_graphic_plot
from wolfram_notebook import MAX_BYTES, MAX_DEPTH, ImportReport, MathematicaSizeLimit, encode_nb, read_nb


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

    def test_dynamic_output_only_displays_explicit_static_display(self):
        source = (
            b'Notebook[{Cell[BoxData["x"],"Input"],'
            b'Cell[BoxData[DynamicModuleBox[{t=0},InterpretationBox['
            b'GraphicsBox[LineBox[{{0,0},{1,1}}]],Dynamic[t]],Initialization:>Print[t]]],"Output"],'
            b'Cell[BoxData[DynamicModuleBox[{t=0},DynamicBox[GraphicsBox[LineBox[{{0,0},{1,1}}]],'
            b'ImageSizeCache->{100,100}]]],"Output"]}]'
        )
        cells, report = self.read(source)
        self.assertEqual((report.output_cells, report.skipped_outputs), (2, 1))
        graphic, = cells[0].mathematica_graphics
        self.assertTrue(graphic.static_snapshot)
        self.assertEqual(graphic.lines, (((0, 0), (1, 1)),))
        self.assertEqual(encode_nb(cells, original=report.original), source)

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

    def test_static_mesh_and_complex_vertices_are_local_and_survive_native_round_trip(self):
        # Current usage/details (2027-01-02): vertex i denotes point i, counting from 1.
        # https://reference.wolfram.com/language/ref/GraphicsComplex.html
        # https://reference.wolfram.com/language/ref/Polygon.html
        # https://reference.wolfram.com/language/ref/TagBox.html (Usage, display portion only)
        # https://reference.wolfram.com/language/ref/StyleBox.html (Usage, no custom interpretation)
        # Only static numeric previews. Actual front-end box encoding is not verified on 11.3.
        data = b'''Notebook[{
          Cell["unknown[x]","Input"],
          Cell[BoxData[Graphics3DBox[GraphicsComplex3DBox[
            {{0,0,0},{1,0,0},{0,1,1},{1,1,1}},{
            RGBColor[0,0,1],Opacity[0.5],EdgeForm[None],Specularity[GrayLevel[1],3],
            StyleBox[GraphicsGroup3DBox[TagBox[{Polygon3DBox[{{1,2,3},{2,4,3}}]},
                Annotation[#, "opaque"]&]],Lighting->None],
            Line3DBox[{2,3},VertexColors->None]}]]],"Output"],
          Cell[BoxData[Graphics3DBox[Polygon3DBox[{{0,0,0},{1,0,0},{1,1,1},{0,1,1}}]]],"Output"],
          Cell[BoxData[GraphicsBox[GraphicsComplexBox[{{1,2},{3,4}},LineBox[{2,1}]]]],"Output"]
        }]'''
        (cell,), report = self.read(data)
        self.assertEqual(report, ImportReport(0, 3, 0))
        mesh, surface, planar = cell.mathematica_graphics
        self.assertEqual(mesh.faces, ((0, 1, 2), (1, 3, 2)))
        self.assertEqual(mesh.lines, (((1, 0, 0), (0, 1, 1)),))
        self.assertEqual(surface.faces, ((0, 1, 2, 3),))
        self.assertEqual(planar.lines, (((3, 4), (1, 2)),))
        self.assertFalse(cell.has_saved_result)
        view = saved_graphic_plot(mesh)
        self.assertTrue(view.spatial)
        self.assertEqual(view.faces, mesh.faces)
        self.assertEqual(len(view.layers), 1)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "surfaces.wun"
            path.write_bytes(encode([cell]))
            self.assertEqual(load(path)[0].mathematica_graphics, cell.mathematica_graphics)

    def test_rejects_bad_face_coordinates_indices_and_active_primitives_atomically(self):
        for face in ("{0,2,3}", "{1,2,4}", "{1,1,2}", "{1,2}", "{1,2,3.0}",
                     "{{1,2,3},{2,3,Execute[x]}}", "{1,2,3,4,5,6,7,8,9}", "{}"):
            raw = ('Notebook[{Cell["x","Input"],Cell[BoxData[Graphics3DBox[GraphicsComplex3DBox['
                   '{{0,0,0},{1,0,0},{0,1,1}},{Line3DBox[{1,2}],Polygon3DBox[' + face + ']}]]],"Output"]}]')
            with self.subTest(face=face):
                (cell,), report = self.read(raw.encode())
                self.assertEqual(report.skipped_outputs, 1)
                self.assertFalse(cell.mathematica_graphics)

    def test_native_mesh_validates_point_types_legacy_lines_and_index_bounds(self):
        graph = {"dimension": 3, "lines": [], "vertices": [[0, 0, 0], [1, 0, 0], [1, 1, 1]],
                 "faces": [[0, 1, 2]], "output_index": 0}
        self.assertEqual(SavedGraphic.from_dict(graph).faces, ((0, 1, 2),))
        from saved_graphic import MAX_SAVED_FACES
        self.assertEqual(len(SavedGraphic.from_dict({**graph, "faces": [[0, 1, 2]] * MAX_SAVED_FACES}).faces),
                         MAX_SAVED_FACES)
        with self.assertRaises(ValueError):
            SavedGraphic.from_dict({**graph, "faces": [[0, 1, 2]] * (MAX_SAVED_FACES + 1)})
        for change in ({"dimension": 2}, {"faces": [[]]}, {"faces": [[0, True, 2]]}, {"faces": [[-1, 1, 2]]},
                       {"faces": [[0, 1, 3]]}, {"vertices": None}, {"faces": "123"},
                       {"vertices": [[0, 0, 0], [1, 0, 0], [1, 1, float("inf")]]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                SavedGraphic.from_dict({**graph, **change})
        old = SavedGraphic.from_dict({"dimension": 2, "lines": [[[0, 0], [1, 1]]], "output_index": 0})
        self.assertFalse(old.faces)

    def test_static_mesh_packed_real_points_and_integer_faces_draw_in_one_view(self):
        from base64 import b64encode
        from struct import pack
        from zlib import compress

        def packed(tag, shape, code, values):
            raw = tag + pack("<I", len(shape)) + pack("<" + "I" * len(shape), *shape)
            raw += pack("<" + code * len(values), *values)
            return 'CompressedData["1:' + b64encode(compress(raw)).decode("ascii") + '"]'

        points = packed(b"!boRe", (4, 3), "d", (0, 0, 0, 1, 0, 0, 0, 1, 1, 1, 1, 1))
        faces = packed(b"!boRn", (2, 3), "i", (1, 2, 3, 2, 4, 3))
        border = packed(b"!boRn", (4,), "i", (1, 2, 4, 3))
        expr = (f'GraphicsComplex3DBox[{points},{{Polygon3DBox[{faces}],'
                f'Line3DBox[{border},VertexColors->None]}}]')
        data = 'Notebook[{Cell["x","Input"],Cell[BoxData[Graphics3DBox[' + expr + ']],"Output"]}]'
        (cell,), report = self.read(data.encode())
        self.assertEqual(report.skipped_outputs, 0)
        mesh, = cell.mathematica_graphics
        self.assertEqual(len(mesh.vertices), 4)
        self.assertEqual(mesh.faces, ((0, 1, 2), (1, 3, 2)))
        self.assertEqual(mesh.lines[0][2], (1, 1, 1))

        # Render the actual Qt canvas, not just the expression model.
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from plot_widget import PlotWidget

        app = QApplication.instance() or QApplication([])
        plot = PlotWidget(saved_graphic_plot(mesh))
        try:
            plot.canvas.draw()
            self.assertEqual(len(plot.axes.collections), 1)
            self.assertEqual(len(plot.axes.lines), 1)
            self.assertEqual(plot.axes.name, "3d")
            self.assertEqual(len(plot.axes.collections[0].get_paths()), 2)
        finally:
            plot.close()
            plot.deleteLater()
            app.processEvents()

    def test_static_multiline_respects_combined_point_and_line_budgets(self):
        from saved_graphic import MAX_SAVED_LINES, MAX_SAVED_POINTS

        for geometry in (",".join(["{{0,0},{1,1}}"] * (MAX_SAVED_LINES + 1)),
                         ",".join(["{" + ",".join(["{0,0}"] * (MAX_SAVED_POINTS // 2 + 1)) + "}"] * 2)):
            data = 'Notebook[{Cell["x","Input"],Cell[BoxData[GraphicsBox[LineBox[{' + geometry + '}]]],"Output"]}]'
            (cell,), report = self.read(data.encode())
            self.assertEqual(report.skipped_outputs, 1)
            self.assertFalse(cell.mathematica_graphics)

    def test_deep_typeset_rows_are_preserved_with_a_bounded_delimiter_stack(self):
        # https://reference.wolfram.com/language/ref/RowBox.html (Details)
        def document(depth):
            # Notebook/List + Cell + BoxData contribute four levels.
            rows = (depth - 4) // 2
            prefix = b'RowBox[{' * rows
            suffix = b'}]' * rows
            if depth % 2:
                prefix += b'SqrtBox['
                suffix = b']' + suffix
            return b'Notebook[{Cell[BoxData[' + prefix + b'"x"' + suffix + b'],"Input"]}]'

        for depth in (68, MAX_DEPTH):
            with self.subTest(depth=depth):
                cells, report = self.read(document(depth))
                self.assertEqual([cell.text for cell in cells], ["x"])
                self.assertEqual(report.skipped_cells, 0)

        with self.assertRaises(ValueError):
            self.read(document(MAX_DEPTH + 1))

    def test_utf16_and_malformed_documents(self):
        data = 'Notebook[{Cell["한글", "Text"]}]'.encode("utf-16")
        self.assertEqual(self.read(data)[0][0].text, "한글")
        for raw in (b"\xff", b"Notebook[{}", b'Notebook[{Cell["x","Output"]}]',
                    b'Notebook[{Cell["x","Input"]}]; Run["anything"]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.read(raw)
