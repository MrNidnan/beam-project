#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# About and Help dialogs (Qt counterparts of bin/dialogs/aboutdialog.py and
# bin/dialogs/helpdialog.py). Links open in the system browser.

import logging
import os

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from bin.beamsettings import beamSettings
from bin.beamutils import getBeamHomePath
from bin.core.about import build_about_html


class HtmlDialog(QDialog):

    def __init__(self, parent, title, html, size=(520, 480)):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(*size)

        self.browser = QTextBrowser(self)
        self.browser.setOpenExternalLinks(True)
        self.browser.setHtml(html)

        buttons = QDialogButtonBox(QDialogButtonBox.Close, self)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addWidget(self.browser, 1)
        layout.addWidget(buttons)


def about_dialog(parent):
    return HtmlDialog(parent, 'About Beam', build_about_html(beamSettings.getString))


def help_html():
    path = os.path.join(getBeamHomePath(), 'docs', 'Help.html')
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            return handle.read()
    except OSError as error:
        logging.error('Help: could not read %s: %s', path, error)
        return '<p>The help file could not be found:<br><code>{0}</code></p>'.format(path)


def help_dialog(parent):
    return HtmlDialog(parent, 'Help', help_html(), size=(600, 600))
