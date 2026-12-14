#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# "Change image every ..." chooser (Qt counterpart of
# bin/dialogs/preferencespanels/timercombobox.py).

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox

from bin.core.background_options import INTERVAL_LABELS, INTERVAL_SECONDS

FALLBACK_SECONDS = 60


class TimerComboBox(QComboBox):
    """secondsEdited(int) is emitted when the user picks an interval."""

    secondsEdited = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        for label, seconds in zip(INTERVAL_LABELS, INTERVAL_SECONDS):
            self.addItem(label, seconds)
        self.setTimeSelection(FALLBACK_SECONDS)
        self.activated.connect(lambda index: self.secondsEdited.emit(int(self.itemData(index))))

    def setTimeSelection(self, seconds):
        """Select `seconds`; unknown values select one minute, as in wx."""
        try:
            index = INTERVAL_SECONDS.index(int(seconds))
        except (TypeError, ValueError):
            index = INTERVAL_SECONDS.index(FALLBACK_SECONDS)
        self.setCurrentIndex(index)

    def getTimeSelection(self):
        return int(self.currentData())
