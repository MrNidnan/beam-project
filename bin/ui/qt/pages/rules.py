#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Rules page (docs/QT_MIGRATION_PLAN.md, Phase 6.3): the rules as a table
# (drag to reorder, check box to enable), an inline editor whose fields follow
# the rule type, and *Try on current song*, which shows the song's tags before
# and after the rules. Writes the same JSON as the wx rule editor
# (bin/core/rules.py).

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from bin.beamsettings import beamSettings
from bin.core import rules as core_rules
from bin.ui.qt.widgets.forms import signals_blocked
from bin.ui.qt.widgets.listmodels import RecordListModel, ReorderTableView

HELP_STYLE = 'color: palette(mid);'
ERROR_STYLE = 'color: #c0392b;'
CHANGED_COLOUR = QColor(255, 214, 102, 110)

TYPE_HELP = {
    'Copy': 'Copy one tag into another, e.g. the singer from the comment.',
    'Cortina': 'Mark songs as cortinas when a tag matches. Separate several values with commas.',
    'Ignore': 'Skip songs completely when a tag matches, e.g. silent tracks.',
    'Parse': 'Split a tag that holds two parts, e.g. "Artist - Title".',
    'Replace': 'Replace the whole tag when it contains some text.',
    'Cut / Trim': 'Cut everything from a symbol on, e.g. "(Remastered)" in titles.',
}


class RuleEditor(QWidget):
    """Edits one rule dict in place; `on_edited()` runs after each user edit."""

    def __init__(self, parent=None, on_edited=None):
        super().__init__(parent)
        self._rule = None
        self._on_edited = on_edited

        self.sentenceLabel = QLabel(self)
        font = self.sentenceLabel.font()
        font.setBold(True)
        self.sentenceLabel.setFont(font)
        self.sentenceLabel.setWordWrap(True)
        self.helpLabel = QLabel(self)
        self.helpLabel.setWordWrap(True)
        self.helpLabel.setStyleSheet(HELP_STYLE)
        self.errorLabel = QLabel(self)
        self.errorLabel.setStyleSheet(ERROR_STYLE)
        self.errorLabel.hide()

        self.typeCombo = self._combo(core_rules.RULE_TYPES)
        self.typeCombo.activated.connect(self._on_type)
        self.tagCombo = self._combo(core_rules.INPUT_FIELDS)
        self.outputCombo = self._combo(core_rules.OUTPUT_FIELDS)
        self.operatorCombo = self._combo(core_rules.OPERATORS)
        self.valuesEdit = QLineEdit(self)
        self.valuesEdit.setPlaceholderText('Value, or several separated by commas')
        self.separatorEdit = QLineEdit(self)
        self.part1Combo = self._combo(core_rules.OUTPUT_FIELDS)
        self.part2Combo = self._combo(core_rules.OUTPUT_FIELDS)
        self.searchEdit = QLineEdit(self)
        self.replacementEdit = QLineEdit(self)
        self.symbolEdit = QLineEdit(self)
        self.symbolEdit.setPlaceholderText('(')

        # (widget, key, label per type); a widget is shown for the types listed.
        self._rows = [
            (self.tagCombo, 'Field1', {'Copy': 'Copy tag', 'Cortina': 'When tag', 'Ignore': 'When tag',
                                       'Parse': 'Split tag', 'Replace': 'In tag', 'Cut / Trim': 'In tag'}),
            (self.outputCombo, 'Field2', {'Copy': 'Into tag'}),
            (self.operatorCombo, 'Field2', {'Cortina': 'Condition', 'Ignore': 'Condition'}),
            (self.valuesEdit, 'Field3', {'Cortina': 'Value(s)', 'Ignore': 'Value(s)'}),
            (self.separatorEdit, 'Field2', {'Parse': 'At the text'}),
            (self.part1Combo, 'Field3', {'Parse': 'First part into'}),
            (self.part2Combo, 'Field4', {'Parse': 'Second part into'}),
            (self.searchEdit, 'Field3', {'Replace': 'When it contains'}),
            (self.replacementEdit, 'Field2', {'Replace': 'Replace it with'}),
            (self.symbolEdit, 'Field2', {'Cut / Trim': 'Cut from'}),
        ]
        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.form.addRow('Rule type', self.typeCombo)
        self._labels = {}
        for widget, key, _labels in self._rows:
            label = QLabel(self)
            self._labels[widget] = label
            self.form.addRow(label, widget)
            if isinstance(widget, QComboBox):
                widget.activated.connect(lambda _index, w=widget, k=key: self._on_field(w, k))
            else:
                widget.textEdited.connect(lambda _text, w=widget, k=key: self._on_field(w, k))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.sentenceLabel)
        layout.addWidget(self.helpLabel)
        layout.addLayout(self.form)
        layout.addWidget(self.errorLabel)
        layout.addStretch(1)
        self.setRule(None)

    def _combo(self, items):
        combo = QComboBox(self)
        combo.addItems(list(items))
        return combo

    # ------------------------------------------------------------ API
    def rule(self):
        return self._rule

    def setRule(self, rule):
        """Show `rule` (a live dict) without writing anything."""
        self._rule = rule
        self.setEnabled(rule is not None)
        self._load()

    def _widgets(self):
        return [self.typeCombo] + [widget for widget, _key, _labels in self._rows]

    def _load(self):
        rule = self._rule or {}
        kind = rule.get('Type', 'Copy')
        with signals_blocked(*self._widgets()):
            _set_combo(self.typeCombo, kind)
            for widget, key, labels in self._rows:
                visible = kind in labels
                widget.setVisible(visible)
                self._labels[widget].setVisible(visible)
                self._labels[widget].setText(labels.get(kind, ''))
                if not visible:
                    continue
                value = str(rule.get(key, ''))
                if isinstance(widget, QComboBox):
                    _set_combo(widget, value)
                elif widget.text() != value:
                    widget.setText(value)
        self._refresh_text()

    def _refresh_text(self):
        rule = self._rule
        if rule is None:
            self.sentenceLabel.setText('Select a rule to edit it, or add one.')
            self.helpLabel.setText('')
            self.errorLabel.hide()
            return
        self.sentenceLabel.setText(core_rules.describe(rule))
        self.helpLabel.setText(TYPE_HELP.get(rule.get('Type'), ''))
        problem = core_rules.validate(rule)
        self.errorLabel.setText(problem)
        self.errorLabel.setVisible(bool(problem))

    # ------------------------------------------------------------ edits
    def _on_type(self, index):
        if self._rule is None:
            return
        changed = core_rules.change_type(self._rule, self.typeCombo.itemText(index))
        # Keep the dict's identity: the rules list holds this object.
        self._rule.clear()
        self._rule.update(changed)
        self._load()
        self._edited()

    def _on_field(self, widget, key):
        if self._rule is None:
            return
        value = widget.currentText() if isinstance(widget, QComboBox) else widget.text()
        if widget is self.symbolEdit:
            value = value.strip() or '('
        self._rule[key] = value
        self._refresh_text()
        self._edited()

    def _edited(self):
        if callable(self._on_edited):
            self._on_edited()


