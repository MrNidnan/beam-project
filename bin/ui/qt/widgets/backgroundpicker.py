#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# The shared background picker (docs/QT_MIGRATION_PLAN.md, Phase 4.5): one
# widget for the mood editor and the artist-background editor, replacing the
# three wx background editors.
#
#   Keep existing   inherit the on-screen background, with Readability
#   Color           a solid colour
#   Single image    one image file
#   Image slideshow a folder, an interval and linear/random order
#
# The picker edits a mood or artist-background dict in place and writes the
# same keys as the wx editors (bin/core/background_options.py). `edited` is
# emitted after every user change; setSettings() never emits it.

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from bin.backgroundassets import import_background_asset, to_persisted_background_reference
from bin.core import background_options as bg
from bin.ui.qt.widgets.forms import signals_blocked
from bin.ui.qt.widgets.pickers import ColourButton, ElidedLabel, ImagePreviewLabel
from bin.ui.qt.widgets.timercombobox import TimerComboBox

IMAGE_FILTER = 'Images (*.png *.jpg *.jpeg)'


def _first_image_in(folder):
    try:
        names = sorted(os.listdir(folder), key=str.lower)
    except OSError:
        return ''
    for name in names:
        if bg.is_image_path(name):
            return os.path.join(folder, name)
    return ''


