#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Tags view (Qt counterpart of tagspreviewpanel.py), under Help ->
# Troubleshooting: every %Token and its value for the current song.

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from bin.core.tags import GROUP_LABELS, tag_rows

AUTO_REFRESH_MS = 2000


class TagsWindow(QWidget):
    """values: callable returning the current token values (convDict)."""

    def __init__(self, values, parent=None):
        super().__init__(parent, Qt.Window)
        self.setWindowTitle('Beam Tags')
        self.resize(720, 480)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self._values = values

        description = QLabel('All tags a layout can use, with their values for the current song.', self)
        description.setWordWrap(True)

        self.groupCombo = QComboBox(self)
        self.groupCombo.addItems(list(GROUP_LABELS))
        self.groupCombo.currentIndexChanged.connect(self.refresh)
        refresh_button = QPushButton('Refresh', self)
        refresh_button.clicked.connect(self.refresh)

        self.table = QTableWidget(0, 2, self)
        self.table.setHorizontalHeaderLabels(['Tag', 'Value'])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)

        controls = QHBoxLayout()
        controls.addWidget(self.groupCombo)
        controls.addWidget(refresh_button)
        controls.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addWidget(description)
        layout.addLayout(controls)
        layout.addWidget(self.table, 1)

        # The song changes under the view; keep it current while it is open.
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(AUTO_REFRESH_MS)
        self.refresh()

    def refresh(self, *_args):
        try:
            values = self._values() or {}
        except Exception:
            values = {}
        rows = tag_rows(values, self.groupCombo.currentText())
        self.table.setRowCount(len(rows))
        for row, (token, value) in enumerate(rows):
            for column, text in enumerate((token, value)):
                item = self.table.item(row, column)
                if item is None:
                    self.table.setItem(row, column, QTableWidgetItem(text))
                elif item.text() != text:
                    item.setText(text)

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)
