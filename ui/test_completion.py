"""Command catalog, native Qt completion, and syntax highlighting checks."""

import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QInputMethodEvent, QKeySequence, QPalette, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QVBoxLayout, QWidget

from main import ExpressionEditor, NotebookWindow
from commands import COMMAND_ARITIES, FUNCTION_ALIASES, parse_command
from completion import COMMAND_HELP, attach, completion_entries


class CatalogTests(unittest.TestCase):
    def test_context_and_parser_catalog_agree(self):
        root = completion_entries("")
        commands = {entry.name for entry in root if entry.opening == "["}
        self.assertEqual(commands, set(COMMAND_ARITIES))
        self.assertEqual(commands, set(COMMAND_HELP))
        self.assertEqual({entry.name for entry in root if entry.opening == "("}, set(FUNCTION_ALIASES))
        self.assertTrue(all(entry.signature and entry.help for entry in root))

        for command in ("D", "Integrate", "Plot", "Plot3D"):
            functions = completion_entries(command + "[")
            self.assertEqual({entry.name.lower() for entry in functions}, set(FUNCTION_ALIASES))
            self.assertTrue(all(entry.opening == "[" for entry in functions))
        for command in ("Expand", "Factor", "Solve", "DensityPlot"):
            self.assertEqual(completion_entries(command + "["), [])
        self.assertEqual(completion_entries("D[x,x] + "), [])
        self.assertTrue(all(entry.opening == "(" for entry in completion_entries("x+")))
        self.assertTrue(all(entry.opening == "(" for entry in completion_entries("", commands=False)))

    def test_insertable_function_aliases(self):
        for entry in completion_entries("Plot["):
            with self.subTest(name=entry.name):
                request = parse_command(f"Plot[{entry.name}[x],{{x,0,1}}]")
                self.assertEqual(request.text, FUNCTION_ALIASES[entry.name.lower()] + "(x)")


class CompletionQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = QWidget()
        layout = QVBoxLayout(self.window)
        self.editor = ExpressionEditor()
        self.note = QPlainTextEdit()
        layout.addWidget(self.editor)
        layout.addWidget(self.note)
        self.controller = attach(self.editor)
        self.window.resize(760, 410)
        self.window.show()
        self.window.activateWindow()
        self.editor.setFocus()
        self.app.processEvents()

    def tearDown(self):
        self.controller.dismiss()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def type_text(self, text):
        QTest.keyClicks(self.editor, text)
        QTest.qWait(30)

    def test_enter_and_tab_complete_command_and_nested_function(self):
        self.type_text("Pl")
        self.assertTrue(self.controller.popup.isVisible())
        self.assertEqual(self.controller.completer.completionCount(), 2)
        QTest.keyClick(self.editor, Qt.Key.Key_Return)
        self.assertEqual(self.editor.toPlainText(), "Plot[]")
        self.assertEqual(self.editor.textCursor().position(), 5)
        self.type_text("Si")
        self.assertTrue(self.controller.popup.isVisible())
        QTest.keyClick(self.editor, Qt.Key.Key_Tab)
        self.assertEqual(self.editor.toPlainText(), "Plot[Sin[]]")
        self.assertEqual(self.editor.textCursor().position(), 9)
        self.assertFalse(self.controller.popup.isVisible())
        QTest.keyClick(self.editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.editor.toPlainText(), "Plot[Si]")

    def test_existing_delimiter_and_word_suffix_are_preserved(self):
        self.editor.setPlainText("Plot[SiCos[x],{x,0,1}]")
        cursor = self.editor.textCursor()
        cursor.setPosition(7)
        self.editor.setTextCursor(cursor)
        self.controller.refresh()
        self.assertTrue(self.controller.popup.isVisible())
        QTest.keyClick(self.editor, Qt.Key.Key_Tab)
        self.assertEqual(self.editor.toPlainText(), "Plot[Sin[x],{x,0,1}]")

    def test_mouse_accepts_popup_and_focus_change_dismisses_it(self):
        self.type_text("Fa")
        popup = self.controller.popup
        self.assertTrue(popup.isVisible())
        rect = popup.visualRect(self.controller.completer.completionModel().index(0, 0))
        QTest.mouseClick(popup.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
        self.assertEqual(self.editor.toPlainText(), "Factor[]")
        self.assertFalse(popup.isVisible())
        self.editor.setPlainText("")
        self.editor.setFocus()
        self.type_text("Pl")
        self.assertTrue(popup.isVisible())
        self.note.setFocus()
        self.app.processEvents()
        self.assertFalse(popup.isVisible())
        self.assertEqual(self.editor.toPlainText(), "Pl")

    def test_escape_navigation_and_execution_shortcuts(self):
        self.type_text("Pl")
        QTest.keyClick(self.editor, Qt.Key.Key_Escape)
        self.assertEqual(self.editor.toPlainText(), "Pl")
        self.assertFalse(self.controller.popup.isVisible())
        self.type_text("o")
        self.assertTrue(self.controller.popup.isVisible())
        QTest.keyClick(self.editor, Qt.Key.Key_Down)
        QTest.keyClick(self.editor, Qt.Key.Key_Tab)
        self.assertEqual(self.editor.toPlainText(), "Plot3D[]")

        events = []
        self.editor.execute_requested.connect(lambda: events.append("single"))
        self.editor.execute_all_requested.connect(lambda: events.append("all"))
        self.editor.setPlainText("")
        self.type_text("D")
        self.assertTrue(self.controller.popup.isVisible())
        QTest.keyClick(self.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(events, ["single"])
        self.assertEqual(self.editor.toPlainText(), "D")
        self.assertFalse(self.controller.popup.isVisible())
        self.controller.refresh()
        QTest.keyClick(self.editor, Qt.Key.Key_Return,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(events, ["single", "all"])
        self.assertEqual(self.editor.toPlainText(), "D")

        shortcut = QShortcut(QKeySequence("Ctrl+S"), self.window)
        shortcut.activated.connect(lambda: events.append("save"))
        self.controller.refresh()
        QTest.keyClick(self.editor, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        self.app.processEvents()
        self.assertEqual(events, ["single", "all", "save"])
        self.assertEqual(self.editor.toPlainText(), "D")
        self.assertFalse(self.controller.popup.isVisible())

    def test_ime_read_only_and_plain_text(self):
        self.assertIs(attach(self.editor), self.controller)
        self.assertIsNone(attach(self.note, enabled=False))
        self.type_text("Ex")
        self.assertTrue(self.controller.popup.isVisible())
        QApplication.sendEvent(self.editor, QInputMethodEvent("한", []))
        self.assertTrue(self.controller.composing)
        self.assertFalse(self.controller.popup.isVisible())
        event = QInputMethodEvent()
        event.setCommitString("한")
        QApplication.sendEvent(self.editor, event)
        QTest.qWait(30)
        self.assertFalse(self.controller.composing)
        self.assertIn("한", self.editor.toPlainText())
        self.assertFalse(self.controller.popup.isVisible())
        self.editor.setPlainText("")
        self.type_text("D")
        self.editor.setReadOnly(True)
        QTest.qWait(20)
        self.assertFalse(self.controller.popup.isVisible())
        self.controller.refresh()
        self.assertFalse(self.controller.popup.isVisible())

        self.note.setFocus()
        QTest.keyClicks(self.note, "Pl")
        QTest.keyClick(self.note, Qt.Key.Key_Return)
        self.assertEqual(self.note.toPlainText(), "Pl\n")

    def test_highlighting_colors_follow_palette_and_do_not_edit_source(self):
        source = "Plot[Sin[x],{x,-Pi,2}]"
        self.editor.setPlainText(source)
        highlighter = self.controller.highlighter
        highlighter.rehighlight()
        self.app.processEvents()

        def color_at(position):
            block = self.editor.document().firstBlock()
            return next(item.format.foreground().color().name() for item in block.layout().formats()
                        if item.start <= position < item.start + item.length)

        light = [color_at(source.index(token)) for token in ("Plot", "Sin", "Pi", "2")]
        self.assertNotEqual(light[0], light[1])
        palette = self.editor.palette()
        palette.setColor(QPalette.ColorRole.Base, QColor("#202225"))
        self.editor.setPalette(palette)
        self.app.processEvents()
        dark = [color_at(source.index(token)) for token in ("Plot", "Sin", "Pi", "2")]
        self.assertNotEqual(light, dark)
        self.assertEqual(self.editor.toPlainText(), source)

    def test_notebook_shift_enter_shortcuts_with_popup_open(self):
        window = NotebookWindow()
        window.show()
        window.activateWindow()
        first = window.cells[0]
        controller = first.editor.completion
        first.editor.setFocus()
        self.app.processEvents()

        def wait_for_worker():
            deadline = time.monotonic() + 10
            while window.worker is not None and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertIsNone(window.worker)

        try:
            QTest.keyClicks(first.editor, "D")
            QTest.qWait(30)
            self.assertTrue(controller.popup.isVisible())
            QTest.keyClick(first.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
            wait_for_worker()
            self.assertEqual(first.cell.output.expression, "D")
            self.assertEqual(len(window.cells), 2)
            self.assertFalse(controller.popup.isVisible())
            self.assertIs(self.app.focusWidget(), window.cells[-1].editor)
            self.assertEqual(first.editor.toPlainText(), "D")

            first.editor.setFocus()
            controller.refresh()
            self.assertTrue(controller.popup.isVisible())
            QTest.keyClick(first.editor, Qt.Key.Key_Return,
                           Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
            wait_for_worker()
            self.assertEqual(first.cell.output.expression, "D")
            self.assertIsNotNone(window.cells[-1].cell.output)
            self.assertEqual(len(window.cells), 2)
            self.assertFalse(controller.popup.isVisible())
        finally:
            wait_for_worker()
            window.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
