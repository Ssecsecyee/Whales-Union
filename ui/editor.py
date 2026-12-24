"""Native text editing and editable mathematical source templates."""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QPainter, QPalette, QPen, QPolygonF, QTextCursor
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)
from completion import attach
from fraction import _unwrap
from structured_input import DIRECT_INPUTS, direct_source


# Delimiters are template metadata; only the text between them enters the document.
TEMPLATES = {
    "분수": ("(«?»)/(«?»)", False),
    "근호": ("sqrt(«?»)", False),
    "거듭제곱": ("(«?»)^(«2»)", False),
    "미분": ("D[«?»,«x»]", True),
    "부정적분": ("Integrate[«?»,«x»]", True),
    "정적분": ("Integrate[«?»,{«x»,«0»,«1»}]", True),
}
_SLOT = re.compile(r"«([^»]+)»")


def _length(text: str) -> int:
    # QTextCursor indexes UTF-16 code units.
    return len(text.encode("utf-16-le")) // 2


class NotebookTextEdit(QPlainTextEdit):
    """Grow with the visible lines, keeping long inputs internally scrollable."""

    def __init__(self, text: str = ""):
        super().__init__(text)
        self.document().documentLayout().documentSizeChanged.connect(self.fit_height)
        self.fit_height()

    def fit_height(self):
        # QPlainTextDocumentLayout reports the number of visual lines, including wraps.
        lines = min(10, max(1, int(self.document().size().height())))
        height = (lines * self.fontMetrics().lineSpacing()
                  + round(2 * self.document().documentMargin()) + 6)
        if self.minimumHeight() != height or self.maximumHeight() != height:
            self.setFixedHeight(height)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.fit_height()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.fit_height()