class TryPanel(QGroupBox):
    """The current song's tags before and after the rules."""

    def __init__(self, song_source, parent=None):
        super().__init__('Try on current song', parent)
        self._song_source = song_source
        self.songLabel = QLabel(self)
        self.songLabel.setWordWrap(True)
        self.songLabel.setStyleSheet(HELP_STYLE)
        self.table = QTableWidget(len(core_rules.SONG_FIELDS), 3, self)
        self.table.setHorizontalHeaderLabels(['Tag', 'Before', 'After'])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(self.table.fontMetrics().height() + 8)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.refreshButton = QPushButton('Refresh', self)
        top = QHBoxLayout()
        top.addWidget(self.songLabel, 1)
        top.addWidget(self.refreshButton)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.table, 1)

    def refresh(self, rules):
        song = None
        try:
            song = self._song_source()
        except Exception:
            song = None
        before, after = core_rules.try_rules(song, rules)
        if song is None:
            self.songLabel.setText('No song is playing; showing an empty song.')
        else:
            self.songLabel.setText('Tags as read from the player, then with the active rules applied.')
        bold = QFont(self.table.font())
        bold.setBold(True)
        for row, name in enumerate(core_rules.SONG_FIELDS):
            changed = before[name] != after[name]
            items = (QTableWidgetItem(name), QTableWidgetItem(before[name]), QTableWidgetItem(after[name]))
            for column, item in enumerate(items):
                if changed:
                    item.setBackground(CHANGED_COLOUR)
                    if column == 2:
                        item.setFont(bold)
                self.table.setItem(row, column, item)
        self.table.resizeColumnToContents(0)
        return before, after


