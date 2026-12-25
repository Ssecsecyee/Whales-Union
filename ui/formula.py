"""Offline mathematical presentation. The renderer never evaluates expressions."""

from __future__ import annotations

import html
import math
import re
import weakref
from collections import OrderedDict
from dataclasses import dataclass

from locale_ui import tr

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMenu, QScrollArea, QSizePolicy, QVBoxLayout
from shiboken6 import isValid


# Only recognized tokens can reach MathText. No user-supplied TeX commands are passed through.
_TOKEN = re.compile(r"\s+|[0-9]+|[A-Za-z][A-Za-z0-9_]*|!=|<=|>=|[+\-*/^()=<>{},]")
_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
_FUNCTIONS = {
    "sin": r"\sin", "cos": r"\cos", "tan": r"\tan", "exp": r"\exp",
    "log": r"\log", "ln": r"\ln", "asin": r"\arcsin", "arcsin": r"\arcsin",
    "acos": r"\arccos", "arccos": r"\arccos", "atan": r"\arctan", "arctan": r"\arctan",
}
_RELATIONS = {"=": "=", "!=": r"\ne", "<": "<", ">": ">", "<=": r"\leq", ">=": r"\geq"}
_MAX_SOURCE = 600
_RENDER_SCALE = 2


@dataclass(frozen=True)
class _Part:
    text: str
    grouped: bool = False

    def displayed(self) -> str:
        return r"\left(" + self.text + r"\right)" if self.grouped else self.text


class _Parser:
    def __init__(self, source: str, calculus: bool):
        matches = _TOKEN.findall(source)
        if "".join(matches) != source:
            raise ValueError("Unsupported formula token")
        self.tokens = [token for token in matches if not token.isspace()]
        self.index = 0
        self.calculus = calculus

    def peek(self) -> str:
        return self.tokens[self.index] if self.index < len(self.tokens) else ""

    def take(self) -> str:
        token = self.peek()
        if not token:
            raise ValueError("Incomplete formula")
        self.index += 1
        return token

    def expect(self, token: str):
        if self.take() != token:
            raise ValueError("Unexpected formula token")

    def parse(self) -> str:
        values = [self.relation()]
        while self.peek() == ",":
            self.take()
            values.append(self.relation())
        if self.peek():
            raise ValueError("Unexpected trailing formula token")
        return r",\;".join(values)

    def relation(self) -> str:
        left = self.sum().displayed()
        if self.peek() in _RELATIONS:
            operator = _RELATIONS[self.take()]
            return left + " " + operator + " " + self.sum().displayed()
        if self.peek() == "in":
            self.take()
            if self.peek() == "R":
                self.take()
                return left + r"\in\mathbb{R}"
            self.expect("{")
            values = []
            if self.peek() != "}":
                values.append(self.sum().displayed())
                while self.peek() == ",":
                    self.take()
                    values.append(self.sum().displayed())
            self.expect("}")
            return left + r"\in\left\{" + r",\;".join(values) + r"\right\}"
        return left

    def sum(self) -> _Part:
        left = self.product()
        while self.peek() in ("+", "-"):
            operator = self.take()
            left = _Part(left.displayed() + operator + self.product().displayed())
        return left

    def product(self) -> _Part:
        left = self.unary()
        while True:
            token = self.peek()
            if token in ("*", "/"):
                operator = self.take()
            elif self.implicit_product(token):
                operator = "*"
            else:
                return left
            right = self.unary()
            if operator == "/":
                left = _Part(r"\frac{" + left.text + "}{" + right.text + "}")
            else:
                left = _Part(left.displayed() + r"\cdot " + right.displayed())

    def implicit_product(self, following: str) -> bool:
        # Match the engine's documented algebra adjacency rules. A relation's
        # membership keyword must still be handled by relation().
        if following == "in" or not following or self.index == 0:
            return False
        previous = self.tokens[self.index - 1]
        identifier = _IDENTIFIER.fullmatch(following) is not None
        return ((previous.isdigit() or previous == ")") and (identifier or following == "(")) or (
            len(previous) == 1 and previous.isalpha() and following == "("
        )

    def unary(self) -> _Part:
        if self.peek() in ("+", "-"):
            return _Part(self.take() + self.unary().displayed())
        return self.power()

    def power(self) -> _Part:
        base = self.primary()
        if self.peek() == "^":
            self.take()
            exponent = self.unary()
            return _Part(base.displayed() + "^{" + exponent.text + "}")
        return base

    def primary(self) -> _Part:
        token = self.take()
        if token == "(":
            inner = self.sum()
            self.expect(")")
            return _Part(inner.displayed(), grouped=True)
        if token.isdigit():
            return _Part(token)
        if not _IDENTIFIER.fullmatch(token):
            raise ValueError("Unsupported primary expression")
        if self.peek() == "(" and token in (*_FUNCTIONS, "sqrt", "abs"):
            self.take()
            inner = self.sum().displayed()
            self.expect(")")
            if token == "sqrt":
                return _Part(r"\sqrt{" + inner + "}")
            if token == "abs":
                return _Part(r"\left|" + inner + r"\right|")
            return _Part(_FUNCTIONS[token] + r"\left(" + inner + r"\right)")
        if self.calculus and token == "pi":
            return _Part(r"\pi")
        if token == "E" and self.calculus:
            return _Part(r"\mathrm{e}")
        if len(token) == 1:
            return _Part(token)
        return _Part(r"\mathit{" + token.replace("_", r"\_") + "}")


