"""Qt completion and syntax highlighting for notebook expression editors."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QModelIndex, QObject, QRegularExpression, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPalette, QStandardItem, QStandardItemModel
from PySide6.QtGui import QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QCompleter, QPlainTextEdit

from advanced_commands import (
    ADVANCED_GRAPH_COMMANDS, GRAPH_COMMANDS, PLOT_COLORS, _OPTIONS_BY_KIND, _STYLE_OPTIONS,
)
from commands import FUNCTION_ALIASES, command_name
from locale_ui import tr
from plot import COLOR_MAPS, LEGEND_VALUES, LINE_COLORS, LINE_STYLES, PlotStyle


@dataclass(frozen=True)
class CompletionEntry:
    name: str
    signature: str
    help: str
    opening: str
    details: str = ""
    value: str = ""


COMMAND_HELP = {
    "Expand": ("Expand[expr]", "다항식 전개"),
    "Factor": ("Factor[expr] / Factor[expr,x]", "지정 변수의 다항식 인수분해"),
    "Solve": ("Solve[eq,x] / Solve[eq,x,Reals]", "2차 이하 방정식의 실근 (== 또는 = 사용)"),
    "D": ("D[expr,x]", "지정 변수로 미분"),
    "Integrate": ("Integrate[expr,x] / Integrate[expr,{x,a,b}]", "부정적분 또는 정적분"),
    "Plot": ("Plot[expr,{x,a,b}]", "2D 함수 그래프 (복수 수식은 목록으로 입력)"),
    "Plot3D": ("Plot3D[expr,{x,a,b},{y,c,d}]", "3D 함수 그래프"),
    "GraphicsRow": ("GraphicsRow[{g1,g2,…}]", "그래프 나란히 배치"),
    "Show": ("Show[g1,g2,…]", "같은 차원의 그래프 합성"),
}
_GRAPH_HELP = {
    "parametric2d": "2D 매개변수 곡선", "parametric3d": "3D 매개변수 곡선",
    "density": "밀도 그래프", "contour": "등고선 그래프",
}
_STYLE_CHOICES = {"colormap": COLOR_MAPS, "line_color": LINE_COLORS,
                  "line_style": LINE_STYLES, "legends": LEGEND_VALUES}
for name, (kind, expression_count, range_count) in ADVANCED_GRAPH_COMMANDS.items():
    coordinates = ",".join(("fx", "fy", "fz")[:expression_count])
    expressions = "expr" if expression_count == 1 else f"{{{coordinates}}}"
    ranges = "{t,a,b}" if range_count == 1 else "{x,a,b},{y,c,d}"
    COMMAND_HELP[name] = (f"{name}[{expressions},{ranges}]", f"{_GRAPH_HELP[kind]} (선택 옵션 도움말)")


def _style_default(defaults: PlotStyle, attribute: str, value_type: str) -> str:
    value = getattr(defaults, attribute)
    if value_type == "directive":
        return value.capitalize()
    return f'"{value}"' if value_type == "string" else str(value)


def _style_help(command: str) -> str:
    kind = GRAPH_COMMANDS[command][0]
    defaults = PlotStyle()
    examples = []
    for name, (attribute, value_type) in _STYLE_OPTIONS.items():
        if name in _OPTIONS_BY_KIND[kind]:
            formatted = _style_default(defaults, attribute, value_type)
            example = f"{name}->{formatted}"
            if value_type == "directive":
                example += f" ({', '.join(PLOT_COLORS)} / Directive[Blue,AbsoluteThickness[3]])"
            elif attribute in _STYLE_CHOICES:
                example += f" ({', '.join(_STYLE_CHOICES[attribute])})"
            elif value_type == "boolean":
                example += " (True, False)"
            examples.append(example)
    return "범위 뒤에 쉼표로 선택 옵션 추가:\n" + "\n".join(examples)


_ADVANCED_STYLE_HELP = {name: _style_help(name) for name in GRAPH_COMMANDS}
_FUNCTION_HELP = {
    "sin": "사인", "cos": "코사인", "tan": "탄젠트",
    "sqrt": "제곱근", "exp": "자연지수", "log": "자연로그", "abs": "절댓값",
    "asin": "아크사인", "acos": "아크코사인", "atan": "아크탄젠트",
}
_FUNCTION_NAMES = {"arcsin": "ArcSin", "arccos": "ArcCos", "arctan": "ArcTan"}
_FUNCTION_COMMANDS = {"D", "Integrate", "Plot", "Plot3D"} | set(ADVANCED_GRAPH_COMMANDS)
_PREFIX = re.compile(r"(?<!\w)[A-Za-z][A-Za-z0-9_]*$")
_SUFFIX = re.compile(r"[A-Za-z0-9_]*")
_ENTRY_ROLE = Qt.ItemDataRole.UserRole
_ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


def _functions(brackets: bool) -> list[CompletionEntry]:
    opening, closing = ("[", "]") if brackets else ("(", ")")
    entries = []
    for alias, canonical in FUNCTION_ALIASES.items():
        name = _FUNCTION_NAMES.get(alias, alias.capitalize()) if brackets else alias
        entries.append(CompletionEntry(name, f"{name}{opening}expr{closing}",
                                       _FUNCTION_HELP[canonical], opening))
    return entries


def _option_entries(before: str) -> list[CompletionEntry] | None:
    command = command_name(before)
    if command not in GRAPH_COMMANDS:
        return None
    kind, _, range_count = GRAPH_COMMANDS[command]
    group = before[before.index("[") + 1:]
    fields, closings = [], []
    quoted = False
    start = 0
    pairs = {"[": "]", "{": "}", "(": ")"}
    for index, character in enumerate(group):
        if character == '"':
            quoted = not quoted
        elif not quoted:
            if character in pairs:
                closings.append(pairs[character])
            elif character in pairs.values():
                if not closings or closings.pop() != character:
                    return None
            elif character == "," and not closings:
                fields.append(group[start:index].strip())
                start = index + 1
    required = 1 + range_count
    if closings or len(fields) < required:
        return None
    if not all(fields[:required]):
        return None
    used = {field.split("->", 1)[0].strip() for field in fields[required:]}
    if "LineColor" in used:
        used.add("PlotStyle")
    if "PlotStyle" in used:
        used.add("LineColor")
        if any(re.match(r"PlotStyle\s*->\s*Directive\s*\[", field) for field in fields[required:]):
            used.add("LineWidth")
    defaults = PlotStyle()
    tail = group[start:].strip()
    if tail:
        match = re.fullmatch(r'([A-Za-z]+)\s*->\s*("?)', tail)
        if not match:
            return None
        name, quote = match.groups()
        if name not in _OPTIONS_BY_KIND[kind] or name in used:
            return []
        attribute, value_type = _STYLE_OPTIONS[name]
        if quote and value_type != "string":
            return []
        if value_type == "directive":
            values = list(PLOT_COLORS)
            if "LineWidth" not in used:
                values.append("Directive[Blue,AbsoluteThickness[3]]")
        else:
            values = (_STYLE_CHOICES[attribute] if value_type in ("string", "legend") else
                      ("True", "False") if value_type == "boolean" else
                      (str(getattr(defaults, attribute)),))
        return [CompletionEntry(value, f'{name}->"{value}"' if value_type == "string" else f"{name}->{value}",
                                "옵션 값", "value", value=f'"{value}"' if value_type == "string" else value)
                for value in values]
    if quoted:
        return None
    entries = []
    for name, (attribute, value_type) in _STYLE_OPTIONS.items():
        if name not in _OPTIONS_BY_KIND[kind] or name in used:
            continue
        formatted = _style_default(defaults, attribute, value_type)
        detail = next(line for line in _ADVANCED_STYLE_HELP[command].splitlines()
                      if line.startswith(name + "->"))
        entries.append(CompletionEntry(name, f"{name}->{formatted}", "그래프 옵션", "->", detail, formatted))
    return entries


def completion_entries(before: str, *, commands: bool = True) -> list[CompletionEntry]:
    """Return context-appropriate entries given source preceding the current word."""
    command = command_name(before) if commands else None
    if command is not None:
        if _real_domain_slot(before):
            return [CompletionEntry("Reals", "Reals", COMMAND_HELP["Solve"][1], "value", value="Reals")]
        options = _option_entries(before)
        if options is not None:
            return options
        if command in _FUNCTION_COMMANDS and before.count("[") > before.count("]"):
            return _functions(True)
        return []

    entries = _functions(False)
    if commands and not before.strip():
        entries.extend(CompletionEntry(name, *COMMAND_HELP[name], "[", _ADVANCED_STYLE_HELP.get(name, ""))
                       for name in COMMAND_HELP)
    return entries


def _real_domain_slot(before: str) -> bool:
    return bool(re.fullmatch(r"\s*Solve\s*\[[^,]+,\s*[A-Za-z][A-Za-z0-9_]*\s*,\s*", before))


class SyntaxHighlighter(QSyntaxHighlighter):
    """Color supported commands, function calls, constants, and mathematical tokens."""

    def __init__(self, editor: QPlainTextEdit, *, commands: bool):
        super().__init__(editor.document())
        self.editor = editor
        command_pattern = "|".join(map(re.escape, COMMAND_HELP))
        functions = "|".join(map(re.escape, FUNCTION_ALIASES))
        self.patterns = [
            (r"[+*/^=,\-]", "operator"),
            (r"[()\[\]{}]", "delimiter"),
            (r"(?<![\w.])(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", "number"),
            (r"\b(?:Pi|pi|E)\b", "constant"),
            (rf"(?i:\b(?:{functions})\b)(?=\s*[\[(])", "function"),
        ]
        if commands:
            self.patterns.append((rf"\b(?:{command_pattern})\b(?=\s*\[)", "command"))
            options = "|".join(map(re.escape, _STYLE_OPTIONS))
            self.patterns.append((rf"\b(?:{options})\b(?=\s*->)", "constant"))
        self.refresh_palette()

    def refresh_palette(self):
        dark = self.editor.palette().color(QPalette.ColorRole.Base).lightness() < 128
        colors = ({
            "command": "#94c2ff", "function": "#8dd9b9", "constant": "#f2ca88",
            "number": "#f2ca88", "operator": "#c0c9d6", "delimiter": "#b0baca",
        } if dark else {
            "command": "#21579a", "function": "#166e53", "constant": "#8c4e13",
            "number": "#8c4e13", "operator": "#586b80", "delimiter": "#586b80",
        })
        self.rules = []
        for pattern, category in self.patterns:
            style = QTextCharFormat()
            style.setForeground(QColor(colors[category]))
            if category in ("command", "function"):
                style.setFontWeight(QFont.Weight.DemiBold)
            self.rules.append((QRegularExpression(pattern), style))
        self.rehighlight()

    def highlightBlock(self, text):
        for pattern, style in self.rules:
            matches = pattern.globalMatch(text)
            while matches.hasNext():
                match = matches.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), style)


class CompletionController(QObject):
    """Own one completer and highlighter for a math editor; never execute input."""

    def __init__(self, editor: QPlainTextEdit, *, commands: bool,
                 tab_reserved: Callable[[], bool] | None = None):
        super().__init__(editor)
        self.editor = editor
        self.commands = commands
        self.tab_reserved = tab_reserved
        self.composing = False
        self.model = QStandardItemModel(self)
        self.completer = QCompleter(self.model, self)
        self.completer.setWidget(editor)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setCompletionRole(_ENTRY_ROLE)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.popup = self.completer.popup()
        self.completer.activated[QModelIndex].connect(self._activate)
        self.highlighter = SyntaxHighlighter(editor, commands=commands)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        editor.installEventFilter(self)
        self.popup.installEventFilter(self)
        editor.cursorPositionChanged.connect(self.popup.hide)
        editor.textChanged.connect(self.popup.hide)

    def _word(self) -> tuple[str, str, str]:
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            return "", "", ""
        left = QTextCursor(cursor)
        left.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
        prefix = _PREFIX.search(left.selectedText())
        prefix = prefix[0] if prefix else ""
        before = QTextCursor(cursor)
        if prefix:
            before.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.MoveAnchor,
                                len(prefix))
        before.movePosition(QTextCursor.MoveOperation.Start, QTextCursor.MoveMode.KeepAnchor)
        right = QTextCursor(cursor)
        right.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        return prefix, before.selectedText().replace("\u2029", "\n"), right.selectedText()

    def dismiss(self):
        self.timer.stop()
        self.popup.hide()

    def refresh(self):
        if self.composing or self.editor.isReadOnly() or not self.editor.hasFocus():
            self.dismiss()
            return
        prefix, before, right = self._word()
        if not prefix and (not self.commands or (_option_entries(before) is None and not _real_domain_slot(before))):
            self.dismiss()
            return
        suffix = _SUFFIX.match(right)[0]
        following = right[len(suffix):].lstrip()
        opening = following[:1] if following.startswith(("[", "(")) else None
        candidates = [entry for entry in completion_entries(before, commands=self.commands)
                      if entry.name.lower().startswith(prefix.lower())
                      and (opening is None or entry.opening == opening)]
        self.model.clear()
        for entry in sorted(candidates, key=lambda item: item.name.lower()):
            help_text = tr(entry.help)
            item = QStandardItem(f"{entry.signature}  ·  {help_text}")
            item.setData(entry.name, _ENTRY_ROLE)
            item.setData(entry.opening, _ENTRY_ROLE + 1)
            item.setData(entry.value, _ENTRY_ROLE + 2)
            tooltip = f"{entry.signature}\n{help_text}"
            if entry.details:
                tooltip += "\n" + "\n".join(tr(line) for line in entry.details.splitlines())
            item.setToolTip(tooltip)
            self.model.appendRow(item)
        if not candidates:
            self.dismiss()
            return
        self.completer.setCompletionPrefix(prefix)
        self.completer.setCurrentRow(0)
        rect = self.editor.cursorRect()
        rect.moveTopLeft(self.editor.viewport().mapTo(self.editor, rect.topLeft()))
        rect.setWidth(max(220, self.popup.sizeHintForColumn(0) +
                          self.popup.verticalScrollBar().sizeHint().width()))
        self.completer.complete(rect)
        self.popup.setCurrentIndex(self.completer.completionModel().index(0, 0))

    def _activate(self, index: QModelIndex):
        if not index.isValid() or self.editor.isReadOnly() or self.composing:
            self.dismiss()
            return
        name, opening = index.data(_ENTRY_ROLE), index.data(_ENTRY_ROLE + 1)
        prefix, before, right = self._word()
        if ((not prefix and (opening not in ("->", "value")
                             or (_option_entries(before) is None and not _real_domain_slot(before))))
                or not name.lower().startswith(prefix.lower())):
            self.dismiss()
            return
        suffix = _SUFFIX.match(right)[0]
        cursor = self.editor.textCursor()
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.MoveAnchor, len(prefix))
        cursor.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor,
                            len(prefix) + len(suffix))
        if opening == "value":
            value = index.data(_ENTRY_ROLE + 2)
            if value.startswith('"') and before.rstrip().endswith('"'):
                value = value[1:]
            if value.endswith('"') and right[len(suffix):].startswith('"'):
                value = value[:-1]
            cursor.insertText(value)
        elif right[len(suffix):].lstrip().startswith(opening):
            cursor.insertText(name)
        elif opening == "->":
            value = index.data(_ENTRY_ROLE + 2)
            cursor.insertText(name + opening + value)
            cursor.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(value))
        else:
            cursor.insertText(name + opening + ("]" if opening == "[" else ")"))
            cursor.movePosition(QTextCursor.MoveOperation.Left)
        cursor.endEditBlock()
        self.editor.setTextCursor(cursor)
        self.dismiss()

    def eventFilter(self, watched, event):
        kind = event.type()
        if watched is self.editor and kind == QEvent.Type.InputMethod:
            self.composing = bool(event.preeditString())
            self.dismiss()
        elif watched is self.editor and kind == QEvent.Type.PaletteChange:
            self.highlighter.refresh_palette()
        elif watched is self.editor and kind == QEvent.Type.FocusOut:
            if event.reason() != Qt.FocusReason.PopupFocusReason:
                self.composing = False
                self.dismiss()
        elif watched is self.editor and kind in (QEvent.Type.ReadOnlyChange, QEvent.Type.Hide):
            self.dismiss()

        if kind not in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
            return False
        key = event.key()
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        popup_visible = self.popup.isVisible()
        reserved_tab = (key == Qt.Key.Key_Tab and modifiers == Qt.KeyboardModifier.NoModifier
                        and self.tab_reserved is not None and self.tab_reserved())
        accept_key = (modifiers == Qt.KeyboardModifier.NoModifier
                      and key in (*_ENTER, Qt.Key.Key_Tab) and not reserved_tab)
        escape_key = modifiers == Qt.KeyboardModifier.NoModifier and key == Qt.Key.Key_Escape
        if kind == QEvent.Type.ShortcutOverride:
            if popup_visible and reserved_tab:
                self.dismiss()
                event.accept()
                return True
            if popup_visible and (accept_key or escape_key):
                event.accept()
                return True
            if popup_visible and (modifiers & (Qt.KeyboardModifier.ControlModifier |
                                               Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)):
                self.dismiss()
            return False

        if popup_visible and accept_key:
            index = self.popup.currentIndex()
            self._activate(index if index.isValid() else self.completer.completionModel().index(0, 0))
            return True
        if popup_visible and escape_key:
            self.dismiss()
            return True
        if popup_visible and modifiers == Qt.KeyboardModifier.NoModifier and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            model = self.completer.completionModel()
            current = self.popup.currentIndex().row()
            offset = 1 if key == Qt.Key.Key_Down else -1
            row = max(0, min(current + offset, model.rowCount() - 1))
            self.popup.setCurrentIndex(model.index(row, 0))
            self.popup.scrollTo(self.popup.currentIndex())
            return True
        if popup_visible and (key in (*_ENTER, Qt.Key.Key_Tab, Qt.Key.Key_Backtab)
                              or modifiers & (Qt.KeyboardModifier.ControlModifier |
                                              Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)):
            self.dismiss()
            if watched is self.popup:
                QApplication.sendEvent(self.editor, event)
                return True
            return False
        if watched is self.editor and not self.composing and not self.editor.isReadOnly():
            if modifiers in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
                if re.fullmatch(r'[A-Za-z0-9_,>"]', event.text()) or key == Qt.Key.Key_Backspace:
                    self.timer.start(0)
                elif key not in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                    self.dismiss()
        return False


def attach(editor: QPlainTextEdit, *, enabled: bool = True, commands: bool = True,
           tab_reserved: Callable[[], bool] | None = None) -> CompletionController | None:
    """Attach once to an expression editor; use enabled=False for a plain text cell.

    Use commands=False for a legacy graph editor with native function syntax.
    A tab_reserved callback can preserve an editor's active template navigation.
    The returned controller is owned by the editor and can be dismissed before
    external UI actions. No changes to the editor's keyPressEvent are required.
    """
    if not enabled:
        return None
    controller = editor.findChild(CompletionController)
    return controller if controller is not None else CompletionController(
        editor, commands=commands, tab_reserved=tab_reserved,
    )
