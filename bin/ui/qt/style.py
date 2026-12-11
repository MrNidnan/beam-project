#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# One form look on every platform. Qt's native macOS style centres
# QFormLayouts, right-aligns their labels and keeps fields at their size hint,
# which truncates combo boxes and spin boxes ("Jntil the song changes") and
# leaves the settings pages with ragged gaps. BeamStyle keeps the native
# widgets but lays forms out like the other platforms: left/top aligned, with
# fields that grow to the available width.

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFormLayout, QProxyStyle, QStyle, QStyleFactory


class BeamStyle(QProxyStyle):

    def styleHint(self, hint, option=None, widget=None, return_data=None):
        if hint == QStyle.SH_FormLayoutFieldGrowthPolicy:
            return int(QFormLayout.AllNonFixedFieldsGrow.value)
        if hint == QStyle.SH_FormLayoutFormAlignment:
            return int((Qt.AlignLeft | Qt.AlignTop).value)
        if hint == QStyle.SH_FormLayoutLabelAlignment:
            return int((Qt.AlignLeft | Qt.AlignVCenter).value)
        if hint == QStyle.SH_FormLayoutWrapPolicy:
            return int(QFormLayout.DontWrapRows.value)
        return super().styleHint(hint, option, widget, return_data)


def apply_app_style(app=None):
    """Install BeamStyle over the platform style, once per application."""
    app = app or QApplication.instance()
    if app is None or isinstance(app.style(), BeamStyle):
        return
    base = QStyleFactory.create(app.style().name())
    app.setStyle(BeamStyle(base) if base is not None else BeamStyle())
