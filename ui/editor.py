"""Native text editing and editable mathematical source templates."""

from __future__ import annotations

import re

from locale_ui import tr

from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QKeySequence, QPainter, QPalette, QPen, QPolygonF, QTextCursor
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)
from completion import attach
from fraction import _unwrap
from structured_input import DIRECT_INPUTS, direct_fields, direct_source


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
STRUCTURE_TEMPLATES = dict(zip(DIRECT_INPUTS, tuple(TEMPLATES)[:3]))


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
        nested = self.active_template_slot()
        previous_slots = self.slots[:]
        previous_index = self.slot_index
        previous_end = self.template_end
        selection_length = cursor.selectionEnd() - position
        insertion_start = position
        selected = cursor.selectedText().replace("\u2029", "\n")
        if nested and selected == "?":
            selected = ""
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
        end = position + _length(suffix)
        if nested:
            delta = end - insertion_start - selection_length
            later = [(left + delta, right + delta) for left, right in previous_slots[previous_index + 1:]]
            self.slots = previous_slots[:previous_index] + ranges + later
            self.template_end = previous_end + delta
            self.slot_index = previous_index + bool(selected)
        else:
            self.slots = ranges
            self.template_end = end
            self.slot_index = int(bool(selected))
        self.slot_source = self.toPlainText()
        self.select_slot()

    def leave_template(self):
        if not self.active_template_slot():
            return False
        cursor = self.textCursor()
        cursor.setPosition(self.template_end)
        self.slots.clear()
        self.setTextCursor(cursor)
        return True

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
        if (event.key() == Qt.Key.Key_Space and modifiers == Qt.KeyboardModifier.ControlModifier
                and not self.completion.composing and self.leave_template()):
            event.accept()
            return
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
    def __init__(self, field: QWidget):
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
    history_requested = Signal(bool)

    def __init__(self, mode: str, parts: tuple[str, ...], *, parent_structure=None, depth=0):
        super().__init__()
        self.mode = mode
        self.parent_structure = parent_structure
        self.depth = depth
        self.child_editors: dict[int, DirectEditor] = {}
        self.child_sources: dict[int, str] = {}
        self.fields = tuple(DirectField(part) for part in parts)
        self.slots = tuple(QWidget() for field in self.fields)
        self.base_delimiters = ()
        for field, slot, title in zip(self.fields, self.slots, DIRECT_INPUTS[mode][1]):
            slot_layout = QHBoxLayout(slot)
            slot_layout.setContentsMargins(0, 0, 0, 0)
            slot_layout.addWidget(field)
            field.setObjectName("directPart")
            field.setPlaceholderText(tr("수식") if mode == "root" else tr(title))
            field.setAccessibleName(tr(title))
            field.setAlignment(Qt.AlignmentFlag.AlignCenter)
            field.installEventFilter(self)
            field.textEdited.connect(self.emit_source)
        fields = QWidget()
        fields.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if mode == "fraction":
            layout = QVBoxLayout(fields)
            layout.addWidget(self.slots[0], alignment=Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(self.rule())
            layout.addWidget(self.slots[1], alignment=Qt.AlignmentFlag.AlignHCenter)
        else:
            layout = QHBoxLayout(fields)
            if mode == "root":
                layout.addWidget(RadicalInput(self.slots[0]))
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
                base.addWidget(self.slots[0])
                base.addWidget(self.base_delimiters[1])
                self.fields[1].setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                self.fields[1].setObjectName("directExponent")
                layout.addLayout(base)
                layout.addWidget(self.slots[1], alignment=Qt.AlignmentFlag.AlignTop)
        layout.setSpacing(2)
        layout.setContentsMargins(0, 0, 0, 0)
        self.text_button = QPushButton(tr("텍스트 편집"))
        self.text_button.setObjectName("directTextCommand")
        self.text_button.clicked.connect(self.return_to_text)
        row = QHBoxLayout(self)
        row.setContentsMargins(4 if depth == 0 else 0, 0, 0, 0)
        row.addWidget(fields)
        if depth == 0:
            row.addStretch()
            row.addWidget(self.text_button, alignment=Qt.AlignmentFlag.AlignTop)
        else:
            self.text_button.hide()
        for field in self.fields:
            field.metrics_changed.connect(self.fit_fields)
        if depth < 6:
            for index, part in enumerate(parts):
                if part.strip():
                    for child_mode in DIRECT_INPUTS:
                        child_parts = direct_fields(child_mode, part)
                        if child_parts is not None:
                            self.add_structure(index, child_mode, child_parts, part)
                            break
        self.fit_fields()

    def add_structure(self, index, mode, parts, source):
        child = DirectEditor(mode, parts, parent_structure=self, depth=self.depth + 1)
        self.child_editors[index] = child
        self.child_sources[index] = source
        self.fields[index].hide()
        self.slots[index].layout().addWidget(child)
        child.changed.connect(lambda value: self.child_changed(index, value))
        child.execute_requested.connect(self.execute_requested)
        child.execute_all_requested.connect(self.execute_all_requested)
        child.history_requested.connect(self.history_requested)
        return child

    def child_changed(self, index, source):
        self.child_sources[index] = source
        self.fit_fields()
        self.emit_source()

    def visible_fields(self):
        fields = []
        for index, field in enumerate(self.fields):
            child = self.child_editors.get(index)
            fields.extend(child.visible_fields() if child is not None else (field,))
        return fields

    def focus_path(self, field):
        if field is None:
            return ()
        for index, own_field in enumerate(self.fields):
            child = self.child_editors.get(index)
            if child is not None and child.isAncestorOf(field):
                return (index, *child.focus_path(field))
            if own_field is field:
                return (index,)
        return ()

    def field_at(self, path):
        index = path[0] if path else 0
        child = self.child_editors.get(index)
        return child.field_at(path[1:]) if child is not None else self.fields[index]

    def insert_structure(self, mode, field):
        for child in self.child_editors.values():
            if child.isAncestorOf(field):
                return child.insert_structure(mode, field)
        if self.depth >= 6 or field not in self.visible_fields():
            return False
        index = self.fields.index(field)
        value = field.text()
        if field.hasSelectedText() and field.selectedText() != value:
            return False
        parts = (value, "?") if mode == "fraction" else (value, "2") if mode == "power" else (value,)
        parts = tuple(part or "?" for part in parts)
        child = self.add_structure(index, mode, parts, direct_source(mode, parts))
        self.fit_fields()
        self.emit_source()
        target = child.field_at((int(bool(value) and len(parts) > 1),))
        target.setFocus()
        target.selectAll()
        return True

    def fit_fields(self):
        widths = [field.preferred_width(96 if index == 1 and self.mode == "power" else 224)
                  for index, field in enumerate(self.fields)]
        if self.mode == "fraction":
            widths = [max(widths)] * len(widths)
        for field, width in zip(self.fields, widths):
            if field.minimumWidth() != width:
                field.setFixedWidth(width)
        if self.base_delimiters:
            base = self.child_sources.get(0, self.fields[0].text()).strip()
            atomic = re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*|[0-9]+", base)
            needs_grouping = bool(base and not atomic and _unwrap(base) == base)
            for delimiter in self.base_delimiters:
                delimiter.setVisible(needs_grouping)

    def emit_source(self):
        parts = tuple(self.child_sources.get(index, field.text()) for index, field in enumerate(self.fields))
        self.changed.emit(direct_source(self.mode, parts))

    @staticmethod
    def rule() -> QFrame:
        line = QFrame()
        line.setObjectName("directRule")
        line.setFixedHeight(1)
        return line

    def set_busy(self, busy: bool):
        for field in self.visible_fields():
            field.setReadOnly(busy)
        self.text_button.setEnabled(not busy)

    def eventFilter(self, field, event):
        if event.type() != QEvent.Type.KeyPress:
            return super().eventFilter(field, event)
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.matches(QKeySequence.StandardKey.Undo) or event.matches(QKeySequence.StandardKey.Redo):
            self.history_requested.emit(event.matches(QKeySequence.StandardKey.Redo))
            return True
        root = self
        while root.parent_structure is not None:
            root = root.parent_structure
        if event.key() == Qt.Key.Key_Space and modifiers == Qt.KeyboardModifier.ControlModifier:
            parent = self.parent_structure
            if parent is not None:
                last = self.visible_fields()[-1]
                fields = root.visible_fields()
                index = fields.index(last) + 1
                if index < len(fields):
                    fields[index].setFocus()
                    fields[index].selectAll()
                else:
                    root.text_button.setFocus()
                return True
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
                fields = root.visible_fields()
                index = fields.index(field) + (-1 if backward else 1)
                if 0 <= index < len(fields):
                    target = fields[index]
                    target.setFocus()
                    target.selectAll()
                    return True
        return super().eventFilter(field, event)