class RulesPage(QWidget):

    title = 'Rules'

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window

        intro = QLabel('Rules correct or rewrite tags before they are shown: copy a tag, mark cortinas, split '
                       'or replace tags, ignore songs or cut titles. Later rules see the result of earlier ones; '
                       'drag to reorder.', self)
        intro.setWordWrap(True)
        intro.setStyleSheet(HELP_STYLE)

        self.model = RecordListModel(beamSettings.getRules, [('Rule', lambda rule, _row: core_rules.describe(rule))],
                                     self)
        self.model.edited.connect(self._list_edited)
        self.table = ReorderTableView(self)
        self.table.setModel(self.model)
        self.table.horizontalHeader().hide()
        self.table.selectionModel().currentRowChanged.connect(lambda current, _prev: self._select(current.row()))

        self.addButton = QPushButton('Add', self)
        self.addButton.clicked.connect(self.addRule)
        self.deleteButton = QPushButton('Delete', self)
        self.deleteButton.clicked.connect(self.onDelete)
        buttons = QHBoxLayout()
        buttons.addWidget(self.addButton)
        buttons.addWidget(self.deleteButton)
        buttons.addStretch(1)

        left = QWidget(self)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.table, 1)
        left_layout.addLayout(buttons)

        editor_box = QGroupBox('Rule', self)
        self.editor = RuleEditor(editor_box, on_edited=self._rule_edited)
        editor_layout = QVBoxLayout(editor_box)
        editor_layout.addWidget(self.editor)

        self.tryPanel = TryPanel(self._current_song, self)
        self.tryPanel.refreshButton.clicked.connect(self.refreshTry)

        right = QWidget(self)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(editor_box)
        right_layout.addWidget(self.tryPanel, 1)

        splitter = QSplitter(Qt.Vertical, self)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([220, 520])

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(splitter, 1)

        self._update_buttons()

    # ------------------------------------------------------------ helpers
    def _current_song(self):
        playlist = self.window.displayData.nowPlayingData.rawPlaylist
        return playlist[0] if playlist else None

    def currentRow(self):
        return self.table.currentRow()

    def _select(self, row):
        self.editor.setRule(self.model.record(row))
        self._update_buttons()

    def _update_buttons(self):
        self.deleteButton.setEnabled(self.model.record(self.currentRow()) is not None)

    def _apply(self):
        beamSettings.markDirty()
        self.window.applySettingsEdit()
        self.refreshTry()

    def _list_edited(self):
        self.editor.setRule(self.model.record(self.currentRow()))
        self._apply()

    def _rule_edited(self):
        self.model.refresh_row(self.currentRow())
        self._apply()

    def refreshTry(self):
        return self.tryPanel.refresh(beamSettings.getRules())

    # ------------------------------------------------------------ actions
    def addRule(self, rule=None):
        rules = beamSettings.getRules()
        self.model.beginResetModel()
        rules.append(rule if rule is not None else core_rules.new_rule())
        self.model.endResetModel()
        self.table.selectRow(len(rules) - 1)
        self._select(len(rules) - 1)
        self._apply()

    def onDelete(self):
        rule = self.model.record(self.currentRow())
        if rule is None:
            return
        answer = QMessageBox.question(self, 'Delete rule', "Delete the rule '{0}'?".format(core_rules.describe(rule)),
                                      QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            self.deleteRule(self.currentRow())

    def deleteRule(self, row):
        rules = beamSettings.getRules()
        if not 0 <= row < len(rules):
            return
        self.model.beginResetModel()
        rules.pop(row)
        self.model.endResetModel()
        row = min(row, len(rules) - 1)
        self.table.selectRow(row)
        self._select(row)
        self._apply()

    def reloadFromSettings(self):
        row = self.currentRow()
        self.model.reset()
        if self.model.record(row) is None:
            row = -1
        self.table.selectRow(row)
        self._select(row)
        self.refreshTry()


def _set_combo(combo, value):
    index = combo.findText(value)
    if index < 0 and value:
        combo.addItem(value)
        index = combo.count() - 1
    combo.setCurrentIndex(max(0, index))
