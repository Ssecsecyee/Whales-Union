"""Direct fraction editing through native Qt and the notebook session."""

import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fraction import fraction_fields
from main import NotebookWindow
from notebook import Cell, load


class FractionTests(unittest.TestCase):
    def test_whole_quotient_recognition(self):
        for source, parts in (
            ("", ("", "")), ("1/(x+1)", ("1", "x+1")),
            ("(x^2+1)/(x-1)", ("x^2+1", "x-1")),
            ("(1/2)/(x+1)", ("1/2", "x+1")), ("(1)/()", ("1", "")),
        ):
            self.assertEqual(fraction_fields(source), parts)
        for source in ("1/2x", "a/b*c", "a/b/c", "1/x+1", "D[1/x,x]",
                       "a=1/2", "(1)/(x", "1/x(y+1)"):
            self.assertIsNone(fraction_fields(source))

    def test_default_fraction_normalization_and_explicit_derivative(self):
        from session import NotebookSession

        session = NotebookSession()
        source = "1/(x+1)"
        plain = Cell(text=source)
        self.assertNotEqual(session.evaluate(plain).status, "OK")
        fraction = Cell(text=source, fraction_view=True)
        result = session.evaluate(fraction)
        self.assertEqual(result.status, "OK")
        self.assertIn("!= 0", " ".join(result.conditions))
        self.assertEqual(fraction.operation, plain.operation)
        fraction.operation = "DIFFERENTIATE"
        derivative = session.evaluate(fraction)
        self.assertEqual(derivative.expression, "-1/(1 + x)^2")

    def test_editor_session_and_save_round_trip(self):
        app = QApplication.instance() or QApplication([])
        window = NotebookWindow()
        window.show()

        def wait():
            deadline = time.monotonic() + 12
            while window.worker is not None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(.01)
            self.assertIsNone(window.worker)

        try:
            window.reset_document([Cell(text="D[1/(x+1),x]"), Cell()])
            app.processEvents()
            command, cell = window.cells
            window.fraction_action.trigger()
            self.assertIsNone(command.fraction_editor)
            self.assertEqual(command.cell.text, "D[1/(x+1),x]")
            window.focus_cell_editor(cell)
            window.fraction_action.trigger()
            fraction = cell.fraction_editor
            app.processEvents()
            self.assertIs(app.focusWidget(), fraction.numerator)
            QTest.keyClick(fraction.numerator, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
            wait()
            self.assertIn("분자와 분모", cell.cell.output.error)

            QTest.keyClicks(fraction.numerator, "1+2")
            QTest.keyClick(fraction.numerator, Qt.Key.Key_Tab)
            self.assertIs(app.focusWidget(), fraction.denominator)
            QTest.keyClicks(fraction.denominator, "5-1")
            QTest.keyClick(fraction.denominator, Qt.Key.Key_Backtab)
            self.assertEqual(fraction.numerator.selectedText(), "1+2")
            self.assertEqual(cell.cell.text, "(1+2)/(5-1)")
            modifiers = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
            QTest.keyClick(fraction.numerator, Qt.Key.Key_Return, modifiers)
            wait()
            self.assertEqual(len(window.cells), 2)
            self.assertEqual(command.cell.output.status, "OK")
            self.assertEqual(cell.cell.output.expression, "3/4")
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "fraction.wun"
                self.assertTrue(window.write_path(path))
                self.assertEqual(load(path)[1].text, "(1+2)/(5-1)")
                self.assertTrue(window.open_path(path))
                wait()
                restored = window.cells[1]
                self.assertEqual(restored.fraction_editor.denominator.text(), "5-1")
                self.assertEqual(restored.cell.output.expression, "3/4")
                restored.fraction_editor.text_button.click()
                self.assertIsNone(restored.fraction_editor)
                self.assertEqual(restored.editor.toPlainText(), "(1+2)/(5-1)")
                self.assertFalse(restored.cell.fraction_view)
                self.assertEqual(restored.cell.output.expression, "3/4")
                window.fraction_action.trigger()
                QTest.keyClick(restored.fraction_editor.numerator, Qt.Key.Key_Return,
                               Qt.KeyboardModifier.ShiftModifier)
                wait()
                self.assertEqual(len(window.cells), 3)
                self.assertIs(app.focusWidget(), window.cells[-1].editor)

            window.reset_document([Cell(text="1/(x+1)")])
            representative = window.cells[0]
            window.fraction_action.trigger()
            QTest.keyClick(representative.fraction_editor.numerator, Qt.Key.Key_Return,
                           Qt.KeyboardModifier.ShiftModifier)
            wait()
            self.assertEqual(representative.cell.output.status, "OK")
            self.assertIn("!= 0", " ".join(representative.cell.output.conditions))
            self.assertEqual(representative.cell.text, "1/(x+1)")
        finally:
            wait()
            window.dirty = False
            window.close()
            window.deleteLater()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
