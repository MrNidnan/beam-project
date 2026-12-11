#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Qt main window, in the Phase 4.5 layout (docs/QT_MIGRATION_PLAN.md):
#
#   live bar     player state, Display ▾ / Blackout / Message (every page)
#   sidebar      page list, and under it the live preview (16:9) with a
#                caption for blackout / message; beside the list when narrow
#   pages        Player, Moods & Layout, Rules, Profiles, DMX: the rest of the
#                window (under the sidebar when narrow)
#   status bar   profile, save state, network display
#
#   View  -> Display options, Sharing & history
#   Help  -> Help, Troubleshooting (Tags, Log viewer, Log level), About
#
# Settings apply live and are saved automatically; only the network display
# and the Icecast listener use an explicit Apply (see widgets/forms.py). A
# profile is an explicit snapshot (Profiles page): the status bar shows a dot
# while there are changes since the last profile save.

import logging
import os
import platform

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QIcon, QKeySequence
from PySide6.QtWidgets import (QBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QScrollArea, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from bin.app import BeamSession
from bin.beamsettings import beamSettings
from bin.beamutils import getBeamConfigPath, getBeamHomePath, setLogLevel
from bin.core import settings_schema as schema
from bin.ui.qt.dialogs.htmldialogs import about_dialog, help_dialog
from bin.ui.qt.dialogs.logviewer import LogViewerWindow
from bin.ui.qt.dialogs.messagedialog import ShowMessageDialog
from bin.ui.qt.dialogs.tagsview import TagsWindow
from bin.ui.qt.display.preview_edit import PreviewTextDragger
from bin.ui.qt.display.widget import create_display_widget
from bin.ui.qt.display.window import DisplayWindow
from bin.ui.qt.livebar import LiveBar
from bin.ui.qt.pages.moods import MoodsPage
from bin.ui.qt.pages.profiles import ProfilesPage
from bin.ui.qt.pages.rules import RulesPage
from bin.ui.qt.pages.settingsforms import PlayerPage, SettingsFormDialog
from bin.ui.qt.scheduler import QtScheduler
from bin.ui.qt.style import apply_app_style

# Below this width the sidebar (pages + preview) goes above the page.
NARROW_WIDTH = 900
SIDEBAR_WIDTH = 320
AUTOSAVE_CHECK_MS = 2000
# Edits on the Moods & Layout and Rules pages reach the display this long
# after the last change (typing does not reprocess the song on every key).
SETTINGS_EDIT_DEBOUNCE_MS = 150
UI_STATE_FILE = 'qt-ui.ini'


def dmx_supported():
    return platform.system() in ('Linux', 'Darwin')


class AspectBox(QWidget):
    """Holds the preview at the display's aspect ratio (16:9), top-centred."""

    def __init__(self, child, parent=None, ratio=16.0 / 9.0):
        super().__init__(parent)
        self._child = child
        self._ratio = ratio
        child.setParent(self)
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return int(round(width / self._ratio))

    def sizeHint(self):
        return QSize(SIDEBAR_WIDTH, self.heightForWidth(SIDEBAR_WIDTH))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self.width()
        height = int(round(width / self._ratio))
        if height > self.height():
            height = self.height()
            width = int(round(height * self._ratio))
        self._child.setGeometry((self.width() - width) // 2, 0, width, height)


def _scrolling(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setWidget(widget)
    return area


def _icon(name):
    path = os.path.join(getBeamHomePath(), 'resources', 'icons', 'preferences', name)
    return QIcon(path) if os.path.isfile(path) else QIcon()


class MainWindow(QMainWindow):

    def __init__(self):
        apply_app_style()
        super().__init__()
        self.setWindowTitle(beamSettings.getString("mainframetitle") + " V" + beamSettings.getString("version"))
        self.move(150, 150)
        self.resize(1100, 720)

        icon_path = os.path.join(getBeamHomePath(), 'resources', 'icons', 'icon_square', 'icon_square_256px.png')
        if os.path.isfile(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.scheduler = QtScheduler()
        self.session = BeamSession(self, self.scheduler)
        self.displayData = self.session.displayData
        self._closed = False
        self._logViewer = None
        self._tagsWindow = None
        self._formDialogs = {}
        # Window layout only (never the settings files, which stay shared with wx).
        self._uiState = QSettings(os.path.join(getBeamConfigPath(), UI_STATE_FILE), QSettings.IniFormat)

        self.displayWindow = DisplayWindow(self.displayData)
        self.displayWindow.visibilityChanged.connect(self._on_display_visibility_changed)

        self._build_live_bar()
        self._build_body()
        self._build_status_bar()
        self._build_menus()

        # Temporary message: one-shot expiry plus a 1 s countdown tick.
        self.messageTimer = self.scheduler.create_timer(self.onMessageExpired)
        self.statusTimer = self.scheduler.create_timer(self.onStatusTick)
        self.autosaveTimer = self.scheduler.repeat(AUTOSAVE_CHECK_MS, self.autosave)
        self.settingsEditTimer = self.scheduler.create_timer(self._apply_settings_edit_now)

        self._restore_ui_state()
        self.session.start()
        self.updateStatusBar()
        logging.info("Beam started (Qt)")

    ###########################################################
    # Layout
    ###########################################################
    def _build_live_bar(self):
        self.liveBar = LiveBar(self)
        self.liveBar.displayToggled.connect(self.onDisplay)
        self.liveBar.fullScreenRequested.connect(self.onFullScreen)
        self.liveBar.screenRequested.connect(self.onShowOnScreen)
        self.liveBar.blackoutToggled.connect(self.onBlackout)
        self.liveBar.messageClicked.connect(self.onMessage)

    def _build_pages(self):
        self.moodsPage = MoodsPage(self)
        self.rulesPage = RulesPage(self)
        self.profilesPage = ProfilesPage(self)
        pages = [
            (PlayerPage(self.session, self.scheduler, on_changed=self.onSettingChanged), '1-BasicSettings32.png'),
            (self.moodsPage, '3-Moods32.png'),
            (self.rulesPage, '4-Rules32.png'),
            (self.profilesPage, '7-Profiles32.png'),
        ]
        self.dmxPage = None
        if dmx_supported():
            from bin.ui.qt.pages.dmx import DMXPage
            self.dmxPage = DMXPage(self)
            pages.append((self.dmxPage, '6-DMXcontrols32.png'))
        return pages

    def _build_body(self):
        self.pageList = QListWidget(self)
        self.pageList.setObjectName('pageList')
        self.pageList.setIconSize(QSize(32, 32))
        self.pageList.setMinimumWidth(150)
        self.pageStack = QStackedWidget(self)

        self.pages = []
        for page, icon_name in self._build_pages():
            self.pages.append(page)
            # Pages scroll rather than widen the window, so it can still fold
            # the preview under the page on a narrow screen.
            self.pageStack.addWidget(_scrolling(page))
            QListWidgetItem(_icon(icon_name), page.title, self.pageList)
        self.playerPage = self.pages[0]
        self.pageList.currentRowChanged.connect(self._on_page_changed)
        self.pageList.setCurrentRow(0)

        self.previewWidget = create_display_widget(self.displayData, label='preview')
        self.previewBox = AspectBox(self.previewWidget, self)
        self.previewDragger = PreviewTextDragger(self.previewWidget, self.displayData, self._preview_edit_target,
                                                 self)
        self.previewBox.setMinimumSize(160, 90)
        self.previewCaption = QLabel(self)
        self.previewCaption.setAlignment(Qt.AlignCenter)
        preview_panel = QWidget(self)
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(2)
        preview_layout.addWidget(self.previewBox)
        preview_layout.addWidget(self.previewCaption)
        preview_layout.addStretch(1)

        # Sidebar: the page list, the preview under it (beside it when narrow).
        self.sidebar = QWidget(self)
        self.sidebarLayout = QBoxLayout(QBoxLayout.TopToBottom, self.sidebar)
        self.sidebarLayout.setContentsMargins(0, 0, 0, 0)
        self.sidebarLayout.addWidget(self.pageList, 1)
        self.sidebarLayout.addWidget(preview_panel)

        self.splitter = QSplitter(Qt.Horizontal, self)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.pageStack)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.splitterMoved.connect(lambda *_: self._save_splitter())

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(4, 0, 4, 4)
        layout.addWidget(self.liveBar)
        layout.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

    def _build_status_bar(self):
        self.profileLabel = QLabel(self)
        self.networkLabel = QLabel(self)
        self.statusBar().addWidget(self.profileLabel, 1)
        self.statusBar().addPermanentWidget(self.networkLabel)

    def _build_menus(self):
        file_menu = self.menuBar().addMenu('&File')
        exit_action = QAction('E&xit', self)
        exit_action.setShortcut(QKeySequence.Quit)
        exit_action.setMenuRole(QAction.QuitRole)
        exit_action.setStatusTip('Terminate the program')
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        view_menu = self.menuBar().addMenu('&View')
        display_options = QAction('&Display options…', self)
        display_options.triggered.connect(lambda: self.openFormDialog(schema.PAGE_DISPLAY))
        view_menu.addAction(display_options)
        sharing = QAction('&Sharing && history…', self)
        sharing.triggered.connect(lambda: self.openFormDialog(schema.PAGE_SHARING))
        view_menu.addAction(sharing)
        view_menu.addSeparator()
        toggle_display = QAction('Show/hide &display', self)
        toggle_display.triggered.connect(self.onDisplay)
        view_menu.addAction(toggle_display)
        full_screen = QAction('Display &full screen', self)
        full_screen.setShortcut(QKeySequence(Qt.Key_F11))
        full_screen.triggered.connect(lambda: self.onFullScreen(not self.displayWindow.isFullScreen()))
        view_menu.addAction(full_screen)

        help_menu = self.menuBar().addMenu('&Help')
        help_action = QAction('Beam &help', self)
        help_action.setShortcut(QKeySequence.HelpContents)
        help_action.triggered.connect(lambda: help_dialog(self).exec())
        help_menu.addAction(help_action)

        troubleshooting = help_menu.addMenu('&Troubleshooting')
        tags_action = QAction('&Tags…', self)
        tags_action.triggered.connect(self.onOpenTags)
        troubleshooting.addAction(tags_action)
        log_action = QAction('&Log viewer…', self)
        log_action.triggered.connect(self.onOpenLogViewer)
        troubleshooting.addAction(log_action)
        self.logLevelMenu = troubleshooting.addMenu('Log &level')
        self.logLevelGroup = QActionGroup(self)
        for level in schema.LOG_LEVELS:
            action = QAction(level, self.logLevelGroup)
            action.setCheckable(True)
            action.triggered.connect(lambda _checked=False, value=level: self.setLogLevel(value))
            self.logLevelMenu.addAction(action)
        self.logLevelMenu.aboutToShow.connect(self._sync_log_level_menu)

        help_menu.addSeparator()
        about_action = QAction('&About', self)
        about_action.setMenuRole(QAction.AboutRole)
        about_action.setStatusTip('Information about this program')
        about_action.triggered.connect(self.onAbout)
        help_menu.addAction(about_action)

    ###########################################################
    # Window layout state (splitter, geometry)
    ###########################################################
    def _orientation_key(self):
        return 'sidebar/' + ('vertical' if self.splitter.orientation() == Qt.Vertical else 'horizontal')

    def _restore_ui_state(self):
        geometry = self._uiState.value('window/geometry')
        if geometry is not None:
            self.restoreGeometry(geometry)
        self._apply_orientation()

    def _save_splitter(self):
        self._uiState.setValue(self._orientation_key(), self.splitter.saveState())

    def _apply_orientation(self):
        wanted = Qt.Vertical if self.width() < NARROW_WIDTH else Qt.Horizontal
        if self.splitter.orientation() == wanted and getattr(self, '_orientation_restored', False):
            return
        self.splitter.setOrientation(wanted)
        self.sidebarLayout.setDirection(QBoxLayout.LeftToRight if wanted == Qt.Vertical else QBoxLayout.TopToBottom)
        self._orientation_restored = True
        state = self._uiState.value(self._orientation_key())
        if state is not None:
            self.splitter.restoreState(state)
        else:
            # First run: a sidebar the width of a small preview; the page
            # gets the rest.
            if wanted == Qt.Horizontal:
                self.splitter.setSizes([SIDEBAR_WIDTH, max(1, self.width() - SIDEBAR_WIDTH)])
            else:
                top = self.previewBox.heightForWidth(SIDEBAR_WIDTH) + 24
                self.splitter.setSizes([top, max(1, self.height() - top)])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_orientation()

    def currentPage(self):
        row = self.pageStack.currentIndex()
        return self.pages[row] if 0 <= row < len(self.pages) else None

    def _preview_edit_target(self):
        if self.currentPage() is not self.moodsPage:
            return None
        mood = self.moodsPage.editedMood()
        return (mood, self.moodsPage.moodEditor) if mood is not None else None

    def _on_page_changed(self, row):
        self.pageStack.setCurrentIndex(row)
        page = self.currentPage()
        if page is not None and hasattr(page, 'reloadFromSettings'):
            page.reloadFromSettings()

    ###########################################################
    # Menus and dialogs
    ###########################################################
    def onAbout(self):
        about_dialog(self).exec()

    def onOpenLogViewer(self):
        # Reuse one viewer: repeated clicks raise it instead of stacking copies.
        if self._logViewer is not None:
            self._logViewer.raise_()
            self._logViewer.activateWindow()
            return
        self._logViewer = LogViewerWindow(beamSettings.getLogFilePath(), self, level=beamSettings.getLogLevel(),
                                          on_level_changed=self.setLogLevel)
        self._logViewer.destroyed.connect(lambda *_: setattr(self, '_logViewer', None))
        self._logViewer.show()

    def onOpenTags(self):
        if self._tagsWindow is not None:
            self._tagsWindow.raise_()
            self._tagsWindow.activateWindow()
            return
        self._tagsWindow = TagsWindow(lambda: self.displayData.nowPlayingData.convDict, self)
        self._tagsWindow.destroyed.connect(lambda *_: setattr(self, '_tagsWindow', None))
        self._tagsWindow.show()

    def openFormDialog(self, page):
        dialog = self._formDialogs.get(page)
        if dialog is None:
            title = 'Display options' if page == schema.PAGE_DISPLAY else 'Sharing & history'
            dialog = SettingsFormDialog(title, page, self.session, self.scheduler, self,
                                        on_changed=self.onSettingChanged)
            self._formDialogs[page] = dialog
        else:
            dialog.reloadFromSettings()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _sync_log_level_menu(self):
        current = beamSettings.getLogLevel()
        for action in self.logLevelGroup.actions():
            action.setChecked(action.text() == current)

    def setLogLevel(self, level):
        try:
            schema.SettingsAccess(beamSettings).set('log.level', level)
            setLogLevel(level)
            if self._logViewer is not None:
                self._logViewer.setLevel(level)
            self.updateStatusBar()
        except schema.ValidationError as error:
            logging.error(error)

    def onSettingChanged(self, key, stored):
        if key.startswith('display.'):
            self.refreshDisplay()
        self.updateStatusBar()

    ###########################################################
    # Edits on the Moods & Layout / Rules pages, profile changes
    ###########################################################
    def applySettingsEdit(self):
        """A mood, text item, rule ... changed in place: show it.

        The preview repaints at once (it lays out from the live settings);
        the song is reprocessed (rules, mood choice) shortly after the last
        edit. The settings are saved by autosave.
        """
        self.previewWidget.update()
        self.settingsEditTimer.stop()
        self.settingsEditTimer.start(SETTINGS_EDIT_DEBOUNCE_MS, one_shot=True)
        self.updateStatusBar()

    def _apply_settings_edit_now(self):
        try:
            self.displayData.refreshProcessedStateImmediately()
            self.refreshDisplay(reload_panels=False)
            self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    def onProfileChanged(self):
        """The settings were replaced (switch, create, delete, revert)."""
        self.settingsEditTimer.stop()
        try:
            setLogLevel(beamSettings.getLogLevel())
            if self.session.updateTimer is not None:
                self.session.updateTimer.start(int(beamSettings.getUpdtime()))
            self.displayData.refreshProcessedStateImmediately()
            self.refreshDisplay(reload_panels=True)
        except Exception as e:
            logging.error(e, exc_info=True)
        self.reloadPreferencesPanels()
        self.applyNetworkServiceState(reason='profile switch')
        self.updateStatusBar()

    def applyNetworkServiceState(self, reason=None):
        """Run the listener transaction once for the stored network settings.

        Used after a profile change: the profile's own values are applied in
        one transaction (never per field). A failure is only logged; the
        settings are not rewritten, so one profile's port never leaks into
        another (see bin/core/listeners.py).
        """
        service = self.session.networkService
        outcome = {}

        def work():
            outcome['result'] = service.apply_config(service.configured_listener(), commit=lambda _config: None)

        def finished():
            result = outcome.get('result')
            if result is None:
                logging.error('Network display could not be applied (%s).', reason or 'settings change')
            elif result.ok:
                if result.active is not None:
                    self.session.publish()
                logging.info('Network display: %s', result.message)
            else:
                logging.error('Network display could not start for this profile: %s', result.message)
            for dialog in self._formDialogs.values():
                dialog.reloadFromSettings()
            self.updateStatusBar()

        if reason:
            logging.info('Applying network display settings (%s).', reason)
        self.scheduler.run_in_worker(work, finished)

    ###########################################################
    # Display controls
    ###########################################################
    def _logHistoryEvent(self, event_text):
        # Record a non-track Played History event (best effort, never raises).
        try:
            self.displayData.nowPlayingData.playedHistory.log_event(event_text, beamSettings)
        except Exception as e:
            logging.error("PlayedHistory event failed: %s", e, exc_info=True)

    def _open_display(self):
        self.displayData.nowPlayingData.restartDisplayTimer()
        self.displayData._display_time_expiry_refresh_done = False
        self.displayData.refreshProcessedStateImmediately()
        self.displayWindow.show()
        self.displayWindow.raise_()
        self.refreshDisplay()
        self._logHistoryEvent('Display opened')

    def onDisplay(self):
        try:
            if self.displayWindow.isVisible():
                self.displayWindow.hide()
            else:
                self._open_display()
            self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    def onFullScreen(self, enabled):
        try:
            if enabled and not self.displayWindow.isVisible():
                self._open_display()
            self.displayWindow.setFullScreen(bool(enabled))
            self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    def onShowOnScreen(self, screen):
        try:
            if not self.displayWindow.isVisible():
                self._open_display()
            self.displayWindow.showOnScreen(screen)
            self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    def onBlackout(self):
        # Final display override; does not touch moods, rules, player state,
        # metadata, timers or background rotation.
        try:
            blackout_active = self.displayData.toggleBlackout()
            self.refreshDisplay(reload_panels=False)
            self._logHistoryEvent('Blackout ON' if blackout_active else 'Blackout OFF / Resume')
            self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    def onMessage(self):
        # Message / Clear message toggle.
        try:
            if self.displayData.isTempMessageActive():
                self.clearTempMessage()
                return
            dialog = ShowMessageDialog(self)
            if dialog.exec() != ShowMessageDialog.Accepted:
                return
            self.showTempMessage(dialog.getMessageText(), dialog.getDurationSeconds())
        except Exception as e:
            logging.error(e, exc_info=True)

    def showTempMessage(self, message_text, duration_seconds):
        if not str(message_text or '').strip():
            return
        self.displayData.showTempMessage(message_text, duration_seconds)
        self.refreshDisplay(reload_panels=False)
        self._logHistoryEvent('Message shown: ' + message_text.strip())
        self.messageTimer.stop()
        self.messageTimer.start(int(max(1, duration_seconds)) * 1000, one_shot=True)
        self.statusTimer.start(1000)
        self.updateStatusBar()

    def clearTempMessage(self, reason='cleared'):
        try:
            # Log only if a message was really active (no event spam).
            was_active = self.displayData.isTempMessageActive()
            self.messageTimer.stop()
            self.statusTimer.stop()
            self.displayData.clearTempMessage()
            self.refreshDisplay(reload_panels=False)
            if was_active:
                self._logHistoryEvent('Message expired' if reason == 'expired' else 'Message cleared')
            self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    def onMessageExpired(self):
        self.clearTempMessage(reason='expired')

    def onStatusTick(self):
        if not self.displayData.isTempMessageActive():
            self.statusTimer.stop()
        self.updateStatusBar()

    def _on_display_visibility_changed(self, visible):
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
            data = self.displayData
            self.liveBar.setPlayerState(beamSettings.getSelectedModuleName(), data.currentPlaybackStatus,
                                        data.currentMoodName)
            self.liveBar.setDisplayState(self.displayWindow.isVisible(), self.displayWindow.isFullScreen(),
                                         self.displayWindow.screen())
            self.liveBar.setBlackout(data.isBlackoutActive())
            message_active = data.isTempMessageActive()
            remaining = data.getTempMessageSecondsRemaining() if message_active else 0
            self.liveBar.setMessageState(message_active, int(remaining + 0.999))
            self._update_preview_caption(data.isBlackoutActive(), message_active, int(remaining + 0.999))

            save_state = 'saving…' if beamSettings.isDirty() else 'saved automatically'
            changed = beamSettings.hasChangesSinceProfileSave()
            self.profileLabel.setText('Profile: {0}{1} · {2}'.format(
                beamSettings.getActiveProfileName() or '-', ' ●' if changed else '', save_state))
            self.profileLabel.setToolTip('Changed since the last profile save (Profiles page)' if changed else
                                         'Matches the saved profile')
            self.networkLabel.setText('Network: ' + self._network_text())
            for page in self.pages:
                if hasattr(page, 'refreshStatus'):
                    page.refreshStatus()
            for dialog in self._formDialogs.values():
                if dialog.isVisible():
                    dialog.refreshStatus()
        except Exception as e:
            logging.error(e, exc_info=True)

    def _update_preview_caption(self, blackout, message_active, seconds):
        parts = []
        if blackout:
            parts.append('Blackout')
        if message_active:
            parts.append('Message ({0} s)'.format(seconds))
        if not self.displayWindow.isVisible():
            parts.append('display hidden')
        self.previewCaption.setText('Live preview' + (' · ' + ' · '.join(parts) if parts else ''))
        self.previewCaption.setStyleSheet('color: #c0392b; font-weight: bold;' if (blackout or message_active)
                                          else 'color: palette(mid);')

    def _network_text(self):
        active = self.session.networkService.active_listener()
        if active is None:
            return 'off'
        return active.address()

    def reloadPreferencesPanels(self):
        for page in self.pages:
            try:
                page.reloadFromSettings()
            except Exception as e:
                logging.error(e, exc_info=True)
        for dialog in self._formDialogs.values():
            dialog.reloadFromSettings()

    ###########################################################
    # Saving
    ###########################################################
    def autosave(self):
        # Ordinary settings apply live; write them shortly after they change.
        try:
            if beamSettings.isDirty():
                self.session.persistDirtySettings()
                self.updateStatusBar()
        except Exception as e:
            logging.error(e, exc_info=True)

    ###########################################################
    # Shutdown
    ###########################################################
    def _confirm_quit(self):
        if not self.displayWindow.isVisible():
            return True
        answer = QMessageBox.question(self, 'Display shown', 'The display is shown. Quit Beam?',
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def closeEvent(self, event):
        if self._closed:
            event.accept()
            return
        if not self._confirm_quit():
            event.ignore()
            return
        self._closed = True
        self._uiState.setValue('window/geometry', self.saveGeometry())
        self._save_splitter()
        self._uiState.sync()
        self.scheduler.stop_all()
        for window in (self._logViewer, self._tagsWindow):
            if window is not None:
                window.close()
        self.displayWindow.closeForExit()
        # Saves dirty settings and stops the network service.
        self.session.shutdown()
        event.accept()

