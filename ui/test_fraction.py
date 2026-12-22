"""Direct fraction editing through native Qt and the notebook session."""

import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QInputMethodEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fraction import fraction_fields
from main import NotebookWindow
from notebook import Cell, load
from structured_input import direct_fields


class FractionTests(unittest.TestCase):
    def test_direct_geometry_tracks_text_without_changing_source(self):
        app = QApplication.instance() or QApplication([])
        window = NotebookWindow()
        window.show()
        try:
            sources = ["(x^2+1)/(x-1)", "sqrt(x+1)", "(x+1)^(1/2)"]
            window.reset_document([Cell(text=source) for source in sources])
            for widget, mode in zip(window.cells, ("fraction", "root", "power")):
                window.focus_cell_editor(widget)
                window.direct_actions[mode].trigger()
            app.processEvents()
            fraction, root, power = [widget.direct_editor for widget in window.cells]
            self.assertEqual([widget.cell.text for widget in window.cells], sources)
            self.assertEqual(fraction.fields[0].width(), fraction.fields[1].width())
            self.assertLess(fraction.fields[0].width(), 140)
            self.assertLess(root.fields[0].width(), 140)
            self.assertTrue(all(delimiter.isVisible() for delimiter in power.base_delimiters))
            base, exponent = power.fields
            base_pos = base.mapTo(power, base.rect().topLeft())
            exponent_pos = exponent.mapTo(power, exponent.rect().topLeft())
            self.assertLess(base_pos.x(), 30)
            self.assertLess(exponent_pos.y(), base_pos.y())
            self.assertLess(exponent_pos.x() - base_pos.x() - base.width(), 22)
            self.assertEqual(base.text(), "x+1")
            base.selectAll()
            QTest.keyClicks(base, "x")
            self.assertTrue(all(delimiter.isHidden() for delimiter in power.base_delimiters))
            self.assertEqual(window.cells[2].cell.text, "(x)^(1/2)")

            field = root.fields[0]
            field.setFocus()
            field.setCursorPosition(len(field.text()))
            width = field.width()
            app.sendEvent(field, QInputMethodEvent("입력중인문자", []))
            self.assertGreater(field.width(), width)
            self.assertEqual(window.cells[1].cell.text, sources[1])
            app.sendEvent(field, QInputMethodEvent("", []))
            self.assertEqual(field.width(), width)
            field.selectAll()
            QTest.keyClicks(field, "x+" * 100 + "x")
            self.assertEqual(field.width(), 224)
            self.assertEqual(field.cursorPosition(), len(field.text()))

            window.resize(680, 540)
            window.set_theme(True)
            app.processEvents()
            for editor in (fraction, root, power):
                button = editor.text_button
                self.assertTrue(editor.rect().contains(button.mapTo(editor, button.rect().bottomRight())))
        finally:
            window.dirty = False
            window.close()
            window.deleteLater()
            app.processEvents()

    def test_root_and_power_source_boundaries(self):
        for mode, source, expected in (
            ("root", "sqrt(x^2+1)", ("x^2+1",)),
            ("root", "sqrt()", ("",)),
            ("power", "(-x)^2", ("-x", "2")),
            ("power", "(x+1)^(1/2)", ("x+1", "1/2")),
            ("power", "x^-2", ("x", "-2")),
            ("power", "()^(2)", ("", "2")),
        ):
            self.assertEqual(direct_fields(mode, source), expected)
        for mode, source in (
            ("root", "-sqrt(x)"), ("root", "sqrt(x)+1"), ("root", "sqrt(x"), ("root", "Integrate[sqrt(x),x]"),
            ("power", "-x^2"), ("power", "x^2+y"), ("power", "x^2^3"), ("power", "x^2 y"),
        ):
            self.assertIsNone(direct_fields(mode, source))

    def test_direct_root_power_execution_and_document_restore(self):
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
            window.reset_document([Cell(text="sqrt(x)"), Cell(text="(-x)^2"), Cell(text="-x^2"),
                                   Cell(text="(x+1)^(1/2)", operation="DIFFERENTIATE")])
            app.processEvents()
            root, power, negative, derivative = window.cells
            for mode, widget in (("root", root), ("power", power), ("power", derivative)):
                window.focus_cell_editor(widget)
                window.direct_actions[mode].trigger()
                self.assertIsNotNone(widget.direct_editor)
            self.assertEqual(root.cell.text, "sqrt(x)")
            self.assertEqual(power.cell.text, "(-x)^2")
            window.focus_cell_editor(negative)
            window.direct_actions["power"].trigger()
            self.assertIsNone(negative.direct_editor)
            self.assertEqual(negative.cell.text, "-x^2")

            window.focus_cell_editor(root)
            field = root.direct_editor.fields[0]
            field.selectAll()
            QTest.keyClick(field, Qt.Key.Key_Backspace)
            QTest.keyClick(field, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
            wait()
            self.assertIn("근호 안의 수식", root.cell.output.error)
            QTest.keyClicks(field, "x")
            QTest.keyClick(field, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
            wait()
            self.assertEqual(root.cell.output.status, "OK")
            self.assertTrue(root.cell.output.conditions)

            window.focus_cell_editor(power)
            base, exponent = power.direct_editor.fields
            QTest.keyClick(base, Qt.Key.Key_Tab)
            self.assertIs(app.focusWidget(), exponent)
            QTest.keyClick(exponent, Qt.Key.Key_Backtab)
            self.assertEqual(base.selectedText(), "-x")
            QTest.keyClick(base, Qt.Key.Key_Tab)
            QTest.keyClicks(exponent, "3")
            self.assertEqual(power.cell.text, "(-x)^(3)")
            modifiers = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
            QTest.keyClick(exponent, Qt.Key.Key_Return, modifiers)
            wait()
            self.assertEqual(power.cell.output.expression.replace(" ", ""), "-x^3")
            self.assertEqual(negative.cell.output.expression.replace(" ", ""), "-x^2")
            self.assertEqual(derivative.cell.output.status, "OK")
            self.assertEqual(derivative.cell.operation, "DIFFERENTIATE")
            self.assertTrue(derivative.cell.output.conditions)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "direct.wun"
                self.assertTrue(window.write_path(path))
                self.assertEqual([cell.direct_mode for cell in load(path)], ["root", "power", "", "power"])
                self.assertTrue(window.open_path(path))
                wait()
                restored = window.cells[1]
                self.assertEqual(restored.direct_editor.fields[1].text(), "3")
                window.focus_cell_editor(restored)
                window.text_input_action.trigger()
                self.assertEqual(restored.editor.toPlainText(), "(-x)^(3)")
                self.assertEqual(restored.cell.direct_mode, "")
        finally:
            wait()
            window.dirty = False
            window.close()
            window.deleteLater()
            app.processEvents()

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
            window.direct_actions["fraction"].trigger()
            self.assertIsNone(command.direct_editor)
            self.assertEqual(command.cell.text, "D[1/(x+1),x]")
            window.focus_cell_editor(cell)
            window.direct_actions["fraction"].trigger()
            fraction = cell.direct_editor
            app.processEvents()
            self.assertIs(app.focusWidget(), fraction.fields[0])
            QTest.keyClick(fraction.fields[0], Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
            wait()
            self.assertIn("분자와 분모", cell.cell.output.error)

            QTest.keyClicks(fraction.fields[0], "1+2")
            QTest.keyClick(fraction.fields[0], Qt.Key.Key_Tab)
            self.assertIs(app.focusWidget(), fraction.fields[1])
            QTest.keyClicks(fraction.fields[1], "5-1")
            QTest.keyClick(fraction.fields[1], Qt.Key.Key_Backtab)
            self.assertEqual(fraction.fields[0].selectedText(), "1+2")
            self.assertEqual(cell.cell.text, "(1+2)/(5-1)")
            modifiers = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
            QTest.keyClick(fraction.fields[0], Qt.Key.Key_Return, modifiers)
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
                self.assertEqual(restored.direct_editor.fields[1].text(), "5-1")
                self.assertEqual(restored.cell.output.expression, "3/4")
                restored.direct_editor.text_button.click()
                self.assertIsNone(restored.direct_editor)
                self.assertEqual(restored.editor.toPlainText(), "(1+2)/(5-1)")
                self.assertFalse(restored.cell.fraction_view)
                self.assertEqual(restored.cell.output.expression, "3/4")
                window.direct_actions["fraction"].trigger()
                QTest.keyClick(restored.direct_editor.fields[0], Qt.Key.Key_Return,
                               Qt.KeyboardModifier.ShiftModifier)
                wait()
                self.assertEqual(len(window.cells), 3)
                self.assertIs(app.focusWidget(), window.cells[-1].editor)

            window.reset_document([Cell(text="1/(x+1)")])
            representative = window.cells[0]
            window.direct_actions["fraction"].trigger()
            QTest.keyClick(representative.direct_editor.fields[0], Qt.Key.Key_Return,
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