class ExpressionEditor(NotebookTextEdit):
    execute_requested = Signal()
    execute_all_requested = Signal()

    def __init__(self, text: str = "", *, commands: bool = True):
        super().__init__(text)
        self.slots: list[tuple[int, int]] = []
        self.slot_index = 0
        self.template_end = 0
        self.slot_source = ""
        self.tracking_ime = False
        self.document().contentsChange.connect(self.track_slots)
        self.completion = attach(self, commands=commands, tab_reserved=self.active_template_slot)
        # A numeric keypad Enter is evaluation, even when the completion popup is open.
        self.installEventFilter(self)
        self.completion.popup.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            if (event.key() == Qt.Key.Key_Enter and modifiers == Qt.KeyboardModifier.NoModifier
                    and not self.completion.composing and not self.isReadOnly()):
                event.accept()
                if event.type() == QEvent.Type.KeyPress:
                    self.completion.dismiss()
                    self.slots.clear()
                    self.execute_requested.emit()
                return True
        return super().eventFilter(watched, event)

    def insert_template(self, template: str):
        if self.isReadOnly():
            return
        self.completion.dismiss()
        cursor = self.textCursor()
        position = cursor.selectionStart()
        selected = cursor.selectedText().replace("\u2029", "\n")
        pieces = []
        ranges = []
        start = 0
        self.slots.clear()
        for match in _SLOT.finditer(template):
            prefix = template[start:match.start()]
            pieces.append(prefix)
            position += _length(prefix)
            value = selected if not ranges and selected else match[1]
            pieces.append(value)
            end = position + _length(value)
            ranges.append((position, end))
            position = end
            start = match.end()
        suffix = template[start:]
        pieces.append(suffix)
        cursor.beginEditBlock()
        cursor.insertText("".join(pieces))
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.slots = ranges
        self.template_end = position + _length(suffix)
        self.slot_index = 1 if selected else 0
        self.slot_source = self.toPlainText()
        self.select_slot()

    def track_slots(self, position: int, removed: int, added: int):
        if not self.slots or self.tracking_ime:
            return
        source = self.toPlainText()
        if source == self.slot_source:
            return
        self.slot_source = source
        start, end = self.slots[self.slot_index]
        if position < start or position + removed > end:
            self.slots.clear()
            return
        delta = added - removed
        self.slots[self.slot_index] = (start, end + delta)
        for index in range(self.slot_index + 1, len(self.slots)):
            left, right = self.slots[index]
            self.slots[index] = (left + delta, right + delta)
        self.template_end += delta

    def inputMethodEvent(self, event):
        if not self.slots:
            super().inputMethodEvent(event)
            return
        # Qt may report an entire paragraph change for IME composition. Compare
        # the unchanged text outside the active argument rather than that range.
        before = self.toPlainText().encode("utf-16-le")
        start, end = self.slots[self.slot_index]
        prefix, suffix = before[:start * 2], before[end * 2:]
        self.tracking_ime = True
        try:
            super().inputMethodEvent(event)
        finally:
            self.tracking_ime = False
        after = self.toPlainText().encode("utf-16-le")
        if (len(after) >= len(prefix) + len(suffix)
                and after.startswith(prefix) and after.endswith(suffix)):
            length = (len(after) - len(prefix) - len(suffix)) // 2
            self.track_slots(start, end - start, length)
        else:
            self.slots.clear()

    def select_slot(self):
        cursor = self.textCursor()
        if self.slot_index >= len(self.slots):
            cursor.setPosition(self.template_end)
            self.slots.clear()
        else:
            start, end = self.slots[self.slot_index]
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)

    def active_template_slot(self) -> bool:
        if not self.slots or self.isReadOnly():
            return False
        start, end = self.slots[self.slot_index]
        cursor = self.textCursor()
        return start <= cursor.selectionStart() <= cursor.selectionEnd() <= end

    def move_slot(self, direction: int) -> bool:
        if not self.active_template_slot():
            if not self.isReadOnly():
                self.slots.clear()
            return False
        self.slot_index = max(0, self.slot_index + direction)
        self.select_slot()
        return True

    def keyPressEvent(self, event):
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if (modifiers == Qt.KeyboardModifier.ShiftModifier or
                    (event.key() == Qt.Key.Key_Enter and modifiers == Qt.KeyboardModifier.NoModifier)):
                self.slots.clear()
                self.execute_requested.emit()
                event.accept()
                return
            if modifiers == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
                self.slots.clear()
                self.execute_all_requested.emit()
                event.accept()
                return
            if modifiers == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                event.accept()
                return
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and modifiers in (
                Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
            backwards = event.key() == Qt.Key.Key_Backtab or modifiers == Qt.KeyboardModifier.ShiftModifier
            if self.move_slot(-1 if backwards else 1):
                event.accept()
                return
        super().keyPressEvent(event)


class DirectField(QLineEdit):
    metrics_changed = Signal()

    def __init__(self, text: str):
        super().__init__(text)
        self.preedit = ""
        self.textChanged.connect(self.metrics_changed)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self.metrics_changed.emit()

    def inputMethodEvent(self, event):
        self.preedit = event.preeditString()
        super().inputMethodEvent(event)
        self.metrics_changed.emit()

    def preferred_width(self, maximum: int) -> int:
        metrics = self.fontMetrics()
        text = self.text() + self.preedit or self.placeholderText()
        return min(maximum, max(metrics.horizontalAdvance("00"), metrics.horizontalAdvance(text)) + 8)


class RadicalInput(QWidget):
    def __init__(self, field: QLineEdit):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 3, 0, 0)
        layout.addWidget(field)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.palette().color(QPalette.ColorRole.WindowText), 1.2))
        mid = self.height() * .57
        painter.drawPolyline(QPolygonF([
            QPointF(1, mid), QPointF(4, mid - 2), QPointF(8, self.height() - 3),
            QPointF(14, 1), QPointF(self.width() - 1, 1),
        ]))
        painter.end()


