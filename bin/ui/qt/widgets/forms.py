#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Forms built from the settings schema (bin/core/settings_schema.py).
#
#   SchemaForm(access, fields)  one group box per schema section, one row per
#                               field, the editor chosen from the field kind.
#
# Rules the form enforces, so pages do not have to:
#   - Live fields are written as soon as the user edits them and the value
#     validates. An invalid value is shown on the field and never stored.
#   - reload() (a profile switch, a settings reload) fills the editors from
#     the settings without emitting any edit: editors only report user input,
#     and programmatic updates run with signals blocked.
#   - Staged fields (network display, Icecast listener) are held in their
#     StagedGroup. Their section shows "Unapplied changes" with Apply and
#     Revert; Apply runs the page's applier (the core listener transaction)
#     and the settings are written only when it succeeds.

import logging
from contextlib import contextmanager

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSizePolicy, QSlider, QSpinBox, QVBoxLayout, QWidget)

from bin.core import settings_schema as schema
from bin.ui.qt.widgets.pickers import PathPicker

ERROR_STYLE = 'color: #c0392b;'
HELP_STYLE = 'color: palette(mid);'
STATUS_STYLE = 'color: palette(mid);'
UNAPPLIED_STYLE = 'color: #b9770e; font-weight: bold;'


@contextmanager
def signals_blocked(*objects):
    """Programmatic updates inside this block emit no signals."""
    previous = [obj.blockSignals(True) for obj in objects]
    try:
        yield
    finally:
        for obj, was_blocked in zip(objects, previous):
            obj.blockSignals(was_blocked)


###############################################################################
# Editors: one per field kind. `edited` carries the UI value (bool, int, str
# or 'auto'); set_value() never emits it.
###############################################################################
class FieldEditor(QObject):

    edited = Signal(object)

    def __init__(self, f, widget):
        super().__init__(widget)
        self.field = f
        self.widget = widget

    def set_value(self, value):
        with signals_blocked(self.widget):
            self._set(value)

    def _set(self, value):
        raise NotImplementedError

    def set_choices(self, choices):
        pass


class _BoolEditor(FieldEditor):
    def __init__(self, f, parent):
        super().__init__(f, QCheckBox(f.label, parent))
        self.widget.toggled.connect(self.edited.emit)

    def _set(self, value):
        self.widget.setChecked(bool(value))


class _SpinEditor(FieldEditor):
    def __init__(self, f, parent):
        spin = QSpinBox(parent)
        spin.setRange(f.minimum if f.minimum is not None else -2 ** 31,
                      f.maximum if f.maximum is not None else 2 ** 31 - 1)
        if f.unit:
            spin.setSuffix(' ' + f.unit)
        spin.setKeyboardTracking(False)
        super().__init__(f, spin)
        spin.valueChanged.connect(self.edited.emit)

    def _set(self, value):
        self.widget.setValue(int(value))


class _PercentEditor(FieldEditor):
    """Shown 0-100 %, stored 0..maximum (e.g. an alpha of 0-255)."""

    def __init__(self, f, parent):
        spin = QSpinBox(parent)
        spin.setRange(0, 100)
        spin.setSuffix(' %')
        spin.setKeyboardTracking(False)
        super().__init__(f, spin)
        self._maximum = f.maximum or 100
        spin.valueChanged.connect(lambda percent: self.edited.emit(int(round(percent * self._maximum / 100.0))))

    def _set(self, value):
        self.widget.setValue(int(round(int(value) * 100.0 / self._maximum)))


def _format_number(value, unit):
    text = ('%.1f' % value).rstrip('0').rstrip('.') if isinstance(value, float) else str(value)
    return text + (' ' + unit if unit else '')


