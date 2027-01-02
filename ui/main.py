"""Whales Union's native Qt notebook application."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from locale_ui import current_language, diagnostic, language_settings, preferred_language, set_language, tr

from PySide6.QtCore import QIODevice, QLibraryInfo, QRect, QSaveFile, QSize, Qt, QThread, QTimer, QTranslator, Signal
from PySide6.QtGui import (
    QAction, QActionGroup, QCloseEvent, QColor, QFont, QFontDatabase, QIcon, QKeySequence,
    QPalette, QShortcut, QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
    QToolBar, QToolButton, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bindings" / "python"))
from whales_union import Engine, Operation
from notebook import Cell, CellGroup, Output, OPERATIONS, PLOT_KINDS, VARIABLE_OPERATIONS, encode, read_document
from wolfram_notebook import MathematicaSizeLimit, encode_nb, read_nb
from matlab_script import UnsupportedMatlabSyntax, encode_m, read_m
from commands import command_name, parse_command, plot_axis_names
from command_help import CommandHelpDialog, command_at_cursor
from diagnostics import cell_diagnostic
from editor import DirectEditor, ExpressionEditor, NotebookTextEdit, STRUCTURE_TEMPLATES, TEMPLATES
from structured_input import DIRECT_INPUTS, direct_fields
from formula import FormulaLabel, FormulaRenderer, math_html, to_mathtext
from session import NotebookSession

if TYPE_CHECKING:
    from plot import PlotData, PlotGroup


CELL_NAMES = {"math": "수식", "text": "텍스트", "plot2d": "2D 그래프", "plot3d": "3D 그래프"}


def label(text: str, name: str = "", *, rich: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


class NotebookCommandBar(QToolBar):
    """A single row of common actions with native overflow handling."""

    def __init__(self, parent, commands):
        super().__init__(tr("노트북 명령"), parent)
        self.setObjectName("notebookCommands")
        self.setMovable(False)
        self.setFloatable(False)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        brand = QWidget()
        layout = QHBoxLayout(brand)
        layout.setContentsMargins(5, 0, 5, 0)
        icon = QLabel()
        icon.setPixmap(parent.windowIcon().pixmap(QSize(20, 20), parent.devicePixelRatioF()))
        icon.setAccessibleName("Whales Union")
        icon.setToolTip("Whales Union")
        layout.addWidget(icon)
        self.addWidget(brand)
        for actions in commands:
            self.addSeparator()
            for action in actions:
                self.addAction(action)
                if action.menu() is not None:
                    self.widgetForAction(action).setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)


class EngineThread(QThread):
    evaluated = Signal(int, int, object)
    started_cell = Signal(int)

    def __init__(self, requests: list[tuple[int, Cell]], session: NotebookSession, parent: QWidget,
                 *, reset_session=False, restoring=False):
        super().__init__(parent)
        self.requests = requests
        self.session = session
        self.reset_session = reset_session
        self.restoring = restoring

    def run(self):
        if self.reset_session:
            self.session.reset()
        number = len(self.session.history)
        for index, cell in self.requests:
            self.started_cell.emit(index)
            output = self.session.evaluate(cell)
            # Each non-text request records exactly one session history entry.
            number += 1
            self.evaluated.emit(index, number, output)


class InsertionPoint(QFrame):
    """A focusable boundary that creates a cell when input actually starts."""

    def __init__(self, window: NotebookWindow, before: CellWidget | None = None):
        super().__init__()
        self.notebook_window = window
        self.before = before
        self.setObjectName("insertionPoint")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled)
        self.setFixedHeight(9)
        self.setAccessibleName(tr("셀 삽입 위치"))
        self.setCursor(Qt.CursorShape.IBeamCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        text_input = event.text().isprintable() and not modifiers & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)
        if text_input or event.matches(QKeySequence.StandardKey.Paste):
            editor = self.notebook_window.start_insertion(self)
            if editor is not None:
                QApplication.sendEvent(editor, event)
                event.accept()
                return
        super().keyPressEvent(event)

    def inputMethodQuery(self, query):
        if query == Qt.InputMethodQuery.ImEnabled:
            return True
        if query == Qt.InputMethodQuery.ImCursorRectangle:
            return QRect(16, 0, 1, self.height())
        if query in (Qt.InputMethodQuery.ImCursorPosition, Qt.InputMethodQuery.ImAnchorPosition):
            return 0
        if query == Qt.InputMethodQuery.ImSurroundingText:
            return ""
        return super().inputMethodQuery(query)

    def inputMethodEvent(self, event):
        if event.commitString() or event.preeditString():
            editor = self.notebook_window.start_insertion(self)
            if editor is not None:
                QApplication.sendEvent(editor, event)
                event.accept()
                return
        super().inputMethodEvent(event)


class CellWidget(QFrame):
    selected = Signal(object)
    range_requested = Signal(object, bool)
    changed = Signal()
    direct_mode_changed = Signal()
    execute_requested = Signal()
    execute_all_requested = Signal()

    def __init__(self, cell: Cell, number: int, renderer: FormulaRenderer):
        super().__init__()
        self.cell = cell
        self.execution_number: int | None = None
        self.output_caption: QLabel | None = None
        self.is_plot = cell.kind in PLOT_KINDS
        self.plot_widget = None
        self.renderer = renderer
        self.setObjectName("cell")
        self.setProperty("selected", False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        frame_layout = QHBoxLayout(self)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        frame_layout.setSpacing(0)
        self.cell_rail = QPushButton()
        self.cell_rail.setObjectName("cellRail")
        self.cell_rail.setProperty("selected", False)
        self.cell_rail.setFixedWidth(16)
        self.cell_rail.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.cell_rail.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.cell_rail.clicked.connect(lambda: self.range_requested.emit(
            self, bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        ))
        frame_layout.addWidget(self.cell_rail)
        self.layout = QVBoxLayout()
        self.layout.setContentsMargins(0, 2, 5, 3)
        self.layout.setSpacing(2)
        frame_layout.addLayout(self.layout, 1)

        self.header = QWidget()
        header = QHBoxLayout(self.header)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(5)
        self.select_button = QPushButton()
        self.select_button.setObjectName("cellNumber")
        self.select_button.clicked.connect(lambda: self.range_requested.emit(self, False))
        header.addWidget(self.select_button)
        header.addStretch()
        self.details_button = QPushButton(tr("연산 설정"))
        self.details_button.setObjectName("copy")
        self.details_button.setCheckable(True)
        self.details_button.setChecked(cell.operation != Operation.EXPAND_STEPS.name)
        self.details_button.setToolTip(tr("일반 수식의 연산 종류와 변수 설정"))
        header.addWidget(self.details_button)
        self.state = label("", "muted")
        self.state.setWordWrap(False)
        header.addWidget(self.state)
        self.layout.addWidget(self.header)
        self.set_number(number)

        self.controls = QWidget()
        control_layout = QHBoxLayout(self.controls)
        control_layout.setContentsMargins(0, 0, 0, 0)
        self.operation_label = label(tr("연산"), "muted")
        control_layout.addWidget(self.operation_label)
        self.operation = QComboBox()
        for operation, caption in OPERATIONS.items():
            self.operation.addItem(tr(caption), operation.name)
        self.operation.setCurrentIndex(self.operation.findData(cell.operation))
        control_layout.addWidget(self.operation)
        self.variable_label = label(tr("변수"), "muted")
        self.variable = QLineEdit(cell.variable)
        self.variable.setFixedWidth(64)
        self.variable.setAccessibleName(tr("연산 변수"))
        self.lower_label = label(tr("x 최솟값") if self.is_plot else tr("하한"), "muted")
        self.upper_label = label(tr("x 최댓값") if self.is_plot else tr("상한"), "muted")
        self.lower, self.upper = QLineEdit(cell.lower), QLineEdit(cell.upper)
        for widget in (self.lower, self.upper):
            widget.setFixedWidth(76)
        self.lower.setAccessibleName(self.lower_label.text())
        self.upper.setAccessibleName(self.upper_label.text())
        for widget in (self.variable_label, self.variable, self.lower_label, self.lower, self.upper_label, self.upper):
            control_layout.addWidget(widget)
        self.y_lower, self.y_upper = QLineEdit(cell.y_lower), QLineEdit(cell.y_upper)
        for title, widget in ((tr("y 최솟값"), self.y_lower), (tr("y 최댓값"), self.y_upper)):
            caption = label(title, "muted")
            caption.setVisible(cell.kind == "plot3d")
            widget.setVisible(cell.kind == "plot3d")
            widget.setFixedWidth(65)
            widget.setAccessibleName(title)
            control_layout.addWidget(caption)
            control_layout.addWidget(widget)
        control_layout.addStretch()
        self.layout.addWidget(self.controls)

        self.editor = (NotebookTextEdit(cell.text) if cell.kind == "text" else
                       ExpressionEditor(cell.text, commands=cell.kind == "math"))
        if isinstance(self.editor, ExpressionEditor):
            self.editor.execute_requested.connect(self.execute_requested)
            self.editor.execute_all_requested.connect(self.execute_all_requested)
        self.editor.setObjectName("note" if cell.kind == "text" else "expression")
        self.editor.setAccessibleName(tr("{kind} 입력", kind=tr(CELL_NAMES[cell.kind])))
        self.layout.addWidget(self.editor)
        self.direct_editor: DirectEditor | None = None
        self.last_direct_field: QLineEdit | None = None

        self.saved_caption = None
        if cell.mathematica_outputs or cell.mathematica_hidden_outputs or cell.mathematica_graphics:
            saved_box = QWidget()
            saved_box.setObjectName("mathematicaOutput")
            saved_layout = QVBoxLayout(saved_box)
            saved_layout.setContentsMargins(4, 0, 0, 1)
            saved_layout.setSpacing(2)
            self.saved_caption = label(tr("수정 전 입력의 저장 결과 · 재계산 필요" if cell.mathematica_stale
                                          else "Mathematica에서 저장된 결과"), "outputCaption")
            saved_layout.addWidget(self.saved_caption)
            graphics = {graphic.output_index: graphic for graphic in cell.mathematica_graphics}
            output_texts = iter(cell.mathematica_outputs)
            for index in range(len(cell.mathematica_outputs) + len(graphics)):
                if index not in graphics:
                    saved_layout.addWidget(label(next(output_texts), "mathematicaOutputValue"))
                else:
                    from plot_widget import PlotWidget
                    from saved_graphic import saved_graphic_plot

                    graphic = graphics[index]
                    if graphic.static_snapshot:
                        saved_layout.addWidget(label(tr("동적 출력의 저장된 정적 미리보기"), "outputCaption"))
                    preview = PlotWidget(saved_graphic_plot(graphic))
                    preview.setObjectName("mathematicaSavedGraphic")
                    saved_layout.addWidget(preview)
            if cell.mathematica_hidden_outputs:
                saved_layout.addWidget(label(tr(
                    "표시할 수 없는 저장 출력 {count}개.", count=cell.mathematica_hidden_outputs),
                    "mathematicaOutputNotice"))
            self.layout.addWidget(saved_box)

        self.output_box = QWidget()
        self.output_layout = QVBoxLayout(self.output_box)
        self.output_layout.setContentsMargins(4, 0, 0, 1)
        self.output_layout.setSpacing(2)
        self.layout.addWidget(self.output_box)
        self.output_box.hide()
        self.output_collapsed = False
        self.rendered_output: Output | PlotData | PlotGroup | None = None
        self.steps_button: QPushButton | None = None
        self.steps_box: QWidget | None = None
        self.controls.setVisible(cell.kind != "text")
        self.update_controls()
        self.details_button.toggled.connect(self.update_controls)
        self.render_output()
        self.input_values = self.current_input()
        self.editor.textChanged.connect(self.update_input)
        self.operation.currentIndexChanged.connect(self.update_input)
        for widget in (self.variable, self.lower, self.upper, self.y_lower, self.y_upper):
            widget.textChanged.connect(self.update_input)
        if cell.direct_mode:
            parts = direct_fields(cell.direct_mode, cell.text)
            if parts is not None:
                self.show_direct_input(cell.direct_mode, parts)
            else:
                cell.direct_mode = ""

    @property
    def input_widget(self) -> QWidget:
        return self.direct_editor or self.editor

    def focus_input(self):
        widget = self.direct_editor.field_at(()) if self.direct_editor is not None else self.editor
        widget.setFocus()

    def show_direct_input(self, mode: str, parts: tuple[str, ...]):
        editor = DirectEditor(mode, parts)
        self.direct_editor = editor
        editor.changed.connect(self.sync_direct_source)
        editor.return_to_text.connect(self.show_text_input)
        editor.execute_requested.connect(self.execute_requested)
        editor.execute_all_requested.connect(self.execute_all_requested)
        editor.history_requested.connect(self.edit_direct_history)
        self.layout.insertWidget(self.layout.indexOf(self.editor) + 1, editor)
        self.editor.hide()

    def switch_to_direct(self, mode: str) -> bool:
        parts = direct_fields(mode, self.cell.text)
        if parts is None:
            return False
        self.show_direct_input(mode, parts)
        self.cell.direct_mode = mode
        self.focus_input()
        self.direct_editor.field_at(()).selectAll()
        self.direct_mode_changed.emit()
        return True

    def sync_direct_source(self, source: str):
        if source == self.editor.toPlainText():
            return
        cursor = self.editor.textCursor()
        cursor.select(cursor.SelectionType.Document)
        cursor.beginEditBlock()
        cursor.insertText(source)
        cursor.endEditBlock()
        self.editor.setTextCursor(cursor)

    def show_text_input(self):
        self.cell.direct_mode = ""
        self.remove_direct_input()
        self.editor.show()
        self.focus_input()
        self.direct_mode_changed.emit()

    def remove_direct_input(self):
        editor, self.direct_editor = self.direct_editor, None
        self.layout.removeWidget(editor)
        editor.hide()
        editor.deleteLater()

    def edit_direct_history(self, redo: bool):
        if self.direct_editor is None or self.editor.isReadOnly():
            return
        document = self.editor.document()
        if not (document.isRedoAvailable() if redo else document.isUndoAvailable()):
            return
        path = self.direct_editor.focus_path(QApplication.focusWidget())
        mode = self.cell.direct_mode
        if redo:
            self.editor.redo()
        else:
            self.editor.undo()
        parts = direct_fields(mode, self.editor.toPlainText())
        if parts is None:
            self.show_text_input()
            return
        self.remove_direct_input()
        self.show_direct_input(mode, parts)
        target = self.direct_editor.field_at(path)
        target.setFocus()
        target.setCursorPosition(len(target.text()))

    def set_number(self, number: int):
        # Document position is useful for accessible selection, independently of execution order.
        text = tr("{kind} 셀 {number} 선택", kind=tr(CELL_NAMES[self.cell.kind]), number=number)
        self.select_button.setAccessibleName(text)
        self.select_button.setToolTip(text)
        self.cell_rail.setAccessibleName(text)
        self.cell_rail.setToolTip(tr("셀 선택"))
        self.set_execution_number(self.execution_number)

    def set_execution_number(self, number: int | None):
        self.execution_number = number
        index = "" if number is None else str(number)
        if self.cell.kind == "text":
            self.select_button.setText(tr("텍스트"))
        else:
            suffix = f" · {tr(CELL_NAMES[self.cell.kind])}" if self.is_plot else ""
            self.select_button.setText(f"In[{index}]{suffix}")
        if self.output_caption is not None:
            self.output_caption.setText(f"Out[{index}]")
        self.select_button.setVisible(self.cell.kind != "math" or number is not None)
        self.refresh_header()

    def refresh_header(self):
        self.state.setVisible(bool(self.state.text()))
        self.header.setVisible(any(not widget.isHidden() for widget in
                                   (self.select_button, self.details_button, self.state)))

    def set_state(self, text: str):
        self.state.setText(text)
        self.refresh_header()

    def set_selected(self, selected: bool, whole=False):
        self.setProperty("selected", selected)
        rail = self.cell_rail
        rail.setProperty("selected", selected)
        rail.setProperty("whole", selected and whole)
        rail.style().unpolish(rail)
        rail.style().polish(rail)
        rail.update()

    def update_controls(self):
        plain_math = self.cell.kind == "math" and command_name(self.cell.text) is None
        self.details_button.setVisible(plain_math and self.details_button.isChecked())
        self.controls.setVisible(self.is_plot or (plain_math and self.details_button.isChecked()))
        self.operation_label.setVisible(not self.is_plot)
        self.operation.setVisible(not self.is_plot)
        operation = Operation[self.operation.currentData()]
        for widget in (self.variable_label, self.variable):
            widget.setVisible(not self.is_plot and operation in VARIABLE_OPERATIONS)
        for widget in (self.lower_label, self.lower, self.upper_label, self.upper):
            widget.setVisible(self.is_plot or operation == Operation.DEFINITE_INTEGRAL)
        self.refresh_header()

    def current_input(self):
        return (self.editor.toPlainText(), self.operation.currentData(), self.variable.text(),
                self.lower.text(), self.upper.text(), self.y_lower.text(), self.y_upper.text())

    def update_input(self):
        values = self.current_input()
        # Syntax highlighting can notify textChanged without changing the source.
        if values == self.input_values:
            return
        if self.saved_caption is not None:
            self.cell.mathematica_stale = True
            self.saved_caption.setText(tr("수정 전 입력의 저장 결과 · 재계산 필요"))
        self.input_values = values
        (self.cell.text, self.cell.operation, self.cell.variable, self.cell.lower,
         self.cell.upper, self.cell.y_lower, self.cell.y_upper) = values
        self.cell.plot_ready = False
        self.cell.output = None
        self.output_collapsed = False
        self.set_execution_number(None)
        self.update_controls()
        self.render_output()
        self.selected.emit(self)
        self.changed.emit()

    def set_busy(self, busy: bool):
        self.editor.setReadOnly(busy)
        if self.direct_editor is not None:
            self.direct_editor.set_busy(busy)
        self.controls.setEnabled(not busy)
        self.details_button.setEnabled(not busy)

    def begin_run(self):
        self.set_state(tr("실행 대기 · 이전 결과") if self.rendered_output is not None else tr("실행 대기"))

    def formula(self, expression: str, *, name="step", points=12) -> FormulaLabel:
        command = command_name(self.cell.text) if self.cell.kind == "math" else None
        calculus = (command in ("D", "Integrate") if command else
                    self.cell.input_operation >= Operation.NORMALIZE_CALCULUS)
        return FormulaLabel(expression, self.renderer, calculus=calculus, name=name, points=points)

    def render_output(self, *, plot: PlotData | PlotGroup | None = None,
                      restoration_error: Output | None = None):
        output = self.cell.output if plot is None else plot
        if restoration_error is not None:
            output = restoration_error
        is_error = isinstance(output, Output) and (
            output.error or output.status in ("INVALID_REQUEST", "ENGINE_ERROR", "INTERNAL_ERROR")
        )
        self.set_state(tr("오류") if is_error else tr("결과 접힘") if self.output_collapsed and output is not None else "")
        if output == self.rendered_output or (
            plot is not None and plot.same_rendered_data(self.rendered_output)
        ):
            return

        self.output_box.hide()
        while self.output_layout.count():
            item = self.output_layout.takeAt(0)
            widget = item.widget()
            widget.hide()
            widget.deleteLater()
        self.rendered_output = output
        self.plot_widget = None
        self.steps_button = None
        self.steps_box = None
        self.output_caption = None
        if output is None:
            return
        if is_error:
            self.output_collapsed = False
        index = "" if self.execution_number is None else str(self.execution_number)
        self.output_caption = label(f"Out[{index}]", "outputCaption")
        self.output_layout.addWidget(self.output_caption)
        if is_error:
            code, message = cell_diagnostic(output.status, output.error)
            self.output_layout.addWidget(label(f"{code} · {message}", "error"))
            copy = QToolButton()
            copy.setObjectName("copyDiagnostic")
            copy.setText(tr("진단 복사"))
            copy.setAutoRaise(True)
            detail = f"{code} [{output.status}]\n{message}"
            if output.error and output.error != message:
                detail += "\n" + output.error
            copy.clicked.connect(lambda: QApplication.clipboard().setText(detail))
            self.output_layout.addWidget(copy, 0, Qt.AlignmentFlag.AlignLeft)
            self.output_box.setVisible(not self.output_collapsed)
            return
        if plot is not None:
            from plot import PlotGroup
            from plot_widget import PlotGroupWidget, PlotWidget

            if isinstance(plot, PlotGroup):
                self.plot_widget = PlotGroupWidget(plot)
            else:
                self.plot_widget = PlotWidget(plot)
                if self.cell.kind == "math" and command_name(self.cell.text) in ("Plot", "Plot3D"):
                    x_name, y_name = plot_axis_names(self.cell.text)
                    self.plot_widget.axes.set_xlabel(x_name)
                    self.plot_widget.axes.set_ylabel(y_name)
            self.output_layout.addWidget(self.plot_widget)
            self.output_box.setVisible(not self.output_collapsed)
            return

        if output.expression and output.status != "NO_REAL_ROOTS":
            self.output_layout.addWidget(self.formula(output.expression, name="result", points=16))
        if output.status == "NO_REAL_ROOTS":
            self.output_layout.addWidget(label(tr("실수 해가 없습니다.")))
            self.output_layout.addWidget(label(tr("실수 범위에서만 계산했습니다. 복소수 해는 확인하지 않았습니다."), "muted"))
        elif output.status == "ALL_REAL_NUMBERS":
            self.output_layout.addWidget(label(tr("모든 실수가 해입니다.")))
        if output.roots:
            self.output_layout.addWidget(label(tr("실수 해"), "section"))
            self.output_layout.addWidget(self.formula(", ".join(output.roots)))
        if output.primitive:
            self.output_layout.addWidget(label(tr("원시함수"), "section"))
            self.output_layout.addWidget(self.formula(output.primitive))
            endpoints = QWidget()
            layout = QHBoxLayout(endpoints)
            layout.setContentsMargins(0, 0, 0, 0)
            for title, value in ((tr("F(하한) ="), output.lower_value), (tr("F(상한) ="), output.upper_value)):
                layout.addWidget(label(title, "muted"))
                layout.addWidget(self.formula(value), 1)
            self.output_layout.addWidget(endpoints)
        if output.conditions:
            self.output_layout.addWidget(label(tr("정의역 조건"), "section"))
            for condition in output.conditions:
                self.output_layout.addWidget(self.formula(condition, name="condition", points=11))
        if output.steps:
            self.steps_button = QPushButton(tr("{arrow} 풀이 단계 {count}개", arrow="▸", count=len(output.steps)))
            self.steps_button.setObjectName("copy")
            self.steps_button.setCheckable(True)
            self.steps_button.toggled.connect(self.toggle_steps)
            self.output_layout.addWidget(self.steps_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.output_box.setVisible(not self.output_collapsed)

    def toggle_output(self):
        if self.rendered_output is not None and self.state.text() in ("", tr("결과 접힘")):
            self.output_collapsed = not self.output_collapsed
            self.output_box.setVisible(not self.output_collapsed)
            self.set_state(tr("결과 접힘") if self.output_collapsed else "")

    def toggle_steps(self, expanded: bool):
        steps = self.rendered_output.steps
        self.steps_button.setText(tr("{arrow} 풀이 단계 {count}개", arrow="▾" if expanded else "▸", count=len(steps)))
        if expanded and self.steps_box is None:
            self.steps_box = QWidget()
            layout = QVBoxLayout(self.steps_box)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)
            for index, step in enumerate(steps, 1):
                layout.addWidget(label(f"{index}. {step['rule_id']}", "muted"))
                layout.addWidget(self.formula(step["before"] + " → " + step["after"]))
            self.output_layout.addWidget(self.steps_box)
        if self.steps_box is not None:
            self.steps_box.setVisible(expanded)


@dataclass(eq=False)
class NotebookGroup:
    first: CellWidget
    last: CellWidget
    header: QToolButton
    collapsed: bool = False


class NotebookWindow(QMainWindow):
    def __init__(self, library: str | None = None, *, settings=None):
        super().__init__()
        self.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "assets/icons/whales-union.ico")))
        self.library = library
        self.settings = settings if settings is not None else language_settings()
        self.cells: list[CellWidget] = []
        self.groups: list[NotebookGroup] = []
        self.folded_cells: set[CellWidget] = set()
        self.active: CellWidget | None = None
        self.range_anchor: CellWidget | None = None
        self.insertion_point: InsertionPoint | None = None
        self.whole_selection = False
        self.math_palette: QDialog | None = None
        self.gaps: dict[CellWidget, InsertionPoint] = {}
        self.path: Path | None = None
        self.external_source: Path | None = None
        self.original_nb: bytes | None = None
        self.dirty = False
        self.formula_renderer = FormulaRenderer(self)
        self.preview_cell: CellWidget | None = None
        self.preview_panel: QWidget | None = None
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(250)
        self.preview_timer.timeout.connect(self.show_input_preview)
        self.worker: EngineThread | None = None
        self.advance_after_run: tuple[CellWidget, QWidget | None] | None = None
        self.pending_results: list[tuple[int, int, Output | PlotData | PlotGroup]] = []
        self.engine_finished = False
        self.result_timer = QTimer(self)
        self.result_timer.setSingleShot(True)
        self.result_timer.timeout.connect(self.flush_results)
        self.dark = False
        self.resize(1120, 780)
        self.setMinimumSize(680, 500)
        self.build_actions()

        central = QWidget()
        central.setObjectName("workspace")
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("notebookScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName("workspace")
        page_layout = QHBoxLayout(page)
        page_layout.setContentsMargins(16, 8, 16, 24)
        self.content = QWidget()
        self.content.setMaximumWidth(980)
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(4)
        self.cell_layout = QVBoxLayout()
        self.cell_layout.setSpacing(0)
        content_layout.addLayout(self.cell_layout)
        self.end_gap = InsertionPoint(self)
        self.cell_layout.addWidget(self.end_gap)
        content_layout.addStretch()
        page_layout.addStretch()
        page_layout.addWidget(self.content, 1)
        page_layout.addStretch()
        self.scroll.setWidget(page)
        central_layout.addWidget(self.scroll)
        self.setCentralWidget(central)
        QApplication.instance().focusChanged.connect(self.focus_changed)
        self.document_info = label("", "muted")
        self.document_info.setWordWrap(False)
        self.statusBar().addPermanentWidget(self.document_info)
        self.statusBar().showMessage(tr("준비"), 3000)
        self.reset_document([Cell()])
        self.set_theme(False)

    def action(self, title, callback, shortcut=None):
        action = QAction(title, self)
        action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        self.addAction(action)
        return action

    def build_actions(self):
        self.new_action = self.action(tr("새 문서"), self.new_document, "Ctrl+N")
        self.open_action = self.action(tr("열기…"), self.open_document, "Ctrl+O")
        self.save_action = self.action(tr("저장"), self.save_document, "Ctrl+S")
        self.save_as_action = self.action(tr("다른 이름으로 저장…"), self.save_as, "Ctrl+Shift+S")
        self.save_nb_action = self.action(tr("Mathematica 노트북으로 저장…"), self.save_nb)
        self.save_m_action = self.action(tr("MATLAB 스크립트로 저장…"), self.save_m)
        self.math_action = self.action(tr("+ 수식 셀"), lambda: self.insert_cell(Cell()), "Ctrl+M")
        self.text_action = self.action(tr("+ 텍스트 셀"), lambda: self.insert_cell(Cell(kind="text")), "Ctrl+T")
        self.plot2d_action = self.action(tr("2D 그래프"), lambda: self.add_plot("plot2d"))
        self.plot3d_action = self.action(tr("3D 그래프"), lambda: self.add_plot("plot3d"))
        graph_menu = QMenu(tr("그래프"), self)
        graph_menu.addActions([self.plot2d_action, self.plot3d_action])
        self.graph_action = graph_menu.menuAction()
        self.math_action.setIconText(tr("+ 수식"))
        self.text_action.setIconText(tr("+ 텍스트"))
        self.delete_action = self.action(tr("셀 삭제"), self.delete_cell)
        self.run_action = self.action(tr("▶ 실행"), self.run_selected)
        self.run_action.setToolTip(tr("선택 셀 실행 (Shift+Enter 또는 숫자 패드 Enter)"))
        self.run_shortcut = QShortcut(self)
        self.run_shortcut.setKeys([QKeySequence("Shift+Return"), QKeySequence("Shift+Enter"),
                                   QKeySequence("Enter"), QKeySequence("Num+Enter")])
        self.run_shortcut.activated.connect(self.run_selected_from_keyboard)
        self.all_action = self.action(tr("전체 실행"), self.run_all, "Ctrl+Alt+Return")
        self.all_action.setShortcuts([QKeySequence("Ctrl+Alt+Return"), QKeySequence("Ctrl+Alt+Enter")])
        self.theme_action = self.action(tr("다크 테마"), lambda checked: self.set_theme(checked))
        self.theme_action.setCheckable(True)
        file_menu = self.menuBar().addMenu(tr("파일"))
        file_menu.addActions([self.new_action, self.open_action, self.save_action, self.save_as_action,
                              self.save_nb_action, self.save_m_action])
        edit_menu = self.menuBar().addMenu(tr("편집"))
        self.edit_actions = {}
        for title, method, shortcut in ((tr("실행 취소"), "undo", "Ctrl+Z"), (tr("다시 실행"), "redo", "Ctrl+Y"),
                                        (tr("잘라내기"), "cut", "Ctrl+X"), (tr("복사"), "copy", "Ctrl+C"),
                                        (tr("붙여넣기"), "paste", "Ctrl+V"), (tr("모두 선택"), "selectAll", "Ctrl+A")):
            action = self.action(title, lambda checked=False, value=method: self.edit_focused(value), shortcut)
            # Text widgets own their native editing shortcuts, including result-copy handling.
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
            self.edit_actions[action] = method
            edit_menu.addAction(action)
        insert_menu = self.menuBar().addMenu(tr("삽입"))
        insert_menu.addActions([self.math_action, self.text_action, self.plot2d_action, self.plot3d_action])
        format_menu = self.menuBar().addMenu(tr("서식"))
        cell_menu = self.menuBar().addMenu(tr("셀"))
        cell_menu.addAction(self.delete_action)
        cell_menu.addSeparator()
        self.previous_cell_action = self.action(tr("이전 셀"), lambda: self.navigate_cells(-1), "Ctrl+PgUp")
        self.next_cell_action = self.action(tr("다음 셀"), lambda: self.navigate_cells(1), "Ctrl+PgDown")
        cell_menu.addActions([self.previous_cell_action, self.next_cell_action])
        self.extend_previous_action = self.action(tr("이전 셀까지 선택"), lambda: self.navigate_cells(-1, extend=True),
                                                  "Ctrl+Shift+PgUp")
        self.extend_next_action = self.action(tr("다음 셀까지 선택"), lambda: self.navigate_cells(1, extend=True),
                                              "Ctrl+Shift+PgDown")
        self.before_gap_action = self.action(tr("이전 삽입 위치"), lambda: self.focus_insertion(-1), "Ctrl+Alt+Up")
        self.after_gap_action = self.action(tr("다음 삽입 위치"), lambda: self.focus_insertion(1), "Ctrl+Alt+Down")
        self.group_action = self.action(tr("선택 셀 묶기"), self.group_selection)
        self.toggle_group_action = self.action(tr("묶음 접기/펼치기"), self.toggle_active_group)
        self.toggle_output_action = self.action(tr("결과 접기/펼치기"), lambda: self.active and self.active.toggle_output())
        self.ungroup_action = self.action(tr("묶음 해제"), self.ungroup)
        cell_menu.addActions([self.extend_previous_action, self.extend_next_action])
        cell_menu.addActions([self.before_gap_action, self.after_gap_action])
        cell_menu.addSeparator()
        cell_menu.addActions([self.group_action, self.toggle_group_action, self.ungroup_action, self.toggle_output_action])
        graphics_menu = self.menuBar().addMenu(tr("그래프"))
        graphics_menu.addActions([self.plot2d_action, self.plot3d_action])
        self.plot_home_action = self.action(tr("그래프 초기 보기"), lambda: self.plot_operation("home"))
        self.plot_save_action = self.action(tr("그래프 이미지 저장…"), lambda: self.plot_operation("save_figure"))
        graphics_menu.addActions([self.plot_home_action, self.plot_save_action])
        file_menu.addAction(self.plot_save_action)
        evaluation_menu = self.menuBar().addMenu(tr("계산"))
        evaluation_menu.addActions([self.run_action, self.all_action])
        self.settings_action = self.action(tr("연산 설정"), self.toggle_operation_settings)
        evaluation_menu.addAction(self.settings_action)
        palette_menu = self.menuBar().addMenu(tr("팔레트"))
        self.palette_action = self.action(tr("수식·기호 팔레트…"), self.open_math_palette)
        palette_menu.addAction(self.palette_action)
        palette_menu.addSeparator()
        self.direct_actions = {}
        for mode, (caption, _, _) in DIRECT_INPUTS.items():
            action = self.action(tr("{name} 직접 편집", name=tr(caption)),
                                 lambda checked=False, value=mode: self.enter_direct_input(value))
            format_menu.addAction(action)
            self.direct_actions[mode] = action
        self.text_input_action = self.action(tr("텍스트 편집으로 돌아가기"), self.exit_direct_input)
        format_menu.addAction(self.text_input_action)
        insert_menu.addSeparator()
        self.template_actions = {}
        for caption, (template, math_only) in TEMPLATES.items():
            action = self.action(tr(caption), lambda checked=False, value=template: self.insert_template(value))
            action.setToolTip(tr("현재 수식 입력의 커서 위치에 삽입"))
            insert_menu.addAction(action)
            palette_menu.addAction(action)
            self.template_actions[action] = math_only
        self.structure_actions = {}
        for mode, shortcut in (("fraction", "Ctrl+/"), ("root", "Ctrl+2"), ("power", "Ctrl+6")):
            caption = DIRECT_INPUTS[mode][0]
            action = self.action(tr("{name} 구조 삽입", name=tr(caption)),
                                 lambda checked=False, value=mode: self.insert_structure(value), shortcut)
            self.structure_actions[mode] = action
        insert_menu.addSeparator()
        insert_menu.addActions(list(self.structure_actions.values()))
        symbols = insert_menu.addMenu(tr("기호"))
        self.symbol_actions = []
        for caption, source in (("π", "pi"), ("ℯ", "E"), ("×", "*"), ("÷", "/")):
            action = self.action(caption, lambda checked=False, value=source: self.insert_symbol(value))
            self.symbol_actions.append(action)
            symbols.addAction(action)
        self.preview_action = self.action(tr("수식 입력 미리보기"), lambda checked: self.schedule_preview())
        self.preview_action.setCheckable(True)
        self.preview_action.setChecked(False)
        window_menu = self.menuBar().addMenu(tr("창"))
        window_menu.addActions([self.theme_action, self.preview_action])
        language_menu = window_menu.addMenu(tr("언어"))
        language_group = QActionGroup(language_menu)
        for language, name in (("en", "English"), ("ko", "한국어")):
            action = self.action(name, lambda checked=False, value=language: self.choose_language(value))
            action.setCheckable(True)
            action.setChecked(language == preferred_language(self.settings))
            language_group.addAction(action)
            language_menu.addAction(action)
        help_menu = self.menuBar().addMenu(tr("도움말"))
        self.command_help_action = self.action(tr("명령 도움말…"), self.open_command_help, "F1")
        help_menu.addAction(self.command_help_action)
        self.example_actions = [self.action(title, lambda checked=False, value=name: self.open_example(value))
                                for title, name in ((tr("그래프 예제 열기"), "graphs.wun"),
                                                    (tr("세션 예제 열기"), "session-graphs.wun"))]
        help_menu.addActions(self.example_actions)
        self.command_bar = NotebookCommandBar(self, (
            (self.new_action, self.open_action, self.save_action),
            (self.math_action, self.text_action, self.graph_action),
            (self.run_action, self.all_action),
        ))
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.command_bar)
        self.command_bar.toggleViewAction().setText(tr("명령줄 표시"))
        window_menu.addAction(self.command_bar.toggleViewAction())
        self.mutating_actions = [self.new_action, self.open_action, self.save_action, self.save_as_action,
                                 self.save_nb_action, self.save_m_action,
                                 self.math_action, self.text_action, self.graph_action, self.plot2d_action, self.plot3d_action,
                                 self.delete_action, self.run_action, self.all_action, self.command_help_action,
                                 *self.example_actions]

    def set_theme(self, dark: bool):
        self.dark = dark
        self.theme_action.setChecked(dark)
        application = QApplication.instance()
        colors = ({"paper": "#1c1e22", "chrome": "#202226", "text": "#e8e9ec",
                   "muted": "#a8aeb8", "line": "#3a3e46", "accent": "#c1cad6", "error": "#f2aaaa", "hover": "#2b2e34"}
                  if dark else {"paper": "#fcfcfb", "chrome": "#f8f8f7", "text": "#26282d",
                                "muted": "#5a626e", "line": "#dce0e4", "accent": "#526174", "error": "#a32832", "hover": "#eceef1"})
        palette = QPalette()
        for role, key in ((QPalette.ColorRole.Window, "paper"), (QPalette.ColorRole.Base, "paper"),
                          (QPalette.ColorRole.Text, "text"), (QPalette.ColorRole.WindowText, "text"),
                          (QPalette.ColorRole.Button, "chrome"), (QPalette.ColorRole.ButtonText, "text"),
                          (QPalette.ColorRole.Highlight, "accent"), (QPalette.ColorRole.HighlightedText, "paper")):
            palette.setColor(role, QColor(colors[key]))
        application.setPalette(palette)
        self.setStyleSheet("""
            QMainWindow, QWidget#workspace, QScrollArea#notebookScroll { background: $paper; }
            QMenuBar, QStatusBar { background: $chrome; color: $text; }
            QLabel { color: $text; }
            QLabel#muted { color: $muted; font-size: 12px; }
            QLabel#section { font-weight: 600; color: $muted; margin-top: 3px; }
            QLabel#result { font: 23px 'Cambria Math'; padding: 2px 0; }
            QLabel#step { font: 17px 'Cambria Math'; padding: 1px 0 3px; }
            QLabel#error { color: $error; padding: 2px 0; }
            QLabel#outputCaption { color: $muted; font-size: 12px; font-weight: 600; }
            QPlainTextEdit { background: $paper; color: $text; border: 0;
                            border-bottom: 1px solid transparent; padding: 2px 0; }
            QPlainTextEdit#expression { font: 17px 'Consolas'; }
            QPlainTextEdit#note { font-size: 15px; }
            QLineEdit#directPart, QLabel#directDelimiter { font: 17px 'Consolas'; }
            QLineEdit#directExponent { font: 13px 'Consolas'; }
            QLineEdit#directPart, QLineEdit#directExponent { border: 0; padding: 1px 3px; border-radius: 2px; }
            QLineEdit#directPart:focus, QLineEdit#directExponent:focus { border: 0; background: $hover; }
            QFrame#directRule { background: $accent; }
            QLineEdit, QComboBox { background: $paper; color: $text; border: 0;
                                  border-bottom: 1px solid $line; padding: 3px 5px; }
            QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus { border-bottom-color: $accent; }
            QPushButton, QToolButton { background: $paper; color: $text; padding: 4px 7px; border: 1px solid $line; border-radius: 3px; }
            QPushButton:hover, QToolButton:hover { background: $hover; }
            QPushButton:disabled, QToolButton:disabled { color: $muted; }
            QToolBar#notebookCommands { background: $chrome; border: 0; border-bottom: 1px solid $line;
                                         spacing: 2px; padding: 1px 4px; }
            QToolBar#notebookCommands::separator { background: $line; width: 1px; margin: 4px 3px; }
            QToolBar#notebookCommands QToolButton { background: transparent; padding: 2px 4px; border: 1px solid transparent; }
            QToolBar#notebookCommands QToolButton:hover, QToolBar#notebookCommands QToolButton:focus {
                background: $hover; border-color: $line;
            }
            QToolButton#groupHeader { background: transparent; color: $muted; border: 0;
                                      border-bottom: 1px solid $line; border-radius: 0; padding: 3px 5px; }
            QToolButton#groupHeader:hover, QToolButton#groupHeader:focus { background: $hover; }
            QPushButton#cellRail { background: transparent; border: 0; border-left: 1px solid $line;
                                   border-radius: 0; padding: 0; }
            QPushButton#cellRail:hover, QPushButton#cellRail:focus { background: $hover; }
            QPushButton#cellRail[selected='true'] { border-left: 2px solid $accent; }
            QPushButton#cellRail[whole='true'] { background: $hover; border-left: 3px solid $accent; }
            QFrame#insertionPoint { border: 0; border-bottom: 1px solid transparent; }
            QFrame#insertionPoint:hover { border-bottom-color: $line; }
            QFrame#insertionPoint:focus { border-bottom: 2px solid $accent; }
            QPushButton#cellNumber, QPushButton#copy, QPushButton#pageCommand {
                background: transparent; border: 0; color: $muted; padding: 2px 4px; text-align: left;
            }
            QPushButton#directTextCommand {
                background: transparent; border: 1px solid transparent; color: $muted;
                font-size: 12px; padding: 2px 4px;
            }
            QPushButton#directTextCommand:hover, QPushButton#directTextCommand:focus {
                background: $hover; border-color: $line;
            }
            QPushButton#cellNumber:hover, QPushButton#copy:hover, QPushButton#pageCommand:hover,
            QPushButton#cellNumber:focus, QPushButton#copy:focus, QPushButton#pageCommand:focus { background: $hover; }
            QToolBar { background: $paper; border: 0; border-bottom: 1px solid $line; spacing: 4px; padding: 3px 0; }
            QStatusBar { border-top: 1px solid $line; padding: 1px 6px; }
        """.replace("$paper", colors["paper"]).replace("$chrome", colors["chrome"]).replace("$text", colors["text"])
            .replace("$muted", colors["muted"]).replace("$line", colors["line"])
            .replace("$accent", colors["accent"]).replace("$error", colors["error"])
            .replace("$hover", colors["hover"]))
        for widget in self.findChildren(FormulaLabel):
            if widget.mask is not None:
                widget.refresh(QColor(colors["text"]))
        for widget in self.cells:
            if widget.plot_widget is not None:
                widget.plot_widget.apply_palette()
            for preview in widget.findChildren(QWidget, "mathematicaSavedGraphic"):
                preview.apply_palette()

    def focus_changed(self, _old, widget):
        if isinstance(widget, InsertionPoint) and widget.notebook_window is self:
            self.select_insertion(widget)
            return
        focused = widget
        while widget is not None:
            if isinstance(widget, CellWidget):
                if widget in self.cells:
                    if widget.direct_editor is not None and focused in widget.direct_editor.visible_fields():
                        widget.last_direct_field = focused
                    if focused in (widget.cell_rail, widget.select_button):
                        if widget is not self.active or not self.whole_selection:
                            self.select_range(widget, False, whole=True)
                    elif widget is not self.active or self.whole_selection:
                        self.select_range(widget, False)
                return
            widget = widget.parentWidget()

    def select_cell(self, widget: CellWidget):
        if widget is self.active or widget not in self.cells:
            return
        self.select_range(widget, False)

    def selected_cells(self) -> list[CellWidget]:
        if self.active is None:
            return []
        if self.range_anchor is None:
            return [self.active]
        first, last = sorted((self.cells.index(self.range_anchor), self.cells.index(self.active)))
        return self.cells[first:last + 1]

    def select_range(self, widget: CellWidget, extend: bool, *, whole=False):
        previous = self.selected_cells()
        old_active = self.active
        self.insertion_point = None
        self.whole_selection = whole or extend
        if extend and self.range_anchor is None:
            self.range_anchor = self.active
        elif not extend:
            self.range_anchor = None
        self.active = widget
        chosen = self.selected_cells()
        for deselected in previous:
            if deselected not in chosen:
                deselected.set_selected(False)
        for selected in chosen:
            selected.set_selected(True, self.whole_selection)
        self.update_actions()
        if old_active is not widget:
            self.schedule_preview()

    def select_from_rail(self, widget: CellWidget, extend: bool):
        self.select_range(widget, extend, whole=True)
        widget.cell_rail.setFocus(Qt.FocusReason.MouseFocusReason)

    def focus_cell_editor(self, widget: CellWidget):
        self.select_range(widget, False)
        widget.focus_input()
        self.scroll.ensureWidgetVisible(widget.input_widget)

    def select_insertion(self, gap: InsertionPoint):
        for widget in self.selected_cells():
            widget.set_selected(False)
        self.active = self.range_anchor = None
        self.whole_selection = False
        self.insertion_point = gap
        self.clear_preview()
        self.update_actions()

    def gap_index(self, gap: InsertionPoint) -> int:
        return self.cells.index(gap.before) if gap.before is not None else len(self.cells)

    def start_insertion(self, gap: InsertionPoint):
        if self.worker is not None:
            return None
        index = self.gap_index(gap)
        self.select_insertion(gap)
        return self.add_cell(Cell(), index=index).editor

    def focus_insertion(self, offset: int):
        gaps = [self.gaps[cell] for cell in self.cells if cell not in self.folded_cells] + [self.end_gap]
        if self.insertion_point in gaps:
            index = gaps.index(self.insertion_point) + offset
        elif self.active is not None:
            index = gaps.index(self.gaps[self.active]) + (1 if offset > 0 else 0)
        else:
            index = 0
        gap = gaps[max(0, min(index, len(gaps) - 1))]
        gap.setFocus()
        self.scroll.ensureWidgetVisible(gap)

    def edit_focused(self, method: str):
        if self.insertion_point is not None:
            if method == "paste" and QApplication.clipboard().text():
                editor = self.start_insertion(self.insertion_point)
                if editor is not None:
                    editor.paste()
            return
        if self.active is None:
            return
        if self.whole_selection:
            if method == "copy":
                QApplication.clipboard().setText("\n\n".join(widget.cell.text for widget in self.selected_cells()))
            return
        focused = QApplication.focusWidget()
        if self.active.direct_editor is not None and method in ("undo", "redo"):
            self.active.edit_direct_history(method == "redo")
            return
        if isinstance(focused, FormulaLabel) and method == "copy":
            QApplication.clipboard().setText(focused.source)
            return
        if not isinstance(focused, (QPlainTextEdit, QLineEdit)) or not self.active.isAncestorOf(focused):
            direct = self.active.direct_editor
            focused = direct.fields[0] if direct else self.active.editor
        if self.worker is None or method in ("copy", "selectAll"):
            getattr(focused, method)()

    def plot_operation(self, method: str):
        if self.active is not None and self.active.plot_widget is not None:
            getattr(self.active.plot_widget.toolbar, method)()

    def toggle_operation_settings(self):
        if self.active is not None and self.active.cell.kind == "math" and command_name(self.active.cell.text) is None:
            button = self.active.details_button
            button.setChecked(not button.isChecked())

    def open_example(self, name: str):
        if self.worker is not None or not self.confirm_discard():
            return
        directory = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent / "examples"
        if self.open_path(directory / name):
            self.path = None
            self.update_title()

    def choose_language(self, language: str):
        self.settings.setValue("interface/language", language)
        self.settings.sync()
        if language != current_language():
            self.statusBar().showMessage(tr("다시 시작하면 표시 언어가 변경됩니다."), 6000)

    def open_command_help(self):
        if self.worker is not None:
            return
        try:
            from help_catalog import search_commands
        except ModuleNotFoundError as error:
            if error.name != "help_catalog":
                raise
            self.statusBar().showMessage(tr("오프라인 명령 도움말을 사용할 수 없습니다."), 6000)
            return

        def known(name):
            key = name.casefold()
            return any(key in {entry.name.casefold(), *(alias.casefold() for alias in entry.aliases)}
                       for entry in search_commands(name))

        query = ""
        if self.active is not None and self.active.cell.kind != "text":
            field = self.active_math_field()
            if isinstance(field, QPlainTextEdit):
                cursor = field.textCursor()
                # Qt cursor offsets count UTF-16 code units.
                source = field.toPlainText()
                prefix = source.encode("utf-16-le")[:2 * cursor.position()].decode("utf-16-le", errors="ignore")
                query = command_at_cursor(source, len(prefix), cursor.selectedText(), known=known)
            elif isinstance(field, QLineEdit):
                source = field.text()
                prefix = source.encode("utf-16-le")[:2 * field.cursorPosition()].decode("utf-16-le", errors="ignore")
                query = command_at_cursor(source, len(prefix), field.selectedText(), known=known)
        dialog = CommandHelpDialog(self, search_commands, query, self.insert_help_example)
        dialog.open()

    def insert_help_example(self, example: str):
        if self.worker is None:
            self.insert_cell(Cell(text=example))
            self.statusBar().showMessage(tr("예제를 삽입했습니다. Shift+Enter로 실행하세요."), 4500)

    def enter_direct_input(self, mode: str):
        cell = self.active
        if self.worker is not None or cell is None or cell.cell.kind != "math" or cell.direct_editor is not None:
            return
        if not cell.switch_to_direct(mode):
            caption, _, example = DIRECT_INPUTS[mode]
            self.statusBar().showMessage(tr("빈 수식 셀이나 {name} 하나인 셀에서 사용하세요 (예: {example}).",
                                            name=tr(caption), example=example), 6000)

    def exit_direct_input(self):
        if self.worker is None and self.active is not None and self.active.direct_editor is not None:
            self.active.show_text_input()

    def on_direct_mode_changed(self):
        self.mark_dirty()
        self.update_actions()
        self.schedule_preview()

    def insert_template(self, template: str):
        if self.worker is not None or self.active is None or self.active.direct_editor is not None:
            return
        editor = self.active.editor
        if isinstance(editor, ExpressionEditor):
            editor.setFocus()
            editor.insert_template(template)

    def active_math_field(self):
        if self.active is None:
            return None
        direct = self.active.direct_editor
        if direct is None:
            return self.active.editor
        field = self.active.last_direct_field
        return field if field in direct.visible_fields() else direct.field_at(())

    def insert_structure(self, mode):
        if self.worker is not None or self.active is None or self.active.cell.kind != "math":
            return
        if self.active.direct_editor is None:
            self.insert_template(TEMPLATES[STRUCTURE_TEMPLATES[mode]][0])
        elif not self.active.direct_editor.insert_structure(mode, self.active_math_field()):
            self.statusBar().showMessage(tr("인수 전체를 선택하거나 텍스트 편집에서 부분식을 선택하세요."), 4500)

    def insert_symbol(self, source):
        if self.worker is not None or self.active is None or self.active.cell.kind == "text":
            return
        field = self.active_math_field()
        field.setFocus()
        if isinstance(field, QLineEdit):
            field.insert(source)
        else:
            field.insertPlainText(source)

    def open_math_palette(self):
        if self.math_palette is None:
            dialog = QDialog(self, Qt.WindowType.Tool)
            dialog.setWindowTitle(tr("수식·기호 팔레트"))
            layout = QVBoxLayout(dialog)
            for actions in (list(self.structure_actions.values()), list(self.template_actions)[3:], self.symbol_actions):
                row = QHBoxLayout()
                for action in actions:
                    button = QToolButton()
                    button.setDefaultAction(action)
                    row.addWidget(button)
                layout.addLayout(row)
            self.math_palette = dialog
        self.math_palette.show()
        self.math_palette.raise_()

    def clear_preview(self):
        self.preview_timer.stop()
        if self.preview_panel is not None:
            self.preview_cell.layout.removeWidget(self.preview_panel)
            self.preview_panel.hide()
            self.preview_panel.deleteLater()
            self.preview_cell = self.preview_panel = None

    def schedule_preview(self):
        self.clear_preview()
        if (self.preview_action.isChecked() and self.worker is None and self.active is not None
                and self.active.direct_editor is None
                and not self.active.cell.has_saved_result
                and self.active.cell.kind != "text" and 0 < len(self.active.cell.text) <= 600):
            self.preview_timer.start()

    def show_input_preview(self):
        cell = self.active
        if (cell is None or self.worker is not None or not self.preview_action.isChecked()
                or cell.cell.has_saved_result):
            return
        source = cell.cell.text
        if not source.strip() or len(source) > 600:
            return
        title = tr("입력 미리보기")
        calculus = cell.is_plot or Operation[cell.cell.operation] >= Operation.NORMALIZE_CALCULUS
        command = command_name(source) if cell.cell.kind == "math" else None
        if command:
            # Preview only the math argument of recognized calculation commands.
            if command not in ("Expand", "D", "Integrate"):
                return
            try:
                request = parse_command(source)
            except ValueError:
                return
            source = request.text
            calculus = Operation[request.operation] >= Operation.NORMALIZE_CALCULUS
            title = tr("명령 수식 인수")
        if to_mathtext(source, calculus=calculus) is None:
            return
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(4, 0, 0, 0)
        layout.addWidget(label(title, "muted"))
        formula = FormulaLabel(source, self.formula_renderer, calculus=calculus, name="previewFormula", points=13)
        layout.addWidget(formula, 1)
        self.preview_cell, self.preview_panel = cell, panel
        cell.layout.insertWidget(cell.layout.indexOf(cell.input_widget) + 1, panel)

    def on_cell_changed(self, widget: CellWidget):
        self.mark_dirty()
        if self.active is widget:
            self.update_actions()
            self.schedule_preview()

    def navigate_cells(self, offset: int, *, extend=False):
        visible = [widget for widget in self.cells if widget not in self.folded_cells]
        if not visible:
            return
        target = 0
        if self.active in visible:
            target = max(0, min(visible.index(self.active) + offset, len(visible) - 1))
        elif self.insertion_point is not None:
            index = self.gap_index(self.insertion_point)
            target = sum(self.cells.index(widget) < index for widget in visible)
            target = max(0, min(target - (offset < 0), len(visible) - 1))
        widget = visible[target]
        if extend:
            self.select_range(widget, True, whole=True)
            widget.cell_rail.setFocus()
            self.scroll.ensureWidgetVisible(widget)
        else:
            self.focus_cell_editor(widget)

    def group_for(self, widget: CellWidget | None) -> NotebookGroup | None:
        if widget is None:
            return None
        index = self.cells.index(widget)
        return next((group for group in self.groups
                     if self.cells.index(group.first) <= index <= self.cells.index(group.last)), None)

    def group_selection(self):
        chosen = self.selected_cells()
        if self.worker is not None or len(chosen) < 2 or any(self.group_for(widget) for widget in chosen):
            return
        self.add_group(chosen[0], chosen[-1], False)
        self.sync_groups()
        self.select_range(chosen[0], False)
        self.mark_dirty()

    def add_group(self, first: CellWidget, last: CellWidget, collapsed: bool):
        header = QToolButton()
        header.setObjectName("groupHeader")
        header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        group = NotebookGroup(first, last, header, collapsed)
        header.clicked.connect(lambda: self.toggle_group(group))
        self.groups.append(group)

    def sync_groups(self):
        """Place group headers in document order and hide folded members."""
        hidden = set()
        self.groups.sort(key=lambda group: self.cells.index(group.first))
        for group in self.groups:
            first, last = self.cells.index(group.first), self.cells.index(group.last)
            group.header.setArrowType(Qt.ArrowType.RightArrow if group.collapsed else Qt.ArrowType.DownArrow)
            label_text = tr("셀 {first}–{last} · {count}개", first=first + 1, last=last + 1, count=last - first + 1)
            group.header.setText(label_text)
            action_text = tr("묶음 펼치기") if group.collapsed else tr("묶음 접기")
            group.header.setAccessibleName(f"{label_text} {action_text}")
            group.header.setToolTip(action_text)
            self.cell_layout.removeWidget(group.header)
            self.cell_layout.insertWidget(self.cell_layout.indexOf(group.first), group.header)
            if group.collapsed:
                hidden.update(self.cells[first + 1:last + 1])
        previously_hidden, self.folded_cells = self.folded_cells, hidden
        if self.active in hidden:
            self.focus_cell_editor(self.group_for(self.active).first)
        for widget in hidden - previously_hidden:
            widget.hide()
            self.gaps[widget].hide()
        for widget in previously_hidden - hidden:
            if widget in self.cells:
                widget.show()
                self.gaps[widget].show()

    def toggle_active_group(self):
        group = self.group_for(self.active)
        if group is not None:
            self.toggle_group(group)

    def toggle_group(self, group: NotebookGroup):
        if self.worker is not None:
            return
        group.collapsed = not group.collapsed
        self.sync_groups()
        self.mark_dirty()

    def remove_group(self, group: NotebookGroup):
        self.groups.remove(group)
        self.cell_layout.removeWidget(group.header)
        group.header.hide()
        group.header.deleteLater()

    def ungroup(self):
        group = self.group_for(self.active)
        if group is None or self.worker is not None:
            return
        self.remove_group(group)
        self.sync_groups()
        self.update_actions()
        self.mark_dirty()

    def insert_cell(self, cell: Cell):
        if self.insertion_point is not None:
            self.add_cell(cell, index=self.gap_index(self.insertion_point))
            return
        group = self.group_for(self.active)
        anchor = group.last if group is not None and group.collapsed else self.active
        index = self.cells.index(anchor) + 1 if anchor is not None else len(self.cells)
        self.add_cell(cell, index=index)

    def add_cell(self, cell: Cell, *, mark_dirty=True, focus=True, index: int | None = None, select=True):
        if self.worker is not None:
            return
        if select and self.range_anchor is not None:
            self.select_range(self.active, False)
        if index is None:
            index = len(self.cells)
        widget = CellWidget(cell, index + 1, self.formula_renderer)
        widget.selected.connect(self.select_cell)
        widget.range_requested.connect(self.select_from_rail)
        widget.changed.connect(lambda: self.on_cell_changed(widget))
        widget.direct_mode_changed.connect(self.on_direct_mode_changed)
        widget.execute_requested.connect(self.run_selected_from_keyboard)
        widget.execute_all_requested.connect(self.run_all)
        boundary = self.gaps[self.cells[index]] if index < len(self.cells) else self.end_gap
        layout_index = self.cell_layout.indexOf(boundary)
        self.cells.insert(index, widget)
        gap = InsertionPoint(self, widget)
        self.gaps[widget] = gap
        self.cell_layout.insertWidget(layout_index, gap)
        self.cell_layout.insertWidget(layout_index + 1, widget)
        for number in range(index + 1, len(self.cells)):
            self.cells[number].set_number(number + 1)
        if self.groups:
            self.sync_groups()
        if focus:
            self.focus_cell_editor(widget)
        elif select:
            self.select_cell(widget)
        if mark_dirty:
            self.mark_dirty()
        self.update_title()
        return widget

    def add_plot(self, kind: str):
        self.insert_cell(Cell(kind=kind))

    def delete_cell(self):
        if self.active is None or self.worker is not None:
            return
        self.clear_preview()
        index = self.cells.index(self.active)
        group = self.group_for(self.active)
        if group is not None:
            first, last = self.cells.index(group.first), self.cells.index(group.last)
            if last - first == 1:
                self.remove_group(group)
            elif index == first:
                group.first = self.cells[index + 1]
            elif index == last:
                group.last = self.cells[index - 1]
        for selected in self.selected_cells():
            selected.set_selected(False)
        widget = self.cells.pop(index)
        self.active = None
        self.range_anchor = None
        self.cell_layout.removeWidget(widget)
        widget.hide()
        widget.deleteLater()
        gap = self.gaps.pop(widget)
        self.cell_layout.removeWidget(gap)
        gap.hide()
        gap.deleteLater()
        for number, cell in enumerate(self.cells, 1):
            cell.set_number(number)
        self.sync_groups()
        if self.cells:
            next_cell = self.cells[min(index, len(self.cells) - 1)]
            if next_cell in self.folded_cells:
                next_cell = self.group_for(next_cell).first
            self.focus_cell_editor(next_cell)
        self.mark_dirty()
        self.update_actions()

    def update_actions(self):
        idle = self.worker is None
        for action in self.mutating_actions:
            action.setEnabled(idle)
        self.delete_action.setEnabled(idle and self.active is not None)
        self.run_action.setEnabled(idle and any(widget.cell.kind != "text" for widget in self.selected_cells()))
        self.run_shortcut.setEnabled(self.run_action.isEnabled())
        for action, method in self.edit_actions.items():
            action.setEnabled((idle and method == "paste" and self.insertion_point is not None)
                              or (self.active is not None and (idle or method in ("copy", "selectAll"))
                                  and (not self.whole_selection or method == "copy")))
        self.settings_action.setEnabled(idle and self.active is not None and self.active.cell.kind == "math"
                                        and command_name(self.active.cell.text) is None)
        has_plot = self.active is not None and self.active.plot_widget is not None
        self.plot_home_action.setEnabled(has_plot)
        self.plot_save_action.setEnabled(has_plot)
        direct = self.active is not None and self.active.direct_editor is not None
        for action in self.direct_actions.values():
            action.setEnabled(idle and not direct and self.active is not None and self.active.cell.kind == "math")
        self.text_input_action.setEnabled(idle and direct)
        for action, math_only in self.template_actions.items():
            action.setEnabled(idle and not direct and self.active is not None and self.active.cell.kind != "text"
                              and (not math_only or self.active.cell.kind == "math"))
        for action in self.structure_actions.values():
            action.setEnabled(idle and self.active is not None and self.active.cell.kind == "math")
        for action in self.symbol_actions:
            action.setEnabled(idle and self.active is not None and self.active.cell.kind != "text")
        self.previous_cell_action.setEnabled(bool(self.cells))
        self.next_cell_action.setEnabled(bool(self.cells))
        self.extend_previous_action.setEnabled(bool(self.cells))
        self.extend_next_action.setEnabled(bool(self.cells))
        chosen = self.selected_cells()
        current_group = self.group_for(self.active)
        self.group_action.setEnabled(idle and len(chosen) > 1 and not any(self.group_for(widget) for widget in chosen))
        self.toggle_group_action.setEnabled(idle and current_group is not None)
        self.toggle_output_action.setEnabled(idle and self.active is not None and self.active.rendered_output is not None
                                             and self.active.state.text() in ("", tr("결과 접힘")))
        self.ungroup_action.setEnabled(idle and current_group is not None)
        for group in self.groups:
            group.header.setEnabled(idle)
        self.all_action.setEnabled(idle and any(widget.cell.kind != "text" for widget in self.cells))

    def run_selected(self):
        self.run([self.cells.index(widget) for widget in self.selected_cells() if widget.cell.kind != "text"])

    def run_selected_from_keyboard(self):
        if self.worker is not None or not self.run_action.isEnabled():
            return
        widget = self.active
        single = len(self.selected_cells()) == 1
        self.run_selected()
        # Disabling the executed cell's controls can move focus synchronously.
        if single and widget is self.cells[-1]:
            self.advance_after_run = widget, QApplication.focusWidget()

    def run_all(self):
        self.run([index for index, widget in enumerate(self.cells) if widget.cell.kind != "text"],
                 reset_session=True)

    def run(self, indices: list[int], *, mark_dirty=True, reset_session=False, restoring=False):
        if self.worker is not None:
            return
        if not indices:
            if reset_session:
                self.session.reset()
            return
        self.clear_preview()
        requests = [(index, deepcopy(self.cells[index].cell)) for index in indices]
        self.worker = EngineThread(requests, self.session, self, reset_session=reset_session,
                                   restoring=restoring)
        self.engine_finished = False
        self.worker.started_cell.connect(self.cell_started)
        self.worker.evaluated.connect(self.cell_finished)
        self.worker.finished.connect(self.run_finished)
        for index in indices:
            self.cells[index].begin_run()
        for widget in self.cells:
            widget.set_busy(True)
        self.update_actions()
        if mark_dirty:
            self.mark_dirty()
        self.worker.start()

    def cell_started(self, index: int):
        widget = self.cells[index]
        widget.set_state(tr("실행 중… · 이전 결과") if widget.rendered_output is not None else tr("실행 중…"))
        self.statusBar().showMessage(tr("셀 {number} 실행 중…", number=index + 1))

    def cell_finished(self, index: int, number: int, output: Output | PlotData | PlotGroup):
        self.pending_results.append((index, number, output))
        if not self.result_timer.isActive():
            self.result_timer.start(10)

    def run_finished(self):
        self.engine_finished = True
        self.result_timer.stop()
        self.flush_results()

    def flush_results(self):
        # Coalesce queued results, then return control to Qt between bounded batches.
        limit = 16
        if any(not isinstance(output, Output) for _, _, output in self.pending_results):
            limit = 2
        elif all(self.cells[index].rendered_output == output for index, _, output in self.pending_results):
            limit = len(self.pending_results)
        batch = self.pending_results[:limit]
        del self.pending_results[:len(batch)]
        if batch:
            for index, number, output in batch:
                widget = self.cells[index]
                if self.worker.restoring:
                    if self.restore_result(widget, output):
                        widget.set_execution_number(number)
                    continue
                widget.set_execution_number(number)
                if isinstance(output, Output):
                    widget.cell.output = output
                    widget.cell.plot_ready = False
                    widget.render_output()
                else:
                    try:
                        widget.cell.output = None
                        widget.render_output(plot=output)
                        widget.cell.plot_ready = True
                    except Exception as exc:
                        widget.cell.plot_ready = False
                        widget.cell.output = Output("INTERNAL_ERROR", error=str(exc))
                        widget.render_output()
        if self.pending_results:
            self.result_timer.start(0)
        elif self.engine_finished:
            self.finish_execution()

    def restore_result(self, widget: CellWidget, output: Output | PlotData | PlotGroup) -> bool:
        """Reconstruct transient session state while preserving the saved cell."""
        if not widget.cell.plot_ready:
            widget.render_output()
            if output != widget.cell.output:
                widget.set_state(tr("세션 재평가 결과 다름 · 저장 결과"))
                return False
            return True
        if isinstance(output, Output):
            error = output if output.error else Output("INVALID_REQUEST", error="그래프를 복원할 수 없습니다.")
        else:
            try:
                widget.render_output(plot=output)
                return True
            except Exception as exc:
                error = Output("INTERNAL_ERROR", error=str(exc))
        widget.render_output(restoration_error=error)
        widget.set_state(tr("그래프 복원 오류"))
        return False

    def finish_execution(self):
        self.worker.deleteLater()
        self.worker = None
        for widget in self.cells:
            widget.set_busy(False)
        self.update_actions()
        self.statusBar().showMessage(tr("실행 완료"), 3000)
        advance, self.advance_after_run = self.advance_after_run, None
        if advance is None:
            return
        widget, original_focus = advance
        output = widget.cell.output
        succeeded = widget.cell.plot_ready or (
            output is not None and not output.error
            and output.status in ("OK", "NO_REAL_ROOTS", "ALL_REAL_NUMBERS")
        )
        if succeeded and widget is self.cells[-1]:
            keep_focus = (original_focus is not None and self.active is widget
                          and QApplication.focusWidget() is original_focus)
            self.add_cell(Cell(), focus=keep_focus, select=keep_focus)

    def mark_dirty(self):
        self.dirty = True
        self.update_title()

    def update_title(self):
        document = self.path or self.external_source
        name = document.stem if document else tr("제목 없는 노트북")
        self.setWindowTitle(f"{name}{' *' if self.dirty else ''} — Whales Union")
        self.document_info.setText(tr("셀 {count}개", count=len(self.cells)) + (tr(" · 미저장") if self.dirty else ""))

    def reset_document(self, cells: list[Cell], path: Path | None = None, groups: Sequence[CellGroup] = ()):
        if self.worker is not None:
            return
        self.session = NotebookSession(engine_factory=partial(Engine, self.library))
        self.clear_preview()
        self.active = None
        self.range_anchor = None
        self.insertion_point = None
        self.whole_selection = False
        for group in self.groups[:]:
            self.remove_group(group)
        self.folded_cells.clear()
        for widget in self.cells:
            self.cell_layout.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
            gap = self.gaps.pop(widget)
            self.cell_layout.removeWidget(gap)
            gap.hide()
            gap.deleteLater()
        self.cells.clear()
        self.path, self.dirty = path, False
        self.external_source = None
        self.original_nb = None
        for cell in cells:
            self.add_cell(cell, mark_dirty=False, focus=False)
        for group in groups:
            self.add_group(self.cells[group.first], self.cells[group.last], group.collapsed)
        if self.groups:
            self.sync_groups()
        if self.cells:
            self.select_cell(self.cells[0])
            self.cells[0].focus_input()
        else:
            self.end_gap.setFocus()
        self.update_title()
        self.update_actions()
        self.scroll.verticalScrollBar().setValue(0)

    def confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        choice = QMessageBox.question(self, tr("변경 사항 저장"), tr("현재 노트북의 변경 사항을 저장하시겠습니까?"),
                                      QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        if choice == QMessageBox.StandardButton.Save:
            return self.save_document()
        return choice == QMessageBox.StandardButton.Discard

    def new_document(self):
        if self.worker is None and self.confirm_discard():
            self.reset_document([Cell()])

    def open_document(self):
        if self.worker is not None or not self.confirm_discard():
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, tr("노트북 열기"), "", tr("노트북 및 스크립트 (*.wun *.nb *.m);;Whales Union 노트북 (*.wun);;Mathematica 노트북 (*.nb);;MATLAB 스크립트 (*.m);;모든 파일 (*)"))
        if filename:
            self.open_path(Path(filename))

    def open_path(self, path: Path):
        if self.worker is not None:
            return False
        extension = path.suffix.lower()
        if extension in (".nb", ".m"):
            output_status = ""
            try:
                if extension == ".nb":
                    cells, report = read_nb(path)
                    skipped = report.skipped_cells
                    if not report.output_cells:
                        output_status = tr("저장된 출력이 없습니다.")
                    elif report.skipped_outputs:
                        output_status = tr("표시할 수 없는 저장 출력 {count}개.", count=report.skipped_outputs)
                else:
                    cells, skipped = read_m(path)
            except UnsupportedMatlabSyntax as exc:
                self.show_matlab_source(path, exc)
                return True
            except MathematicaSizeLimit as exc:
                message = tr("Mathematica 노트북이 읽기 한도를 초과합니다. 파일 {size} MiB, 한도 {limit} MiB.",
                             size=f"{exc.size / (1024 * 1024):.2f}", limit=f"{exc.limit / (1024 * 1024):g}")
                QMessageBox.critical(self, tr("열기 실패"), message)
                return False
            except (OSError, ValueError) as exc:
                QMessageBox.critical(self, tr("열기 실패"), diagnostic(str(exc), "문서를 열 수 없습니다."))
                return False
            self.reset_document(cells)
            self.external_source = path
            if extension == ".nb":
                self.original_nb = report.original
            self.mark_dirty()
            summary = tr("셀 {count}개를 가져왔습니다. 제외 {skipped}개.", count=len(cells), skipped=skipped)
            self.statusBar().showMessage(f"{summary} {output_status}" if output_status else summary, 10000)
            return True
        try:
            cells, groups, original_nb = read_document(path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, tr("열기 실패"), diagnostic(str(exc), "문서를 열 수 없습니다."))
            return False
        self.reset_document(cells, path, groups)
        self.original_nb = original_nb
        self.run([index for index, cell in enumerate(cells) if cell.has_saved_result],
                 mark_dirty=False, restoring=True)
        return True

    def show_matlab_source(self, path: Path, error: UnsupportedMatlabSyntax):
        dialog = QDialog(self)
        dialog.setObjectName("matlabSource")
        dialog.setWindowTitle(f"{path.name} · {tr('읽기 전용')}")
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(diagnostic(str(error), "문서를 열 수 없습니다.")))
        source = QPlainTextEdit(dialog)
        source.setObjectName("matlabSourceText")
        source.setReadOnly(True)
        source.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        source.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        source.setPlainText(error.source)
        cursor = QTextCursor(source.document().findBlockByNumber(error.line - 1))
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        source.setTextCursor(cursor)
        layout.addWidget(source)
        close = QPushButton(tr("닫기"), dialog)
        close.clicked.connect(dialog.reject)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        dialog.open()
        source.setFocus()
        source.centerCursor()

    def save_document(self) -> bool:
        return self.write_path(self.path) if self.path else self.save_as()

    def save_as(self) -> bool:
        preferred = self.path or (self.external_source.with_suffix(".wun") if self.external_source else "notebook.wun")
        filename, _ = QFileDialog.getSaveFileName(self, tr("노트북 저장"), str(preferred), tr("Whales Union 노트북 (*.wun)"))
        return bool(filename) and self.write_path(Path(filename))

    def save_nb(self) -> bool:
        return self.save_external(".nb", "Mathematica 노트북으로 저장…", "Mathematica 노트북 (*.nb)")

    def save_m(self) -> bool:
        return self.save_external(".m", "MATLAB 스크립트로 저장…", "MATLAB 스크립트 (*.m)")

    def save_external(self, suffix: str, title: str, file_filter: str) -> bool:
        source = self.path or self.external_source
        name = source.stem if source else "notebook"
        filename, _ = QFileDialog.getSaveFileName(self, tr(title), f"{name}-export{suffix}", tr(file_filter))
        return bool(filename) and self.write_external_path(Path(filename), suffix)

    def write_nb_path(self, path: Path) -> bool:
        return self.write_external_path(path, ".nb")

    def write_external_path(self, path: Path, suffix: str) -> bool:
        if self.worker is not None:
            return False
        try:
            if not path.suffix and not path.with_suffix(suffix).exists():
                path = path.with_suffix(suffix)
            if path.suffix.lower() != suffix:
                raise ValueError(tr("파일 이름에 {suffix} 확장자를 지정하세요.", suffix=suffix))
            if self.external_source and (
                path.resolve() == self.external_source.resolve()
                or (path.exists() and self.external_source.exists() and path.samefile(self.external_source))
            ):
                raise ValueError(tr("원본 파일은 보존됩니다. 다른 파일 이름을 선택하세요."))
            cells = [widget.cell for widget in self.cells]
            if suffix == ".nb":
                data = encode_nb(cells, original=self.original_nb)
                if self.original_nb and not self.external_source:
                    if path.exists():
                        raise ValueError(tr("원본 파일은 보존됩니다. 다른 파일 이름을 선택하세요."))
                    choice = QMessageBox.warning(
                        self, tr("Mathematica 원본 포함"),
                        tr("사본에 표시되지 않은 원본 셀과 동적 코드도 포함됩니다. 신뢰하는 문서만 내보내세요."),
                        QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel,
                        QMessageBox.StandardButton.Cancel)
                    if choice != QMessageBox.StandardButton.Save:
                        return False
            else:
                data = encode_m(cells)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, tr("저장 실패"), diagnostic(str(exc), "입력을 확인하세요."))
            return False
        if not self.write_document_bytes(path, data):
            return False
        self.statusBar().showMessage(tr("외부 형식 파일을 저장했습니다."), 5000)
        return True

    def write_path(self, path: Path) -> bool:
        if self.worker is not None:
            return False
        if not path.suffix:
            path = path.with_suffix(".wun")
        if path.suffix.lower() in (".nb", ".m"):
            QMessageBox.critical(self, tr("저장 실패"), tr("파일 메뉴에서 해당 외부 형식으로 저장을 선택하세요."))
            return False
        groups = [CellGroup(self.cells.index(group.first), self.cells.index(group.last), group.collapsed)
                  for group in self.groups]
        try:
            data = encode([widget.cell for widget in self.cells], groups, original_nb=self.original_nb)
        except ValueError as exc:
            QMessageBox.critical(self, tr("저장 실패"), diagnostic(str(exc), "입력을 확인하세요."))
            return False
        if not self.write_document_bytes(path, data):
            return False
        self.path, self.dirty = path, False
        self.update_title()
        notice = "원본 .nb의 숨은 셀과 코드도 .wun 사본에 포함됩니다." if self.original_nb else "노트북 저장 완료"
        self.statusBar().showMessage(tr(notice), 8000)
        return True

    def write_document_bytes(self, path: Path, data: bytes) -> bool:
        file = QSaveFile(str(path))
        if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(data) != len(data) or not file.commit():
            QMessageBox.critical(self, tr("저장 실패"), file.errorString())
            return False
        return True

    def closeEvent(self, event: QCloseEvent):
        if self.worker is not None:
            self.statusBar().showMessage(tr("실행 완료 후 창을 닫을 수 있습니다."))
            event.ignore()
        elif self.confirm_discard():
            self.formula_renderer.shutdown()
            event.accept()
        else:
            event.ignore()


def main():
    parser = argparse.ArgumentParser(description="Whales Union notebook")
    parser.add_argument("document", nargs="?", type=Path)
    parser.add_argument("--library", help="Path to the Whales Union native library")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Whales Union")
    settings = language_settings()
    set_language(preferred_language(settings))
    qt_translator = QTranslator(app)
    if current_language() == "ko" and qt_translator.load(
            "qtbase_ko", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(qt_translator)
    app.setStyle("Fusion")
    app.setFont(QFont("Malgun Gothic", 10))
    window = NotebookWindow(args.library, settings=settings)
    app.setWindowIcon(window.windowIcon())
    if args.document:
        window.open_path(args.document)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
