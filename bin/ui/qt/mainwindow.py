#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Qt main window: menu bar, status bar, display preview, Display/Blackout
# controls and the shared core session. The remaining dialogs and the settings
# pages are ported in Phases 5-6 (docs/QT_MIGRATION_PLAN.md).

import logging
import os

from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QVBoxLayout, QWidget

from bin.app import BeamSession
from bin.beamsettings import beamSettings
from bin.beamutils import getBeamHomePath
from bin.core.status import format_status_text
from bin.ui.qt.display.widget import create_display_widget
from bin.ui.qt.display.window import DisplayWindow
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

        self.displayWindow = DisplayWindow(self.displayData)
        self.displayWindow.visibilityChanged.connect(self._on_display_visibility_changed)

        self.previewWidget = create_display_widget(self.displayData, label='preview')

        self.displayButton = QPushButton('Display')
        self.displayButton.clicked.connect(self.onDisplay)
        self.blackoutButton = QPushButton('Blackout')
        self.blackoutButton.clicked.connect(self.onBlackout)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.displayButton)
        buttons.addWidget(self.blackoutButton)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self.previewWidget, 1)
        layout.addLayout(buttons)
        self.setCentralWidget(central)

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
    # Display controls
    ###########################################################
    def _logHistoryEvent(self, event_text):
        # Record a non-track Played History event (best effort, never raises).
        try:
            self.displayData.nowPlayingData.playedHistory.log_event(event_text, beamSettings)
        except Exception as e:
            logging.error("PlayedHistory event failed: %s", e, exc_info=True)

    def onDisplay(self):
        try:
            if self.displayWindow.isVisible():
                self.displayWindow.hide()
            else:
                self.displayData.nowPlayingData.restartDisplayTimer()
                self.displayData._display_time_expiry_refresh_done = False
                self.displayData.refreshProcessedStateImmediately()
                self.displayWindow.show()
                self.displayWindow.raise_()
                self.refreshDisplay()
                self._logHistoryEvent('Display opened')
            self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    def onBlackout(self):
        # Final display override; does not touch moods, rules, player state,
        # metadata, timers or background rotation.
        try:
            blackout_active = self.displayData.toggleBlackout()
            self.blackoutButton.setText("Resume" if blackout_active else "Blackout")
            self.refreshDisplay(reload_panels=False)
            self._logHistoryEvent('Blackout ON' if blackout_active else 'Blackout OFF / Resume')
            self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    def _on_display_visibility_changed(self, visible):
        self.displayButton.setText("Hide display" if visible else "Display")
        self.updateStatusBar()

    ###########################################################
    # Called by the core (DisplayData)
    ###########################################################
    def refreshDisplay(self, reload_panels=True):
        # Repaints are coalesced by Qt; during a fade this runs once per
        # animation frame, and not at all while the display is idle.
        try:
            for widget in (self.previewWidget, self.displayWindow.display):
                if reload_panels:
                    widget.reloadFromSettings()
                else:
                    widget.update()
            self.session.publish()
        except Exception as e:
            logging.error(e, exc_info=True)

    def updateStatusBar(self):
        try:
            self.statusLabel.setText(format_status_text(
                self.displayData,
                self.displayWindow.isVisible(),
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
            self.displayWindow.closeForExit()
            # Saves dirty settings and stops the network service.
            self.session.shutdown()
        event.accept()