class _SliderEditor(FieldEditor):
    """Slider in steps of `step` stored units; shows value / scale with the unit."""

    def __init__(self, f, parent, auto=False):
        container = QWidget(parent)
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        super().__init__(f, container)

        self._scale = max(1, f.scale)
        self._step = self._scale // 2 if self._scale > 1 else 1
        minimum = f.minimum if f.minimum is not None else 0
        maximum = f.maximum if f.maximum is not None else 100

        self.autoCheck = None
        if auto:
            self.autoCheck = QCheckBox('Auto', container)
            self.autoCheck.toggled.connect(self._on_auto_toggled)
            layout.addWidget(self.autoCheck)

        self.slider = QSlider(Qt.Horizontal, container)
        self.slider.setRange(int(round(minimum / self._step)), int(round(maximum / self._step)))
        self.slider.valueChanged.connect(self._on_slider)
        layout.addWidget(self.slider, 1)

        self.valueLabel = QLabel(container)
        self.valueLabel.setMinimumWidth(64)
        layout.addWidget(self.valueLabel)

    def _stored_from_slider(self):
        return self.slider.value() * self._step

    def _update_label(self):
        if self.autoCheck is not None and self.autoCheck.isChecked():
            self.valueLabel.setText('Auto')
            return
        stored = self._stored_from_slider()
        shown = stored / float(self._scale) if self._scale > 1 else stored
        self.valueLabel.setText(_format_number(shown, self.field.unit))

    def _on_slider(self, _position):
        self._update_label()
        self.edited.emit(self._stored_from_slider())

    def _on_auto_toggled(self, checked):
        self.slider.setEnabled(not checked)
        self._update_label()
        self.edited.emit('auto' if checked else self._stored_from_slider())

    def set_value(self, value):
        widgets = [self.slider] + ([self.autoCheck] if self.autoCheck is not None else [])
        with signals_blocked(*widgets):
            is_auto = value == 'auto'
            if self.autoCheck is not None:
                self.autoCheck.setChecked(is_auto)
                self.slider.setEnabled(not is_auto)
            if not is_auto:
                self.slider.setValue(int(round(int(value) / float(self._step))))
            self._update_label()


class _LineEditor(FieldEditor):
    def __init__(self, f, parent):
        edit = QLineEdit(parent)
        if f.secret:
            edit.setEchoMode(QLineEdit.Password)
        super().__init__(f, edit)
        edit.textEdited.connect(self.edited.emit)

    def _set(self, value):
        if self.widget.text() != str(value):
            self.widget.setText(str(value))


class _PathEditor(FieldEditor):
    def __init__(self, f, parent):
        picker = PathPicker('folder' if f.widget == 'folder' else 'file', parent, editable=True,
                            caption=f.label)
        super().__init__(f, picker)
        picker.pathEdited.connect(self.edited.emit)

    def _set(self, value):
        self.widget.setPath(str(value))


class _ChoiceEditor(FieldEditor):
    def __init__(self, f, parent, settings):
        combo = QComboBox(parent)
        super().__init__(f, combo)
        self.set_choices(f.choice_list(settings))
        combo.activated.connect(lambda index: self.edited.emit(combo.itemText(index)))

    def set_choices(self, choices):
        with signals_blocked(self.widget):
            current = self.widget.currentText()
            self.widget.clear()
            self.widget.addItems([str(choice) for choice in choices])
            index = self.widget.findText(current)
            if index >= 0:
                self.widget.setCurrentIndex(index)

    def _set(self, value):
        value = str(value)
        index = self.widget.findText(value)
        if index < 0 and value:
            self.widget.addItem(value)
            index = self.widget.count() - 1
        self.widget.setCurrentIndex(index)


def make_editor(f, parent, settings=None):
    """FieldEditor for a schema field, or None for hidden fields."""
    if f.widget == 'hidden':
        return None
    if f.kind == schema.BOOL:
        return _BoolEditor(f, parent)
    if f.kind == schema.AUTO_INT:
        return _SliderEditor(f, parent, auto=True)
    if f.kind == schema.INT:
        if f.widget == 'slider':
            return _SliderEditor(f, parent)
        if f.widget == 'percent':
            return _PercentEditor(f, parent)
        return _SpinEditor(f, parent)
    if f.kind == schema.CHOICE:
        return _ChoiceEditor(f, parent, settings)
    if f.widget in ('file', 'folder'):
        return _PathEditor(f, parent)
    return _LineEditor(f, parent)


###############################################################################
# Rows and sections
###############################################################################
class _FieldRow:
    """Editor plus its error and help labels, in one QFormLayout row."""

    def __init__(self, f, editor, form_layout):
        self.field = f
        self.editor = editor

        self.container = QWidget()
        # Expanding, so QFormLayout gives the row (and its help text) the full width.
        self.container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(editor.widget)

        self.errorLabel = QLabel(self.container)
        self.errorLabel.setStyleSheet(ERROR_STYLE)
        self.errorLabel.setWordWrap(True)
        self.errorLabel.hide()
        layout.addWidget(self.errorLabel)

        if f.help:
            help_label = QLabel(f.help, self.container)
            help_label.setWordWrap(True)
            help_label.setStyleSheet(HELP_STYLE)
            layout.addWidget(help_label)
            editor.widget.setToolTip(f.help)

        label_text = '' if f.kind == schema.BOOL else f.label
        self.label = QLabel(label_text)
        self.label.setBuddy(editor.widget)
        form_layout.addRow(self.label, self.container)

    def set_error(self, message):
        self.errorLabel.setText(message or '')
        self.errorLabel.setVisible(bool(message))

    def set_visible(self, visible):
        self.label.setVisible(visible)
        self.container.setVisible(visible)


