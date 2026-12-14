#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Profiles page (docs/QT_MIGRATION_PLAN.md, Phase 6.2).
#
# Settings apply live and are saved automatically into the active profile,
# exactly as in wx, so both UIs keep reading the same files. On top of that a
# profile is an explicit snapshot: *Save to profile* records the current
# settings, *Revert to profile* goes back to them, and the status bar shows a
# dot while there are changes since the last profile save. There are no
# "unsaved changes" prompts.

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGroupBox, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from bin.beamsettings import beamSettings
from bin.ui.qt.widgets.listmodels import fit_to_rows

CHANGED_STYLE = 'color: #b9770e; font-weight: bold;'
HELP_STYLE = 'color: palette(mid);'


class ProfilesPage(QWidget):
    """window: the main window; it applies a profile change everywhere
    (display, pages, network display) in onProfileChanged()."""

    title = 'Profiles'

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window

        heading = QLabel('Profiles', self)
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() * 1.3)
        font.setBold(True)
        heading.setFont(font)
        intro = QLabel('A profile holds the full Beam configuration, for example one per venue. Changes are '
                       'saved automatically; save them to the profile to keep a version you can go back to.', self)
        intro.setWordWrap(True)
        intro.setStyleSheet(HELP_STYLE)

        # Snapshot of the active profile.
        snapshot_box = QGroupBox('Active profile', self)
        self.activeLabel = QLabel(snapshot_box)
        self.changesLabel = QLabel(snapshot_box)
        self.changesLabel.setWordWrap(True)
        self.saveButton = QPushButton('Save to profile', snapshot_box)
        self.saveButton.clicked.connect(self.onSaveToProfile)
        self.revertButton = QPushButton('Revert to profile', snapshot_box)
        self.revertButton.clicked.connect(self.onRevertToProfile)
        snapshot_buttons = QHBoxLayout()
        snapshot_buttons.addWidget(self.saveButton)
        snapshot_buttons.addWidget(self.revertButton)
        snapshot_buttons.addStretch(1)
        snapshot_layout = QVBoxLayout(snapshot_box)
        snapshot_layout.addWidget(self.activeLabel)
        snapshot_layout.addWidget(self.changesLabel)
        snapshot_layout.addLayout(snapshot_buttons)

        # All profiles.
        list_box = QGroupBox('All profiles', self)
        self.profileList = QListWidget(list_box)
        self.profileList.currentRowChanged.connect(lambda _row: self._update_buttons())
        self.profileList.itemDoubleClicked.connect(lambda _item: self.onSwitch())
        fit_to_rows(self.profileList)
        self.switchButton = QPushButton('Switch to', list_box)
        self.switchButton.clicked.connect(self.onSwitch)
        self.createButton = QPushButton('New…', list_box)
        self.createButton.clicked.connect(self.onCreate)
        self.renameButton = QPushButton('Rename…', list_box)
        self.renameButton.clicked.connect(self.onRename)
        self.deleteButton = QPushButton('Delete', list_box)
        self.deleteButton.clicked.connect(self.onDelete)
        list_buttons = QHBoxLayout()
        for button in (self.switchButton, self.createButton, self.renameButton, self.deleteButton):
            list_buttons.addWidget(button)
        list_buttons.addStretch(1)
        list_layout = QVBoxLayout(list_box)
        list_layout.addWidget(self.profileList)
        list_layout.addLayout(list_buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(intro)
        layout.addWidget(snapshot_box)
        layout.addWidget(list_box)
        layout.addStretch(1)

        self._profile_ids = []
        self.reloadFromSettings()

    # ------------------------------------------------------------ state
    def reloadFromSettings(self):
        active_id = beamSettings.getActiveProfileId()
        # Keep the user's selection, unless the active profile changed.
        selected_id = self.selectedProfileId()
        if selected_id is None or active_id != getattr(self, '_shown_active_id', active_id):
            selected_id = active_id
        self._shown_active_id = active_id
        self.profileList.blockSignals(True)
        try:
            self.profileList.clear()
            self._profile_ids = []
            for profile in beamSettings.getProfiles():
                profile_id = profile.get('Id', '')
                label = profile.get('Name', profile_id)
                if profile_id == active_id:
                    label += '  (active)'
                if profile.get('Locked'):
                    label += '  [built in]'
                item = QListWidgetItem(label, self.profileList)
                if profile_id == active_id:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self._profile_ids.append(profile_id)
            if selected_id in self._profile_ids:
                self.profileList.setCurrentRow(self._profile_ids.index(selected_id))
        finally:
            self.profileList.blockSignals(False)
        self.refreshStatus()

    def refreshStatus(self):
        self.activeLabel.setText('<b>{0}</b>'.format(_escape(beamSettings.getActiveProfileName())))
        changed = beamSettings.hasChangesSinceProfileSave()
        if changed:
            self.changesLabel.setText('● Changed since the last profile save. Your changes are kept either way; '
                                      'save them to the profile, or revert to the saved version.')
            self.changesLabel.setStyleSheet(CHANGED_STYLE)
        else:
            self.changesLabel.setText('Matches the saved profile.')
            self.changesLabel.setStyleSheet(HELP_STYLE)
        self.saveButton.setEnabled(changed)
        self.revertButton.setEnabled(changed)
        self._update_buttons()

    def selectedProfileId(self):
        row = self.profileList.currentRow()
        return self._profile_ids[row] if 0 <= row < len(self._profile_ids) else None

    def _selected_profile(self):
        selected = self.selectedProfileId()
        return next((p for p in beamSettings.getProfiles() if p.get('Id') == selected), None)

    def _update_buttons(self):
        profile = self._selected_profile()
        has_selection = profile is not None
        is_active = has_selection and profile.get('Id') == beamSettings.getActiveProfileId()
        locked = has_selection and bool(profile.get('Locked'))
        self.switchButton.setEnabled(has_selection and not is_active)
        self.renameButton.setEnabled(has_selection and not locked)
        self.deleteButton.setEnabled(has_selection and not locked)

    def _error(self, error):
        logging.error(error, exc_info=True)
        QMessageBox.warning(self, 'Profiles', str(error))

    # ------------------------------------------------------------ snapshot
    def onSaveToProfile(self):
        try:
            beamSettings.saveToProfile()
        except Exception as error:
            self._error(error)
        self.window.updateStatusBar()
        self.refreshStatus()

    def onRevertToProfile(self):
        answer = QMessageBox.question(
            self, 'Revert to profile',
            "Discard the changes since '{0}' was last saved?".format(beamSettings.getActiveProfileName()),
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer != QMessageBox.Yes:
            return
        self.revertToProfile()

    def revertToProfile(self):
        try:
            if beamSettings.revertToProfile():
                self.window.onProfileChanged()
        except Exception as error:
            self._error(error)

    # ------------------------------------------------------------ profiles
    def onSwitch(self):
        profile_id = self.selectedProfileId()
        if profile_id is None or profile_id == beamSettings.getActiveProfileId():
            return
        self.switchTo(profile_id)

    def switchTo(self, profile_id):
        try:
            # The current settings are saved into the current profile first
            # (BeamSettings.switchProfile), so nothing is lost.
            beamSettings.switchProfile(profile_id)
        except Exception as error:
            self._error(error)
        self.window.onProfileChanged()

    def onCreate(self):
        name, ok = QInputDialog.getText(self, 'New profile', 'Name of the new profile (a copy of the current '
                                        'settings):')
        if ok:
            self.createProfile(name)

    def createProfile(self, name):
        try:
            if beamSettings.isDirty():
                beamSettings.saveActiveProfile()
            beamSettings.createProfile(name)
        except Exception as error:
            self._error(error)
            return
        self.window.onProfileChanged()

    def onRename(self):
        profile = self._selected_profile()
        if profile is None or profile.get('Locked'):
            return
        name, ok = QInputDialog.getText(self, 'Rename profile', 'Profile name:', text=profile.get('Name', ''))
        if ok:
            self.renameProfile(profile.get('Id'), name)

    def renameProfile(self, profile_id, name):
        try:
            beamSettings.renameProfile(profile_id, name)
        except Exception as error:
            self._error(error)
        self.reloadFromSettings()
        self.window.updateStatusBar()

    def onDelete(self):
        profile = self._selected_profile()
        if profile is None or profile.get('Locked'):
            return
        answer = QMessageBox.question(self, 'Delete profile',
                                      "Delete the profile '{0}'? This cannot be undone.".format(profile.get('Name', '')),
                                      QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            self.deleteProfile(profile.get('Id'))

    def deleteProfile(self, profile_id):
        was_active = profile_id == beamSettings.getActiveProfileId()
        try:
            beamSettings.deleteProfile(profile_id)
        except Exception as error:
            self._error(error)
            return
        if was_active:
            self.window.onProfileChanged()
        else:
            self.reloadFromSettings()


def _escape(text):
    return str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
