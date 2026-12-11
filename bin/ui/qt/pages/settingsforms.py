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

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QScrollArea, QVBoxLayout, QWidget

from bin.beamsettings import beamSettings
from bin.beamutils import setLogLevel
from bin.core import settings_schema as schema
from bin.core.listeners import ListenerConfig
from bin.ui.qt.widgets.forms import SchemaForm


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
# Player page
###############################################################################
class PlayerPage(QWidget):
    """The selected player and only that player's settings."""

    title = 'Player'

    def __init__(self, session, scheduler, parent=None, on_changed=None):
        super().__init__(parent)
        self.session = session
        self._on_changed = on_changed
        access = schema.SettingsAccess(beamSettings)
        self.form = SchemaForm(
            access,
            schema.fields_for_page(schema.PAGE_PLAYER),
            appliers={schema.GROUP_ICECAST: make_icecast_applier(scheduler)},
            statuses={schema.GROUP_ICECAST: icecast_status},
            on_changed=self._changed,
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(_scrolling(self.form))

    def _changed(self, key, stored):
        apply_live_side_effects(self.session, key, stored)
        if callable(self._on_changed):
            self._on_changed(key, stored)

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
