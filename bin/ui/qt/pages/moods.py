#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Moods & Layout page (docs/QT_MIGRATION_PLAN.md, Phases 6.4 and 6.5).
#
#   Moods tab           mood transition; the moods (drag to reorder, check box
#                       to enable; Default is the fixed fallback)
#   Artist backgrounds  the global switches and the mappings (drag to reorder)
#   editor              the selected mood or mapping, edited inline:
#     mood              name, condition sentence, play state, display time,
#                       background (shared picker), text items with an inline
#                       item editor and token autocomplete, DMX colours
#     artist background name, condition, mode/opacity, image or slideshow
#
# Every edit goes straight into the live settings dicts and is shown on the
# preview at once; the settings are saved automatically. The keys written are
# the ones the wx editors write (bin/core/moods.py, background_options.py).

import platform

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QSizePolicy, QSlider, QSpinBox, QStackedWidget, QTabBar, QVBoxLayout, QWidget)

from bin.beamsettings import beamSettings
from bin.core import background_options as bg
from bin.core import moods as core_moods
from bin.core.tags import first_token
from bin.ui.qt.widgets.backgroundpicker import BackgroundPicker
from bin.ui.qt.widgets.forms import signals_blocked
from bin.ui.qt.widgets.listmodels import RecordListModel, ReorderTableView, fit_to_rows
from bin.ui.qt.widgets.pickers import ColourButton, FontPicker
from bin.ui.qt.widgets.tokenedit import TokenLineEdit

HELP_STYLE = 'color: palette(mid);'


def dmx_supported():
    return platform.system() != 'Windows'


def _heading(text, parent):
    label = QLabel(text, parent)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * 1.2)
    font.setBold(True)
    label.setFont(font)
    return label


def _hint(text, parent):
    label = QLabel(text, parent)
    label.setWordWrap(True)
    label.setStyleSheet(HELP_STYLE)
    return label


def _combo(items, parent, editable=False):
    combo = QComboBox(parent)
    combo.addItems([str(item) for item in items])
    combo.setEditable(editable)
    return combo


def _set_combo(combo, value):
    value = str(value)
    index = combo.findText(value)
    if index < 0:
        if combo.isEditable():
            combo.setEditText(value)
            return
        if value:
            combo.addItem(value)
            index = combo.count() - 1
    combo.setCurrentIndex(max(0, index))


def _fit_current(stack):
    """Let a QStackedWidget take the height of its current page only."""
    for index in range(stack.count()):
        page = stack.widget(index)
        vertical = QSizePolicy.Preferred if index == stack.currentIndex() else QSizePolicy.Ignored
        page.setSizePolicy(QSizePolicy.Preferred, vertical)
        page.updateGeometry()
    stack.updateGeometry()


class CompactTabs(QWidget):
    """Tabs as tall as the current tab (QTabWidget reserves the tallest one)."""

    currentChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bar = QTabBar(self)
        self.bar.setExpanding(False)
        self.stack = QStackedWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.bar)
        layout.addWidget(self.stack)
        self.bar.currentChanged.connect(self._on_changed)

    def addTab(self, widget, label):
        self.stack.addWidget(widget)
        index = self.bar.addTab(label)
        _fit_current(self.stack)
        return index

    def count(self):
        return self.stack.count()

    def currentIndex(self):
        return self.stack.currentIndex()

    def setCurrentIndex(self, index):
        self.bar.setCurrentIndex(index)

    def widget(self, index):
        return self.stack.widget(index)

    def _on_changed(self, index):
        self.stack.setCurrentIndex(index)
        _fit_current(self.stack)
        self.currentChanged.emit(index)


