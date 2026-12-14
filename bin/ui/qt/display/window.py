#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# The window shown on the projector/TV (Qt counterpart of
# bin/dialogs/displayframe.py).
#
#   F11 / double-click   toggle full screen (frameless) on the window's screen
#   Esc                  leave full screen
#   right-click          full screen, "Show on screen" list, hide
#   close                hides the window (the main window owns its lifetime)
#
# Screen hot-plug: when the screen showing the display goes away, the display
# moves to the primary screen and stays full screen; when that screen comes
# back, a full-screen display returns to it.
#
# Windows: a full-screen display gets a 1-pixel border, or some drivers stop
# showing its new frames (see winfullscreen.py).

import logging

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QMenu, QVBoxLayout, QWidget

from bin.ui.qt.display import winfullscreen
from bin.ui.qt.display.widget import create_display_widget


class DisplayWindow(QWidget):

    visibilityChanged = Signal(bool)

    def __init__(self, display_data):
        super().__init__(None, Qt.Window)
        self.setWindowTitle("F11: toggle Full Screen")
        self.move(200, 200)
        self.resize(800, 600)

        self.display = create_display_widget(display_data, self, label='display window')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.display)
        # After the display widget is in place (an OpenGL child changes how
        # Qt creates the native window), before the window is first shown.
        winfullscreen.request_border_in_full_screen(self)

        # Name of the screen the user chose (or last went full screen on).
        self._preferred_screen_name = None
        self._allow_close = False

        app = QGuiApplication.instance()
        app.screenAdded.connect(self._on_screen_added)
        app.screenRemoved.connect(self._on_screen_removed)

    ###########################################################
    # Full screen and screen choice
    ###########################################################
    def setFullScreen(self, enabled):
        if enabled:
            screen = self.screen()
            if screen is not None:
                self._preferred_screen_name = screen.name()
                self._place_on_screen(screen)
            self.showFullScreen()
        else:
            self.showNormal()

    def toggleFullScreen(self):
        self.setFullScreen(not self.isFullScreen())

    def showOnScreen(self, screen):
        if screen is None:
            return
        self._preferred_screen_name = screen.name()
        was_full_screen = self.isFullScreen()
        if was_full_screen:
            self.showNormal()
        self._place_on_screen(screen)
        if was_full_screen:
            self.showFullScreen()
        elif not self.isVisible():
            self.show()

    def _place_on_screen(self, screen):
        # setScreen on the native window is what Wayland honours; X11, Windows
        # and macOS also follow the geometry.
        window_handle = self.windowHandle()
        if window_handle is not None:
            window_handle.setScreen(screen)
        area = screen.availableGeometry()
        size = self.size().boundedTo(area.size())
        self.resize(size)
        self.move(area.center().x() - size.width() // 2, area.center().y() - size.height() // 2)

    def _screen_named(self, name):
        for screen in QGuiApplication.screens():
            if screen.name() == name:
                return screen
        return None

    def _on_screen_removed(self, screen):
        try:
            if not self.isVisible() or screen is not self.screen():
                return
            full_screen = self.isFullScreen()
            # Let Qt finish moving the window off the removed screen first.
            QTimer.singleShot(0, lambda: self._move_to(QGuiApplication.primaryScreen(), full_screen))
        except Exception as e:
            logging.error(e, exc_info=True)

    def _on_screen_added(self, screen):
        try:
            if screen.name() != self._preferred_screen_name or not self.isVisible():
                return
            if self.screen() is not screen:
                full_screen = self.isFullScreen()
                QTimer.singleShot(0, lambda: self._move_to(screen, full_screen))
        except Exception as e:
            logging.error(e, exc_info=True)

    def _move_to(self, screen, full_screen):
        if screen is None:
            return
        if self.isFullScreen():
            self.showNormal()
        self._place_on_screen(screen)
        if full_screen:
            self.showFullScreen()
        self.display.update()

    ###########################################################
    # Input
    ###########################################################
    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F11:
            self.toggleFullScreen()
        elif event.key() == Qt.Key_Escape:
            if self.isFullScreen():
                self.setFullScreen(False)
        else:
            super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.toggleFullScreen()

    def contextMenuEvent(self, event):
        menu = QMenu(self)

        full_screen_action = QAction('Full screen\tF11', menu)
        full_screen_action.setCheckable(True)
        full_screen_action.setChecked(self.isFullScreen())
        full_screen_action.triggered.connect(self.setFullScreen)
        menu.addAction(full_screen_action)

        screens_menu = menu.addMenu('Show on screen')
        current = self.screen()
        for screen in QGuiApplication.screens():
            geometry = screen.geometry()
            label = '{0} ({1}x{2})'.format(screen.name() or 'Screen', geometry.width(), geometry.height())
            action = QAction(label, screens_menu)
            action.setCheckable(True)
            action.setChecked(screen is current)
            action.triggered.connect(lambda checked=False, target=screen: self.showOnScreen(target))
            screens_menu.addAction(action)

        menu.addSeparator()
        hide_action = QAction('Hide display', menu)
        hide_action.triggered.connect(self.hide)
        menu.addAction(hide_action)

        menu.exec(event.globalPos())

    ###########################################################
    # Visibility
    ###########################################################
    def showEvent(self, event):
        super().showEvent(event)
        self.visibilityChanged.emit(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.visibilityChanged.emit(False)

    def closeEvent(self, event):
        if self._allow_close:
            event.accept()
            return
        # Closing the display only hides it, as in the wx UI.
        event.ignore()
        self.hide()

    def closeForExit(self):
        self._allow_close = True
        self.close()
