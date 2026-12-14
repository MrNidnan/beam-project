#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Quick message: a temporary centred message on the display (Qt counterpart
# of bin/dialogs/messagedialog.py). Opened from the live bar's Message button.

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel, QPlainTextEdit, QSpinBox,
                               QVBoxLayout)

DEFAULT_DURATION = 15
MIN_DURATION = 5
MAX_DURATION = 60


class ShowMessageDialog(QDialog):

    def __init__(self, parent=None, text='', duration=DEFAULT_DURATION):
        super().__init__(parent)
        self.setWindowTitle('Show Message')

        self.messageInput = QPlainTextEdit(self)
        self.messageInput.setPlainText(text)
        self.messageInput.setMinimumSize(320, 120)
        self.messageInput.setTabChangesFocus(True)

        self.durationInput = QSpinBox(self)
        self.durationInput.setRange(MIN_DURATION, MAX_DURATION)
        self.durationInput.setValue(max(MIN_DURATION, min(MAX_DURATION, int(duration))))
        self.durationInput.setSuffix(' s')

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        self.showButton = buttons.button(QDialogButtonBox.Ok)
        self.showButton.setText('Show')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.messageInput.textChanged.connect(self._update_show_enabled)

        form = QFormLayout()
        form.addRow('Duration', self.durationInput)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Message', self))
        layout.addWidget(self.messageInput, 1)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self._update_show_enabled()
        self.messageInput.setFocus()

    def _update_show_enabled(self):
        self.showButton.setEnabled(bool(self.getMessageText().strip()))

    def getMessageText(self):
        return self.messageInput.toPlainText()

    def getDurationSeconds(self):
        return int(self.durationInput.value())
