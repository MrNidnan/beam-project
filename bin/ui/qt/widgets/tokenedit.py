#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# A line edit for layout templates such as "c. %Artist" that autocompletes
# %Tokens. Typing '%' (or any partial token) opens a list of matching tokens
# with their values for the current song, i.e. the data behind the Tags view.

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QAbstractItemView, QCompleter, QLineEdit, QTreeView

from bin.core.tags import all_tokens, tag_value

_TOKEN_AT_CURSOR = re.compile(r'%[A-Za-z0-9]*$')


class TokenLineEdit(QLineEdit):
    """templateEdited(str) is emitted for user edits (typing or completion).

    values: callable returning the current token values (convDict), or None.
    """

    templateEdited = Signal(str)

    def __init__(self, parent=None, values=None, tokens=None):
        super().__init__(parent)
        self._values = values
        self._tokens = list(tokens) if tokens is not None else all_tokens()

        self._model = QStandardItemModel(0, 2, self)
        self._completer = QCompleter(self._model, self)
        self._completer.setWidget(self)
        self._completer.setCompletionColumn(0)
        self._completer.setCaseSensitivity(Qt.CaseInsensitive)
        self._completer.setCompletionMode(QCompleter.PopupCompletion)
        self._completer.setMaxVisibleItems(12)

        popup = QTreeView()
        popup.setRootIsDecorated(False)
        popup.setHeaderHidden(True)
        popup.setUniformRowHeights(True)
        popup.setSelectionBehavior(QAbstractItemView.SelectRows)
        popup.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._completer.setPopup(popup)
        self._completer.activated[str].connect(self._insert_token)

        self.textEdited.connect(self._on_text_edited)
        self._fill_model()

    def tokens(self):
        return list(self._tokens)

    def _fill_model(self):
        values = {}
        if callable(self._values):
            try:
                values = self._values() or {}
            except Exception:
                values = {}
        self._model.clear()
        self._model.setColumnCount(2)
        for token in self._tokens:
            value = tag_value(values, token)
            token_item = QStandardItem(token)
            value_item = QStandardItem(value)
            value_item.setForeground(Qt.gray)
            token_item.setToolTip(value or '(empty)')
            self._model.appendRow([token_item, value_item])
        popup = self._completer.popup()
        popup.resizeColumnToContents(0)

    def _token_prefix(self):
        before = self.text()[:self.cursorPosition()]
        match = _TOKEN_AT_CURSOR.search(before)
        return match.group(0) if match else None

    def _on_text_edited(self, text):
        prefix = self._token_prefix()
        if prefix is None:
            self._completer.popup().hide()
        else:
            self._fill_model()
            self._completer.setCompletionPrefix(prefix)
            if self._completer.completionCount() > 0:
                rect = self.cursorRect()
                rect.setWidth(max(320, self.width() // 2))
                self._completer.complete(rect)
            else:
                self._completer.popup().hide()
        self.templateEdited.emit(text)

    def _insert_token(self, token):
        prefix = self._token_prefix()
        if prefix is None:
            return
        cursor = self.cursorPosition()
        text = self.text()
        start = cursor - len(prefix)
        new_text = text[:start] + token + text[cursor:]
        self.setText(new_text)
        self.setCursorPosition(start + len(token))
        self.templateEdited.emit(new_text)

    def keyPressEvent(self, event):
        # Let the completer popup handle Enter/Tab while it is open.
        if self._completer.popup().isVisible() and event.key() in (
                Qt.Key_Enter, Qt.Key_Return, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Escape):
            event.ignore()
            return
        super().keyPressEvent(event)

