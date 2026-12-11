#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# DMX page (docs/QT_MIGRATION_PLAN.md, Phase 6.6), Linux and macOS only:
#
#   Devices     the device library (dmxdevicedefs.json): add, edit, delete,
#               restore the defaults
#   Universes   the fixtures in universe 1 and 2 (add from the library,
#               remove), a colour per fixture and *Run pattern*
#
# A device's palette is edited as a table (colours x channels) with a 0-255
# spin-box delegate, in PaletteDialog. The files written are the ones the wx
# DMX panel writes (bin/core/dmx_palettes.py).

import logging

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QSpinBox, QStyledItemDelegate, QTableView, QVBoxLayout,
                               QWidget)

from bin.beamsettings import beamSettings
from bin.core import dmx_palettes
from bin.ui.qt.widgets.forms import signals_blocked
from bin.ui.qt.widgets.listmodels import fit_to_rows

HELP_STYLE = 'color: palette(mid);'
ERROR_STYLE = 'color: #c0392b;'
OLA_URL = 'https://www.openlighting.org/ola/'
UNIVERSES_SIDE_BY_SIDE_WIDTH = 620


###############################################################################
# Palette model, delegate and dialog
###############################################################################
class PaletteModel(QAbstractTableModel):
    """Colours (rows) x channels (columns), values 0-255."""

    def __init__(self, grid, parent=None):
        super().__init__(parent)
        self._grid = [list(row) for row in grid]

    def grid(self):
        return [list(row) for row in self._grid]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._grid)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() or not self._grid else len(self._grid[0])

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Vertical:
            return dmx_palettes.PALETTE_ROWS[section]
        return str(section + 1)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role in (Qt.DisplayRole, Qt.EditRole):
            return int(self._grid[index.row()][index.column()])
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def flags(self, index):
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        parsed = dmx_palettes.parse_channel_value(value)
        if parsed is None:
            return False
        self._grid[index.row()][index.column()] = parsed
        self.dataChanged.emit(index, index)
        return True


class ChannelDelegate(QStyledItemDelegate):
    """A 0-255 spin box: invalid values cannot be entered."""

    def createEditor(self, parent, option, index):
        spin = QSpinBox(parent)
        spin.setRange(0, 255)
        spin.setFrame(False)
        spin.setAlignment(Qt.AlignRight)
        return spin

    def setEditorData(self, editor, index):
        editor.setValue(int(index.data(Qt.EditRole) or 0))

    def setModelData(self, editor, model, index):
        editor.interpretText()
        model.setData(index, editor.value(), Qt.EditRole)


class PaletteDialog(QDialog):
    """Edit (or create) a device: its name and palette."""

    def __init__(self, name, grid, parent=None, title='Edit DMX device'):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.nameEdit = QLineEdit(name, self)
        self.model = PaletteModel(grid, self)
        self.table = QTableView(self)
        self.table.setModel(self.model)
        self.table.setItemDelegate(ChannelDelegate(self.table))
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                   | QAbstractItemView.AnyKeyPressed | QAbstractItemView.SelectedClicked)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setMinimumSectionSize(44)
        self.errorLabel = QLabel(self)
        self.errorLabel.setStyleSheet(ERROR_STYLE)
        self.errorLabel.hide()
        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel, self)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        form = QFormLayout()
        form.addRow('Name', self.nameEdit)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel('Palette: one value (0-255) per channel for each colour', self))
        layout.addWidget(self.table, 1)
        layout.addWidget(self.errorLabel)
        layout.addWidget(self.buttons)
        columns = self.model.columnCount()
        self.resize(min(1100, 160 + 52 * columns), 560)

    def name(self):
        return self.nameEdit.text()

    def device(self):
        return dmx_palettes.device_from_grid(self.model.grid())

    def accept(self):
        if not self.name().strip():
            self.errorLabel.setText('Device name cannot be empty.')
            self.errorLabel.show()
            return
        super().accept()


