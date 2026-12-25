"""D7 sampler, notebook compatibility, and inline QtAgg interaction checks."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

from main import NotebookWindow
from locale_ui import tr
from notebook import Cell, load
from advanced_commands import parse_advanced_command, parse_graph_group
from commands import parse_command
from plot import MAX_CURVES, MAX_GROUP_PLOTS, PlotGroup, PlotSpec, sample_plot, sample_plot_spec


def graph(text, kind="plot2d", **fields):
    cell = Cell(kind=kind, text=text, lower="-2", upper="2")
    for name, value in fields.items():
        setattr(cell, name, value)
    return cell


class SamplerTests(unittest.TestCase):
    def test_multi_curve_plot_and_legacy_compatibility(self):
        spec = parse_advanced_command("Plot[{Sin[t],Cos[t]},{t,0,Pi},PlotLegends->Automatic]")
        self.assertEqual(spec.expressions, ("sin(t)", "cos(t)"))
        self.assertEqual(spec.style.legends, "Automatic")
        self.assertEqual(PlotSpec.from_dict(json.loads(json.dumps(spec.to_dict()))), spec)
        old_record = spec.to_dict()
        old_record["style"].pop("legends")
        self.assertEqual(PlotSpec.from_dict(old_record).style.legends, "None")
        data = sample_plot_spec(spec)
        self.assertEqual(data.axis_names, ("t", "y", "z"))
        self.assertEqual(data.x.shape, (1201,))
        self.assertEqual(len(data.curves), 2)
        self.assertIs(data.y, data.curves[0])
        self.assertIsNone(data.z)
        self.assertEqual(data.curve_labels, spec.expressions)
        for option in ("", ",PlotLegends->None"):
            with self.subTest(option=option):
                source = "Plot[{Sin[t],Cos[t]},{t,0,Pi}" + option + "]"
                hidden = sample_plot_spec(parse_advanced_command(source))
                self.assertEqual(hidden.curve_labels, ())
                self.assertEqual(len(hidden.curves), 2)
        np.testing.assert_allclose(data.curves[0], np.sin(data.x))
        np.testing.assert_allclose(data.curves[1], np.cos(data.x))
        plain = "Plot[Sin[x],{x,0,Pi}]"
        self.assertIsNone(parse_advanced_command(plain))
        legacy = sample_plot(parse_command(plain))
        self.assertEqual(legacy.curves, ())
        self.assertEqual(legacy.curve_labels, ())
        one = sample_plot_spec(parse_advanced_command("Plot[{Sin[x]},{x,0,Pi}]"))
        self.assertEqual(one.curves, ())
        np.testing.assert_allclose(one.y, legacy.y)
        single_legend = sample_plot_spec(parse_advanced_command(
            "Plot[Sin[x],{x,0,Pi},PlotLegends->Automatic]"))
        self.assertEqual(single_legend.curve_labels, ("sin(x)",))

    def test_independent_curve_domains_and_limits(self):
        data = sample_plot_spec(parse_advanced_command(
            "Plot[{Sqrt[x-1/10],Sqrt[-x-1/10],1/(x-0.041)},{x,-1,1}]"))
        a, b, pole = data.curves
        self.assertFalse(np.any(np.isfinite(a) & np.isfinite(b)))
        self.assertTrue(np.isfinite(a).any() and np.isfinite(b).any())
        index = np.searchsorted(data.x, 0.041)
        self.assertTrue(np.isnan(pole[index - 1:index + 1]).all())
        self.assertTrue(np.isfinite(a[data.x > .2]).all())
        mixed = sample_plot_spec(parse_advanced_command("Plot[{Sqrt[-1],x},{x,0,1}]"))
        self.assertTrue(np.isnan(mixed.curves[0]).all())
        np.testing.assert_array_equal(mixed.curves[1], mixed.x)
        valid = "Plot[{" + ",".join("x" for _ in range(MAX_CURVES)) + "},{x,0,1}]"
        self.assertEqual(len(sample_plot_spec(parse_advanced_command(valid)).curves), MAX_CURVES)
        for source in (
            "Plot[{" + ",".join("x" for _ in range(MAX_CURVES + 1)) + "},{x,0,1}]",
            "Plot[{},{x,0,1}]", "Plot[{x,y},{x,0,1}]",
            "Plot[{x,__import__('os')},{x,0,1}]", "Plot[{x,x},{x,0,1},PlotLegends->foo]",
        ):
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse_advanced_command(source)
        with self.assertRaises(ValueError):
            sample_plot_spec(parse_advanced_command("Plot[{Sqrt[-1],1/0},{x,0,1}]"))

    def test_graph_group_sources_and_limits(self):
        sources = ("DensityPlot[x*y,{x,-1,1},{y,-1,1}]",
                   "Plot[{Sin[t],Cos[t]},{t,0,Pi},PlotLegends->Automatic]",
                   "Plot3D[x*y,{x,0,1},{y,0,1}]")
        group = "{" + ", ".join(sources) + "}"
        self.assertEqual(parse_graph_group(group), sources)
        self.assertEqual(parse_graph_group("GraphicsRow[" + group + "]"), sources)
        self.assertEqual(len(parse_graph_group("{" + ",".join([sources[0]] * MAX_GROUP_PLOTS) + "}")),
                         MAX_GROUP_PLOTS)
        raw = parse_graph_group("{Plot[f[t],{t,0,a}],Plot[g[t],{t,0,a}]}")
        self.assertEqual(raw[0], "Plot[f[t],{t,0,a}]")
        data = tuple(sample_plot_spec(spec) if (spec := parse_advanced_command(source)) else
                     sample_plot(parse_command(source)) for source in sources)
        plots = PlotGroup(data)
        self.assertEqual(plots.layout, "row")
        self.assertEqual(tuple(p.plot_kind for p in plots.plots), ("density", "plot2d", "plot3d"))
        self.assertIsNone(parse_graph_group("Expand[(x+1)^2]"))
        for source in ("{1,2}", "{Plot[x,{x,0,1}],2}", "GraphicsRow[Plot[x,{x,0,1}]]",
                       "GraphicsRow[{" + sources[0] + "}]",
                       "{{" + ",".join(sources[:2]) + "}," + sources[0] + "}",
                       "{" + ",".join([sources[0]] * (MAX_GROUP_PLOTS + 1)) + "}",
                       "{" + sources[0] + ",Plot[x,{x,0,1}]+1}"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse_graph_group(source)
        with self.assertRaises(ValueError):
            PlotGroup(data[:1])

    def test_values_and_discontinuities(self):
        line = sample_plot(graph("sin(x)^2+0.5"))
        self.assertEqual(line.x.shape, (1201,))
        np.testing.assert_allclose(line.y, np.sin(line.x) ** 2 + 0.5)
        surface = sample_plot(graph("x-y", "plot3d", y_lower="-1", y_upper="3"))
        self.assertEqual(surface.z.shape, (65, 65))
        np.testing.assert_allclose(surface.z, surface.x - surface.y)

        for source in ("1/(x-0.041)", "1/(x-0.041)^2"):
            pole = sample_plot(graph(source))
            index = np.searchsorted(pole.x, 0.041)
            self.assertTrue(np.isnan(pole.y[index - 1:index + 1]).all())
        tangent = sample_plot(graph("tan(x)"))
        self.assertTrue(np.isnan(tangent.y).any())
        arc = sample_plot(graph("sqrt(x)"))
        self.assertTrue(np.isnan(arc.y[arc.x < 0]).all())
        ridge = sample_plot(graph("(x-y)^-1", "plot3d"))
        self.assertTrue(np.isnan(ridge.z).any())

    def test_invalid_inputs(self):
        for source in ("__import__('os')", "(1).real", "x[0]", "unknown(x)", "y", "1/0",
                       "sqrt(-1)", "2**3", "x" * 401):
            with self.subTest(source=source), self.assertRaises(ValueError):
                sample_plot(graph(source))
        for low, high in (("nan", "1"), ("2", "1"), ("0", "1e100"), ("0", "1e-15")):
            with self.subTest(low=low, high=high), self.assertRaises(ValueError):
                sample_plot(graph("x", lower=low, upper=high))


class GraphNotebookTests(unittest.TestCase):
    def test_graph_row_survives_notebook_reopen(self):
        app = QApplication.instance() or QApplication([])
        window = NotebookWindow()
        window.show()

        def wait():
            deadline = time.monotonic() + 15
            while window.worker is not None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
            self.assertIsNone(window.worker)

        source = "{DensityPlot[Sin[x]*Sin[y],{x,0,Pi},{y,0,Pi}],Plot3D[x+y,{x,0,1},{y,0,1}]}"
        try:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "plot-row.wun"
                window.reset_document([Cell(text=source)])
                window.run_all()
                wait()
                self.assertTrue(window.cells[0].cell.plot_ready)
                self.assertEqual(len(window.cells[0].plot_widget.plots), 2)
                self.assertEqual(window.cells[0].output_caption.text(), "Out[1]")
                self.assertTrue(window.write_path(path))
                self.assertTrue(window.open_path(path))
                wait()
                restored = window.cells[0]
                self.assertEqual(restored.cell.text, source)
                self.assertEqual([plot.axes.name for plot in restored.plot_widget.plots],
                                 ["rectilinear", "3d"])
                self.assertFalse(window.dirty)
        finally:
            window.dirty = False
            window.close()

    def test_group_layout_and_context_plot_actions(self):
        from plot_widget import PlotGroupWidget

        app = QApplication.instance() or QApplication([])
        line = sample_plot_spec(parse_advanced_command("Plot[{Sin[x],Cos[x]},{x,0,Pi},PlotLegends->Automatic]"))
        surface = sample_plot(graph("x+y", kind="plot3d"))
        group = PlotGroupWidget(PlotGroup((line, surface)))
        group.resize(850, 400)
        group.show()
        try:
            app.processEvents()
            self.assertEqual(group.columns, 2)
            line_widget, surface_widget = group.plots
            self.assertEqual(len(line_widget.axes.lines), 2)
            self.assertIsNotNone(line_widget.axes.get_legend())
            self.assertEqual(surface_widget.axes.name, "3d")
            self.assertTrue(line_widget.toolbar.isHidden())
            QTest.mouseClick(line_widget.canvas, Qt.MouseButton.RightButton,
                             pos=line_widget.canvas.rect().center())
            menus = [menu for menu in line_widget.findChildren(QMenu) if menu.isVisible()]
            self.assertEqual(len(menus), 1)
            captions = {action.text(): action for action in menus[0].actions()}
            self.assertIn(tr("이미지 저장…"), captions)
            captions[tr("이동")].trigger()
            self.assertTrue(line_widget.toolbar.mode)
            captions[tr("그래프 크기")].menu().actions()[-1].trigger()
            self.assertEqual(line_widget.canvas.height(), 520)
            menus[0].close()
            surface_widget.canvas.setFocus()
            self.assertIs(group.toolbar, surface_widget.toolbar)
            group.resize(480, 880)
            app.processEvents()
            self.assertEqual(group.columns, 1)
        finally:
            group.close()

    def test_example_execution_navigation_and_round_trip(self):
        app = QApplication.instance() or QApplication([])
        window = NotebookWindow()
        window.resize(950, 820)
        window.show()

        def wait():
            deadline = time.monotonic() + 15
            while window.worker is not None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
            self.assertIsNone(window.worker)

        try:
            example = Path(__file__).parent / "examples" / "graphs.wun"
            self.assertTrue(window.open_path(example))
            window.run_all()
            wait()
            line, surface = [widget for widget in window.cells if widget.is_plot]
            self.assertTrue(line.cell.plot_ready and surface.cell.plot_ready)
            self.assertEqual(window.cells[-1].cell.output.expression, "1 + 2*x + x^2")
            self.assertEqual(line.plot_widget.axes.name, "rectilinear")
            self.assertEqual(surface.plot_widget.axes.name, "3d")
            from matplotlib.backend_bases import MouseEvent

            def drag(plot, button):
                plot.canvas.draw()
                box = plot.axes.bbox
                start = (box.x0 + box.width / 4, box.y0 + box.height / 4)
                end = (box.x0 + box.width / 2, box.y0 + box.height / 2)
                for signal, position in (("button_press_event", start), ("motion_notify_event", end),
                                         ("button_release_event", end)):
                    mouse_state = {"buttons": {button}} if signal == "motion_notify_event" else {"button": button}
                    event = MouseEvent(signal, plot.canvas, *position, **mouse_state)
                    plot.canvas.callbacks.process(signal, event)

            line_toolbar = line.plot_widget.canvas.toolbar
            original_xlim = line.plot_widget.axes.get_xlim()
            line_toolbar.pan()
            drag(line.plot_widget, 1)
            self.assertNotEqual(line.plot_widget.axes.get_xlim(), original_xlim)
            line_toolbar.pan()
            line_toolbar.zoom()
            drag(line.plot_widget, 1)
            self.assertLess(np.ptp(line.plot_widget.axes.get_xlim()), np.ptp(original_xlim))
            angles = (surface.plot_widget.axes.elev, surface.plot_widget.axes.azim)
            drag(surface.plot_widget, 1)
            self.assertNotEqual((surface.plot_widget.axes.elev, surface.plot_widget.axes.azim), angles)
            original_zlim = surface.plot_widget.axes.get_zlim()
            drag(surface.plot_widget, 3)
            self.assertNotEqual(surface.plot_widget.axes.get_zlim(), original_zlim)
            surface_canvas = surface.plot_widget.canvas
            surface_angles = (surface.plot_widget.axes.elev, surface.plot_widget.axes.azim)
            window.select_range(line, False)
            window.select_range(surface, True)
            window.group_action.trigger()
            window.toggle_group_action.trigger()
            self.assertTrue(surface.isHidden())
            window.toggle_group_action.trigger()
            self.assertIs(surface_canvas, surface.plot_widget.canvas)
            self.assertEqual(surface_angles, (surface.plot_widget.axes.elev, surface.plot_widget.axes.azim))
            window.toggle_group_action.trigger()

            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "graphs.wun"
                self.assertTrue(window.write_path(path))
                self.assertTrue(window.open_path(path))
                wait()
                self.assertTrue(all(w.plot_widget is not None for w in window.cells if w.is_plot))
                self.assertEqual(len(window.cells), 3)
                self.assertTrue(window.cells[1].isHidden())
                self.assertFalse(window.dirty)
                line = next(w for w in window.cells if w.is_plot)
                line.editor.setPlainText("sqrt(-1)")
                self.assertIsNone(line.plot_widget)
                line.editor.setFocus()
                QTest.keyClick(line.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
                wait()
                self.assertEqual(line.cell.output.status, "INVALID_REQUEST")

                legacy = Path(directory) / "legacy.wun"
                document = json.loads(path.read_text(encoding="utf-8"))
                document["version"] = 1
                document["cells"] = [document["cells"][-1]]
                for field in ("plot_ready", "y_lower", "y_upper"):
                    document["cells"][0].pop(field)
                legacy.write_text(json.dumps(document), encoding="utf-8")
                self.assertEqual(load(legacy)[0].output.expression, "1 + 2*x + x^2")

            window.reset_document([graph("sin(x)")])
            line = window.cells[0]
            window.activateWindow()
            app.processEvents()
            line.editor.setFocus()
            self.assertIs(app.focusWidget(), line.editor)
            QTest.keyClick(line.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
            wait()
            self.assertTrue(line.cell.plot_ready)
            self.assertEqual([widget.cell.kind for widget in window.cells], ["plot2d", "math"])
            self.assertIs(app.focusWidget(), window.cells[-1].editor)
        finally:
            wait()
            window.dirty = False
            window.close()
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    unittest.main()