class _StagedBar(QWidget):
    """Live status, 'Unapplied changes', Apply and Revert for a staged group."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)

        buttons = QHBoxLayout()
        self.pendingLabel = QLabel('Unapplied changes', self)
        self.pendingLabel.setStyleSheet(UNAPPLIED_STYLE)
        buttons.addWidget(self.pendingLabel)
        buttons.addStretch(1)
        self.revertButton = QPushButton('Revert', self)
        self.applyButton = QPushButton('Apply', self)
        buttons.addWidget(self.revertButton)
        buttons.addWidget(self.applyButton)
        layout.addLayout(buttons)

        self.resultLabel = QLabel(self)
        self.resultLabel.setWordWrap(True)
        self.resultLabel.hide()
        layout.addWidget(self.resultLabel)

        self.statusLabel = QLabel(self)
        self.statusLabel.setStyleSheet(STATUS_STYLE)
        self.statusLabel.setWordWrap(True)
        layout.addWidget(self.statusLabel)

    def set_pending(self, pending, busy=False):
        self.pendingLabel.setText('Applying…' if busy else 'Unapplied changes')
        self.pendingLabel.setVisible(pending or busy)
        self.applyButton.setEnabled(pending and not busy)
        self.revertButton.setEnabled(pending and not busy)

    def set_result(self, ok, message):
        if not message:
            self.resultLabel.hide()
            return
        self.resultLabel.setStyleSheet('' if ok else ERROR_STYLE)
        self.resultLabel.setText(message)
        self.resultLabel.show()


class SchemaForm(QWidget):
    """A form for a list of schema fields.

    access     bin.core.settings_schema.SettingsAccess on the live settings
    fields     the schema Fields to show (hidden ones are skipped)
    appliers   {group: applier(values, done)} for staged groups. The applier
               runs the listener transaction (off the UI thread) and then
               calls done(ok, message) on the UI thread. The form commits the
               held values only when ok is True.
    statuses   {group: callable() -> str}, the group's live state
    on_changed called as on_changed(key, stored) after a live write or a
               successful Apply (for side effects such as the log level)
    editors    {key: factory(field, parent) -> FieldEditor} for fields that
               need a page-specific editor (e.g. the Now Playing source)
    """

    changed = Signal(str, object)

    def __init__(self, access, fields, parent=None, appliers=None, statuses=None, on_changed=None, editors=None):
        super().__init__(parent)
        custom_editors = dict(editors or {})
        self.access = access
        self._appliers = dict(appliers or {})
        self._statuses = dict(statuses or {})
        self._on_changed = on_changed
        self._rows = {}
        self._sections = []                # [(QGroupBox, [rows])]
        self.sectionBoxes = {}             # section name -> QGroupBox
        self.groups = {}                   # group id -> StagedGroup
        self._bars = {}                    # group id -> _StagedBar
        self._busy = set()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        by_section = []
        for f in fields:
            if f.widget == 'hidden':
                continue
            for name, members in by_section:
                if name == f.section:
                    members.append(f)
                    break
            else:
                by_section.append((f.section, [f]))

        for section, members in by_section:
            box = QGroupBox(section or '', self)
            box_layout = QVBoxLayout(box)
            form_layout = QFormLayout()
            form_layout.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
            box_layout.addLayout(form_layout)
            rows = []
            for f in members:
                factory = custom_editors.get(f.key)
                editor = factory(f, box) if factory is not None else make_editor(f, box, access.settings)
                row = _FieldRow(f, editor, form_layout)
                editor.edited.connect(lambda value, key=f.key: self._on_edited(key, value))
                self._rows[f.key] = row
                rows.append(row)
                if f.apply == schema.STAGED and f.group not in self.groups:
                    self.groups[f.group] = schema.StagedGroup(access, f.group)
                    bar = _StagedBar(box)
                    bar.applyButton.clicked.connect(lambda _=False, g=f.group: self.apply_group(g))
                    bar.revertButton.clicked.connect(lambda _=False, g=f.group: self.revert_group(g))
                    self._bars[f.group] = bar
                    box_layout.addWidget(bar)
            self._sections.append((box, rows))
            self.sectionBoxes[section] = box
            outer.addWidget(box)
        outer.addStretch(1)

        self.reload()

    # ------------------------------------------------------------------ API
    def editor(self, key):
        return self._rows[key].editor

    def row(self, key):
        return self._rows[key]

    def reload(self):
        """Fill every editor from the settings. Never writes anything."""
        for group in self.groups.values():
            group.load()
        for key, row in self._rows.items():
            f = row.field
            if f.kind == schema.CHOICE and callable(f.choices):
                row.editor.set_choices(f.choice_list(self.access.settings))
            value = self.groups[f.group].get(key) if f.apply == schema.STAGED else self.access.get(key)
            row.editor.set_value(value)
            row.set_error('')
        for group, bar in self._bars.items():
            bar.set_result(True, '')
        self._refresh_staged_bars()
        self.refresh_visibility()
        self.refresh_status()

    def refresh_visibility(self):
        config = self.access.config
        for box, rows in self._sections:
            any_visible = False
            for row in rows:
                visible = schema.is_visible(config, row.field)
                row.set_visible(visible)
                any_visible = any_visible or visible
            box.setVisible(any_visible)

    def refresh_status(self):
        for group, bar in self._bars.items():
            status = self._statuses.get(group)
            text = ''
            if callable(status):
                try:
                    text = status() or ''
                except Exception as e:
                    logging.error(e, exc_info=True)
            bar.statusLabel.setText(text)
            bar.statusLabel.setVisible(bool(text))

    def has_unapplied_changes(self, group=None):
        groups = [self.groups[group]] if group else self.groups.values()
        return any(g.has_changes() for g in groups)

    # ------------------------------------------------------------ editing
    def _on_edited(self, key, value):
        row = self._rows[key]
        f = row.field
        try:
            if f.apply == schema.STAGED:
                self.groups[f.group].set(key, value)
                row.set_error('')
                self._bars[f.group].set_result(True, '')
                self._refresh_staged_bars()
                return
            stored = self.access.set(key, value)
        except schema.ValidationError as error:
            row.set_error(str(error))
            if f.apply == schema.STAGED:
                self._refresh_staged_bars()
            return
        row.set_error('')
        self.refresh_visibility()
        self._notify(key, stored)

    def _notify(self, key, stored):
        if callable(self._on_changed):
            try:
                self._on_changed(key, stored)
            except Exception as e:
                logging.error(e, exc_info=True)
        self.changed.emit(key, stored)

    def _refresh_staged_bars(self):
        for group, bar in self._bars.items():
            has_errors = any(row.errorLabel.isVisible() for row in self._rows.values() if row.field.group == group)
            bar.set_pending(self.groups[group].has_changes() or has_errors, busy=group in self._busy)

    # --------------------------------------------------------- staged groups
    def revert_group(self, group):
        staged = self.groups[group]
        staged.revert()
        for key, row in self._rows.items():
            if row.field.group == group:
                row.editor.set_value(staged.get(key))
                row.set_error('')
        self._bars[group].set_result(True, '')
        self._refresh_staged_bars()

    def apply_group(self, group):
        if group in self._busy:
            return
        rows = [row for row in self._rows.values() if row.field.group == group]
        if any(row.errorLabel.isVisible() for row in rows):
            self._bars[group].set_result(False, 'Fix the highlighted fields first.')
            return
        applier = self._appliers.get(group)
        staged = self.groups[group]
        values = staged.values()
        if applier is None:
            staged.commit(values)
            self._after_apply(group, True, '')
            return

        self._busy.add(group)
        self._refresh_staged_bars()

        def done(ok, message):
            self._busy.discard(group)
            if ok:
                staged.commit(values)
                for f in staged.fields:
                    self._notify(f.key, schema.validate(f, values[f.key], self.access.settings))
            self._after_apply(group, ok, message)

        try:
            applier(values, done)
        except Exception as e:
            logging.error(e, exc_info=True)
            done(False, str(e))

    def _after_apply(self, group, ok, message):
        if ok:
            # Show what is stored now (the transaction may normalise values).
            staged = self.groups[group]
            for key, row in self._rows.items():
                if row.field.group == group:
                    row.editor.set_value(staged.get(key))
        self._bars[group].set_result(ok, message)
        self._refresh_staged_bars()
        self.refresh_visibility()
        self.refresh_status()
