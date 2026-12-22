"""Native text editing and editable mathematical source templates."""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget
from completion import attach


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


class ExpressionEditor(QPlainTextEdit):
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
            if modifiers == Qt.KeyboardModifier.ShiftModifier:
                self.slots.clear()
                self.execute_requested.emit()
                event.accept()
                return
            if modifiers == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                self.slots.clear()
                self.execute_all_requested.emit()
                event.accept()
                return
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and modifiers in (
                Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
            backwards = event.key() == Qt.Key.Key_Backtab or modifiers == Qt.KeyboardModifier.ShiftModifier
            if self.move_slot(-1 if backwards else 1):
                event.accept()
                return
        super().keyPressEvent(event)


class FractionEditor(QWidget):
    changed = Signal(str)
    return_to_text = Signal()
    execute_requested = Signal()
    execute_all_requested = Signal()

    def __init__(self, numerator: str, denominator: str):
        super().__init__()
        self.numerator = QLineEdit(numerator)
        self.denominator = QLineEdit(denominator)
        stack = QVBoxLayout()
        stack.setSpacing(2)
        for field, title in ((self.numerator, "분자"), (self.denominator, "분모")):
            field.setObjectName("fractionPart")
            field.setPlaceholderText(title)
            field.setAccessibleName(title)
            field.setAlignment(Qt.AlignmentFlag.AlignCenter)
            field.installEventFilter(self)
            field.textEdited.connect(self.emit_source)
        bar = QFrame()
        bar.setObjectName("fractionBar")
        bar.setFixedHeight(1)
        stack.addWidget(self.numerator)
        stack.addWidget(bar)
        stack.addWidget(self.denominator)
        fields = QWidget()
        fields.setMaximumWidth(440)
        fields.setLayout(stack)
        stack.setContentsMargins(0, 0, 0, 0)
        self.text_button = QPushButton("텍스트 편집")
        self.text_button.setObjectName("pageCommand")
        self.text_button.clicked.connect(self.return_to_text)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 0, 0, 0)
        row.addWidget(fields, 1)
        row.addWidget(self.text_button, alignment=Qt.AlignmentFlag.AlignTop)
        row.addStretch()

    def emit_source(self):
        self.changed.emit(f"({self.numerator.text().strip()})/({self.denominator.text().strip()})")

    def set_busy(self, busy: bool):
        self.numerator.setReadOnly(busy)
        self.denominator.setReadOnly(busy)
        self.text_button.setEnabled(not busy)

    def eventFilter(self, field, event):
        if event.type() != QEvent.Type.KeyPress:
            return super().eventFilter(field, event)
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if modifiers == Qt.KeyboardModifier.ShiftModifier:
                self.execute_requested.emit()
                return True
            if modifiers == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                self.execute_all_requested.emit()
                return True
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            backward = event.key() == Qt.Key.Key_Backtab or modifiers == Qt.KeyboardModifier.ShiftModifier
            if modifiers in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
                target = self.numerator if backward else self.denominator
                if field is not target:
                    target.setFocus()
                    target.selectAll()
                    return True
        return super().eventFilter(field, event)
