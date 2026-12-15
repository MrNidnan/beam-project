#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Pages and dialogs built from the settings schema with SchemaForm:
#
#   PlayerPage          the Player page (main window)
#   SettingsFormDialog  View -> Sharing & history, View -> Display options
#
# The two listeners (network display, Icecast) are staged: their appliers run
# the core transaction (bin/core/listeners.py) on a worker thread and report
# back on the UI thread; the form writes the settings only on success.

import logging

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from bin.beamsettings import beamSettings
from bin.beamutils import setLogLevel
from bin.core import player_test
from bin.core import settings_schema as schema
from bin.core.listeners import ListenerConfig
from bin.ui.qt.widgets.forms import ERROR_STYLE, HELP_STYLE, FieldEditor, SchemaForm, signals_blocked


###############################################################################
# Staged listener appliers and their status lines
###############################################################################
def make_network_applier(session, scheduler, on_applied=None):
    def apply(values, done):
        config = ListenerConfig(values['network.enabled'], values['network.host'], values['network.port'])
        outcome = {}

        def work():
            # The form commits the values itself once this reports success.
            outcome['result'] = session.networkService.apply_config(config, commit=lambda _config: None)

        def finished():
            result = outcome.get('result')
            if result is None:
                done(False, 'The network display could not be changed (see the log).')
                return
            if result.ok and result.active is not None:
                session.publish()
            logging.info('Network display: %s', result.message)
            done(result.ok, result.message)
            if callable(on_applied):
                on_applied()

        scheduler.run_in_worker(work, finished)
    return apply


def network_status(session):
    service = session.networkService
    active = service.active_listener()
    if active is None:
        return 'Stopped'
    count = service.client_count()
    return 'Listening on {0} · {1} browser{2}'.format(active.address(), count, '' if count == 1 else 's')


def make_icecast_applier(scheduler):
    def apply(values, done):
        outcome = {}

        def work():
            from bin.modules import icecastmodule
            outcome['result'] = icecastmodule.apply_port(values['icecast.port'], commit=lambda _port: None)

        def finished():
            result = outcome.get('result')
            if result is None:
                done(False, 'The Icecast listener could not be changed (see the log).')
            else:
                done(result.ok, result.message)

        scheduler.run_in_worker(work, finished)
    return apply


def icecast_status():
    try:
        from bin.modules import icecastmodule
        active = icecastmodule.active_listener()
    except Exception:
        return ''
    if active is None:
        return 'Not listening (starts when Icecast is the selected player)'
    return 'Listening on port {0}'.format(active.port)


###############################################################################
# Live side effects of a few fields
###############################################################################
def apply_live_side_effects(session, key, stored):
    if key == 'log.level':
        setLogLevel(stored)
    elif key == 'player.refresh_interval':
        timer = session.updateTimer
        if timer is not None:
            timer.start(int(stored))


def _scrolling(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setWidget(widget)
    return area


###############################################################################
# Now Playing source: the configured app, or the active session
###############################################################################
class NowPlayingSourceEditor(FieldEditor):
    """Dropdown of the media sessions Now Playing can follow, with Detect.

    Writes the session's app id (SMTC AUMID / MPRIS bus name / macOS bundle id), or '' for the
    active session, as the wx Player page does.
    """

    def __init__(self, f, parent, scheduler):
        container = QWidget(parent)
        super().__init__(f, container)
        self._scheduler = scheduler
        self._sessions = []
        self.combo = QComboBox(container)
        self.combo.activated.connect(lambda index: self.edited.emit(self.combo.itemData(index) or ''))
        self.detectButton = QPushButton('Detect', container)
        self.detectButton.setToolTip('List the apps that are playing media now')
        self.detectButton.clicked.connect(self.detect)
        self.messageLabel = QLabel(container)
        self.messageLabel.setWordWrap(True)
        self.messageLabel.setStyleSheet(HELP_STYLE)
        self.messageLabel.hide()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.combo, 1)
        row.addWidget(self.detectButton)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(row)
        layout.addWidget(self.messageLabel)
        self._value = ''

    def set_value(self, value):
        self._value = str(value or '')
        self._fill()

    def _fill(self):
        with signals_blocked(self.combo):
            self.combo.clear()
            for label, aumid in player_test.smtc_choices(self._value, self._sessions):
                self.combo.addItem(label, aumid)
            index = self.combo.findData(self._value)
            self.combo.setCurrentIndex(max(0, index))

    def setSessions(self, sessions, message=''):
        self._sessions = list(sessions or [])
        self._fill()
        if not message and not self._sessions:
            message = 'No media sessions found. Start playback in a supported app and try again.'
        self.messageLabel.setText(message)
        self.messageLabel.setVisible(bool(message))

    def detect(self):
        outcome = {}
        self.detectButton.setEnabled(False)

        def work():
            outcome['result'] = player_test.list_now_playing_sessions()

        def finished():
            self.detectButton.setEnabled(True)
            sessions, error = outcome.get('result', ([], 'Detect failed (see the log).'))
            self.setSessions(sessions, error)

        self._scheduler.run_in_worker(work, finished)