class BackgroundPicker(QWidget):
    """modes: the background modes offered (bg.MOOD_MODES or bg.ARTIST_MODES).
    asset_type: the managed library folder imports go to ('moods', 'artists').
    writes_mode_key: moods store BackgroundMode; artist backgrounds do not.
    """

    edited = Signal()

    def __init__(self, parent=None, modes=bg.MOOD_MODES, asset_type='moods', writes_mode_key=True,
                 show_preview=True):
        super().__init__(parent)
        self._modes = tuple(modes)
        self._asset_type = asset_type
        self._writes_mode_key = writes_mode_key
        self._settings = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        top = QFormLayout()
        self.modeCombo = QComboBox(self)
        for mode in self._modes:
            self.modeCombo.addItem(bg.MODE_LABELS[mode], mode)
        self.modeCombo.activated.connect(self._on_mode_activated)
        top.addRow('Background', self.modeCombo)
        layout.addLayout(top)

        self.stack = QStackedWidget(self)
        self._pages = {}
        for mode in self._modes:
            page = getattr(self, '_build_' + mode + '_page')()
            self._pages[mode] = page
            self.stack.addWidget(page)
        layout.addWidget(self.stack)

        self.preview = None
        if show_preview:
            self.preview = ImagePreviewLabel(self, placeholder='No background')
            self.preview.setMaximumHeight(140)
            layout.addWidget(self.preview)

    # ------------------------------------------------------------ pages
    def _build_keep_page(self):
        page = QWidget(self)
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.readabilitySlider = QSlider(Qt.Horizontal, page)
        self.readabilitySlider.setRange(0, 100)
        self.readabilitySlider.valueChanged.connect(self._on_readability)
        self.readabilityLabel = QLabel('0 %', page)
        self.readabilityLabel.setMinimumWidth(48)
        row.addWidget(self.readabilitySlider, 1)
        row.addWidget(self.readabilityLabel)
        form.addRow('Readability', row)
        hint = QLabel('Blurs and dims the background already on screen so text stays readable.', page)
        hint.setWordWrap(True)
        hint.setStyleSheet('color: palette(mid);')
        form.addRow('', hint)
        return page

    def _build_color_page(self):
        page = QWidget(self)
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        self.colourButton = ColourButton(QColor(0, 0, 0), page, title='Background colour')
        self.colourButton.colourEdited.connect(self._on_colour)
        form.addRow('Colour', self.colourButton)
        return page

    def _build_image_page(self):
        page = QWidget(self)
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.imageLabel = ElidedLabel('', page)
        browse = QPushButton('Choose image…', page)
        browse.clicked.connect(self.chooseImage)
        row.addWidget(self.imageLabel, 1)
        row.addWidget(browse)
        form.addRow('Image', row)
        return page

    def _build_slideshow_page(self):
        page = QWidget(self)
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.folderLabel = ElidedLabel('', page)
        choose = QPushButton('Choose folder…', page)
        choose.clicked.connect(self.chooseFolder)
        row.addWidget(self.folderLabel, 1)
        row.addWidget(choose)
        form.addRow('Folder', row)
        self.intervalCombo = TimerComboBox(page)
        self.intervalCombo.secondsEdited.connect(self._on_slideshow_options)
        form.addRow('Change image', self.intervalCombo)
        self.randomCheck = QCheckBox('Random order', page)
        self.randomCheck.toggled.connect(self._on_slideshow_options)
        form.addRow('', self.randomCheck)
        return page

    # ------------------------------------------------------------ API
    def settings(self):
        return self._settings

    def setSettings(self, settings):
        """Bind to a mood / artist-background dict and show it (emits nothing)."""
        self._settings = settings if settings is not None else {}
        self._load()

    def mode(self):
        return self.modeCombo.currentData()

    def _load(self):
        s = self._settings
        mode = bg.resolve_mode(s, self._modes)
        widgets = [self.modeCombo]
        for name in ('readabilitySlider', 'intervalCombo', 'randomCheck'):
            if hasattr(self, name):
                widgets.append(getattr(self, name))
        with signals_blocked(*widgets):
            self.modeCombo.setCurrentIndex(max(0, self.modeCombo.findData(mode)))
            if hasattr(self, 'readabilitySlider'):
                try:
                    readability = int(s.get('Readability', 0) or 0)
                except (TypeError, ValueError):
                    readability = 0
                self.readabilitySlider.setValue(readability)
                self.readabilityLabel.setText('{0} %'.format(self.readabilitySlider.value()))
            if hasattr(self, 'intervalCombo'):
                self.intervalCombo.setTimeSelection(bg.interval_seconds(s))
                self.randomCheck.setChecked(bg.is_random(s))
        self._refresh_labels()

    def _refresh_labels(self):
        mode = self.mode()
        self.stack.setCurrentWidget(self._pages[mode])
        reference = self._settings.get('Background', '')
        image_name, folder_name = bg.image_and_folder_names(reference)
        if hasattr(self, 'imageLabel'):
            self.imageLabel.setText(image_name or 'No image chosen')
            self.imageLabel.setToolTip(bg.label_path(reference))
        if hasattr(self, 'folderLabel'):
            self.folderLabel.setText(folder_name or 'No folder chosen')
            self.folderLabel.setToolTip(bg.label_path(reference))
        if hasattr(self, 'colourButton') and bg.is_color_reference(reference):
            self.colourButton.setColour(QColor(*bg.color_from_reference(reference)))
        self._refresh_preview(mode, reference)

    def _refresh_preview(self, mode, reference):
        if self.preview is None:
            return
        self.preview.setVisible(mode != bg.MODE_KEEP)
        if mode == bg.MODE_COLOR:
            if bg.is_color_reference(reference):
                self.preview.setColour(QColor(*bg.color_from_reference(reference)))
            else:
                self.preview.setPath('')
            return
        path = bg.picker_path(reference)
        if path and os.path.isdir(path):
            path = _first_image_in(path)
        self.preview.setPath(path if bg.is_image_path(path) else '')

    # ------------------------------------------------------------ edits
    def _changed(self):
        self._refresh_labels()
        self.edited.emit()

    def _on_mode_activated(self, index):
        mode = self.modeCombo.itemData(index)
        bg.apply_mode(self._settings, mode, self._writes_mode_key,
                      random_order=self.randomCheck.isChecked() if hasattr(self, 'randomCheck') else None,
                      seconds=self.intervalCombo.getTimeSelection() if hasattr(self, 'intervalCombo') else None)
        self._changed()

    def _on_readability(self, value):
        self.readabilityLabel.setText('{0} %'.format(value))
        self._settings['Readability'] = int(value)
        self.edited.emit()

    def _on_colour(self, colour):
        self._settings['Background'] = bg.color_reference(colour.red(), colour.green(), colour.blue())
        bg.apply_mode(self._settings, bg.MODE_COLOR, self._writes_mode_key)
        self._select(bg.MODE_COLOR)
        self._changed()

    def _on_slideshow_options(self, *_args):
        if self.mode() != bg.MODE_SLIDESHOW:
            return
        bg.apply_mode(self._settings, bg.MODE_SLIDESHOW, self._writes_mode_key,
                      random_order=self.randomCheck.isChecked(), seconds=self.intervalCombo.getTimeSelection())
        self.edited.emit()

    def _select(self, mode):
        with signals_blocked(self.modeCombo):
            self.modeCombo.setCurrentIndex(max(0, self.modeCombo.findData(mode)))

    def chooseImage(self):
        start = bg.picker_path(self._settings.get('Background', ''))
        chosen, _ = QFileDialog.getOpenFileName(self, 'Choose background image', start, IMAGE_FILTER)
        if not chosen:
            return
        reference = self._persist_selection(chosen)
        if reference is None:
            return
        self._settings['Background'] = reference
        bg.apply_mode(self._settings, bg.MODE_IMAGE, self._writes_mode_key)
        self._select(bg.MODE_IMAGE)
        self._changed()

    def chooseFolder(self):
        start = bg.picker_path(self._settings.get('Background', ''))
        if bg.is_image_path(start):
            start = os.path.dirname(start)
        chosen = QFileDialog.getExistingDirectory(self, 'Choose background folder', start)
        if not chosen:
            return
        reference = self._persist_selection(chosen)
        if reference is None:
            return
        self._settings['Background'] = reference
        self._select(bg.MODE_SLIDESHOW)
        bg.apply_mode(self._settings, bg.MODE_SLIDESHOW, self._writes_mode_key,
                      random_order=self.randomCheck.isChecked(), seconds=self.intervalCombo.getTimeSelection())
        self._changed()

    def _persist_selection(self, path):
        """Reference to store for a chosen file/folder, or None if cancelled.

        Paths inside the managed library are stored as library references.
        Others can be copied into the library or kept as external paths.
        """
        reference = to_persisted_background_reference(path, self._asset_type)
        if reference is not None:
            return reference

        root = os.path.join('~', '.beam', 'backgrounds', self._asset_type)
        box = QMessageBox(QMessageBox.Question, 'Import background',
                          "Copy the selected background into Beam's background library ({0})?".format(root),
                          QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, self)
        box.setInformativeText('Yes: import a copy.  No: keep using it from where it is.')
        box.button(QMessageBox.No).setText('Keep external path')
        box.button(QMessageBox.Yes).setText('Import')
        decision = box.exec()
        if decision == QMessageBox.Cancel:
            return None
        if decision == QMessageBox.Yes:
            result = import_background_asset(path, self._asset_type)
            if result['status'] == 'failed':
                QMessageBox.warning(self, 'Background import failed', result['message'])
                return None
            return result['reference']
        return os.path.normpath(path)

