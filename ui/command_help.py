"""Search and present the local command catalog."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QPushButton,
    QVBoxLayout,
)

from locale_ui import current_language, tr

_WORD = re.compile(r"[^\W\d]\w*")
_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|' + _WORD.pattern + r"|[\[\]()]")


def command_at_cursor(source: str, position: int, selected: str = "", *, known=None) -> str:
    """Prefer the selected name, then the name under or enclosing the caret."""
    selected = selected.strip()
    if _WORD.fullmatch(selected) and (known is None or known(selected)):
        return selected
    previous = None
    calls = []
    closing = {"[": "]", "(": ")"}
    for match in _TOKEN.finditer(source):
        token = match.group()
        if (_WORD.fullmatch(token) and match.start() <= position <= match.end()
                and (known is None or known(token))):
            return token
        if match.start() >= position:
            break
        if token in closing:
            name = (previous.group() if previous and _WORD.fullmatch(previous.group())
                    and not source[previous.end():match.start()].strip() else "")
            calls.append((name, closing[token]))
        elif calls and token == calls[-1][1]:
            calls.pop()
        previous = match
    return next((name for name, _ in reversed(calls) if name and (known is None or known(name))), "")


class CommandHelpDialog(QDialog):
    def __init__(self, parent, search_commands, query, insert_example):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(tr("명령 도움말"))
        self.resize(580, 390)
        self.search_commands = search_commands
        self.insert_example = insert_example
        self.entries = ()

        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("명령 이름 또는 설명 검색"))
        self.search.setAccessibleName(self.search.placeholderText())
        layout.addWidget(self.search)
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        self.results = QListWidget()
        self.results.setAccessibleName(tr("명령 검색 결과"))
        body.addWidget(self.results, 2)
        detail = QVBoxLayout()
        body.addLayout(detail, 3)
        self.description = QLabel()
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.description.setWordWrap(True)
        self.description.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        detail.addWidget(self.description)
        self.example = QPlainTextEdit()
        self.example.setReadOnly(True)
        self.example.setAccessibleName(tr("실행 예제"))
        self.example.setMaximumHeight(105)
        detail.addWidget(self.example)
        detail.addStretch()
        buttons = QHBoxLayout()
        self.insert = QPushButton(tr("예제를 새 셀에 삽입"))
        self.insert.setAutoDefault(False)
        self.insert.clicked.connect(self.insert_selected)
        close = QPushButton(tr("닫기"))
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        buttons.addWidget(self.insert)
        buttons.addStretch()
        buttons.addWidget(close)
        layout.addLayout(buttons)

        self.search.textChanged.connect(self.refresh_results)
        self.results.currentRowChanged.connect(self.show_entry)
        if query:
            self.search.setText(query)
        else:
            self.refresh_results()
        self.search.selectAll()
        self.search.setFocus()

    def refresh_results(self):
        self.entries = self.search_commands(self.search.text())
        self.results.clear()
        self.results.addItems([entry.name for entry in self.entries])
        if self.entries:
            exact = self.search.text().strip().casefold()
            index = next((index for index, entry in enumerate(self.entries)
                          if entry.name.casefold() == exact), 0)
            self.results.setCurrentRow(index)
        else:
            self.show_entry(-1)

    def show_entry(self, index):
        entry = self.entries[index] if 0 <= index < len(self.entries) else None
        if entry is None:
            self.description.setText(tr("일치하는 명령이 없습니다."))
        else:
            summary = entry.summary_ko if current_language() == "ko" else entry.summary_en
            self.description.setText(f"{entry.signature}\n{summary}")
        self.example.setPlainText(entry.example if entry is not None else "")
        self.insert.setEnabled(bool(entry and entry.example.strip()))

    def insert_selected(self):
        index = self.results.currentRow()
        if 0 <= index < len(self.entries):
            example = self.entries[index].example
            if example.strip():
                self.accept()
                self.insert_example(example)
