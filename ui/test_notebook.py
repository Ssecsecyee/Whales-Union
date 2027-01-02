"""Offscreen interaction checks using the actual Whales Union native engine."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QElapsedTimer, QSettings
from PySide6.QtGui import QFont, QInputMethodEvent, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QPlainTextEdit, QToolButton, QWidget

from main import NotebookWindow, math_html
from notebook import Cell, CellGroup, Output, load, load_document
from formula import FormulaLabel, to_mathtext
from editor import TEMPLATES
from completion import CompletionController
from command_help import CommandHelpDialog
from locale_ui import current_language, preferred_language, set_language, tr
from plot import PlotStyle
from session import HistoryEntry


class NotebookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setFont(QFont("Malgun Gothic", 10))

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

    def test_runtime_brand_icon(self):
        icon = self.window.windowIcon()
        self.assertFalse(icon.isNull())
        for size in (16, 32, 64, 256):
            with self.subTest(size=size):
                self.assertFalse(icon.pixmap(size, size).isNull())

    def test_language_preference_preserves_source_and_reapplies_at_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "settings.ini")
            settings = QSettings(path, QSettings.Format.IniFormat)
            self.assertEqual(preferred_language(settings), "en")
            window = NotebookWindow(settings=settings)
            reopened = None
            try:
                source = "D[Sin[x],x]"
                window.cells[0].editor.setPlainText(source)
                self.assertEqual(window.new_action.text(), "New")
                window.choose_language("ko")
                self.assertEqual(window.new_action.text(), "New")
                self.assertEqual(window.cells[0].cell.text, source)
                self.assertTrue(window.dirty)
                reread = QSettings(path, QSettings.Format.IniFormat)
                self.assertEqual(preferred_language(reread), "ko")
                set_language(preferred_language(reread))
                reopened = NotebookWindow(settings=reread)
                self.assertEqual(reopened.new_action.text(), "새 문서")
                self.assertEqual(reopened.command_help_action.text(), "명령 도움말…")
            finally:
                if reopened is not None:
                    reopened.close()
                set_language("en")
                window.dirty = False
                window.close()

    def test_diagnostic_code_and_copy_round_trip(self):
        window = self.window
        window.reset_document([Cell(text=s) for s in
                               ("1/0", "Sin[", "Solve[x^2+1==0,x]", "Integrate[1/x,{x,-1,1}]")])
        window.run_all()
        self.wait_for_engine()
        first, bracket, solve, interval = window.cells
        self.assertEqual(first.cell.output.status, "ENGINE_ERROR")
        self.assertIn("WU-E201", first.findChild(QLabel, "error").text())
        self.assertIn("WU-E101", bracket.findChild(QLabel, "error").text())
        self.assertIn("WU-E203", interval.findChild(QLabel, "error").text())
        self.assertIsNone(solve.findChild(QToolButton, "copyDiagnostic"))
        self.assertEqual(solve.cell.output.status, "NO_REAL_ROOTS")
        self.assertTrue(any("Complex roots" in message.text() for message in solve.findChildren(QLabel)))
        first.findChild(QToolButton, "copyDiagnostic").click()
        copied = QApplication.clipboard().text()
        self.assertIn("WU-E201 [ENGINE_ERROR]", copied)
        self.assertIn(first.cell.output.error, copied)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagnostic.wun"
            self.assertTrue(window.write_path(path))
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            self.assertIn("WU-E201", window.cells[0].findChild(QLabel, "error").text())

    def test_bilingual_diagnostic_hints_and_internal_error(self):
        from diagnostics import cell_diagnostic
        before = current_language()
        try:
            for language, hint in (("ko", "분모"), ("en", "denominator")):
                set_language(language)
                code, message = cell_diagnostic("ENGINE_ERROR", "Division by zero")
                self.assertEqual(code, "WU-E201")
                self.assertIn(hint, message)
                for status, reason, expected in (
                        ("INVALID_REQUEST", "그래프는 스칼라 수식으로 참조할 수 없습니다.", "WU-E102"),
                        ("INVALID_REQUEST", "지원하는 그래프 옵션을 이름->값 형식으로 입력하세요.", "WU-E103"),
                        ("ENGINE_ERROR", "syntax error", "WU-E101"),
                        ("ENGINE_ERROR", "Invalid real domain: -1 > 0", "WU-E202"),
                        ("ENGINE_ERROR", "Polynomial degree greater than two is unsupported", "WU-E204"),
                        ("ENGINE_ERROR", "Unsupported integration rule for: f", "WU-E205"),
                        ("ENGINE_ERROR", "abs is supported only as the argument of log", "WU-E205"),
                        ("INTERNAL_ERROR", "internal exception", "WU-E300")):
                    key, message = cell_diagnostic(status, reason)
                    self.assertEqual(key, expected)
                    self.assertTrue(message)
                    self.assertNotIn("internal exception", message)
            widget = self.window.cells[0]
            widget.render_output(restoration_error=Output("INTERNAL_ERROR", error="<b>internal</b>"))
            self.assertIn("WU-E300", widget.findChild(QLabel, "error").text())
            widget.findChild(QToolButton, "copyDiagnostic").click()
            self.assertIn("<b>internal</b>", QApplication.clipboard().text())
        finally:
            set_language(before)

    def test_compatibility_diagnostics_are_visible_after_evaluation(self):
        window = self.window
        window.reset_document([Cell(text=source) for source in (
            "7", "Plot[x,{x,0,1}]", "%", "Out[1]", "Solve[x^2+1==0,x,Reals]",
            "Solve[x^2+1==0,x,Complexes]", "Plot[x,{x,0,1},PlotStyle->Pink]",
            'Plot[x,{x,0,1},PlotLegends->"Expressions"]', "Plot[x,{x,0,Automatic}]",
        )])
        window.run_all()
        self.wait_for_engine()
        _, plot, previous, scalar, no_roots, unsupported, style, legend, bound = window.cells
        self.assertTrue(plot.cell.plot_ready)
        self.assertIn("WU-E102", previous.findChild(QLabel, "error").text())
        self.assertEqual(scalar.cell.output.expression, "7")
        self.assertEqual(no_roots.cell.output.status, "NO_REAL_ROOTS")
        for cell in (unsupported, style, legend):
            self.assertIn("WU-E103", cell.findChild(QLabel, "error").text())
            self.assertEqual(cell.cell.output.status, "INVALID_REQUEST")
        self.assertIn("WU-E104", bound.findChild(QLabel, "error").text())
        self.assertEqual(bound.cell.output.status, "INVALID_REQUEST")

    def test_graph_rerun_reuses_canvas_until_session_changes_samples(self):
        window = self.window
        window.reset_document([Cell(text="a=2"), Cell(text="Plot3D[a*x*y,{x,0,1},{y,0,1}]")])
        window.run_all()
        self.wait_for_engine()
        graph = window.cells[1]
        plot = graph.plot_widget
        self.assertIsNotNone(plot)
        plot.axes.view_init(elev=41, azim=33)
        window.run_all()
        self.wait_for_engine()
        self.assertIs(graph.plot_widget, plot)
        self.assertEqual((plot.axes.elev, plot.axes.azim), (41, 33))
        self.assertEqual(graph.rendered_output.z[-1, -1], 2)

        window.cells[0].editor.setPlainText("a=3")
        window.run_all()
        self.wait_for_engine()
        self.assertIsNot(graph.plot_widget, plot)
        self.assertEqual(graph.rendered_output.z[-1, -1], 3)

    def test_command_help_f1_then_search_insert_and_run(self):
        try:
            from help_catalog import search_commands
        except ModuleNotFoundError:
            self.skipTest("The independently maintained help catalog is unavailable.")
        window = self.window
        cell = window.cells[0]
        source = "D[Sin[x],x]"
        cell.editor.setPlainText(source)
        cursor = cell.editor.textCursor()
        cursor.setPosition(6)
        cell.editor.setTextCursor(cursor)
        QTest.keyClick(cell.editor, Qt.Key.Key_F1)
        self.app.processEvents()
        dialog = window.findChild(CommandHelpDialog)
        self.assertIsNotNone(dialog)
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.results.currentItem().text(), "Sin")
        self.assertEqual(current_language(), "en")
        dialog.search.setText("정적분")
        entry = search_commands("정적분")[0]
        self.assertEqual(dialog.results.currentItem().text(), entry.name)
        self.assertIn(entry.summary_en, dialog.description.text())
        self.assertEqual(len(window.cells), 1)
        QTest.mouseClick(dialog.insert, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        example = window.active
        self.assertEqual(cell.cell.text, source)
        self.assertEqual(example.cell.text, entry.example)
        self.assertIsNone(example.cell.output)
        QTest.keyClick(example.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertEqual(example.cell.output.expression, "2")

    def test_math_templates_cursor_slots_and_native_undo(self):
        window = self.window
        editor = window.cells[0].editor
        fraction = next(action for action in window.template_actions if action.text() == tr("분수"))
        editor.setPlainText("x+1")
        editor.selectAll()
        fraction.trigger()
        self.assertEqual(editor.toPlainText(), "(x+1)/(?)")
        self.assertEqual(editor.textCursor().selectedText(), "?")
        QTest.keyClicks(editor, "2")
        QTest.keyClick(editor, Qt.Key.Key_Backtab)
        self.assertEqual(editor.textCursor().selectedText(), "x+1")
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertEqual(editor.textCursor().selectedText(), "2")
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertFalse(editor.slots)
        self.assertEqual(editor.toPlainText(), "(x+1)/(2)")
        QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.toPlainText(), "(x+1)/(?)")
        QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.toPlainText(), "x+1")
        QTest.keyClick(editor, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.toPlainText(), "(x+1)/(?)")
        editor.setPlainText("x\ny")
        editor.moveCursor(QTextCursor.MoveOperation.Start)
        editor.insert_template(TEMPLATES["근호"][0])
        self.assertEqual(editor.toPlainText(), "sqrt(?)x\ny")
        self.assertEqual(editor.textCursor().selectedText(), "?")
        editor.moveCursor(QTextCursor.MoveOperation.End)
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertFalse(editor.slots)
        self.assertTrue(editor.toPlainText().endswith("y\t"))
        editor.setPlainText("")
        editor.insert_template(TEMPLATES["분수"][0])
        event = QInputMethodEvent()
        event.setCommitString("한글")
        self.app.sendEvent(editor, event)
        self.assertEqual(editor.toPlainText(), "(한글)/(?)")
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertEqual(editor.textCursor().selectedText(), "?")

    def test_integral_template_execution_and_round_trip(self):
        window = self.window
        cell = window.cells[0]
        editor = cell.editor
        editor.insert_template(TEMPLATES["정적분"][0])
        QTest.keyClicks(editor, "sin(x)")
        for expected in ("x", "0", "1"):
            QTest.keyClick(editor, Qt.Key.Key_Tab)
            self.assertEqual(editor.textCursor().selectedText(), expected)
        QTest.keyClicks(editor, "Pi")
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        source = "Integrate[sin(x),{x,0,Pi}]"
        self.assertEqual(editor.toPlainText(), source)
        QTest.keyClick(editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertEqual(cell.cell.output.expression, "2")
        self.assertEqual(cell.cell.text, source)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "template.wun"
            self.assertTrue(window.write_path(path))
            self.assertEqual(load(path)[0].text, source)

    def test_integrated_completion_reserves_template_tab_and_preserves_undo(self):
        window = self.window
        editor = window.cells[0].editor
        controller = editor.completion
        editor.insert_template(TEMPLATES["미분"][0])
        QTest.keyClicks(editor, "Si")
        QTest.qWait(30)
        self.assertTrue(controller.popup.isVisible())
        self.assertIn("Sin[expr]", controller.popup.currentIndex().data())
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertEqual(editor.textCursor().selectedText(), "x")
        self.assertEqual(editor.toPlainText(), "D[Si,x]")
        self.assertFalse(controller.popup.isVisible())
        QTest.keyClick(editor, Qt.Key.Key_Backtab)
        self.assertEqual(editor.textCursor().selectedText(), "Si")
        QTest.keyClicks(editor, "Co")
        QTest.qWait(30)
        QTest.keyClick(editor, Qt.Key.Key_Return)
        self.assertEqual(editor.toPlainText(), "D[Cos[],x]")
        self.assertTrue(editor.active_template_slot())
        QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.toPlainText(), "D[Co,x]")
        QTest.keyClick(editor, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.toPlainText(), "D[Cos[],x]")

        editor.setPlainText("")
        editor.insert_template(TEMPLATES["미분"][0])
        QTest.keyClicks(editor, "Si")
        QTest.qWait(30)
        QTest.keyClick(editor, Qt.Key.Key_Return)
        QTest.keyClicks(editor, "x")
        window.set_theme(True)
        self.app.processEvents()
        self.assertTrue(editor.active_template_slot())
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertEqual(editor.textCursor().selectedText(), "x")
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertEqual(editor.toPlainText(), "D[Sin[x],x]")
        QTest.keyClick(editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertEqual(window.cells[0].cell.output.expression, "cos(x)")
        self.assertEqual(len(window.cells), 2)

    def test_integrated_completion_modes_and_theme_keep_saved_results(self):
        window = self.window
        window.reset_document([Cell(text="Factor[x^2-1]"), Cell(text="Solve[x^2=1,x]"),
                               Cell(kind="plot2d", text="sin(x)"), Cell(kind="text", text="Plot")])
        factor, solve, legacy, note = window.cells
        self.assertTrue(factor.editor.completion.commands)
        self.assertTrue(solve.editor.completion.commands)
        self.assertFalse(legacy.editor.completion.commands)
        self.assertIsNone(note.editor.findChild(CompletionController))
        window.run_all()
        self.wait_for_engine()
        self.assertEqual(factor.cell.output.status, "OK")
        self.assertEqual(solve.cell.output.roots, ["-1", "1"])
        self.assertTrue(legacy.cell.plot_ready)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "completion.wun"
            self.assertTrue(window.write_path(path))
            expected = load(path)
            window.set_theme(not window.dark)
            self.app.processEvents()
            self.assertEqual([widget.cell for widget in window.cells], expected)
            self.assertFalse(window.dirty)

        legacy.editor.setPlainText("")
        legacy.editor.setFocus()
        QTest.keyClicks(legacy.editor, "Pl")
        QTest.qWait(30)
        self.assertFalse(legacy.editor.completion.popup.isVisible())
        legacy.editor.setPlainText("")
        QTest.keyClicks(legacy.editor, "si")
        QTest.qWait(30)
        self.assertTrue(legacy.editor.completion.popup.isVisible())
        QTest.keyClick(legacy.editor, Qt.Key.Key_Tab)
        self.assertEqual(legacy.editor.toPlainText(), "sin()")
        QTest.keyClicks(legacy.editor, "x")
        window.run_selected()
        self.wait_for_engine()
        self.assertTrue(legacy.cell.plot_ready)

    def test_input_preview_debounced_selected_and_safe(self):
        window = self.window
        self.assertFalse(window.preview_action.isChecked())
        window.preview_action.trigger()
        cell = window.cells[0]
        cell.editor.setPlainText("sqrt(x)")
        cell.editor.setPlainText("(x+1)/(x-1)")
        self.assertTrue(window.preview_timer.isActive())
        self.assertIsNone(window.preview_panel)
        QTest.qWait(320)
        self.assertIs(window.preview_cell, cell)
        formula = window.preview_panel.findChild(FormulaLabel)
        self.assertEqual(formula.source, "(x+1)/(x-1)")
        self.assertIsNone(cell.cell.output)
        window.add_cell(Cell(text="D[Sin[x],x]"))
        QTest.qWait(320)
        self.assertIs(window.preview_cell, window.cells[1])
        self.assertEqual(window.preview_panel.findChild(FormulaLabel).source, "sin(x)")
        window.cells[1].editor.setPlainText("D[?,x]")
        QTest.qWait(320)
        self.assertIsNone(window.preview_panel)
        window.cells[1].editor.setPlainText("x" * 10000)
        self.assertFalse(window.preview_timer.isActive())
        window.cells[1].editor.setPlainText("x^2")
        window.preview_action.trigger()
        QTest.qWait(320)
        self.assertIsNone(window.preview_panel)

    def test_command_bar_shared_actions_and_compact_layout(self):
        window = self.window
        window.resize(1320, 800)
        self.app.processEvents()
        height = window.command_bar.height()
        actions = (window.new_action, window.open_action, window.save_action, window.math_action,
                   window.text_action, window.graph_action, window.run_action, window.all_action)
        buttons = {action: window.command_bar.widgetForAction(action) for action in actions}
        self.assertTrue(all(button.isVisible() for button in buttons.values()))
        window.resize(680, 560)
        self.app.processEvents()
        self.assertEqual(window.command_bar.height(), height)
        for action, button in buttons.items():
            self.assertIsInstance(button, QToolButton)
            self.assertIs(button.defaultAction(), action)
            if button.isVisible():
                for corner in (button.rect().topLeft(), button.rect().bottomRight()):
                    self.assertTrue(window.command_bar.rect().contains(button.mapTo(window.command_bar, corner)))
        if any(not button.isVisible() for button in buttons.values()):
            # Offscreen font metrics can require Qt's native overflow menu.
            extension = window.command_bar.findChild(QToolButton, "qt_toolbar_ext_button")
            self.assertTrue(extension.isVisible())
        menu_actions = [item for entry in window.menuBar().actions() for item in entry.menu().actions()]
        for action in (*actions[:5], *actions[6:], window.plot2d_action, window.plot3d_action, window.theme_action):
            self.assertIn(action, menu_actions)
        self.assertEqual(window.graph_action.menu().actions(), [window.plot2d_action, window.plot3d_action])
        window.resize(1320, 800)
        self.app.processEvents()
        buttons[window.text_action].click()
        self.assertEqual(window.active.cell.kind, "text")
        self.assertFalse(buttons[window.run_action].isEnabled())
        window.cells[0].cell_rail.click()
        self.assertIs(window.active, window.cells[0])
        self.assertTrue(buttons[window.run_action].isEnabled())
        window.theme_action.trigger()
        self.assertTrue(window.dark)
        self.assertTrue(window.theme_action.isChecked())

    def test_input_height_follows_lines_and_width(self):
        window = self.window
        editor = window.cells[0].editor
        self.assertTrue(editor.hasFocus())
        height = editor.height()
        editor.setPlainText("x+1\nx+2\nx+3")
        self.app.processEvents()
        self.assertGreater(editor.height(), height)
        self.assertEqual(editor.verticalScrollBar().maximum(), 0)
        editor.setPlainText("x\n" * 20)
        self.app.processEvents()
        tall_height = editor.height()
        self.assertGreater(editor.verticalScrollBar().maximum(), 0)
        editor.setPlainText("x\n" * 40)
        self.app.processEvents()
        self.assertEqual(editor.height(), tall_height)
        editor.setPlainText("x")
        self.app.processEvents()
        self.assertEqual(editor.height(), height)

        window.resize(1320, 800)
        self.app.processEvents()
        source = "x" * 240
        editor.setPlainText(source)
        self.app.processEvents()
        wide_height = editor.height()
        window.resize(680, 560)
        self.app.processEvents()
        self.assertGreater(editor.height(), wide_height)
        self.assertEqual(editor.toPlainText(), source)

        window.text_action.trigger()
        note = window.active.editor
        self.app.processEvents()
        note_height = note.height()
        note.setPlainText("첫 줄\n둘째 줄")
        self.app.processEvents()
        self.assertGreater(note.height(), note_height)
        note.setPlainText("")
        self.app.processEvents()
        self.assertEqual(note.height(), note_height)

    def test_cell_group_fold_execution_and_save(self):
        window = self.window
        window.reset_document([Cell(kind="text", text="연습"), Cell(text="(x+1)^2"), Cell(text="x+2")])
        heading, hidden, tail = window.cells
        heading.editor.setFocus()
        QTest.keyClick(heading.editor, Qt.Key.Key_PageDown,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(window.selected_cells(), [heading, hidden])
        window.group_action.trigger()
        self.assertEqual(window.groups[0].first, heading)
        window.groups[0].header.click()
        self.app.processEvents()
        self.assertTrue(hidden.isHidden())
        self.assertFalse(heading.isHidden())
        self.assertFalse(tail.isHidden())
        window.run_all()
        self.wait_for_engine()
        self.assertTrue(hidden.isHidden())
        self.assertEqual(hidden.cell.output.expression, "1 + 2*x + x^2")
        self.assertEqual(tail.cell.output.expression, "2 + x")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "group.wun"
            self.assertTrue(window.write_path(path))
            cells, groups = load_document(path)
            self.assertEqual(groups, [CellGroup(0, 1, True)])
            self.assertEqual([cell.text for cell in cells], ["연습", "(x+1)^2", "x+2"])
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            heading, hidden, tail = window.cells
            self.assertTrue(hidden.isHidden())
            self.assertEqual(hidden.cell.output.expression, "1 + 2*x + x^2")
            heading.editor.setFocus()
            window.math_action.trigger()
            self.assertEqual(window.cells[2], window.active)
            self.assertEqual(window.groups[0].last, hidden)
            window.select_cell(heading)
            window.toggle_group_action.trigger()
            self.assertFalse(hidden.isHidden())
            window.select_cell(hidden)
            window.delete_cell()
            self.assertFalse(window.groups)

    def test_shift_click_cell_rails_selects_contiguous_range(self):
        window = self.window
        window.reset_document([Cell() for _ in range(4)])
        QTest.mouseClick(window.cells[1].cell_rail, Qt.MouseButton.LeftButton)
        QTest.mouseClick(window.cells[3].cell_rail, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(window.selected_cells(), window.cells[1:4])
        window.group_action.trigger()
        self.assertEqual(len(window.groups), 1)
        window.ungroup_action.trigger()
        self.assertFalse(window.groups)

    def test_shortcut_and_edit_invalidate_result(self):
        cell = self.window.cells[0]
        cell.editor.setPlainText("(x+1)^3")
        cell.editor.setFocus()
        QTest.keyClick(cell.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertEqual(cell.cell.output.status, "OK")
        self.assertEqual(cell.cell.output.expression, "1 + 3*x + 3*x^2 + x^3")
        self.assertTrue(cell.cell.output.steps)
        self.assertEqual(len(self.window.cells), 2)
        next_cell = self.window.cells[1]
        self.assertEqual(next_cell.cell, Cell())
        self.assertIs(self.app.focusWidget(), next_cell.editor)
        cell.editor.setFocus()
        QTest.keyClick(cell.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertEqual(len(self.window.cells), 2)
        self.assertIs(self.app.focusWidget(), cell.editor)
        cell.editor.setPlainText("x+2")
        self.assertIsNone(cell.cell.output)

    def test_insert_and_navigate_in_document_order(self):
        window = self.window
        window.reset_document([Cell(text="x"), Cell(text="y")])
        first, last = window.cells
        self.app.processEvents()
        first.editor.setFocus()
        QTest.keyClick(first.editor, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)
        window.text_action.trigger()
        window.plot2d_action.trigger()
        window.plot3d_action.trigger()
        self.assertEqual([widget.cell.kind for widget in window.cells],
                         ["math", "math", "text", "plot2d", "plot3d", "math"])
        for widget in window.cells[1:5]:
            self.assertEqual(widget.cell.text, "")
            self.assertEqual(widget.editor.placeholderText(), "")
        self.assertIs(window.cells[-1], last)
        self.assertEqual(last.select_button.text(), "In[]")
        self.assertIn("6", last.select_button.accessibleName())
        layout_widgets = [window.cell_layout.itemAt(i).widget() for i in range(window.cell_layout.count())]
        self.assertEqual([widget for widget in layout_widgets if widget in window.cells], window.cells)
        first.editor.setPlainText("x\nx+1")
        first.editor.setFocus()
        QTest.keyClick(first.editor, Qt.Key.Key_PageDown, Qt.KeyboardModifier.ControlModifier)
        self.assertIs(self.app.focusWidget(), window.cells[1].editor)
        QTest.keyClick(window.cells[1].editor, Qt.Key.Key_PageDown, Qt.KeyboardModifier.ControlModifier)
        note = window.cells[2]
        self.assertIs(self.app.focusWidget(), note.editor)
        QTest.keyClick(note.editor, Qt.Key.Key_PageUp, Qt.KeyboardModifier.ControlModifier)
        self.assertIs(self.app.focusWidget(), window.cells[1].editor)
        self.assertEqual(first.editor.toPlainText(), "x\nx+1")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cell-order.wun"
            self.assertTrue(window.write_path(path))
            self.assertEqual(load(path), [widget.cell for widget in window.cells])

    def test_execution_labels_follow_history_and_copy_result(self):
        window = self.window
        self.assertEqual(window.cells[0].editor.placeholderText(), "")
        self.assertEqual(window.cells[0].select_button.text(), "In[]")
        window.reset_document([Cell(text="x+1"), Cell(kind="text"), Cell(text="2+3"), Cell(text="1/0")])
        first, note, last, failed = window.cells
        window.run([2])
        self.wait_for_engine()
        self.assertEqual(last.select_button.text(), "In[1]")
        self.assertEqual(last.output_caption.text(), "Out[1]")
        self.assertEqual(last.state.text(), "")
        self.assertEqual(first.select_button.text(), "In[]")
        result = last.findChild(FormulaLabel, "result")
        result.setFocus()
        QTest.keyClick(result, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(QApplication.clipboard().text(), "5")
        window.run([2])
        self.wait_for_engine()
        self.assertEqual(last.output_caption.text(), "Out[2]")
        self.assertEqual(last.select_button.text(), "In[2]")
        window.run([3])
        self.wait_for_engine()
        self.assertEqual(failed.output_caption.text(), "Out[3]")
        self.assertEqual(failed.state.text(), tr("오류"))
        window.run_all()
        self.wait_for_engine()
        self.assertEqual([w.execution_number for w in window.cells], [1, None, 2, 3])
        self.assertEqual(note.select_button.text(), tr("텍스트"))
        window.select_cell(last)
        QTest.qWait(300)
        self.assertIsNone(window.preview_panel)
        last.editor.setPlainText("6")
        self.assertEqual(last.select_button.text(), "In[]")
        self.assertIsNone(last.output_caption)

    def test_insertion_points_selection_and_keypad_execution(self):
        window = self.window
        window.reset_document([Cell(text="x"), Cell(text="y")])
        first, last = window.cells
        self.app.processEvents()
        gap = window.gaps[last]
        QTest.mouseClick(gap, Qt.MouseButton.LeftButton)
        self.assertIs(window.insertion_point, gap)
        self.assertIsNone(window.active)
        self.assertFalse(window.dirty)
        QTest.keyClick(gap, Qt.Key.Key_2)
        middle = window.active
        self.assertEqual(middle.editor.toPlainText(), "2")
        self.assertEqual(window.cells, [first, middle, last])
        QTest.keyClick(middle.editor, Qt.Key.Key_Return)
        self.assertEqual(middle.editor.toPlainText(), "2\n")
        QTest.keyClick(middle.editor, Qt.Key.Key_Return,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertIsNone(window.worker)
        self.assertEqual(middle.editor.toPlainText(), "2\n")
        QTest.keyClick(middle.editor, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)
        self.wait_for_engine()
        self.assertEqual(middle.cell.output.expression, "2")
        self.assertIsNone(first.cell.output)
        window.toggle_output_action.trigger()
        self.assertTrue(middle.output_box.isHidden())
        self.assertEqual(middle.cell.output.expression, "2")
        window.toggle_output_action.trigger()
        self.assertFalse(middle.output_box.isHidden())

        window.focus_insertion(-1)
        self.assertIs(window.insertion_point, window.gaps[middle])
        window.focus_insertion(-1)
        self.assertIs(window.insertion_point, window.gaps[first])
        event = QInputMethodEvent()
        event.setCommitString("한글")
        QApplication.sendEvent(window.gaps[first], event)
        self.assertEqual(window.cells[0].cell.text, "한글")
        self.assertIs(window.cells[1], first)
        QTest.mouseClick(window.end_gap, Qt.MouseButton.LeftButton)
        QApplication.clipboard().setText("3")
        QTest.keyClick(window.end_gap, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(window.cells[-1].cell.text, "3")

        first.cell_rail.click()
        self.assertTrue(window.whole_selection)
        QTest.keyClick(first.cell_rail, Qt.Key.Key_PageDown,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(window.selected_cells(), [first, middle])
        window.run_selected()
        self.wait_for_engine()
        self.assertEqual(first.cell.output.expression, "x")
        self.assertEqual(middle.cell.output.expression, "2")
        self.assertIsNone(last.cell.output)
        first.editor.setFocus()
        self.assertFalse(window.whole_selection)
        self.assertEqual(window.selected_cells(), [first])

    def test_nested_direct_structure_history_and_reopen(self):
        window = self.window
        cell = window.cells[0]
        cell.editor.setPlainText("4/2")
        window.enter_direct_input("fraction")
        direct = cell.direct_editor
        QTest.keyClick(direct.fields[0], Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(cell.cell.text, "(sqrt(4))/(2)")
        root = direct.child_editors[0]
        QTest.keyClick(root.fields[0], Qt.Key.Key_6, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(cell.cell.text, "(sqrt((4)^(2)))/(2)")
        power = root.child_editors[0]
        self.assertIs(self.app.focusWidget(), power.fields[1])
        QTest.keyClick(power.fields[1], Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
        self.assertIs(self.app.focusWidget(), direct.fields[1])
        QTest.keyClick(direct.fields[1], Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(cell.cell.text, "(sqrt(4))/(2)")
        QTest.keyClick(self.app.focusWidget(), Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(cell.cell.text, "(sqrt((4)^(2)))/(2)")
        window.run_selected()
        self.wait_for_engine()
        self.assertEqual(cell.cell.output.expression, "2", cell.cell.output.error)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested.wun"
            self.assertTrue(window.write_path(path))
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            restored = window.cells[0]
            self.assertEqual(restored.cell.text, "(sqrt((4)^(2)))/(2)")
            self.assertEqual([field.text() for field in restored.direct_editor.visible_fields()], ["4", "2", "2"])
            self.assertEqual(restored.cell.output.expression, "2")

    def test_nested_template_cursor_selection_and_palette(self):
        window = self.window
        editor = window.cells[0].editor
        editor.setPlainText("1+x")
        cursor = editor.textCursor()
        cursor.setPosition(2)
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        QTest.keyClick(editor, Qt.Key.Key_Slash, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.toPlainText(), "1+(x)/(?)")
        self.assertEqual(editor.textCursor().selectedText(), "?")
        QTest.keyClick(editor, Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(editor, "4")
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertEqual(editor.toPlainText(), "1+(x)/(sqrt(4))")
        self.assertFalse(editor.slots)
        self.assertEqual(editor.textCursor().position(), len(editor.toPlainText()))
        window.palette_action.trigger()
        self.assertTrue(window.math_palette.isVisible())
        window.symbol_actions[2].trigger()
        window.symbol_actions[0].trigger()
        self.assertTrue(editor.toPlainText().endswith("*pi"))
        window.math_palette.close()

    def test_empty_graph_insert_keyboard_execution_and_reopen(self):
        window = self.window
        window.plot2d_action.trigger()
        plot = window.active
        self.assertEqual(plot.cell.text, "")
        self.assertTrue(plot.editor.hasFocus())
        plot.editor.setPlainText("sin(x)")
        QTest.keyClick(plot.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertIsNotNone(plot.plot_widget)
        self.assertEqual(plot.output_caption.text(), "Out[1]")
        self.assertEqual(window.active.cell.text, "")
        window.plot3d_action.trigger()
        surface = window.active
        self.assertEqual(surface.cell.text, "")
        surface.editor.setPlainText("sin(x)*cos(y)")
        QTest.keyClick(surface.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertIsNotNone(surface.plot_widget)
        self.assertEqual(surface.output_caption.text(), "Out[2]")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "blank-graphs.wun"
            self.assertTrue(window.write_path(path))
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            restored = [cell for cell in window.cells if cell.is_plot]
            self.assertEqual([cell.execution_number for cell in restored], [1, 2])
            self.assertTrue(all(cell.plot_widget is not None for cell in restored))

    def test_keyboard_append_preserves_moved_focus(self):
        window = self.window
        window.reset_document([Cell(text="x"), Cell(text="x+1")])
        first, last = window.cells
        last.editor.setFocus()
        QTest.keyClick(last.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.assertIsNotNone(window.worker)
        QTest.keyClick(last.editor, Qt.Key.Key_PageUp, Qt.KeyboardModifier.ControlModifier)
        self.wait_for_engine()
        self.assertEqual(len(window.cells), 3)
        self.assertIs(window.active, first)
        self.assertIs(self.app.focusWidget(), first.editor)

    def test_only_successful_final_keyboard_execution_appends(self):
        window = self.window
        cell = window.cells[0]
        cell.editor.setPlainText("x+1")
        window.run_action.trigger()
        self.wait_for_engine()
        window.run_all()
        self.wait_for_engine()
        self.assertEqual(len(window.cells), 1)
        cell.editor.setPlainText("x+?")
        cell.editor.setFocus()
        QTest.keyClick(cell.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertEqual(len(window.cells), 1)
        self.assertTrue(cell.cell.output.error)

    def test_document_round_trip_and_reexecution(self):
        window = self.window
        window.cells[0].editor.setPlainText("x^2-5*x+6=0")
        window.cells[0].operation.setCurrentIndex(window.cells[0].operation.findData("SOLVE"))
        window.add_cell(Cell(kind="text", text="풀이 메모"))
        window.add_cell(Cell(text="sin(x)", operation="DEFINITE_INTEGRAL", lower="0", upper="pi"))
        window.add_cell(Cell(text="x+?", operation="EXPAND"))
        window.cells[0].editor.setFocus()
        QTest.keyClick(window.cells[0].editor, Qt.Key.Key_Return,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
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
            self.wait_for_engine()
            window.run_all()
            self.wait_for_engine()
            self.assertEqual([widget.cell for widget in window.cells], expected)
            window.select_cell(window.cells[1])
            window.delete_cell()
            self.assertEqual(len(window.cells), 3)
            self.assertTrue(window.dirty)
            self.assertEqual(window.cells[1].cell.operation, "DEFINITE_INTEGRAL")

    def test_command_cells_run_and_restore_with_folded_group(self):
        window = self.window
        sources = [
            "Expand[(x+1)^2]", "D[Sin[t],t]", "Integrate[Cos[x],x]",
            "Integrate[Sin[x],{x,0,Pi}]", "Plot[Sin[t],{t,-Pi,Pi}]",
            "Plot3D[Sin[u]*Cos[v],{u,-3,3},{v,-3,3}]",
        ]
        window.reset_document([Cell(text=source) for source in sources])
        window.add_group(window.cells[3], window.cells[-1], True)
        window.sync_groups()
        window.run_all()
        self.wait_for_engine()
        self.assertEqual([widget.cell.output.expression for widget in window.cells[:4]],
                         ["1 + 2*x + x^2", "cos(t)", "sin(x)", "2"])
        line, surface = window.cells[-2:]
        self.assertTrue(line.isHidden() and surface.isHidden())
        self.assertTrue(line.cell.plot_ready and surface.cell.plot_ready)
        self.assertEqual(line.plot_widget.axes.name, "rectilinear")
        self.assertEqual(line.plot_widget.axes.get_xlabel(), "t")
        self.assertEqual(surface.plot_widget.axes.name, "3d")
        self.assertEqual((surface.plot_widget.axes.get_xlabel(), surface.plot_widget.axes.get_ylabel()), ("u", "v"))
        self.assertEqual([widget.cell.text for widget in window.cells], sources)
        self.assertTrue(all(widget.cell.kind == "math" for widget in window.cells))
        self.assertEqual(len(window.cells), 6)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "commands.wun"
            expected = [widget.cell for widget in window.cells]
            self.assertTrue(window.write_path(path))
            self.assertEqual(load(path), expected)
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            self.assertEqual([widget.cell for widget in window.cells], expected)
            self.assertIsNotNone(window.cells[-2].plot_widget)
            self.assertIsNotNone(window.cells[-1].plot_widget)
            self.assertTrue(window.cells[-1].isHidden())
            self.assertFalse(window.dirty)
            self.assertEqual(len(window.cells), 6)
            window.toggle_group(window.groups[0])
            self.assertFalse(window.cells[-1].isHidden())

    def test_cold_process_mixed_formula_and_plot_output(self):
        # The suite may already have loaded Matplotlib. Check simultaneous
        # first-use formula and graph rendering in a fresh interpreter.
        script = """