class NewDeviceDialog(QDialog):
    """First step of adding a device: name and number of channels."""

    def __init__(self, existing_names, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Add DMX device')
        self._existing = set(existing_names)
        self.channels = 0
        self.nameEdit = QLineEdit(dmx_palettes.NEW_DEVICE_NAME, self)
        self.channelSpin = QSpinBox(self)
        self.channelSpin.setRange(dmx_palettes.MIN_CHANNELS, dmx_palettes.MAX_CHANNELS)
        self.errorLabel = QLabel(self)
        self.errorLabel.setStyleSheet(ERROR_STYLE)
        self.errorLabel.hide()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.button(QDialogButtonBox.Ok).setText('Continue')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form = QFormLayout(self)
        form.addRow('Name', self.nameEdit)
        form.addRow('Channels', self.channelSpin)
        form.addRow('', self.errorLabel)
        form.addRow(buttons)

    def accept(self):
        channels, error = dmx_palettes.validate_new_device(self.nameEdit.text(), self.channelSpin.value(),
                                                           self._existing)
        if error:
            self.errorLabel.setText(error)
            self.errorLabel.show()
            return
        self.channels = channels
        super().accept()


###############################################################################
# The page
###############################################################################
class DMXPage(QWidget):

    title = 'DMX'

    def __init__(self, window, parent=None, ola_running=None):
        super().__init__(parent)
        self.window = window
        self._ola_running = ola_running

        self.olaWarning = QLabel('The OLA server is not running, so DMX output is off. '
                                 '<a href="{0}">About OLA</a>'.format(OLA_URL), self)
        self.olaWarning.setStyleSheet(ERROR_STYLE)
        self.olaWarning.setWordWrap(True)
        self.olaWarning.setTextFormat(Qt.RichText)
        self.olaWarning.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))

        # Device library ---------------------------------------------------------
        library_box = QGroupBox('Device library', self)
        self.deviceCombo = QComboBox(library_box)
        self.editDeviceButton = QPushButton('Edit…', library_box)
        self.editDeviceButton.clicked.connect(self.onEditDevice)
        self.addDeviceButton = QPushButton('New…', library_box)
        self.addDeviceButton.clicked.connect(self.onAddDevice)
        self.deleteDeviceButton = QPushButton('Delete', library_box)
        self.deleteDeviceButton.clicked.connect(self.onDeleteDevice)
        self.restoreButton = QPushButton('Restore defaults', library_box)
        self.restoreButton.clicked.connect(self.onRestoreDefaults)
        library_row = QHBoxLayout()
        for button in (self.editDeviceButton, self.addDeviceButton, self.deleteDeviceButton, self.restoreButton):
            library_row.addWidget(button)
        library_row.addStretch(1)
        library_layout = QVBoxLayout(library_box)
        library_layout.addWidget(self.deviceCombo)
        library_layout.addLayout(library_row)
        library_layout.addWidget(_hint('Delete and Restore defaults are available once you have changed the '
                                       'library.', library_box))

        # Universes --------------------------------------------------------------
        # Side by side when there is room, one above the other otherwise.
        universes = self.universesLayout = QBoxLayout(QBoxLayout.LeftToRight)
        self._universes = {}
        for key, label in (('U1', 'Universe 1'), ('U2', 'Universe 2')):
            box = QGroupBox(label, self)
            fixtures = QListWidget(box)
            fixtures.setSelectionMode(QAbstractItemView.ExtendedSelection)
            fit_to_rows(fixtures)
            add = QPushButton('Add selected device', box)
            add.clicked.connect(lambda _c=False, k=key: self.addFixture(k))
            remove = QPushButton('Remove', box)
            remove.clicked.connect(lambda _c=False, k=key: self.removeFixture(k))
            palette = QComboBox(box)
            palette.setToolTip('Colour for the selected fixtures (all when none is selected)')
            palette.activated.connect(lambda _i, k=key: self.setColour(k))
            run = QPushButton('Run pattern', box)
            run.clicked.connect(lambda _c=False, k=key: self.runPattern(k))
            row = QHBoxLayout()
            row.addWidget(add)
            row.addWidget(remove)
            row.addStretch(1)
            test = QHBoxLayout()
            test.addWidget(QLabel('Colour', box))
            test.addWidget(palette, 1)
            test.addWidget(run)
            layout = QVBoxLayout(box)
            layout.addLayout(row)
            layout.addWidget(fixtures)
            layout.addLayout(test)
            universes.addWidget(box)
            self._universes[key] = {'fixtures': fixtures, 'add': add, 'remove': remove, 'palette': palette,
                                    'run': run}

        layout = QVBoxLayout(self)
        layout.addWidget(self.olaWarning)
        layout.addWidget(library_box)
        layout.addLayout(universes)
        layout.addWidget(_hint('Fixture addresses follow each other: a fixture starts after the channels of '
                               'the one before it. Moods choose their colours on the Moods & Layout page.', self))
        layout.addStretch(1)
        self.reloadFromSettings()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        direction = QBoxLayout.LeftToRight if self.width() >= UNIVERSES_SIDE_BY_SIDE_WIDTH else QBoxLayout.TopToBottom
        if self.universesLayout.direction() != direction:
            self.universesLayout.setDirection(direction)

    # ------------------------------------------------------------ helpers
    def _universe(self, key):
        return beamSettings._Universe1 if key == 'U1' else beamSettings._Universe2

    def _store_universe(self, key):
        if key == 'U1':
            beamSettings.setDMXuniverse1(beamSettings._Universe1)
        else:
            beamSettings.setDMXuniverse2(beamSettings._Universe2)

    def _device_name(self, key):
        return beamSettings.getSelectedU1DMXdeviceName() if key == 'U1' else beamSettings.getSelectedU2DMXdeviceName()

    def _library(self):
        return beamSettings.getDMXdeviceDict()

    def _ola_is_running(self):
        if callable(self._ola_running):
            return self._ola_running()
        try:
            from bin.DMX import olamodule
            return bool(olamodule.isRunningOlad())
        except Exception:
            return False

    def selectedDevice(self):
        return self.deviceCombo.currentText()

    # ------------------------------------------------------------ loading
    def reloadFromSettings(self):
        self.olaWarning.setVisible(not self._ola_is_running())
        current = self.deviceCombo.currentText()
        with signals_blocked(self.deviceCombo):
            self.deviceCombo.clear()
            self.deviceCombo.addItems(beamSettings.getDMXdeviceList())
            index = self.deviceCombo.findText(current or beamSettings.getSelectedU1DMXdeviceName())
            self.deviceCombo.setCurrentIndex(max(0, index))
        modified = self._library().libraryIsModified()
        self.deleteDeviceButton.setEnabled(modified)
        self.restoreButton.setEnabled(modified)
        for key in self._universes:
            self._reload_universe(key)

    def _reload_universe(self, key):
        from bin.DMX import dmxmodule
        widgets = self._universes[key]
        universe = self._universe(key)
        selected = [widgets['fixtures'].row(item) for item in widgets['fixtures'].selectedItems()]
        with signals_blocked(widgets['fixtures'], widgets['palette']):
            widgets['fixtures'].clear()
            for address, name, colour in zip(universe.FixtureAddresses(), universe.FixtureNames(),
                                             universe.FixtureColours()):
                QListWidgetItem('({0}) {1} · {2}'.format(address, name, colour), widgets['fixtures'])
            for row in selected:
                if row < widgets['fixtures'].count():
                    widgets['fixtures'].item(row).setSelected(True)
            widgets['palette'].clear()
            device = self._device_name(key)
            try:
                widgets['palette'].addItems(dmxmodule.DMXdevice(device).GetPaletteList())
            except Exception:
                widgets['palette'].addItem('None')
        has_fixtures = universe.FixtureCount() > 0
        widgets['remove'].setEnabled(has_fixtures)
        widgets['palette'].setEnabled(device != 'None')
        widgets['run'].setEnabled(device != 'None' and not universe.HasMissingFixtures())

    # ------------------------------------------------------------ universes
    def addFixture(self, key, device=None):
        device = device or self.selectedDevice()
        if not device:
            return
        universe = self._universe(key)
        universe.AddFixture(device)
        self._store_universe(key)
        self._reload_universe(key)
        self.window.updateStatusBar()

    def removeFixture(self, key, rows=None):
        widgets = self._universes[key]
        if rows is None:
            rows = [widgets['fixtures'].row(item) for item in widgets['fixtures'].selectedItems()]
        universe = self._universe(key)
        for row in sorted(rows, reverse=True):
            if 0 <= row < universe.FixtureCount():
                universe.DelFixture(row)
        self._store_universe(key)
        self._reload_universe(key)
        self.window.updateStatusBar()

    def setColour(self, key, colour=None, rows=None):
        widgets = self._universes[key]
        colour = colour or widgets['palette'].currentText()
        universe = self._universe(key)
        if rows is None:
            rows = [widgets['fixtures'].row(item) for item in widgets['fixtures'].selectedItems()]
        if not rows:
            rows = list(range(universe.FixtureCount()))
        universe.setFixtureColours(colour, rows)
        self._reload_universe(key)

    def runPattern(self, key):
        universe = self._universe(key)
        pattern = universe.FixturePatterns()
        logging.debug('DMX %s pattern: %s', key, pattern)
        if beamSettings._oladIsRunning and pattern:
            from bin.DMX import olamodule
            olamodule.sendDMXrequest(1 if key == 'U1' else 2, pattern)

    # ------------------------------------------------------------ library
    def onEditDevice(self):
        name = self.selectedDevice()
        if not name:
            return
        device = self._library().getDMXdeviceDict(name)
        dialog = PaletteDialog(name, dmx_palettes.palette_grid(device), self, title='Edit DMX device')
        if dialog.exec() == QDialog.Accepted:
            self.saveDevice(dialog.name(), dialog.device())

    def onAddDevice(self):
        step = NewDeviceDialog(beamSettings.getDMXdeviceList(), self)
        if step.exec() != QDialog.Accepted:
            return
        grid = dmx_palettes.palette_grid({'Palette': dmx_palettes.empty_palette(step.channels)})
        dialog = PaletteDialog(step.nameEdit.text(), grid, self, title='Add DMX device')
        if dialog.exec() == QDialog.Accepted:
            self.saveDevice(dialog.name(), dialog.device())

    def saveDevice(self, name, device):
        try:
            self._library().addDeviceToLibrary(name, device)
        except Exception as error:
            logging.error(error, exc_info=True)
            QMessageBox.warning(self, 'DMX', str(error))
        self.reloadFromSettings()
        index = self.deviceCombo.findText(name)
        if index >= 0:
            self.deviceCombo.setCurrentIndex(index)

    def onDeleteDevice(self):
        name = self.selectedDevice()
        if not name:
            return
        answer = QMessageBox.question(self, 'Delete DMX device',
                                      "Delete '{0}' from the device library?".format(name),
                                      QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            self.deleteDevice(name)

    def deleteDevice(self, name):
        try:
            self._library().delDeviceFromLibrary(name)
        except Exception as error:
            logging.error(error, exc_info=True)
            QMessageBox.warning(self, 'DMX', str(error))
        self.reloadFromSettings()

    def onRestoreDefaults(self):
        answer = QMessageBox.question(
            self, 'Restore default devices',
            'This removes custom devices and resets changes to the default devices. DMX output pauses in a '
            'universe that uses a removed device until you remove that fixture or recreate the device. Continue?',
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            beamSettings.restoreDefaultDMXlibrary()
            self.reloadFromSettings()


def _hint(text, parent):
    label = QLabel(text, parent)
    label.setWordWrap(True)
    label.setStyleSheet(HELP_STYLE)
    return label