def to_mathtext(source: str, *, calculus: bool = False) -> str | None:
    """Translate a complete engine expression (or a displayed step) or decline it."""
    if not source.strip() or len(source) > _MAX_SOURCE:
        return None
    try:
        parts = source.split(" → ")
        if len(parts) > 2:
            return None
        return r"\;\longrightarrow\;".join(_Parser(part, calculus).parse() for part in parts)
    except (ValueError, RecursionError):
        return None


def math_html(expression: str) -> str:
    """Fast escaped preview while the background renderer prepares the formula."""
    if expression.count("^") > 1:
        return html.escape(expression).replace("\n", "<br>")
    parts = re.split(r"(\^\(-?\d+\)(?!\^)|\^-?\d+(?![\w.^]))", expression)
    for index, part in enumerate(parts):
        if index % 2:
            parts[index] = "<sup>" + html.escape(part[1:].strip("()")) + "</sup>"
        else:
            parts[index] = html.escape(part).replace("\n", "<br>")
            parts[index] = re.sub(r"(?<!\*)\*(?!\*)", " · ", parts[index])
    return "".join(parts)


class _RenderTask(QRunnable):
    def __init__(self, renderer, key):
        super().__init__()
        self.renderer = renderer
        self.key = key

    def run(self):
        self.renderer.completed.emit(self.key, self.renderer.render_mask(self.key))


class FormulaRenderer(QObject):
    """Serialize MathText work off the GUI thread and share bounded alpha masks."""

    completed = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.completed.connect(self.deliver)
        self.pending = {}
        self.cache = OrderedDict()
        self.cache_bytes = 0
        self.parser = None
        self.closed = False
        self.priority = 0

    def request(self, widget):
        if self.closed or not isValid(widget):
            return
        key = widget.render_key
        if key in self.cache:
            self.cache.move_to_end(key)
            widget.set_mask(self.cache[key])
            return
        if key in self.pending:
            self.pending[key].append(weakref.ref(widget))
            return
        self.pending[key] = [weakref.ref(widget)]
        self.priority += 1
        self.pool.start(_RenderTask(self, key), self.priority)

    def render_mask(self, key) -> QImage | None:
        source, calculus, points = key
        latex = to_mathtext(source, calculus=calculus)
        if latex is None:
            return None
        try:
            # The import and font discovery are deferred until the first visible formula.
            # Finish initializing the parent package before QtAgg imports its submodules.
            import matplotlib
            from matplotlib.font_manager import FontProperties
            from matplotlib.mathtext import MathTextParser
            import numpy as np

            if self.parser is None:
                self.parser = MathTextParser("agg")
            font = FontProperties(size=points, math_fontfamily="stix")
            result = self.parser.parse(f"${latex}$", dpi=96 * _RENDER_SCALE, prop=font)
            pixels = np.asarray(result.image)
            height, width = pixels.shape
            if not width or not height or width > 8192 or height > 1024 or width * height > 1024 * 1024:
                return None
            return QImage(pixels.data, width, height, pixels.strides[0], QImage.Format.Format_Alpha8).copy()
        except Exception:
            # Optional render dependencies or unsupported glyph/layout: keep the original text.
            return None

    def deliver(self, key, mask):
        if self.closed:
            return
        self.cache[key] = mask
        if mask is not None:
            self.cache_bytes += mask.sizeInBytes()
        while len(self.cache) > 128 or self.cache_bytes > 16 * 1024 * 1024:
            _, old = self.cache.popitem(last=False)
            if old is not None:
                self.cache_bytes -= old.sizeInBytes()
        for reference in self.pending.pop(key, []):
            widget = reference()
            if widget is not None and isValid(widget):
                widget.set_mask(mask)

    def shutdown(self):
        self.closed = True
        self.pool.clear()
        self.pool.waitForDone()
        self.pending.clear()