###############################################################################
# Text item editor
###############################################################################
class TextItemEditor(QWidget):
    """Edits one text item (an entry of a mood's 'Display') in place."""

    edited = Signal()

    def __init__(self, parent=None, values=None):
        super().__init__(parent)
        self._item = None

        self.templateEdit = TokenLineEdit(self, values=values)
        self.templateEdit.setPlaceholderText('Text and %Tokens, e.g. %Artist or c. %Year')
        self.templateEdit.templateEdited.connect(self._on_template)

        self.hideTag = _combo(core_moods.HIDE_TAGS, self)
        self.hideTag.setItemText(0, '(never hide)')
        self.hideOperator = _combo(core_moods.OPERATORS, self)
        self.hideValue = QLineEdit(self)
        self.hideValue.setPlaceholderText('empty')
        self.hideTag.activated.connect(lambda _i: self._write('HideControl', self._hide_tag()))
        self.hideOperator.activated.connect(lambda _i: self._write('HideControlOperator',
                                                                   self.hideOperator.currentText()))
        self.hideValue.textEdited.connect(lambda text: self._write('HideControlValue', text.strip()))
        hide_row = QHBoxLayout()
        hide_row.addWidget(self.hideTag, 2)
        hide_row.addWidget(self.hideOperator, 1)
        hide_row.addWidget(self.hideValue, 1)

        self.fontPicker = FontPicker(self)
        self.fontPicker.fontEdited.connect(lambda family: self._write('Font', family))
        self.sizeSpin = self._spin(core_moods.SIZE_MIN, core_moods.SIZE_MAX, ' % of height')
        self.sizeSpin.valueChanged.connect(lambda value: self._write('Size', int(value)))
        self.styleCombo = _combo(core_moods.FONT_STYLES, self)
        self.styleCombo.activated.connect(lambda _i: self._write('Style', self.styleCombo.currentText()))
        self.weightCombo = _combo(core_moods.FONT_WEIGHTS, self)
        self.weightCombo.activated.connect(lambda _i: self._write('Weight', self.weightCombo.currentText()))
        self.colourButton = ColourButton(parent=self, alpha=True, title='Text colour')
        self.colourButton.colourEdited.connect(lambda _c: self._write('FontColor', self.colourButton.rgbaText()))
        style_row = QHBoxLayout()
        style_row.addWidget(self.styleCombo)
        style_row.addWidget(self.weightCombo)
        style_row.addWidget(self.colourButton)

        self.alignCombo = _combo(core_moods.ALIGNMENTS, self)
        self.alignCombo.activated.connect(self._on_alignment)
        self.flowCombo = _combo(core_moods.TEXT_FLOWS, self)
        self.flowCombo.activated.connect(lambda _i: self._write('TextFlow', self.flowCombo.currentText()))
        self.verticalSpin = self._spin(core_moods.POSITION_MIN, core_moods.POSITION_MAX, ' % from top')
        self.verticalSpin.valueChanged.connect(lambda _v: self._write_position())
        self.horizontalSpin = self._spin(core_moods.POSITION_MIN, core_moods.POSITION_MAX, ' % from side')
        self.horizontalSpin.valueChanged.connect(lambda _v: self._write_position())
        position_row = QHBoxLayout()
        position_row.addWidget(self.verticalSpin)
        position_row.addWidget(self.horizontalSpin)
        self.maxLinesCombo = _combo(['Auto', '1', '2', '3'], self)
        self.maxLinesCombo.activated.connect(
            lambda index: self._write('MaxLines', core_moods.MAX_LINES[index]))
        self.adaptiveCheck = QCheckBox('Shrink to fit (down to 75 %)', self)
        self.adaptiveCheck.toggled.connect(lambda checked: self._write('AdaptiveSize', 'yes' if checked else 'no'))
        lines_row = QHBoxLayout()
        lines_row.addWidget(self.maxLinesCombo)
        lines_row.addWidget(self.adaptiveCheck, 1)

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        form.addRow('Text', self.templateEdit)
        form.addRow('Hide when', hide_row)
        form.addRow('Font', self.fontPicker)
        form.addRow('Size', self.sizeSpin)
        form.addRow('Style', style_row)
        form.addRow('Alignment', self.alignCombo)
        form.addRow('Position', position_row)
        form.addRow('Text flow', self.flowCombo)
        form.addRow('Max lines', lines_row)
        self.setItem(None)

    def _spin(self, minimum, maximum, suffix):
        spin = QSpinBox(self)
        spin.setRange(minimum, maximum)
        spin.setSuffix(suffix)
        spin.setKeyboardTracking(False)
        return spin

    def _widgets(self):
        return [self.templateEdit, self.hideTag, self.hideOperator, self.hideValue, self.fontPicker, self.sizeSpin,
                self.styleCombo, self.weightCombo, self.alignCombo, self.flowCombo, self.verticalSpin,
                self.horizontalSpin, self.maxLinesCombo, self.adaptiveCheck]

    # ------------------------------------------------------------ API
    def item(self):
        return self._item

    def setItem(self, item):
        """Show a text item without writing to it."""
        self._item = core_moods.complete_text_item(item) if item is not None else None
        self.setEnabled(item is not None)
        self.reload()

    def reload(self):
        item = self._item or core_moods.new_text_item()
        with signals_blocked(*self._widgets()):
            if self.templateEdit.text() != str(item.get('Field', '')):
                self.templateEdit.setText(str(item.get('Field', '')))
            hide_tag = str(item.get('HideControl', ''))
            index = self.hideTag.findText(hide_tag) if hide_tag else 0
            if index < 0:
                self.hideTag.addItem(hide_tag)
                index = self.hideTag.count() - 1
            self.hideTag.setCurrentIndex(index)
            _set_combo(self.hideOperator, item.get('HideControlOperator', 'is'))
            self.hideValue.setText(str(item.get('HideControlValue', 'empty')))
            self.fontPicker.setFamily('' if item.get('Font') == 'Default' else item.get('Font', ''))
            self.sizeSpin.setValue(int(item.get('Size', 20)))
            _set_combo(self.styleCombo, item.get('Style', 'Normal'))
            _set_combo(self.weightCombo, item.get('Weight', 'Normal'))
            self.colourButton.setRgbaText(item.get('FontColor', '(255, 255, 255, 255)'))
            _set_combo(self.alignCombo, item.get('Alignment', 'Center'))
            _set_combo(self.flowCombo, item.get('TextFlow', 'Wrap'))
            position = list(item.get('Position', [50, 50])) + [50, 50]
            self.verticalSpin.setValue(int(position[0]))
            self.horizontalSpin.setValue(int(position[1]))
            try:
                max_lines = int(item.get('MaxLines', 0) or 0)
            except (TypeError, ValueError):
                max_lines = 0
            self.maxLinesCombo.setCurrentIndex(max_lines if max_lines in core_moods.MAX_LINES else 0)
            self.adaptiveCheck.setChecked(item.get('AdaptiveSize', 'yes') == 'yes')
        self._update_horizontal()

    def _update_horizontal(self):
        centred = self.alignCombo.currentText() == 'Center'
        self.horizontalSpin.setEnabled(not centred)
        self.horizontalSpin.setToolTip('Only used for left and right alignment.' if centred else
                                       'Offset from the left or right edge.')

    # ------------------------------------------------------------ edits
    def _hide_tag(self):
        return '' if self.hideTag.currentIndex() == 0 else self.hideTag.currentText()

    def _write(self, key, value):
        if self._item is None:
            return
        self._item[key] = value
        self.edited.emit()

    def _on_template(self, text):
        if self._item is None:
            return
        # *Hide when* follows the template's first token while it still
        # matches the old one (or for a new item).
        previous_first = first_token(self._item.get('Field', ''))
        if previous_first and self._item.get('HideControl', '') == previous_first:
            new_first = first_token(text)
            self._item['HideControl'] = new_first
            with signals_blocked(self.hideTag):
                index = self.hideTag.findText(new_first) if new_first else 0
                self.hideTag.setCurrentIndex(max(0, index))
        self._write('Field', text)

    def _on_alignment(self, _index):
        self._update_horizontal()
        self._write('Alignment', self.alignCombo.currentText())

    def _write_position(self):
        self._write('Position', [int(self.verticalSpin.value()), int(self.horizontalSpin.value())])

    def setPosition(self, vertical, horizontal):
        """Position from a drag on the preview (writes, as a user edit)."""
        with signals_blocked(self.verticalSpin, self.horizontalSpin):
            self.verticalSpin.setValue(int(vertical))
            self.horizontalSpin.setValue(int(horizontal))
        self._write_position()


