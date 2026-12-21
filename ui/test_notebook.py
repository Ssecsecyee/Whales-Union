"""Offscreen interaction checks using the actual Whales Union native engine."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QElapsedTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from main import NotebookWindow, math_html
from notebook import Cell, load


class NotebookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        self.window = NotebookWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.wait_for_engine()
        self.window.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def wait_for_engine(self):
        elapsed = QElapsedTimer()
        elapsed.start()
        while self.window.worker is not None and elapsed.elapsed() < 10000:
            QTest.qWait(10)
        self.assertIsNone(self.window.worker)

    def test_shortcut_and_edit_invalidate_result(self):
        cell = self.window.cells[0]
        cell.editor.setPlainText("(x+1)^3")
        cell.editor.setFocus()
        QTest.keyClick(cell.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertEqual(cell.cell.output.status, "OK")
        self.assertEqual(cell.cell.output.expression, "1 + 3*x + 3*x^2 + x^3")
        self.assertTrue(cell.cell.output.steps)
        cell.editor.setPlainText("x+2")
        self.assertIsNone(cell.cell.output)

    def test_document_round_trip_and_reexecution(self):
        window = self.window
        window.cells[0].editor.setPlainText("x^2-5*x+6=0")
        window.cells[0].operation.setCurrentIndex(window.cells[0].operation.findData("SOLVE"))
        window.add_cell(Cell(kind="text", text="풀이 메모"))
        window.add_cell(Cell(text="sin(x)", operation="DEFINITE_INTEGRAL", lower="0", upper="pi"))
        window.add_cell(Cell(text="x+?", operation="EXPAND"))
        window.cells[0].editor.setFocus()
        QTest.keyClick(window.cells[0].editor, Qt.Key.Key_Return,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertFalse(window.save_action.isEnabled())
        self.wait_for_engine()
        self.assertEqual(window.cells[0].cell.output.roots, ["2", "3"])
        self.assertIsNone(window.cells[1].cell.output)
        self.assertEqual(window.cells[2].cell.output.expression, "2")
        self.assertTrue(window.cells[3].cell.output.error)
        self.assertTrue(window.save_action.isEnabled())

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "document.wun"
            expected = [widget.cell for widget in window.cells]
            self.assertTrue(window.write_path(path))
            self.assertFalse(window.dirty)
            self.assertEqual(load(path), expected)
            self.assertTrue(window.open_path(path))
            self.assertEqual([widget.cell for widget in window.cells], expected)
            window.run_all()
            self.wait_for_engine()
            self.assertEqual([widget.cell for widget in window.cells], expected)
            window.select_cell(window.cells[1])
            window.delete_cell()
            self.assertEqual(len(window.cells), 3)
            self.assertTrue(window.dirty)
            self.assertEqual(window.cells[1].cell.operation, "DEFINITE_INTEGRAL")

    def test_render_and_invalid_document(self):
        self.assertEqual(math_html("x^12 < 2"), "x<sup>12</sup> &lt; 2")
        self.assertEqual(math_html("x^(1/2)"), "x^(1/2)")
        self.assertEqual(math_html("2*x"), "2 · x")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.wun"
            path.write_text('{"format":"whales-union-notebook","version":2,"cells":[]}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load(path)

    def test_batched_results_and_lazy_steps(self):
        window = self.window
        window.reset_document([Cell(text="(x+1)^2") for _ in range(18)])
        window.run_all()
        self.assertFalse(window.save_action.isEnabled())
        self.wait_for_engine()
        self.assertFalse(window.pending_results)
        self.assertTrue(window.save_action.isEnabled())
        self.assertTrue(all(widget.cell.output.steps for widget in window.cells))
        self.assertTrue(all(widget.steps_box is None for widget in window.cells))

        first = window.cells[0]
        first.steps_button.click()
        self.assertFalse(first.steps_box.isHidden())
        self.assertEqual(first.steps_box.layout().count(), 2 * len(first.cell.output.steps))
        steps_box = first.steps_box
        first.steps_button.click()
        self.assertTrue(steps_box.isHidden())
        expected_outputs = [widget.cell.output for widget in window.cells]
        window.run_all()
        self.wait_for_engine()
        self.assertEqual([widget.cell.output for widget in window.cells], expected_outputs)
        self.assertIs(first.steps_box, steps_box)
        self.assertTrue(steps_box.isHidden())

        window.select_cell(first)
        window.run_selected()
        self.wait_for_engine()
        self.assertTrue(first.steps_button.isChecked())
        self.assertFalse(steps_box.isHidden())
        first.editor.setPlainText("x+3")
        self.assertIsNone(first.cell.output)
        self.assertIsNone(first.steps_button)
        self.assertTrue(first.output_box.isHidden())

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "steps.wun"
            self.assertTrue(window.write_path(path))
            self.assertTrue(window.open_path(path))
            self.assertEqual([widget.cell.output for widget in window.cells], [None, *expected_outputs[1:]])
            self.assertTrue(all(widget.steps_box is None for widget in window.cells))


if __name__ == "__main__":
    unittest.main()