class DirectEditor(QWidget):
    changed = Signal(str)
    return_to_text = Signal()
    execute_requested = Signal()
    execute_all_requested = Signal()

    def __init__(self, mode: str, parts: tuple[str, ...]):
        super().__init__()
        self.mode = mode
        self.fields = tuple(DirectField(part) for part in parts)
        self.base_delimiters = ()
        for field, title in zip(self.fields, DIRECT_INPUTS[mode][1]):
            field.setObjectName("directPart")
            field.setPlaceholderText("수식" if mode == "root" else title)
            field.setAccessibleName(title)
            field.setAlignment(Qt.AlignmentFlag.AlignCenter)
            field.installEventFilter(self)
            field.textEdited.connect(self.emit_source)
        fields = QWidget()
        fields.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if mode == "fraction":
            layout = QVBoxLayout(fields)
            layout.addWidget(self.fields[0])
            layout.addWidget(self.rule())
            layout.addWidget(self.fields[1])
        else:
            layout = QHBoxLayout(fields)
            if mode == "root":
                layout.addWidget(RadicalInput(self.fields[0]))
            else:
                base = QHBoxLayout()
                base.setContentsMargins(0, 8, 0, 0)
                base.setSpacing(0)
                self.base_delimiters = (QLabel("("), QLabel(")"))
                for delimiter in self.base_delimiters:
                    delimiter.setObjectName("directDelimiter")
                    delimiter.setAlignment(Qt.AlignmentFlag.AlignVCenter)
                    delimiter.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
                base.addWidget(self.base_delimiters[0])
                base.addWidget(self.fields[0])
                base.addWidget(self.base_delimiters[1])
                self.fields[1].setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                self.fields[1].setObjectName("directExponent")
                layout.addLayout(base)
                layout.addWidget(self.fields[1], alignment=Qt.AlignmentFlag.AlignTop)
        layout.setSpacing(2)
        layout.setContentsMargins(0, 0, 0, 0)
        self.text_button = QPushButton("텍스트 편집")
        self.text_button.setObjectName("directTextCommand")
        self.text_button.clicked.connect(self.return_to_text)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 0, 0, 0)
        row.addWidget(fields)
        row.addStretch()
        row.addWidget(self.text_button, alignment=Qt.AlignmentFlag.AlignTop)
        for field in self.fields:
            field.metrics_changed.connect(self.fit_fields)
        self.fit_fields()

    def fit_fields(self):
        widths = [field.preferred_width(96 if index == 1 and self.mode == "power" else 224)
                  for index, field in enumerate(self.fields)]
        if self.mode == "fraction":
            widths = [max(widths)] * len(widths)
        for field, width in zip(self.fields, widths):
            if field.minimumWidth() != width:
                field.setFixedWidth(width)
        if self.base_delimiters:
            base = self.fields[0].text().strip()
            atomic = re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*|[0-9]+", base)
            needs_grouping = bool(base and not atomic and _unwrap(base) == base)
            for delimiter in self.base_delimiters:
                delimiter.setVisible(needs_grouping)

    def emit_source(self):
        self.changed.emit(direct_source(self.mode, tuple(field.text() for field in self.fields)))

    @staticmethod
    def rule() -> QFrame:
        line = QFrame()
        line.setObjectName("directRule")
        line.setFixedHeight(1)
        return line

    def set_busy(self, busy: bool):
        for field in self.fields:
            field.setReadOnly(busy)
        self.text_button.setEnabled(not busy)

    def eventFilter(self, field, event):
        if event.type() != QEvent.Type.KeyPress:
            return super().eventFilter(field, event)
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if (modifiers == Qt.KeyboardModifier.ShiftModifier or
                    (event.key() == Qt.Key.Key_Enter and modifiers == Qt.KeyboardModifier.NoModifier)):
                self.execute_requested.emit()
                return True
            if modifiers == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
                self.execute_all_requested.emit()
                return True
            if modifiers == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                return True
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            backward = event.key() == Qt.Key.Key_Backtab or modifiers == Qt.KeyboardModifier.ShiftModifier
            if modifiers in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
                index = self.fields.index(field) + (-1 if backward else 1)
                if 0 <= index < len(self.fields):
                    target = self.fields[index]
                    target.setFocus()
                    target.selectAll()
                    return True
        return super().eventFilter(field, event)