###############################################################################
# DMX colours of a mood
###############################################################################
class MoodLightingEditor(QWidget):

    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mood = None
        self._universes = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for key, label in (('U1', 'Universe 1'), ('U2', 'Universe 2')):
            column = QVBoxLayout()
            column.addWidget(QLabel(label, self))
            fixtures = QListWidget(self)
            fixtures.setSelectionMode(QAbstractItemView.ExtendedSelection)
            fit_to_rows(fixtures, extra=0)
            palette = QComboBox(self)
            palette.setToolTip('Colour for the selected fixtures (all fixtures when none is selected)')
            palette.activated.connect(lambda _i, k=key: self._on_palette(k))
            column.addWidget(fixtures)
            column.addWidget(palette)
            layout.addLayout(column, 1)
            self._universes.append((key, fixtures, palette))

    def _universe(self, key):
        return beamSettings._Universe1 if key == 'U1' else beamSettings._Universe2

    def _device_name(self, key):
        return beamSettings.getSelectedU1DMXdeviceName() if key == 'U1' else beamSettings.getSelectedU2DMXdeviceName()

    def setMood(self, mood):
        self._mood = mood
        from bin.DMX import dmxmodule
        for key, fixtures, palette in self._universes:
            names = self._universe(key).FixtureNames()
            colours = core_moods.fixture_colours(mood or {}, key, len(names))
            with signals_blocked(fixtures, palette):
                fixtures.clear()
                for name, colour in zip(names, colours):
                    QListWidgetItem('{0}: {1}'.format(name, colour), fixtures)
                palette.clear()
                try:
                    palette.addItems(dmxmodule.DMXdevice(self._device_name(key)).GetPaletteList())
                except Exception:
                    palette.addItem('None')
                _set_combo(palette, (mood or {}).get(key + 'DMXcolour', 'None'))
            fixtures.setEnabled(bool(names))
            palette.setEnabled(bool(names) and mood is not None)

    def _on_palette(self, key):
        if self._mood is None:
            return
        _, fixtures, palette = next(u for u in self._universes if u[0] == key)
        names = self._universe(key).FixtureNames()
        colours = core_moods.fixture_colours(self._mood, key, len(names))
        selected = [fixtures.row(item) for item in fixtures.selectedItems()] or list(range(len(names)))
        colour = palette.currentText()
        for row in selected:
            colours[row] = colour
        self._mood[key + 'DMXcolour'] = colour
        self._mood[key + 'DMXcolours'] = colours
        self.setMood(self._mood)
        for row in selected:
            fixtures.item(row).setSelected(True)
        self.edited.emit()


