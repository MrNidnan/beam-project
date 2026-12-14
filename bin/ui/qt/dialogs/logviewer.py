#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Live log viewer (Qt counterpart of bin/dialogs/logviewerdialog.py), opened
# from Help -> Troubleshooting. Reads the log file with bin/core/logtail.py,
# so it never touches the logging system. Also offers the log level.

import logging
import os

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase, QGuiApplication, QTextCursor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from bin.core import logtail
from bin.core.settings_schema import LOG_LEVELS

POLL_INTERVAL_MS = 750

# Upper bound on the text the view holds; the oldest lines are dropped beyond it.
MAX_VIEW_BLOCKS = 20000


class LogViewerWindow(QWidget):
    """on_level_changed(level): called when the user picks a log level."""

    def __init__(self, log_file_path, parent=None, level='Info', on_level_changed=None):
        super().__init__(parent, Qt.Window)
        self.setWindowTitle('Beam Log')
        self.resize(900, 600)
        self.setAttribute(Qt.WA_DeleteOnClose, True)

        self._log_file_path = log_file_path
        self._tail = logtail.LogTail(log_file_path)
        self._on_level_changed = on_level_changed

        self.logText = QPlainTextEdit(self)
        self.logText.setReadOnly(True)
        self.logText.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.logText.setMaximumBlockCount(MAX_VIEW_BLOCKS)
        self.logText.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))

        self.autoScrollCheckBox = QCheckBox('Auto-scroll', self)
        self.autoScrollCheckBox.setChecked(True)

        self.levelCombo = QComboBox(self)
        self.levelCombo.addItems(list(LOG_LEVELS))
        index = self.levelCombo.findText(str(level))
        self.levelCombo.setCurrentIndex(index if index >= 0 else self.levelCombo.findText('Info'))
        self.levelCombo.activated.connect(self._on_level_activated)

        self.copyButton = QPushButton('Copy', self)
        self.clearButton = QPushButton('Clear View', self)
        self.openFolderButton = QPushButton('Open Log Folder', self)
        self.closeButton = QPushButton('Close', self)
        self.copyButton.clicked.connect(self.onCopy)
        self.clearButton.clicked.connect(self.logText.clear)
        self.openFolderButton.clicked.connect(self.onOpenLogFolder)
        self.closeButton.clicked.connect(self.close)

        controls = QHBoxLayout()
        controls.addWidget(self.autoScrollCheckBox)
        controls.addSpacing(12)
        controls.addWidget(QLabel('Log level', self))
        controls.addWidget(self.levelCombo)
        controls.addStretch(1)
        for button in (self.copyButton, self.clearButton, self.openFolderButton, self.closeButton):
            controls.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.logText, 1)
        layout.addLayout(controls)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_timer)
        self.poll()
        self.timer.start(POLL_INTERVAL_MS)

    def _on_timer(self):
        try:
            self.poll()
        except Exception as error:
            # Never let a polling hiccup take down the timer or the app.
            logging.error(error, exc_info=True)

    def poll(self):
        update = self._tail.poll()
        if update is None:
            return
        action, text = update
        if action in (logtail.RESET, logtail.NOT_FOUND):
            self.logText.setPlainText(text)
            self._scroll_to_end()
        else:
            self._append(text)

    def _append(self, text):
        bar = self.logText.verticalScrollBar()
        position = bar.value()
        cursor = QTextCursor(self.logText.document())
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(text)
        if self.autoScrollCheckBox.isChecked():
            self._scroll_to_end()
        else:
            bar.setValue(position)

    def _scroll_to_end(self):
        bar = self.logText.verticalScrollBar()
        bar.setValue(bar.maximum())

    def onCopy(self):
        selection = self.logText.textCursor().selectedText().replace(' ', '\n')
        text = selection or self.logText.toPlainText()
        if text:
            QGuiApplication.clipboard().setText(text)

    def onOpenLogFolder(self):
        folder = os.path.dirname(self._log_file_path)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(folder)):
            QMessageBox.warning(self, 'Beam Log', 'Could not open the log folder:\n{0}'.format(folder))

    def _on_level_activated(self, index):
        if callable(self._on_level_changed):
            self._on_level_changed(self.levelCombo.itemText(index))

    def setLevel(self, level):
        index = self.levelCombo.findText(str(level))
        if index >= 0:
            self.levelCombo.setCurrentIndex(index)

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)
