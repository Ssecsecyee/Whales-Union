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
from PySide6.QtWidgets import QApplication

from main import NotebookWindow
from notebook import Cell, load
from plot import sample_plot


def graph(text, kind="plot2d", **fields):
    cell = Cell(kind=kind, text=text, lower="-2", upper="2")
    for name, value in fields.items():
        setattr(cell, name, value)
    return cell


class SamplerTests(unittest.TestCase):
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
