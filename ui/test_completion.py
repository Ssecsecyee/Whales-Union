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
from advanced_commands import (
    ADVANCED_GRAPH_COMMANDS, GRAPH_COMMANDS, GRAPH_LAYOUT_COMMANDS, _OPTIONS_BY_KIND, parse_advanced_command,
)
from commands import COMMAND_ARITIES, FUNCTION_ALIASES, parse_command
from completion import COMMAND_HELP, attach, completion_entries
from plot import COLOR_MAPS, LEGEND_VALUES, LINE_COLORS, LINE_STYLES, PlotStyle


class CatalogTests(unittest.TestCase):
    def test_solve_real_domain_candidate(self):
        self.assertEqual([entry.name for entry in completion_entries("Solve[x^2==1,x,")], ["Reals"])
        self.assertIn("Reals", COMMAND_HELP["Solve"][0])

    def test_context_and_parser_catalog_agree(self):
        root = completion_entries("")
        commands = {entry.name for entry in root if entry.opening == "["}
        self.assertEqual(commands, set(COMMAND_ARITIES) | set(ADVANCED_GRAPH_COMMANDS) | GRAPH_LAYOUT_COMMANDS)
        self.assertEqual(commands, set(COMMAND_HELP))
        self.assertEqual({entry.name for entry in root if entry.opening == "("}, set(FUNCTION_ALIASES))
        self.assertTrue(all(entry.signature and entry.help for entry in root))

        for command in ("D", "Integrate", "Plot", "Plot3D", *ADVANCED_GRAPH_COMMANDS):
            functions = completion_entries(command + "[")
            self.assertEqual({entry.name.lower() for entry in functions}, set(FUNCTION_ALIASES))
            self.assertTrue(all(entry.opening == "[" for entry in functions))
        for command in ("Expand", "Factor", "Solve", "UnknownPlot"):
            self.assertEqual(completion_entries(command + "["), [])
        self.assertEqual(completion_entries("D[x,x] + "), [])
        self.assertTrue(all(entry.opening == "(" for entry in completion_entries("x+")))
        self.assertTrue(all(entry.opening == "(" for entry in completion_entries("", commands=False)))

    def test_insertable_function_aliases(self):
        for entry in completion_entries("Plot["):
            with self.subTest(name=entry.name):
                request = parse_command(f"Plot[{entry.name}[x],{{x,0,1}}]")
                self.assertEqual(request.text, FUNCTION_ALIASES[entry.name.lower()] + "(x)")

    def test_advanced_signatures_and_style_examples_execute_with_parser(self):
        sources = {
            "Plot": ("Sin[x],{x,0,Pi}", "expr,{x,a,b}"),
            "Plot3D": ("x*y,{x,0,1},{y,0,1}", "expr,{x,a,b},{y,c,d}"),
            "ParametricPlot": ("{Cos[t],Sin[t]},{t,0,Pi}", "{fx,fy},{t,a,b}"),
            "ParametricPlot3D": ("{Cos[t],Sin[t],t},{t,0,Pi}", "{fx,fy,fz},{t,a,b}"),
            "DensityPlot": ("Sin[x]*Cos[y],{x,-1,1},{y,-1,1}", "expr,{x,a,b},{y,c,d}"),
            "ContourPlot": ("x^2+y^2,{x,-1,1},{y,-1,1}", "expr,{x,a,b},{y,c,d}"),
        }
        for entry in completion_entries(""):
            if entry.name not in GRAPH_COMMANDS:
                self.assertFalse(entry.details)
                continue
            with self.subTest(command=entry.name):
                kind = GRAPH_COMMANDS[entry.name][0]
                arguments, signature = sources[entry.name]
                self.assertEqual(entry.signature, f"{entry.name}[{signature}]")
                examples = [line.split(" (", 1)[0] for line in entry.details.splitlines()[1:]]
                self.assertEqual({example.split("->")[0] for example in examples}, _OPTIONS_BY_KIND[kind])
                for example in examples:
                    spec = parse_advanced_command(f"{entry.name}[{arguments},{example}]")
                    self.assertEqual(spec.kind, kind)
                    self.assertEqual(spec.style, PlotStyle())
                for option, choices in (("ColorMap", COLOR_MAPS), ("LineColor", LINE_COLORS),
                                        ("LineStyle", LINE_STYLES)):
                    if option in _OPTIONS_BY_KIND[kind]:
                        self.assertIn(", ".join(choices), entry.details)

    def test_style_option_candidates_are_contextual(self):
        styles = completion_entries("Plot[x,{x,0,1},PlotStyle->")
        self.assertEqual({entry.name for entry in styles},
                         {name.capitalize() for name in LINE_COLORS} | {"Directive[Blue,AbsoluteThickness[3]]"})
        for entry in styles:
            parse_advanced_command(f"Plot[x,{{x,0,1}},PlotStyle->{entry.value}]")
        self.assertNotIn("PlotStyle", {entry.name for entry in completion_entries('Plot[x,{x,0,1},LineColor->"red",')})
        self.assertNotIn("PlotStyle", {entry.name for entry in completion_entries("Plot3D[x*y,{x,0,1},{y,0,1},")})
        entries = completion_entries("Plot[x,{x,0,1},")
        self.assertEqual({entry.name for entry in entries}, _OPTIONS_BY_KIND["plot2d"])
        self.assertEqual({entry.name for entry in completion_entries("Plot[x,{x,0,1},Axes->False,")},
                         _OPTIONS_BY_KIND["plot2d"] - {"Axes"})
        self.assertTrue(all(entry.opening == "[" for entry in completion_entries("Plot[x,{x,0,")))
        self.assertEqual({entry.name for entry in completion_entries("Plot3D[x*y,{x,0,1},{y,0,1},")},
                         _OPTIONS_BY_KIND["plot3d"])
        self.assertEqual({entry.name for entry in completion_entries("Plot[x,{x,0,1},Axes->")},
                         {"True", "False"})
        self.assertEqual({entry.name for entry in completion_entries('Plot[x,{x,0,1},LineColor->"')},
                         set(LINE_COLORS))
        self.assertEqual({entry.name for entry in completion_entries("Plot[x,{x,0,1},PlotLegends->")},
                         set(LEGEND_VALUES))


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

    def test_advanced_command_prefixes_and_style_help_in_popup(self):
        for prefix, command, option in (
            ("Par", "ParametricPlot3D", 'LineColor->"blue"'),
            ("Den", "DensityPlot", 'ColorMap->"viridis"'),
            ("Cont", "ContourPlot", "Levels->12"),
        ):
            with self.subTest(command=command):
                self.editor.setPlainText("")
                self.editor.setFocus()
                self.type_text(prefix)
                popup = self.controller.popup
                self.assertTrue(popup.isVisible())
                if prefix == "Par":
                    self.assertEqual(self.controller.completer.completionCount(), 2)
                    QTest.keyClick(self.editor, Qt.Key.Key_Down)
                current = popup.currentIndex()
                self.assertTrue(current.data().startswith(command + "["))
                self.assertIn(option, current.data(Qt.ItemDataRole.ToolTipRole))
                QTest.keyClick(self.editor, Qt.Key.Key_Tab)
                self.assertEqual(self.editor.toPlainText(), command + "[]")
                self.assertEqual(self.editor.textCursor().position(), len(command) + 1)
                coordinate_list = "{" if command.startswith("Parametric") else ""
                self.type_text(coordinate_list)
                self.type_text("Si")
                self.assertTrue(popup.isVisible())
                QTest.keyClick(self.editor, Qt.Key.Key_Return)
                self.assertEqual(self.editor.toPlainText(), command + "[" + coordinate_list + "Sin[]]")

    def test_existing_delimiter_and_word_suffix_are_preserved(self):
        self.editor.setPlainText("Plot[SiCos[x],{x,0,1}]")
        cursor = self.editor.textCursor()
        cursor.setPosition(7)
        self.editor.setTextCursor(cursor)
        self.controller.refresh()
        self.assertTrue(self.controller.popup.isVisible())
        QTest.keyClick(self.editor, Qt.Key.Key_Tab)
        self.assertEqual(self.editor.toPlainText(), "Plot[Sin[x],{x,0,1}]")

    def test_option_popup_after_comma_inserts_editable_default(self):
        self.editor.setPlainText("Plot[x,{x,0,1}]")
        cursor = self.editor.textCursor()
        cursor.setPosition(len(self.editor.toPlainText()) - 1)
        self.editor.setTextCursor(cursor)
        self.type_text(",")
        self.assertTrue(self.controller.popup.isVisible())
        self.assertEqual(self.controller.completer.completionCount(), len(_OPTIONS_BY_KIND["plot2d"]))
        self.type_text("Ax")
        self.assertTrue(self.controller.popup.isVisible())
        QTest.keyClick(self.editor, Qt.Key.Key_Tab)
        self.assertEqual(self.editor.toPlainText(), "Plot[x,{x,0,1},Axes->True]")
        self.assertEqual(self.editor.textCursor().selectedText(), "True")
        self.type_text("False")
        self.assertFalse(parse_advanced_command(self.editor.toPlainText()).style.axes)
        self.editor.setPlainText('Plot[x,{x,0,1},LineColor->""]')
        cursor = self.editor.textCursor()
        cursor.setPosition(len(self.editor.toPlainText()) - 2)
        self.editor.setTextCursor(cursor)
        self.type_text("re")
        self.assertTrue(self.controller.popup.isVisible())
        QTest.keyClick(self.editor, Qt.Key.Key_Return)
        self.assertEqual(self.editor.toPlainText(), 'Plot[x,{x,0,1},LineColor->"red"]')
        self.assertEqual(parse_advanced_command(self.editor.toPlainText()).style.line_color, "red")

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
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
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
        advanced = "ContourPlot[Sin[x],{x,0,Pi},{y,0,2},Levels->12]"
        self.editor.setPlainText(advanced)
        highlighter.rehighlight()
        self.app.processEvents()
        self.assertEqual(color_at(advanced.index("ContourPlot")), dark[0])
        self.assertEqual(color_at(advanced.index("Levels")), dark[2])
        self.assertEqual(self.editor.toPlainText(), advanced)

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
                           Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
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