def _tinted(mask: QImage, color: QColor) -> QImage:
    image = QImage(mask.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(color)
    painter = QPainter(image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    painter.drawImage(0, 0, mask)
    painter.end()
    return image


class FormulaLabel(QLabel):
    """Paint-visible formulas only; keep the exact source accessible and copyable."""

    def __init__(self, source: str, renderer: FormulaRenderer, *, calculus=False, name="step", points=12):
        super().__init__()
        self.source = source
        self.renderer = renderer
        self.render_key = (source, calculus, points)
        self.requested = False
        self.mask = None
        self.presentation = None
        self.text_maximum_height = self.maximumHeight()
        self.setObjectName(name)
        self.setAccessibleName(source)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if name == "result":
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setAccessibleDescription(tr("Ctrl+C로 원본 수식 복사"))
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setText(math_html(source))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_menu)

    def request_render(self):
        if not self.requested:
            self.requested = True
            self.renderer.request(self)

    def paintEvent(self, event):
        super().paintEvent(event)
        self.request_render()

    def set_mask(self, mask):
        self.mask = mask
        self.presentation = None
        self.refresh()

    def refresh(self, color: QColor | None = None):
        if not self.requested:
            return
        color = color or self.palette().color(QPalette.ColorRole.WindowText)
        available = max(1, self.contentsRect().width())
        natural = self.mask.width() / _RENDER_SCALE if self.mask is not None else 0
        # Very wide expressions retain readable wrapping and can be opened at full size.
        if self.mask is None or available < natural * 0.55:
            if self.presentation != "text":
                self.presentation = "text"
                self.setMinimumHeight(0)
                self.setMaximumHeight(self.text_maximum_height)
                self.setWordWrap(True)
                self.setTextFormat(Qt.TextFormat.PlainText)
                self.setText(self.source)
            return
        dpr = self.devicePixelRatioF()
        width = round(min(available, natural) * dpr)
        presentation = (color.rgba(), width, dpr)
        if presentation == self.presentation:
            return
        self.presentation = presentation
        image = _tinted(self.mask, color)
        pixmap = QPixmap.fromImage(image.scaledToWidth(max(width, 1), Qt.TransformationMode.SmoothTransformation))
        pixmap.setDevicePixelRatio(dpr)
        self.setWordWrap(False)
        self.setPixmap(pixmap)
        # QLabel's wrapped-text height hint disappears when replacing text with a pixmap.
        padding = 12 if self.objectName() == "result" else 9 if self.objectName() == "step" else 4
        self.setFixedHeight(max(16, math.ceil(pixmap.deviceIndependentSize().height()) + padding))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.mask is not None:
            self.refresh()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy) and not self.hasSelectedText():
            QApplication.clipboard().setText(self.source)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Menu or (event.key() == Qt.Key.Key_F10
                                              and event.modifiers() == Qt.KeyboardModifier.ShiftModifier):
            self.show_menu(self.rect().center())
            event.accept()
            return
        super().keyPressEvent(event)

    def show_menu(self, position):
        menu = QMenu(self)
        copy = menu.addAction(tr("원본 수식 복사"))
        zoom = menu.addAction(tr("수식 확대…"))
        zoom.setEnabled(self.mask is not None)
        chosen = menu.exec(self.mapToGlobal(position))
        if chosen == copy:
            QApplication.clipboard().setText(self.source)
        elif chosen == zoom:
            self.show_zoom()

    def show_zoom(self):
        if self.mask is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("수식 확대"))
        dialog.resize(800, 300)
        scroll = QScrollArea(dialog)
        image = QLabel()
        image.setPixmap(QPixmap.fromImage(_tinted(self.mask, self.palette().color(QPalette.ColorRole.WindowText))))
        image.adjustSize()
        scroll.setWidget(image)
        QVBoxLayout(dialog).addWidget(scroll)
        dialog.exec()