###############################################################################
# Player page
###############################################################################
class PlayerPage(QWidget):
    """The selected player and only that player's settings, with one
    *Test connection* that reports the play state and song inline."""

    title = 'Player'

    def __init__(self, session, scheduler, parent=None, on_changed=None):
        super().__init__(parent)
        self.session = session
        self.scheduler = scheduler
        self._on_changed = on_changed
        self._testing = False
        access = schema.SettingsAccess(beamSettings)
        self.form = SchemaForm(
            access,
            schema.fields_for_page(schema.PAGE_PLAYER),
            appliers={schema.GROUP_ICECAST: make_icecast_applier(scheduler)},
            statuses={schema.GROUP_ICECAST: icecast_status},
            on_changed=self._changed,
            editors={'smtc.preferred_app': lambda f, parent: NowPlayingSourceEditor(f, parent, scheduler)},
        )
        self._build_test_row()
        self._show_mixxx_default()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(_scrolling(self.form))

    def _build_test_row(self):
        box = self.form.sectionBoxes.get('Media player')
        container = QWidget(box)
        self.testButton = QPushButton('Test connection', container)
        self.testButton.clicked.connect(self.runTest)
        self.testResult = QLabel(container)
        self.testResult.setWordWrap(True)
        self.testDetails = QLabel(container)
        self.testDetails.setWordWrap(True)
        self.testDetails.setStyleSheet(HELP_STYLE)
        self.testDetails.hide()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.testButton)
        row.addWidget(self.testResult, 1)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.addLayout(row)
        layout.addWidget(self.testDetails)
        if box is not None:
            box.layout().addWidget(container)

    def _show_mixxx_default(self):
        # An empty path means the platform default: show which one.
        try:
            from bin.modules import mixxxutils
            self._show_default_path('mixxx.database_path', mixxxutils.get_mixxx_database_candidates())
        except Exception:
            pass
        try:
            from bin.modules import tangoqmodule
            self._show_default_path('tangoq.database_path', tangoqmodule.get_tangoq_database_candidates())
        except Exception:
            pass

    def _show_default_path(self, key, candidates):
        editor = self.form.editor(key)
        edit = getattr(editor.widget, 'edit', None) if editor is not None else None
        if candidates and edit is not None:
            edit.setPlaceholderText('Default: ' + candidates[0])

    def _changed(self, key, stored):
        apply_live_side_effects(self.session, key, stored)
        if key == 'player.module':
            self.clearTestResult()
        if callable(self._on_changed):
            self._on_changed(key, stored)

    def clearTestResult(self):
        self.testResult.setText('')
        self.testDetails.setText('')
        self.testDetails.hide()

    def showTestResult(self, result):
        symbol = '\u2713' if result.ok else '\u2717'
        self.testResult.setText('{0} {1}'.format(symbol, result.summary))
        self.testResult.setStyleSheet('' if result.ok else ERROR_STYLE)
        self.testDetails.setText('\n'.join(result.details))
        self.testDetails.setVisible(bool(result.details))

    def runTest(self):
        if self._testing:
            return
        self._testing = True
        self.testButton.setEnabled(False)
        self.testResult.setStyleSheet('')
        self.testResult.setText('Testing {0}…'.format(beamSettings.getSelectedModuleName()))
        self.testDetails.hide()
        outcome = {}

        def work():
            outcome['result'] = player_test.run_test(beamSettings)

        def finished():
            self._testing = False
            self.testButton.setEnabled(True)
            result = outcome.get('result') or player_test.PlayerTestResult(False, 'The test failed (see the log).')
            self.showTestResult(result)

        self.scheduler.run_in_worker(work, finished)

    def reloadFromSettings(self):
        self.form.reload()

    def refreshStatus(self):
        self.form.refresh_status()


###############################################################################
# View -> Sharing & history / Display options
###############################################################################
class SettingsFormDialog(QDialog):

    def __init__(self, title, page, session, scheduler, parent=None, on_changed=None, intro=''):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 560)
        self.session = session
        self._on_changed = on_changed

        appliers = {}
        statuses = {}
        if page == schema.PAGE_SHARING:
            appliers[schema.GROUP_NETWORK] = make_network_applier(session, scheduler, on_applied=self._applied)
            statuses[schema.GROUP_NETWORK] = lambda: network_status(session)

        self.form = SchemaForm(schema.SettingsAccess(beamSettings), schema.fields_for_page(page),
                               appliers=appliers, statuses=statuses, on_changed=self._changed)

        layout = QVBoxLayout(self)
        if intro:
            label = QLabel(intro, self)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addWidget(_scrolling(self.form), 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close, self)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _changed(self, key, stored):
        apply_live_side_effects(self.session, key, stored)
        if callable(self._on_changed):
            self._on_changed(key, stored)

    def _applied(self):
        if callable(self._on_changed):
            self._on_changed('network', None)

    def reloadFromSettings(self):
        self.form.reload()

    def refreshStatus(self):
        self.form.refresh_status()
