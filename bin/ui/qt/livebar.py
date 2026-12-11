#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# The live bar at the top of the main window (Phase 4.5 layout):
#
#   ● Foobar2000 · Playing · Mood: Vals      [Display ▾] [Blackout] [Message]
#
# It shows the player state and keeps the three live controls one click away
# on every page. It only emits signals; the main window acts on them.

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QPushButton, QToolButton, QWidget

PLAYING_COLOUR = '#27ae60'
PAUSED_COLOUR = '#e67e22'
IDLE_COLOUR = '#95a5a6'


def _state_colour(playback):
    text = str(playback or '').lower()
    if 'playing' in text:
        return PLAYING_COLOUR
    if 'pause' in text:
        return PAUSED_COLOUR
    return IDLE_COLOUR


class LiveBar(QWidget):

    displayToggled = Signal()           # Display button clicked
    fullScreenRequested = Signal(bool)
    screenRequested = Signal(object)    # QScreen
    blackoutToggled = Signal()
    messageClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('liveBar')

        self.stateDot = QLabel('●', self)
        self.stateDot.setAccessibleName('Player state')
        self.stateLabel = QLabel('Starting…', self)
        self.stateLabel.setTextFormat(Qt.PlainText)

        self.displayButton = QToolButton(self)
        self.displayButton.setText('Display')
        self.displayButton.setPopupMode(QToolButton.MenuButtonPopup)
        self.displayButton.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.displayButton.clicked.connect(self.displayToggled.emit)
        self.displayMenu = QMenu(self.displayButton)
        self.displayMenu.aboutToShow.connect(self._fill_display_menu)
        self.displayButton.setMenu(self.displayMenu)

        self.blackoutButton = QPushButton('Blackout', self)
        self.blackoutButton.setCheckable(True)
        self.blackoutButton.clicked.connect(lambda _checked=False: self.blackoutToggled.emit())

        self.messageButton = QPushButton('Message', self)
        self.messageButton.clicked.connect(self.messageClicked.emit)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.addWidget(self.stateDot)
        layout.addWidget(self.stateLabel, 1)
        layout.addWidget(self.displayButton)
        layout.addWidget(self.blackoutButton)
        layout.addWidget(self.messageButton)

        self._display_visible = False
        self._full_screen = False
        self._current_screen = None
        self.setPlayerState('', '', '')

    # ------------------------------------------------------------ state
    def setPlayerState(self, module, playback, mood):
        parts = [module or 'No player', playback or '-']
        if mood:
            parts.append('Mood: ' + mood)
        self.stateLabel.setText(' · '.join(parts))
        self.stateDot.setStyleSheet('color: {0}; font-size: 14pt;'.format(_state_colour(playback)))

    def setDisplayState(self, visible, full_screen=False, screen=None):
        self._display_visible = bool(visible)
        self._full_screen = bool(full_screen)
        self._current_screen = screen
        self.displayButton.setText('Hide display' if visible else 'Display')

    def setBlackout(self, active):
        self.blackoutButton.setChecked(bool(active))
        self.blackoutButton.setText('Resume' if active else 'Blackout')

    def setMessageState(self, active, seconds_remaining=0):
        if active:
            self.messageButton.setText('Clear message ({0} s)'.format(int(seconds_remaining)))
        else:
            self.messageButton.setText('Message')

    # ------------------------------------------------------------ menu
    def _fill_display_menu(self):
        menu = self.displayMenu
        menu.clear()

        toggle = QAction('Hide display' if self._display_visible else 'Show display', menu)
        toggle.triggered.connect(self.displayToggled.emit)
        menu.addAction(toggle)

        full_screen = QAction('Full screen', menu)
        full_screen.setCheckable(True)
        full_screen.setChecked(self._display_visible and self._full_screen)
        full_screen.triggered.connect(self.fullScreenRequested.emit)
        menu.addAction(full_screen)

        menu.addSection('Show on screen')
        for screen in QGuiApplication.screens():
            geometry = screen.geometry()
            label = '{0} ({1}×{2})'.format(screen.name() or 'Screen', geometry.width(), geometry.height())
            action = QAction(label, menu)
            action.setCheckable(True)
            action.setChecked(self._display_visible and screen is self._current_screen)
            action.triggered.connect(lambda _checked=False, target=screen: self.screenRequested.emit(target))
            menu.addAction(action)