###############################################################################
# Mood editor
###############################################################################
class MoodEditor(QWidget):
    """Edits one mood in place. `edited` after every user change;
    `textItemSelected(row)` when a text item is selected (or -1)."""

    edited = Signal()
    textItemSelected = Signal(int)

    def __init__(self, parent=None, values=None):
        super().__init__(parent)
        self._mood = None
        self._index = -1

        self.header = _heading('', self)

        # Properties and condition ------------------------------------------
        self.propertiesBox = QGroupBox('Mood', self)
        self.nameEdit = QLineEdit(self.propertiesBox)
        self.nameEdit.textEdited.connect(self._on_name)
        self.fieldCombo = _combo(core_moods.CONDITION_FIELDS, self.propertiesBox)
        self.operatorCombo = _combo(core_moods.OPERATORS, self.propertiesBox)
        self.valuesEdit = QLineEdit(self.propertiesBox)
        self.valuesEdit.setPlaceholderText('Vals, Vals Criollo')
        self.fieldCombo.activated.connect(lambda _i: self._write('Field1', self.fieldCombo.currentText()))
        self.operatorCombo.activated.connect(lambda _i: self._write('Field2', self.operatorCombo.currentText()))
        self.valuesEdit.textEdited.connect(lambda text: self._write('Field3', text))
        condition = QHBoxLayout()
        condition.addWidget(self.fieldCombo, 1)
        condition.addWidget(self.operatorCombo)
        condition.addWidget(self.valuesEdit, 2)
        self.stateCombo = _combo(core_moods.PLAY_STATES, self.propertiesBox)
        self.stateCombo.activated.connect(lambda _i: self._write('PlayState', self.stateCombo.currentText()))
        self.sentenceLabel = _hint('', self.propertiesBox)
        properties = QFormLayout(self.propertiesBox)
        properties.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        properties.addRow('Name', self.nameEdit)
        properties.addRow('When', condition)
        properties.addRow('Play state', self.stateCombo)
        properties.addRow('', self.sentenceLabel)

        timing_box = QGroupBox('Timing', self)
        self.timerSpin = QSpinBox(timing_box)
        self.timerSpin.setRange(0, 24 * 3600)
        self.timerSpin.setSuffix(' s')
        self.timerSpin.setSpecialValueText('Until the song changes')
        self.timerSpin.setKeyboardTracking(False)
        self.timerSpin.valueChanged.connect(lambda value: self._write('DisplayTimer', int(value)))
        timing = QFormLayout(timing_box)
        timing.addRow('Show for', self.timerSpin)
        timing.addRow('', _hint('After this time the display falls back to the Default mood. 0 keeps the mood.',
                                timing_box))

        # Background -----------------------------------------------------------
        background_box = QGroupBox('Background', self)
        self.backgroundPicker = BackgroundPicker(background_box, modes=bg.MOOD_MODES,
                                                 asset_type=core_moods.MOOD_ASSET_TYPE, writes_mode_key=True)
        self.backgroundPicker.edited.connect(self.edited.emit)
        QVBoxLayout(background_box).addWidget(self.backgroundPicker)

        # Text items -----------------------------------------------------------
        texts_box = QGroupBox('Text items', self)
        self.textModel = RecordListModel(
            self._display_items, [('Text item', lambda item, _row: core_moods.text_item_label(item))], self,
            tooltip=lambda item, _row: 'Template: ' + str(item.get('Field', '')))
        self.textModel.edited.connect(self._on_text_list_edited)
        self.textTable = ReorderTableView(texts_box)
        self.textTable.setModel(self.textModel)
        self.textTable.horizontalHeader().hide()
        fit_to_rows(self.textTable)
        self.textTable.selectionModel().currentRowChanged.connect(
            lambda current, _prev: self._select_text(current.row()))
        self.addTextButton = QPushButton('Add', texts_box)
        self.addTextButton.clicked.connect(self.addTextItem)
        self.deleteTextButton = QPushButton('Delete', texts_box)
        self.deleteTextButton.clicked.connect(self.onDeleteTextItem)
        text_buttons = QHBoxLayout()
        text_buttons.addWidget(self.addTextButton)
        text_buttons.addWidget(self.deleteTextButton)
        text_buttons.addStretch(1)
        text_buttons.addWidget(_hint('Click a text on the preview to select it; drag it to move it.', texts_box))
        self.textEditor = TextItemEditor(texts_box, values=values)
        self.textEditor.edited.connect(self._on_text_item_edited)
        texts = QVBoxLayout(texts_box)
        texts.addWidget(self.textTable)
        texts.addLayout(text_buttons)
        texts.addWidget(self.textEditor)

        # Lighting --------------------------------------------------------------
        lighting_box = QGroupBox('Lighting (DMX)', self)
        lighting = QVBoxLayout(lighting_box)
        self.lightingEditor = None
        if dmx_supported():
            self.lightingEditor = MoodLightingEditor(lighting_box)
            self.lightingEditor.edited.connect(self.edited.emit)
            lighting.addWidget(self.lightingEditor)
        else:
            lighting.addWidget(_hint('DMX is not available on this system.', lighting_box))

        layout = QVBoxLayout(self)
        layout.addWidget(self.header)
        layout.addWidget(self.propertiesBox)
        layout.addWidget(timing_box)
        layout.addWidget(background_box)
        layout.addWidget(texts_box)
        layout.addWidget(lighting_box)
        layout.addStretch(1)

    # ------------------------------------------------------------ API
    def mood(self):
        return self._mood

    def moodIndex(self):
        return self._index

    def _display_items(self):
        return self._mood.get('Display', []) if self._mood is not None else []

    def setMood(self, mood, index):
        """Show a mood (a live dict) without writing to it."""
        self._mood = mood
        self._index = index
        is_default = core_moods.is_default(mood, index)
        self.propertiesBox.setVisible(not is_default)
        with signals_blocked(self.nameEdit, self.fieldCombo, self.operatorCombo, self.valuesEdit, self.stateCombo,
                             self.timerSpin):
            self.nameEdit.setText(str(mood.get('Name', '')))
            _set_combo(self.fieldCombo, mood.get('Field1', '%Genre'))
            _set_combo(self.operatorCombo, mood.get('Field2', 'is'))
            self.valuesEdit.setText(str(mood.get('Field3', '')))
            _set_combo(self.stateCombo, mood.get('PlayState', 'Playing'))
            self.timerSpin.setValue(core_moods.display_timer(mood))
        self.backgroundPicker.setSettings(mood)
        self.textModel.reset()
        self.selectTextItem(-1)
        if self.lightingEditor is not None:
            self.lightingEditor.setMood(mood)
        self._refresh_header()

    def _refresh_header(self):
        if self._mood is None:
            return
        if core_moods.is_default(self._mood, self._index):
            self.header.setText('Default mood')
        else:
            self.header.setText('Mood: ' + (str(self._mood.get('Name', '')).strip() or 'New Mood'))
        self.sentenceLabel.setText(core_moods.describe_condition(self._mood))

    # ------------------------------------------------------------ edits
    def _write(self, key, value):
        if self._mood is None:
            return
        self._mood[key] = value
        self._refresh_header()
        self.edited.emit()

    def _on_name(self, text):
        if self._mood is None:
            return
        self._mood['Name'] = text
        self._mood['Type'] = 'Default' if text == core_moods.DEFAULT_MOOD_NAME else 'Mood'
        self._refresh_header()
        self.edited.emit()

    # ------------------------------------------------------------ text items
    def currentTextRow(self):
        return self.textTable.currentRow()

    def selectTextItem(self, row):
        self.textTable.selectRow(row)
        self._select_text(row)

    def _select_text(self, row):
        self.textEditor.setItem(self.textModel.record(row))
        self.deleteTextButton.setEnabled(self.textModel.record(row) is not None)
        self.textItemSelected.emit(row if self.textModel.record(row) is not None else -1)

    def _on_text_list_edited(self):
        self.textEditor.setItem(self.textModel.record(self.currentTextRow()))
        self.edited.emit()

    def _on_text_item_edited(self):
        self.textModel.refresh_row(self.currentTextRow())
        self.edited.emit()

    def addTextItem(self):
        if self._mood is None:
            return
        item = core_moods.new_text_item()
        item['HideControl'] = first_token(item['Field'])
        items = self._mood.setdefault('Display', [])
        self.textModel.beginResetModel()
        items.append(item)
        self.textModel.endResetModel()
        self.selectTextItem(len(items) - 1)
        self.edited.emit()

    def onDeleteTextItem(self):
        item = self.textModel.record(self.currentTextRow())
        if item is None:
            return
        answer = QMessageBox.question(self, 'Delete text item',
                                      "Delete '{0}'?".format(core_moods.text_item_label(item)),
                                      QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            self.deleteTextItem(self.currentTextRow())

    def deleteTextItem(self, row):
        items = self._display_items()
        if not 0 <= row < len(items):
            return
        self.textModel.beginResetModel()
        items.pop(row)
        self.textModel.endResetModel()
        self.selectTextItem(min(row, len(items) - 1))
        self.edited.emit()

    def moveTextItem(self, row, vertical, horizontal):
        """Position of text item `row` from a drag on the preview."""
        if row != self.currentTextRow():
            self.selectTextItem(row)
        self.textEditor.setPosition(vertical, horizontal)


###############################################################################
# Artist background editor
###############################################################################
class ArtistBackgroundEditor(QWidget):

    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mapping = None
        self.header = _heading('Artist background', self)

        box = QGroupBox('Mapping', self)
        self.nameEdit = QLineEdit(box)
        self.nameEdit.textEdited.connect(
            lambda text: self._write('Name', text.strip() or 'Artist background'))
        self.activeCheck = QCheckBox('Active', box)
        self.activeCheck.toggled.connect(lambda checked: self._write('Active', 'yes' if checked else 'no'))
        self.fieldCombo = _combo(core_moods.MAPPING_FIELDS, box)
        self.fieldCombo.activated.connect(lambda _i: self._write('Field', self.fieldCombo.currentText()))
        self.operatorCombo = _combo(core_moods.OPERATORS, box)
        self.operatorCombo.activated.connect(lambda _i: self._write('Operator', self.operatorCombo.currentText()))
        self.valueEdit = QLineEdit(box)
        self.valueEdit.setPlaceholderText('Carlos Di Sarli')
        self.valueEdit.textEdited.connect(lambda text: self._write('Value', text.strip()))
        condition = QHBoxLayout()
        condition.addWidget(self.fieldCombo, 1)
        condition.addWidget(self.operatorCombo)
        condition.addWidget(self.valueEdit, 2)
        self.modeCombo = _combo(core_moods.MAPPING_MODES, box)
        self.modeCombo.activated.connect(self._on_mode)
        self.opacitySlider = QSlider(Qt.Horizontal, box)
        self.opacitySlider.setRange(0, 100)
        self.opacityLabel = QLabel(box)
        self.opacityLabel.setMinimumWidth(48)
        self.opacitySlider.valueChanged.connect(self._on_opacity)
        opacity = QHBoxLayout()
        opacity.addWidget(self.opacitySlider, 1)
        opacity.addWidget(self.opacityLabel)
        form = QFormLayout(box)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        form.addRow('Name', self.nameEdit)
        form.addRow('', self.activeCheck)
        form.addRow('When', condition)
        form.addRow('Mode', self.modeCombo)
        form.addRow('Opacity', opacity)
        form.addRow('', _hint('Blend lays the image over the mood background; replace shows only the image; '
                              'off shows no artist image for these songs.', box))

        background_box = QGroupBox('Image', self)
        self.backgroundPicker = BackgroundPicker(background_box, modes=bg.ARTIST_MODES,
                                                 asset_type=core_moods.ARTIST_ASSET_TYPE, writes_mode_key=False)
        self.backgroundPicker.edited.connect(self.edited.emit)
        QVBoxLayout(background_box).addWidget(self.backgroundPicker)

        layout = QVBoxLayout(self)
        layout.addWidget(self.header)
        layout.addWidget(box)
        layout.addWidget(background_box)
        layout.addStretch(1)

    def mapping(self):
        return self._mapping

    def setMapping(self, mapping):
        self._mapping = mapping
        with signals_blocked(self.nameEdit, self.activeCheck, self.fieldCombo, self.operatorCombo, self.valueEdit,
                             self.modeCombo, self.opacitySlider):
            self.nameEdit.setText(str(mapping.get('Name', '')))
            self.activeCheck.setChecked(core_moods.is_active(mapping))
            _set_combo(self.fieldCombo, mapping.get('Field', '%AlbumArtist'))
            _set_combo(self.operatorCombo, mapping.get('Operator', 'is'))
            self.valueEdit.setText(str(mapping.get('Value', '')))
            _set_combo(self.modeCombo, mapping.get('Mode', 'blend'))
            try:
                self.opacitySlider.setValue(int(mapping.get('Opacity', 35)))
            except (TypeError, ValueError):
                self.opacitySlider.setValue(35)
        self._refresh_opacity()
        self.backgroundPicker.setSettings(mapping)

    def _refresh_opacity(self):
        self.opacityLabel.setText('{0} %'.format(self.opacitySlider.value()))
        blend = self.modeCombo.currentText() == 'blend'
        self.opacitySlider.setEnabled(blend)
        self.opacityLabel.setEnabled(blend)

    def _write(self, key, value):
        if self._mapping is None:
            return
        self._mapping[key] = value
        self.edited.emit()

    def _on_mode(self, _index):
        self._refresh_opacity()
        self._write('Mode', self.modeCombo.currentText())

    def _on_opacity(self, value):
        self._refresh_opacity()
        self._write('Opacity', int(value))


###############################################################################
# The page
###############################################################################
class MoodsPage(QWidget):

    title = 'Moods & Layout'

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        values = lambda: window.displayData.nowPlayingData.convDict

        self.tabs = CompactTabs(self)
        self.tabs.addTab(self._build_moods_tab(), 'Moods')
        self.tabs.addTab(self._build_artist_tab(), 'Artist backgrounds')
        self.tabs.currentChanged.connect(self._on_tab)

        self.moodEditor = MoodEditor(self, values=values)
        self.moodEditor.edited.connect(self._mood_edited)
        self.artistEditor = ArtistBackgroundEditor(self)
        self.artistEditor.edited.connect(self._artist_edited)
        placeholder = _hint('Select a mood or an artist background to edit it here.', self)
        placeholder.setAlignment(Qt.AlignCenter)
        self.editorStack = QStackedWidget(self)
        self.editorStack.addWidget(placeholder)
        self.editorStack.addWidget(self.moodEditor)
        self.editorStack.addWidget(self.artistEditor)
        # Stacks size to their current page only (not the largest one).
        self.editorStack.currentChanged.connect(lambda _i: _fit_current(self.editorStack))

        # One column: the lists are as tall as their rows, and the whole page
        # scrolls (the main window puts every page in a scroll area).
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabs)
        layout.addWidget(self.editorStack)
        layout.addStretch(1)
        _fit_current(self.editorStack)
        self.reloadFromSettings()

    # ------------------------------------------------------------ moods tab
    def _build_moods_tab(self):
        tab = QWidget(self)
        self.transitionCombo = _combo(core_moods.TRANSITIONS, tab)
        self.transitionCombo.activated.connect(self._on_transition)
        self.transitionSlider = QSlider(Qt.Horizontal, tab)
        self.transitionSlider.setRange(500, 5000)
        self.transitionSlider.setSingleStep(100)
        self.transitionSlider.setPageStep(500)
        self.transitionSlider.valueChanged.connect(self._on_transition_speed)
        self.transitionLabel = QLabel(tab)
        self.transitionLabel.setMinimumWidth(110)
        transition = QHBoxLayout()
        transition.addWidget(self.transitionCombo)
        transition.addWidget(self.transitionSlider, 1)
        transition.addWidget(self.transitionLabel)
        self.songTransitionCombo = _combo(beamSettings.SONG_TRANSITIONS, tab)
        self.songTransitionCombo.setToolTip(
            'Between two songs that keep the same mood (a tanda).\n'
            'Fade text: the text fades, the background stays as it is.\n'
            'Same as moods: use the mood transition above.')
        self.songTransitionCombo.activated.connect(self._on_song_transition)

        self.moodModel = RecordListModel(
            beamSettings.getMoods,
            [('Mood', lambda mood, row: 'Default (fallback)' if row == 0 else str(mood.get('Name', ''))),
             ('When', lambda mood, row: core_moods.describe_condition(mood))],
            self, locked_rows=lambda row: row == 0, move=core_moods.move_mood)
        self.moodModel.edited.connect(self._mood_list_edited)
        self.moodTable = ReorderTableView(tab)
        self.moodTable.setModel(self.moodModel)
        self.moodTable.setColumnWidth(0, 160)
        fit_to_rows(self.moodTable)
        self.moodTable.selectionModel().currentRowChanged.connect(
            lambda current, _prev: self._open_mood(current.row()))

        self.addMoodButton = QPushButton('Add', tab)
        self.addMoodButton.clicked.connect(self.addMood)
        self.deleteMoodButton = QPushButton('Delete', tab)
        self.deleteMoodButton.clicked.connect(self.onDeleteMood)
        buttons = QHBoxLayout()
        buttons.addWidget(self.addMoodButton)
        buttons.addWidget(self.deleteMoodButton)
        buttons.addStretch(1)

        layout = QVBoxLayout(tab)
        form = QFormLayout()
        form.addRow('Transition', transition)
        form.addRow('Between songs', self.songTransitionCombo)
        layout.addLayout(form)
        layout.addWidget(self.moodTable)
        layout.addWidget(_hint('When several moods match a song, the lowest one in the list wins. '
                               'Drag to reorder.', tab))
        layout.addLayout(buttons)
        return tab

    # ------------------------------------------------------------ artist tab
    def _build_artist_tab(self):
        tab = QWidget(self)
        self.artistEnable = QCheckBox('Enable artist backgrounds', tab)
        self.artistEnable.toggled.connect(lambda _c: self._artist_settings_edited())
        self.artistCoverArt = QCheckBox('Use cover art when no mapping matches', tab)
        self.artistCoverArt.toggled.connect(lambda _c: self._artist_settings_edited())
        self.artistMatchField = _combo(core_moods.MATCH_FIELDS, tab)
        self.artistMatchField.activated.connect(lambda _i: self._artist_settings_edited())
        self.artistFallbackField = _combo(core_moods.MATCH_FIELDS, tab)
        self.artistFallbackField.activated.connect(lambda _i: self._artist_settings_edited())
        self.artistDefaultMode = _combo(core_moods.MAPPING_MODES, tab)
        self.artistDefaultMode.activated.connect(lambda _i: self._artist_settings_edited())
        self.artistOpacity = QSlider(Qt.Horizontal, tab)
        self.artistOpacity.setRange(0, 100)
        self.artistOpacity.valueChanged.connect(lambda _v: self._artist_settings_edited())
        self.artistOpacityLabel = QLabel(tab)
        self.artistOpacityLabel.setMinimumWidth(48)
        opacity = QHBoxLayout()
        opacity.addWidget(self.artistOpacity, 1)
        opacity.addWidget(self.artistOpacityLabel)
        settings = QFormLayout()
        settings.addRow('', self.artistEnable)
        settings.addRow('', self.artistCoverArt)
        settings.addRow('Match field', self.artistMatchField)
        settings.addRow('Fallback field', self.artistFallbackField)
        settings.addRow('Default mode', self.artistDefaultMode)
        settings.addRow('Default opacity', opacity)

        self.artistModel = RecordListModel(
            beamSettings.getArtistBackgroundMappings,
            [('Artist background', lambda mapping, _row: core_moods.describe_artist_background(mapping))], self)
        self.artistModel.edited.connect(self._artist_list_edited)
        self.artistTable = ReorderTableView(tab)
        self.artistTable.setModel(self.artistModel)
        self.artistTable.horizontalHeader().hide()
        fit_to_rows(self.artistTable)
        self.artistTable.selectionModel().currentRowChanged.connect(
            lambda current, _prev: self._open_artist(current.row()))

        self.addArtistButton = QPushButton('Add', tab)
        self.addArtistButton.clicked.connect(self.addArtistBackground)
        self.deleteArtistButton = QPushButton('Delete', tab)
        self.deleteArtistButton.clicked.connect(self.onDeleteArtistBackground)
        buttons = QHBoxLayout()
        buttons.addWidget(self.addArtistButton)
        buttons.addWidget(self.deleteArtistButton)
        buttons.addStretch(1)

        layout = QVBoxLayout(tab)
        layout.addWidget(_hint('Artist backgrounds add an orchestra or artist image on top of the mood '
                               'background.', tab))
        layout.addLayout(settings)
        layout.addWidget(self.artistTable)
        layout.addLayout(buttons)
        return tab

    # ------------------------------------------------------------ loading
    def reloadFromSettings(self):
        """Settings were replaced (profile switch, revert): rebuild, write nothing."""
        mood_row = self.moodTable.currentRow()
        artist_row = self.artistTable.currentRow()
        with signals_blocked(self.transitionCombo, self.transitionSlider, self.songTransitionCombo):
            _set_combo(self.transitionCombo, beamSettings.getMoodTransition())
            _set_combo(self.songTransitionCombo, beamSettings.getSongTransition())
            try:
                self.transitionSlider.setValue(int(beamSettings.getMoodTransitionSpeed()))
            except (TypeError, ValueError):
                self.transitionSlider.setValue(1000)
        self._refresh_transition()
        artist = beamSettings.getArtistBackgrounds()
        with signals_blocked(self.artistEnable, self.artistCoverArt, self.artistMatchField, self.artistFallbackField,
                             self.artistDefaultMode, self.artistOpacity):
            self.artistEnable.setChecked(beamSettings.getArtistBackgroundsEnabled())
            self.artistCoverArt.setChecked(beamSettings.getArtistBackgroundsUseCoverArt())
            _set_combo(self.artistMatchField, artist.get('MatchField', '%AlbumArtist'))
            _set_combo(self.artistFallbackField, artist.get('FallbackField', '%Artist'))
            _set_combo(self.artistDefaultMode, artist.get('DefaultMode', 'blend'))
            try:
                self.artistOpacity.setValue(int(artist.get('DefaultOpacity', 35)))
            except (TypeError, ValueError):
                self.artistOpacity.setValue(35)
        self._refresh_artist_controls()

        self.moodModel.reset()
        self.artistModel.reset()
        if self.tabs.currentIndex() == 0:
            self.moodTable.selectRow(mood_row if self.moodModel.record(mood_row) is not None else -1)
            self._open_mood(self.moodTable.currentRow())
        else:
            self.artistTable.selectRow(artist_row if self.artistModel.record(artist_row) is not None else -1)
            self._open_artist(self.artistTable.currentRow())

    def _refresh_transition(self):
        self.transitionSlider.setEnabled(self.transitionCombo.currentText() != 'No transition')
        self.transitionLabel.setText(core_moods.transition_speed_label(self.transitionSlider.value()))

    def _refresh_artist_controls(self):
        self.artistOpacityLabel.setText('{0} %'.format(self.artistOpacity.value()))
        enabled = self.artistEnable.isChecked()
        for widget in (self.artistCoverArt, self.artistMatchField, self.artistFallbackField, self.artistDefaultMode,
                       self.artistOpacity, self.artistOpacityLabel):
            widget.setEnabled(enabled)

    # ------------------------------------------------------------ editors
    def _on_tab(self, index):
        if index == 0:
            self._open_mood(self.moodTable.currentRow())
        else:
            self._open_artist(self.artistTable.currentRow())

    def _open_mood(self, row):
        mood = self.moodModel.record(row)
        self.deleteMoodButton.setEnabled(mood is not None and row > 0)
        if mood is None:
            self.editorStack.setCurrentIndex(0)
            return
        if self.moodEditor.mood() is not mood or self.moodEditor.moodIndex() != row:
            self.moodEditor.setMood(mood, row)
        self.editorStack.setCurrentIndex(1)

    def _open_artist(self, row):
        mapping = self.artistModel.record(row)
        self.deleteArtistButton.setEnabled(mapping is not None)
        if mapping is None:
            self.editorStack.setCurrentIndex(0)
            return
        if self.artistEditor.mapping() is not mapping:
            self.artistEditor.setMapping(mapping)
        self.editorStack.setCurrentIndex(2)

    def editedMood(self):
        """The mood open in the editor (None when an artist background is)."""
        if self.editorStack.currentIndex() != 1:
            return None
        return self.moodEditor.mood()

    # ------------------------------------------------------------ edits
    def _apply(self):
        beamSettings.markDirty()
        self.window.applySettingsEdit()

    def _on_transition(self, _index):
        beamSettings.setMoodTransition(self.transitionCombo.currentText())
        self._refresh_transition()
        self._apply()

    def _on_song_transition(self, _index):
        beamSettings.setSongTransition(self.songTransitionCombo.currentText())
        self._apply()

    def _on_transition_speed(self, value):
        beamSettings.setMoodTransitionSpeed(int(value))
        self._refresh_transition()
        self._apply()

    def _mood_edited(self):
        self.moodModel.refresh_row(self.moodEditor.moodIndex())
        self._apply()

    def _mood_list_edited(self):
        # A check box changed or a mood moved: the open mood's row may differ.
        row = self.moodTable.currentRow()
        mood = self.moodModel.record(row)
        if mood is not None:
            self.moodEditor.setMood(mood, row)
        self._apply()

    def _artist_edited(self):
        rows = self.artistModel.records()
        mapping = self.artistEditor.mapping()
        for row, candidate in enumerate(rows):
            if candidate is mapping:
                self.artistModel.refresh_row(row)
        self._apply()

    def _artist_list_edited(self):
        mapping = self.artistModel.record(self.artistTable.currentRow())
        if mapping is not None:
            self.artistEditor.setMapping(mapping)
        self._apply()

    def _artist_settings_edited(self):
        artist = beamSettings.getArtistBackgrounds()
        artist['Enabled'] = 'True' if self.artistEnable.isChecked() else 'False'
        artist['UseCoverArt'] = 'True' if self.artistCoverArt.isChecked() else 'False'
        artist['MatchField'] = self.artistMatchField.currentText()
        artist['FallbackField'] = self.artistFallbackField.currentText()
        artist['DefaultMode'] = self.artistDefaultMode.currentText()
        artist['DefaultOpacity'] = int(self.artistOpacity.value())
        self._refresh_artist_controls()
        self._apply()

    # ------------------------------------------------------------ add / delete
    def addMood(self):
        moods = beamSettings.getMoods()
        self.tabs.setCurrentIndex(0)
        self.moodModel.beginResetModel()
        moods.append(core_moods.new_mood(moods))
        self.moodModel.endResetModel()
        self.moodTable.selectRow(len(moods) - 1)
        self._open_mood(len(moods) - 1)
        self._apply()

    def onDeleteMood(self):
        row = self.moodTable.currentRow()
        mood = self.moodModel.record(row)
        if mood is None or row == 0:
            return
        answer = QMessageBox.question(self, 'Delete mood', "Delete the mood '{0}'?".format(mood.get('Name', '')),
                                      QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            self.deleteMood(row)

    def deleteMood(self, row):
        moods = beamSettings.getMoods()
        if not 0 < row < len(moods):
            return
        self.moodModel.beginResetModel()
        moods.pop(row)
        self.moodModel.endResetModel()
        row = min(row, len(moods) - 1)
        self.moodTable.selectRow(row)
        self._open_mood(row)
        self._apply()

    def addArtistBackground(self):
        mappings = beamSettings.getArtistBackgroundMappings()
        self.tabs.setCurrentIndex(1)
        self.artistModel.beginResetModel()
        mappings.append(core_moods.new_artist_background())
        self.artistModel.endResetModel()
        self.artistTable.selectRow(len(mappings) - 1)
        self._open_artist(len(mappings) - 1)
        self._apply()

    def onDeleteArtistBackground(self):
        row = self.artistTable.currentRow()
        mapping = self.artistModel.record(row)
        if mapping is None:
            return
        answer = QMessageBox.question(self, 'Delete artist background',
                                      "Delete '{0}'?".format(mapping.get('Name', '')),
                                      QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            self.deleteArtistBackground(row)

    def deleteArtistBackground(self, row):
        mappings = beamSettings.getArtistBackgroundMappings()
        if not 0 <= row < len(mappings):
            return
        self.artistModel.beginResetModel()
        mappings.pop(row)
        self.artistModel.endResetModel()
        row = min(row, len(mappings) - 1)
        self.artistTable.selectRow(row)
        self._open_artist(row)
        self._apply()
