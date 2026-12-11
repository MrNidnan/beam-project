#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Stand-in for the pages ported in Phase 6 (docs/QT_MIGRATION_PLAN.md).

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class PlaceholderPage(QWidget):

    def __init__(self, title, description, parent=None):
        super().__init__(parent)
        self.title = title
        heading = QLabel(title, self)
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() * 1.3)
        font.setBold(True)
        heading.setFont(font)

        body = QLabel(
            description + '\n\nThis page is not in the Qt interface yet. To edit it, start Beam with '
            '--ui=wx; both interfaces read and write the same settings.', self)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(body)
        layout.addStretch(1)

    def reloadFromSettings(self):
        pass
