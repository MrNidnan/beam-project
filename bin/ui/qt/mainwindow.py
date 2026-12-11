#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Qt main window (Phase 3 shell): menu bar, status bar and the shared core
# session. The display preview arrives in Phase 4 and the settings pages in
# Phases 5-6 (docs/QT_MIGRATION_PLAN.md).

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import QLabel, QMainWindow, QMessageBox

from bin.app import BeamSession
from bin.beamsettings import beamSettings
from bin.beamutils import getBeamHomePath
from bin.core.status import format_status_text
from bin.ui.qt.scheduler import QtScheduler


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle(beamSettings.getString("mainframetitle") + " V" + beamSettings.getString("version"))
        self.move(150, 150)
        self.resize(960, 720)

        icon_path = os.path.join(getBeamHomePath(), 'resources', 'icons', 'icon_square', 'icon_square_256px.png')
        if os.path.isfile(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.scheduler = QtScheduler()
        self.session = BeamSession(self, self.scheduler)
        self.displayData = self.session.displayData
        self._closed = False

        self._build_menus()

        self.statusLabel = QLabel('Initializing...')
        self.statusBar().addWidget(self.statusLabel, 1)

        placeholder = QLabel('Beam Qt preview build.\nDisplay preview and settings are not ported yet.')
        placeholder.setAlignment(Qt.AlignCenter)
        self.setCentralWidget(placeholder)

        self.session.start()
        logging.info("Beam started (Qt)")

    def _build_menus(self):
        file_menu = self.menuBar().addMenu('&File')
        exit_action = QAction('E&xit', self)
        exit_action.setShortcut(QKeySequence.Quit)
        exit_action.setStatusTip('Terminate the program')
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = self.menuBar().addMenu('&Help')
        about_action = QAction('&About', self)
        about_action.setStatusTip('Information about this program')
        about_action.triggered.connect(self.onAbout)
        help_menu.addAction(about_action)

    def onAbout(self):
        QMessageBox.about(
            self,
            beamSettings.getString("mainframetitle"),
            beamSettings.getString("mainframetitle") + " V" + beamSettings.getString("version"),
        )

    ###########################################################
    # Called by the core (DisplayData)
    ###########################################################
    def refreshDisplay(self, reload_panels=True):
        try:
            self.session.publish()
        except Exception as e:
            logging.error(e, exc_info=True)

    def updateStatusBar(self):
        try:
            self.statusLabel.setText(format_status_text(
                self.displayData,
                False,  # no display window until Phase 4
                beamSettings.getNetworkServiceEnabled(),
            ))
        except Exception as e:
            logging.error(e, exc_info=True)

    ###########################################################
    # Shutdown
    ###########################################################
    def closeEvent(self, event):
        if not self._closed:
            self._closed = True
            self.scheduler.stop_all()
            # Saves dirty settings and stops the network service.
            self.session.shutdown()
        event.accept()