import time
from main import QApplication, NotebookWindow
from formula import FormulaLabel
from notebook import Cell
app = QApplication([])
window = NotebookWindow()
window.reset_document([Cell(text="D[Sin[x],x]"), Cell(text="Plot[Sin[x],{x,-Pi,Pi}]")])
window.show()
app.processEvents()
window.run_all()
deadline = time.monotonic() + 15
while window.worker is not None and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.01)
assert window.worker is None
assert window.cells[0].cell.output.expression == "cos(x)"
assert window.cells[1].cell.plot_ready, window.cells[1].cell.output
assert window.cells[1].plot_widget is not None
result = window.cells[0].output_box.findChild(FormulaLabel, "result")
while result.mask is None and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.01)
assert result.mask is not None
window.dirty = False
window.close()
"""
        result = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).parent,
                                capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_command_cell_edit_transitions_and_keyboard_append(self):
        window = self.window
        cell = window.cells[0]
        self.assertTrue(cell.controls.isHidden())
        window.settings_action.trigger()
        self.assertFalse(cell.controls.isHidden())
        cell.editor.setPlainText("Plot[Sin[x],{x,-Pi,Pi}]")
        self.assertTrue(cell.controls.isHidden())
        cell.editor.setFocus()
        QTest.keyClick(cell.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.wait_for_engine()
        self.assertTrue(cell.cell.plot_ready)
        self.assertIsNotNone(cell.plot_widget)
        self.assertEqual(len(window.cells), 2)
        self.assertIs(self.app.focusWidget(), window.cells[-1].editor)

        cell.editor.setPlainText("D[Sin[x],x]")
        self.assertIsNone(cell.plot_widget)
        self.assertFalse(cell.cell.plot_ready)
        cell.editor.setFocus()
        window.run_selected()
        self.wait_for_engine()
        self.assertEqual(cell.cell.output.expression, "cos(x)")
        result = cell.output_box.findChild(FormulaLabel, "result")
        self.assertTrue(result.render_key[1])
        self.assertIsNone(cell.plot_widget)
        for source in ("Plot[x,{x,1,0}]", "DensityPlot[x,{x,0,1}]"):
            cell.editor.setPlainText(source)
            self.assertIsNone(cell.cell.output)
            window.run_selected()
            self.wait_for_engine()
            self.assertEqual(cell.cell.output.status, "INVALID_REQUEST")
            self.assertFalse(cell.cell.plot_ready)
            self.assertIsNone(cell.plot_widget)

        cell.editor.setPlainText("(x+1)^2")
        self.assertFalse(cell.controls.isHidden())
        window.run_selected()
        self.wait_for_engine()
        self.assertEqual(cell.cell.output.expression, "1 + 2*x + x^2")

    def test_session_shift_enter_definitions_history_and_document_isolation(self):
        window = self.window
        for source, expected in (
            ("a=5", "5"), ("a^2", "25"), ("f[x_]:=x^2+3*x+2", "2 + 3*x + x^2"),
            ("f[5]", "42"), ("%+1", "43"), ("Out[2]", "25"),
        ):
            cell = window.cells[-1]
            cell.editor.setPlainText(source)
            cell.editor.setFocus()
            QTest.keyClick(cell.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
            self.wait_for_engine()
            self.assertEqual(cell.cell.output.expression, expected, cell.cell.output.error)
            self.assertIs(window.active, window.cells[-1])
        self.assertEqual(len(window.session.history), 6)
        failed = window.cells[-1]
        failed.editor.setPlainText("a=1/0")
        window.run_selected()
        self.wait_for_engine()
        self.assertTrue(failed.cell.output.error)
        failed.editor.setPlainText("a")
        window.run_selected()
        self.wait_for_engine()
        self.assertEqual(failed.cell.output.expression, "5")

        other = NotebookWindow()
        try:
            other.reset_document([Cell(text="a=7"), Cell(text="a^2")])
            other.run_all()
            deadline = time.monotonic() + 10
            while other.worker is not None and time.monotonic() < deadline:
                QTest.qWait(10)
            self.assertIsNone(other.worker)
            self.assertEqual(other.cells[1].cell.output.expression, "49")
            self.assertIsNot(other.session, window.session)
            window.run_selected()
            self.wait_for_engine()
            self.assertEqual(failed.cell.output.expression, "5")
        finally:
            other.dirty = False
            other.close()
            other.deleteLater()
        window.reset_document([Cell(text="a")])
        window.run_selected()
        self.wait_for_engine()
        self.assertEqual(window.cells[0].cell.output.expression, "a")
        self.assertEqual(window.session.history, (HistoryEntry("math", "a"),))

    def test_session_graphs_save_restore_and_full_replay(self):
        window = self.window
        sources = [
            "a=5", "a^2", "f(x)=x^2+a*x+2", "Out[2]", "a=99",
            "Plot[f[x],{x,-3,3}]", "Plot3D[f[x]+y,{x,-1,1},{y,-1,1}]",
            'ParametricPlot[{Cos[t],Sin[t]},{t,0,2*Pi},LineColor->"red",LineWidth->2]',
            "ParametricPlot3D[{Cos[t],Sin[t],t},{t,0,6*Pi}]",
            'DensityPlot[Sin[u]^2*Sin[v]^2,{u,0,Pi},{v,0,Pi},ColorMap->"plasma",ColorBar->True]',
            'ContourPlot[f[u]+v,{u,0,1},{v,0,1},Levels->8,LineStyle->"dashed"]',
        ]
        window.reset_document([Cell(text=source) for source in sources])
        window.add_group(window.cells[5], window.cells[-1], True)
        window.sync_groups()
        window.run([index for index in range(len(sources)) if index != 4])
        self.wait_for_engine()
        self.assertIsNone(window.cells[4].cell.output)
        self.assertEqual(window.cells[3].cell.output.expression, "25")
        kinds = ["plot2d", "plot3d", "parametric2d", "parametric3d", "density", "contour"]
        graphs = [widget.rendered_output for widget in window.cells[5:]]
        self.assertEqual([data.plot_kind for data in graphs], kinds)
        self.assertTrue(all(widget.cell.plot_ready and widget.plot_widget is not None for widget in window.cells[5:]))
        self.assertTrue(window.cells[-1].isHidden())
        np.testing.assert_allclose(graphs[0].y, graphs[0].x**2 + 5*graphs[0].x + 2)
        np.testing.assert_allclose(graphs[3].x, np.cos(graphs[3].z))
        self.assertEqual(graphs[2].style, PlotStyle(line_color="red", line_width=2))
        self.assertEqual(window.cells[8].plot_widget.axes.name, "3d")
        self.assertEqual(window.cells[9].plot_widget.axes.get_xlabel(), "u")
        self.assertEqual(window.cells[9].plot_widget.axes.get_ylabel(), "v")
        self.assertIsNotNone(window.cells[9].plot_widget.colorbar)
        self.assertEqual(graphs[5].style.levels, 8)
        self.assertEqual(len(window.session.history), len(sources)-1)
        self.assertTrue(all(entry == HistoryEntry("plot") for entry in window.session.history[-6:]))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session-graphs.wun"
            expected = [widget.cell for widget in window.cells]
            self.assertTrue(window.write_path(path))
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            self.assertEqual([widget.cell for widget in window.cells], expected)
            self.assertIsNone(window.cells[4].cell.output)
            self.assertFalse(window.dirty)
            self.assertTrue(window.cells[-1].isHidden())
            for widget, data in zip(window.cells[5:], graphs):
                restored = widget.rendered_output
                self.assertEqual(restored.plot_kind, data.plot_kind)
                self.assertEqual(restored.style, data.style)
                np.testing.assert_array_equal(restored.x, data.x)
                np.testing.assert_array_equal(restored.y, data.y)
                if data.z is not None:
                    np.testing.assert_array_equal(restored.z, data.z)
            self.assertEqual(len(window.session.history), len(sources)-1)
            window.run_all()
            self.wait_for_engine()
            self.assertEqual(window.cells[4].cell.output.expression, "99")
            line = window.cells[5].rendered_output
            np.testing.assert_allclose(line.y, line.x**2 + 99*line.x + 2)
            history = window.session.history
            window.run_all()
            self.wait_for_engine()
            self.assertEqual(window.session.history, history)
            np.testing.assert_array_equal(window.cells[5].rendered_output.y, line.y)

    def test_restore_skips_edited_inputs_and_preserves_saved_results(self):
        window = self.window
        window.reset_document([Cell(text="a=5"), Cell(text="a^2"), Cell(text="Plot[a*x,{x,0,1}]")])
        window.run_all()
        self.wait_for_engine()
        window.cells[0].editor.setPlainText("a=9")
        self.assertIsNone(window.cells[0].cell.output)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "edited.wun"
            self.assertTrue(window.write_path(path))
            expected = load(path)
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            self.assertEqual([widget.cell for widget in window.cells], expected)
            self.assertEqual(window.cells[1].cell.output.expression, "25")
            self.assertEqual(window.cells[1].state.text(), tr("세션 재평가 결과 다름 · 저장 결과"))
            self.assertEqual(window.cells[1].output_caption.text(), "Out[]")
            self.assertTrue(window.cells[2].cell.plot_ready)
            self.assertIsNone(window.cells[2].plot_widget)
            self.assertEqual(window.cells[2].state.text(), tr("그래프 복원 오류"))
            self.assertEqual(window.cells[2].execution_number, None)
            self.assertFalse(window.dirty)
            self.assertEqual(len(window.session.history), 2)
            window.run_all()
            self.wait_for_engine()
            self.assertEqual(window.cells[1].cell.output.expression, "81")
            graph = window.cells[2].rendered_output
            np.testing.assert_allclose(graph.y, 9*graph.x)

    def test_v1_document_reconstructs_only_saved_scalar_results(self):
        window = self.window
        window.reset_document([Cell(text="(x+1)^2"), Cell(text="Out[1]")])
        window.run([0])
        self.wait_for_engine()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy-v1.wun"
            self.assertTrue(window.write_path(path))
            document = json.loads(path.read_text(encoding="utf-8"))
            document["version"] = 1
            for cell in document["cells"]:
                for name in ("plot_ready", "y_lower", "y_upper"):
                    cell.pop(name)
            path.write_text(json.dumps(document), encoding="utf-8")
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            self.assertEqual(window.cells[0].cell.output.expression, "1 + 2*x + x^2")
            self.assertIsNone(window.cells[1].cell.output)
            self.assertEqual(window.session.history, (HistoryEntry("math", "1 + 2*x + x^2"),))
            window.select_cell(window.cells[1])
            window.run_selected()
            self.wait_for_engine()
            self.assertEqual(window.cells[1].cell.output.expression, "1 + 2*x + x^2")
            self.assertTrue(window.write_path(path))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["version"], 2)

    def test_mathematica_open_export_and_reopen(self):
        window = self.window
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "original.nb"
            data = ('Notebook[{Cell["Note", "Text"], '
                    'Cell[BoxData[RowBox[{"Expand","[","(","x","+","1",")","^","2","]"}]], "Input"], '
                    'Cell[BoxData["7"], "Output"]}]')
            path.write_text(data, encoding="utf-8")
            with patch("main.QFileDialog.getOpenFileName", return_value=(str(path), "")) as dialog:
                window.open_action.trigger()
            self.assertIn("*.nb", dialog.call_args.args[-1])
            self.assertIsNone(window.path)
            self.assertEqual(window.external_source, path)
            self.assertEqual(len(window.cells), 2)
            self.assertEqual(window.cells[1].cell.text, "Expand[(x+1)^2]")
            self.assertIsNone(window.worker)
            self.assertIsNone(window.cells[1].cell.output)
            window.run_all()
            self.wait_for_engine()
            self.assertEqual(window.cells[1].cell.output.expression, "1 + 2*x + x^2")
            with patch("main.QMessageBox.critical") as warning:
                self.assertFalse(window.write_nb_path(path))
                warning.assert_called_once()
            target = Path(folder) / "export.nb"
            with patch("main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                window.save_nb_action.trigger()
            self.assertTrue(target.read_text(encoding="utf-8").startswith("Notebook[{"))
            with patch("main.QMessageBox.critical") as warning:
                self.assertFalse(window.write_nb_path(target.with_suffix("")))
                warning.assert_called_once()
            self.assertEqual(path.read_text(encoding="utf-8"), data)
            self.assertTrue(window.open_path(target))
            self.assertEqual(window.cells[0].cell.text, "Note")
            self.assertIsNone(window.cells[1].cell.output)
            native = Path(folder) / "native.wun"
            self.assertTrue(window.write_path(native))
            self.assertEqual(load(native)[1].text, "Expand[(x+1)^2]")

    def test_nb_copy_preserves_raw_outputs_through_native_save_and_marks_stale(self):
        window = self.window
        data = (b'Notebook[{Cell["Note","Text"],Cell[BoxData["1+1"],"Input"],'
                b'Cell[BoxData["2"],"Output"],Cell[BoxData[UnknownBox[foo]],"Output"]}]')
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "source.nb"
            original.write_bytes(data)
            self.assertTrue(window.open_path(original))
            window.cells[0].editor.setPlainText("Changed")
            native = Path(folder) / "copy.wun"
            self.assertTrue(window.write_path(native))
            self.assertTrue(window.open_path(native))
            target = Path(folder) / "copy.nb"
            with patch("main.QMessageBox.warning", return_value=QMessageBox.StandardButton.Cancel):
                self.assertFalse(window.write_nb_path(target))
            self.assertFalse(target.exists())
            with patch("main.QMessageBox.warning", return_value=QMessageBox.StandardButton.Save):
                self.assertTrue(window.write_nb_path(target))
            self.assertEqual(target.read_bytes(), data.replace(b'"Note"', b'"Changed"'))
            self.assertEqual(original.read_bytes(), data)
            self.assertTrue(window.open_path(target))
            window.cells[1].editor.setPlainText("2+2")
            box = window.cells[1].findChild(QWidget, "mathematicaOutput")
            self.assertIn(tr("수정 전 입력의 저장 결과 · 재계산 필요"),
                          [child.text() for child in box.findChildren(QLabel)])
            self.assertTrue(window.write_path(native))
            self.assertTrue(window.open_path(native))
            self.assertTrue(window.cells[1].cell.mathematica_stale)
            self.assertIsNone(window.worker)
            self.assertEqual(window.session.history, ())
            window.add_cell(Cell(text="x"))
            with patch("main.QMessageBox.critical") as failure:
                self.assertFalse(window.write_nb_path(target))
            failure.assert_called_once()
            self.assertEqual(target.read_bytes(), data.replace(b'"Note"', b'"Changed"'))

    def test_saved_mathematica_output_visible_without_entering_evaluation_history(self):
        window = self.window
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "cached.nb"
            data = ('Notebook[{'
                    'Cell[BoxData["UnavailableMethod[x]"],"Input"],'
                    'Cell[BoxData["9000"],"Output"],'
                    'Cell["<b>saved text</b>","Output"],'
                    'Cell[BoxData["Out[1]+1"],"Input"],'
                    'Cell[BoxData["2+3"],"Input"],'
                    'Cell[BoxData["9999"],"Output"]}]')
            source.write_text(data, encoding="utf-8")
            self.assertTrue(window.open_path(source))
            self.app.processEvents()
            self.assertEqual(window.session.history, ())
            self.assertIsNone(window.worker)
            stale = window.cells[0].findChildren(QLabel, "mathematicaOutputValue")
            self.assertEqual([result.text() for result in stale], ["9000", "<b>saved text</b>"])
            self.assertTrue(all(result.isVisible() and result.textFormat() == Qt.TextFormat.PlainText
                                for result in stale))
            native = Path(folder) / "cached.wun"
            self.assertTrue(window.write_path(native))
            self.assertTrue(window.open_path(native))
            self.app.processEvents()
            self.assertEqual(window.session.history, ())
            self.assertIsNone(window.worker)
            saved = window.cells[0].findChild(QLabel, "mathematicaOutputValue")
            self.assertEqual(saved.text(), "9000")
            self.assertTrue(saved.isVisible())
            output_box = window.cells[0].findChild(QWidget, "mathematicaOutput")
            self.assertIn(tr("Mathematica에서 저장된 결과"),
                          [label.text() for label in output_box.findChildren(QLabel)])

            window.run_all()
            self.wait_for_engine()
            self.assertNotEqual(window.cells[0].cell.output.status, "OK")
            self.assertNotEqual(window.cells[1].cell.output.status, "OK")
            self.assertEqual(window.cells[2].cell.output.expression, "5")
            self.assertEqual(window.cells[2].cell.mathematica_outputs, ["9999"])
            self.assertEqual(window.session.history[-1].expression, "5")
            self.assertTrue(saved.isVisible())
            self.assertEqual(source.read_text(encoding="utf-8"), data)

    def test_saved_mathematica_graph_shows_inline_and_reopens_without_execution(self):
        window = self.window
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "sample.nb"
            native = Path(folder) / "saved-graphic.wun"
            source.write_text('Notebook[{Cell["unavailable[x]","Input"],'
                              'Cell[BoxData[Graphics3DBox[LineBox[{{0,0,0},{1,2,3}}]]],"Output"]}]',
                              encoding="utf-8")
            self.assertTrue(window.open_path(source))
            self.app.processEvents()
            plot = window.cells[0].findChild(QWidget, "mathematicaSavedGraphic")
            self.assertTrue(plot.isVisible())
            self.assertEqual(plot.axes.name, "3d")
            self.assertEqual(len(plot.axes.lines), 1)
            self.assertTrue(window.write_path(native))
            self.assertTrue(window.open_path(native))
            plot = window.cells[0].findChild(QWidget, "mathematicaSavedGraphic")
            np.testing.assert_array_equal(plot.axes.lines[0].get_data_3d()[2], [0, 3])
            self.assertEqual(window.session.history, ())
            self.assertIsNone(window.worker)

    def test_graphics_row_reflows_mixed_plots_between_notes_and_reopens(self):
        window = self.window
        source = ("GraphicsRow[{Plot[x,{x,-1,1}],Plot3D[x*y,{x,-1,1},{y,-1,1}],"
                  "Plot[Sin[x],{x,-1,1}],Plot[Cos[x],{x,-1,1}],"
                  "Plot[x^2,{x,-1,1}],Plot[x^3,{x,-1,1}]}]")
        window.resize(1440, 720)
        window.reset_document([Cell(kind="text", text="Heading"), Cell(text=source),
                               Cell(kind="text", text="Next note")])
        window.run_all()
        self.wait_for_engine()

        def check_layout(columns):
            before, cell, after = window.cells
            row = cell.plot_widget
            self.assertEqual(row.columns, columns)
            self.assertGreaterEqual(row.height(), row.minimumSizeHint().height())
            self.assertLessEqual(row.height(), row.sizeHint().height())
            self.assertEqual(window.scroll.horizontalScrollBar().maximum(), 0)
            self.assertLess(before.geometry().bottom(), cell.y())
            self.assertLess(cell.geometry().bottom(), after.y())
            for index, plot in enumerate(row.plots):
                self.assertTrue(row.rect().contains(plot.geometry()))
                self.assertGreaterEqual(plot.canvas.height(), plot.canvas.minimumHeight())
                for earlier in row.plots[:index]:
                    self.assertFalse(plot.geometry().intersects(earlier.geometry()))
            self.assertEqual(row.plots[2].y() > row.plots[0].y(), columns == 2)
            return row

        QTest.qWait(100)
        row = check_layout(3)
        active = row.plots[1]
        active.canvas.setFocus()
        window.resize(860, 720)
        QTest.qWait(40)
        check_layout(2)
        self.assertIs(row.active_plot, active)
        self.assertTrue(active.canvas.hasFocus())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mixed.wun"
            self.assertTrue(window.write_path(path))
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            QTest.qWait(100)
            row = check_layout(2)
            stacked_height = row.height()
            window.resize(1440, 720)
            QTest.qWait(40)
            self.assertLess(check_layout(3).height(), stacked_height)
            self.assertEqual([widget.cell.text for widget in window.cells], ["Heading", source, "Next note"])

    def test_show_uses_one_canvas_and_can_expand_view_to_all_layers(self):
        window = self.window
        graphs = "Plot[x,{x,0,1}],Plot[2*x,{x,2,3},PlotStyle->Red]"
        spatial = ("Show[Plot3D[x+y,{x,0,1},{y,0,1}],"
                   "ParametricPlot3D[{t,t,4t},{t,0,1},PlotStyle->Red],PlotRange->All]")
        window.reset_document([Cell(text=f"Show[{graphs}]"),
                               Cell(text=f"Show[{graphs},PlotRange->All]"), Cell(text=spatial)])
        window.run_all()
        self.wait_for_engine()
        first, whole, overlay = (widget.plot_widget.axes for widget in window.cells)
        self.assertEqual(len(first.lines), 2)
        self.assertEqual(len(whole.lines), 2)
        self.assertEqual(first.get_xlim(), (0, 1))
        self.assertGreaterEqual(whole.get_xlim()[1], 3)
        self.assertEqual(overlay.name, "3d")
        self.assertEqual(len(overlay.lines), 1)
        self.assertEqual(len(overlay.collections), 1)
        self.assertGreaterEqual(overlay.get_zlim()[1], 4)
        self.assertEqual(window.session.history, (HistoryEntry("plot"),) * 3)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "show.wun"
            self.assertTrue(window.write_path(path))
            self.assertTrue(window.open_path(path))
            self.wait_for_engine()
            self.assertEqual(len(window.cells[2].plot_widget.axes.lines), 1)

    def test_mathematica_distinguishes_absent_and_unsupported_saved_outputs(self):
        from wolfram_notebook import MAX_BYTES

        window = self.window
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "sample.nb"
            source.write_text('Notebook[{Cell["x","Input"]}]', encoding="utf-8")
            self.assertTrue(window.open_path(source))
            self.assertIn(tr("저장된 출력이 없습니다."), window.statusBar().currentMessage())
            self.assertIsNone(window.cells[0].findChild(QLabel, "mathematicaOutputNotice"))
            source.write_text('Notebook[{Cell["x","Input"],'
                              'Cell[BoxData[GraphicsBox[{}]],"Output"]}]', encoding="utf-8")
            self.assertTrue(window.open_path(source))
            self.app.processEvents()
            expected = tr("표시할 수 없는 저장 출력 {count}개.", count=1)
            self.assertIn(expected, window.statusBar().currentMessage())
            notice = window.cells[0].findChild(QLabel, "mathematicaOutputNotice")
            self.assertTrue(notice.isVisible())
            self.assertEqual(notice.text(), expected)
            native = Path(folder) / "sampler.wun"
            self.assertTrue(window.write_path(native))
            self.assertTrue(window.open_path(native))
            self.assertEqual(window.cells[0].findChild(QLabel, "mathematicaOutputNotice").text(), expected)
            self.assertEqual(window.session.history, ())
            self.assertIsNone(window.worker)
            source.write_bytes(b" " * (MAX_BYTES * 2))
            with patch("main.QMessageBox.critical") as error:
                self.assertFalse(window.open_path(source))
            self.assertEqual(error.call_args.args[2], tr(
                "Mathematica 노트북이 읽기 한도를 초과합니다. 파일 {size} MiB, 한도 {limit} MiB.",
                size="8.00", limit="4"))
            self.assertEqual(window.path, native)

    def test_matlab_open_compute_export_and_reopen(self):
        window = self.window
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.m"
            data = "% note\na=3;\nfplot(@(x) a.*sin(x), [0 2*pi]);\n"
            path.write_text(data, encoding="utf-8")
            self.assertTrue(window.open_path(path))
            self.assertIsNone(window.worker)
            self.assertEqual(window.cells[0].cell.text, "note")
            window.run_all()
            self.wait_for_engine()
            self.assertEqual(window.cells[1].cell.output.expression, "3")
            self.assertTrue(window.cells[2].cell.plot_ready)
            with patch("main.QMessageBox.critical") as warning:
                self.assertFalse(window.write_external_path(path, ".m"))
                warning.assert_called_once()
            exported = Path(folder) / "output.m"
            with patch("main.QFileDialog.getSaveFileName", return_value=(str(exported), "")):
                window.save_m_action.trigger()
            self.assertIn("fplot", exported.read_text(encoding="utf-8"))
            self.assertEqual(path.read_text(encoding="utf-8"), data)
            self.assertTrue(window.open_path(exported))
            self.assertIsNone(window.cells[1].cell.output)
            self.assertFalse(window.cells[2].cell.plot_ready)

    def test_unsupported_matlab_opens_full_source_without_replacing_notebook(self):
        window = self.window
        original = window.cells[0]
        data = "a = 3;\nfigure();\nb = 4;\n"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.m"
            path.write_bytes(data.encode("utf-8"))
            with patch("main.QFileDialog.getOpenFileName", return_value=(str(path), "")):
                window.open_document()
            preview = window.findChild(QDialog, "matlabSource")
            self.assertTrue(preview.isVisible())
            source = preview.findChild(QPlainTextEdit, "matlabSourceText")
            self.assertTrue(source.isReadOnly())
            self.assertEqual(source.toPlainText(), data)
            self.assertEqual(source.textCursor().selectedText(), "figure();")
            self.assertIn("2", preview.findChild(QLabel).text())
            self.assertIs(window.cells[0], original)
            self.assertIsNone(window.external_source)
            self.assertIsNone(window.worker)
            self.assertEqual(window.session.history, ())
            self.assertEqual(path.read_bytes(), data.encode("utf-8"))
            preview.close()

    def test_render_and_invalid_document(self):
        self.assertEqual(math_html("x^12 < 2"), "x<sup>12</sup> &lt; 2")
        self.assertEqual(math_html("x^(1/2)"), "x^(1/2)")
        self.assertEqual(math_html("2*x"), "2 · x")
        self.assertEqual(math_html("2^3^2"), "2^3^2")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.wun"
            path.write_text('{"format":"whales-union-notebook","version":3,"cells":[]}', encoding="utf-8")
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
        last_formula = window.cells[-1].findChild(FormulaLabel)
        self.assertFalse(last_formula.requested)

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
        self.assertFalse(first.steps_button.isChecked())
        self.assertTrue(steps_box.isHidden())
        first.steps_button.click()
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

    def test_mathtext_translation_preserves_grouping(self):
        cases = {
            "(x+1)/(x-1)": r"\frac{x+1}{x-1}",
            "8/4/2": r"\frac{\frac{8}{4}}{2}",
            "8/(4/2)": r"\frac{8}{\frac{4}{2}}",
            "-x^2": r"-x^{2}",
            "(-x)^2": r"\left(-x\right)^{2}",
            "2^3^2": r"2^{3^{2}}",
            "x^(-1/2)": r"x^{\frac{-1}{2}}",
            "1/2x": r"\frac{1}{2}\cdot x",
            "sqrt(1-x^2)": r"\sqrt{1-x^{2}}",
            "log(abs(x))": r"\log\left(\left|x\right|\right)",
            "pi/2": r"\frac{\pi}{2}",
            "x in {-sqrt(2), sqrt(2)}": r"x\in\left\{-\sqrt{2},\;\sqrt{2}\right\}",
            "x != 0": r"x \ne 0",
            "x^2 → 2*x": r"x^{2}\;\longrightarrow\;2\cdot x",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(to_mathtext(source, calculus=True), expected)
        self.assertEqual(to_mathtext("pi/2"), r"\frac{\mathit{pi}}{2}")
        self.assertIsNone(to_mathtext(r"\input{file}"))
        self.assertIsNone(to_mathtext("x^(1/2"))
        self.assertIsNone(to_mathtext("unknown(x)"))

    def test_mathtext_render_cache_and_source(self):
        window = self.window
        window.reset_document([Cell(text="1/(1+x^2)", operation="DEFINITE_INTEGRAL", lower="-1", upper="1")])
        window.run_selected()
        self.wait_for_engine()
        cell = window.cells[0]
        source = cell.cell.output.expression
        result = cell.findChild(FormulaLabel, "result")
        labels = cell.findChildren(FormulaLabel)
        for widget in labels:
            widget.request_render()
        self.wait_for_mathtext()
        self.assertTrue(all(widget.mask is not None for widget in labels))
        self.assertEqual(result.source, source)
        self.assertFalse(result.pixmap().isNull())
        self.assertGreaterEqual(result.height(), result.pixmap().deviceIndependentSize().height())
        QTest.keyClick(result, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.app.clipboard().text(), source)
        color = result.presentation[0]
        window.set_theme(True)
        self.assertNotEqual(result.presentation[0], color)

        duplicate = FormulaLabel(source, window.formula_renderer, calculus=True, name="result", points=16)
        duplicate.resize(500, 80)
        duplicate.request_render()
        self.assertIs(duplicate.mask, result.mask)
        duplicate.resize(10, 80)
        duplicate.refresh()
        self.assertEqual(duplicate.text(), source)
        duplicate.resize(500, 80)
        duplicate.refresh()
        self.assertFalse(duplicate.pixmap().isNull())
        unsupported = FormulaLabel("<unsupported>", window.formula_renderer)
        unsupported.request_render()
        self.wait_for_mathtext()
        self.assertIsNone(unsupported.mask)
        self.assertEqual(unsupported.text(), unsupported.source)
        self.assertEqual(unsupported.textFormat(), Qt.TextFormat.PlainText)

    def wait_for_mathtext(self):
        # QTest.qWait keeps the GIL during most of the native wait on Windows.
        deadline = time.monotonic() + 15
        while self.window.formula_renderer.pending and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertFalse(self.window.formula_renderer.pending)


if __name__ == "__main__":
    unittest.main()
