#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# A table model over a list of settings dicts (rules, moods, text items,
# artist-background mappings), and a view that reorders it by drag and drop.
#
#   RecordListModel   column 0 has the 'Active' check box; the columns show
#                     text produced by the page. Edits go straight into the
#                     live dicts; `edited` reports every user change.
#   ReorderTableView  drag a row to move it. The move is done by the model
#                     (RecordListModel.move_row), so the dicts keep their
#                     identity and nothing is copied or re-created.
#
# The model reads the list through a callable on every access, because a
# settings reload (profile switch, revert) replaces the lists.

import shiboken6
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView


class RecordListModel(QAbstractTableModel):
    """records: callable() -> the live list of dicts.
    columns: [(header, callable(record, row) -> str)].
    checkable: column 0 toggles record['Active'] between 'yes' and 'no'.
    locked_rows: callable(row) -> True for rows that cannot move or be unchecked
                 (the Default mood).
    move: callable(list, source, target) -> new index; defaults to a plain move.
    """

    edited = Signal()          # a check box changed or a row moved (user action)
    rowMoved = Signal(int, int)

    def __init__(self, records, columns, parent=None, checkable=True, locked_rows=None, move=None,
                 tooltip=None):
        super().__init__(parent)
        self._records = records
        self._columns = list(columns)
        self._checkable = checkable
        self._locked = locked_rows or (lambda row: False)
        self._move = move
        self._tooltip = tooltip

    # ------------------------------------------------------------ access
    def records(self):
        return self._records() or []

    def record(self, row):
        records = self.records()
        return records[row] if 0 <= row < len(records) else None

    def reset(self):
        self.beginResetModel()
        self.endResetModel()

    def refresh_row(self, row):
        if 0 <= row < self.rowCount():
            self.dataChanged.emit(self.index(row, 0), self.index(row, self.columnCount() - 1))

    def refresh_all(self):
        if self.rowCount():
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1))

    # ------------------------------------------------------------ Qt model API
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.records())

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal and 0 <= section < len(self._columns):
            return self._columns[section][0]
        return None

    def data(self, index, role=Qt.DisplayRole):
        record = self.record(index.row()) if index.isValid() else None
        if record is None:
            return None
        if role == Qt.DisplayRole:
            return self._columns[index.column()][1](record, index.row())
        if role == Qt.CheckStateRole and self._checkable and index.column() == 0:
            return Qt.Checked if str(record.get('Active', 'yes')).lower() == 'yes' else Qt.Unchecked
        if role == Qt.ToolTipRole and callable(self._tooltip):
            return self._tooltip(record, index.row())
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemIsDropEnabled
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        locked = self._locked(index.row())
        if not locked:
            flags |= Qt.ItemIsDragEnabled
        if self._checkable and index.column() == 0 and not locked:
            flags |= Qt.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.CheckStateRole or not index.isValid() or index.column() != 0 or self._locked(index.row()):
            return False
        record = self.record(index.row())
        if record is None:
            return False
        checked = Qt.CheckState(value) == Qt.Checked if not isinstance(value, bool) else value
        record['Active'] = 'yes' if checked else 'no'
        self.refresh_row(index.row())
        self.edited.emit()
        return True

    def supportedDropActions(self):
        return Qt.MoveAction

    def supportedDragActions(self):
        return Qt.MoveAction

    # ------------------------------------------------------------ moving
    def move_row(self, source, target):
        """Move row `source` so it ends at index `target`. Returns the new row."""
        records = self.records()
        if not (0 <= source < len(records)) or self._locked(source):
            return source
        target = max(0, min(int(target), len(records) - 1))
        while self._locked(target) and target != source:
            target += 1 if target < source else -1
        if target == source:
            return source
        self.beginResetModel()
        try:
            if callable(self._move):
                target = self._move(records, source, target)
            else:
                records.insert(target, records.pop(source))
        finally:
            self.endResetModel()
        self.rowMoved.emit(source, target)
        self.edited.emit()
        return target


class ReorderTableView(QTableView):
    """Rows of a RecordListModel, reordered by dragging."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDropIndicatorShown(True)
        self.setDragDropOverwriteMode(False)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(self.fontMetrics().height() + 10)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)

    def currentRow(self):
        index = self.currentIndex()
        return index.row() if index.isValid() else -1

    def selectRow(self, row):
        model = self.model()
        if model is not None and 0 <= row < model.rowCount():
            self.setCurrentIndex(model.index(row, 0))
            super().selectRow(row)
        else:
            self.clearSelection()
            self.setCurrentIndex(QModelIndex())

    def drop_target_row(self, position):
        """Row a drop at `position` (viewport coordinates) lands on."""
        index = self.indexAt(position)
        model = self.model()
        if not index.isValid():
            return model.rowCount() - 1
        rect = self.visualRect(index)
        row = index.row()
        if position.y() > rect.center().y():
            row += 1
        return row

    def dropEvent(self, event):
        model = self.model()
        if event.source() is not self or not isinstance(model, RecordListModel):
            event.ignore()
            return
        source = self.currentRow()
        target = self.drop_target_row(event.position().toPoint())
        if source < 0:
            event.ignore()
            return
        if target > source:
            target -= 1
        new_row = model.move_row(source, target)
        self.selectRow(new_row)
        # The model already moved the row; tell the drag it was not a move,
        # so the view does not remove the source row afterwards.
        event.setDropAction(Qt.CopyAction)
        event.accept()


###############################################################################
# Lists and tables as tall as their rows
###############################################################################
def _row_height(view):
    if isinstance(view, QTableView):
        return view.verticalHeader().defaultSectionSize()
    model = view.model()
    if model is not None and model.rowCount() > 0:
        height = view.sizeHintForRow(0)
        if height > 0:
            return height
    return view.fontMetrics().height() + 6


def _header_height(view):
    if isinstance(view, QTableView) and not view.horizontalHeader().isHidden():
        return view.horizontalHeader().sizeHint().height()
    return 0


def fit_to_rows(view, extra=1, min_rows=1):
    """Make an item view exactly as tall as its rows plus `extra` empty rows.

    The page scrolls instead of the list, and the empty row leaves room for
    the next Add, so the new row shows without scrolling. Updates on every
    insert, removal and reset. Returns the update function.
    """
    view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    view.setSizeAdjustPolicy(QAbstractItemView.AdjustIgnored)

    def update(*_args):
        # QListWidget / QTableWidget models outlive their view by a moment
        # and report a reset while being destroyed.
        if not shiboken6.isValid(view):
            return
        model = view.model()
        rows = model.rowCount() if model is not None else 0
        height = (_header_height(view) + _row_height(view) * (max(rows, min_rows) + extra)
                  + 2 * view.frameWidth())
        scroll_bar = view.horizontalScrollBar()
        if view.horizontalScrollBarPolicy() != Qt.ScrollBarAlwaysOff and scroll_bar.maximum() > 0:
            height += scroll_bar.sizeHint().height()
        view.setFixedHeight(height)

    def connect(model):
        if model is None:
            return
        for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.layoutChanged):
            signal.connect(update)

    connect(view.model())
    view._fitToRows = update
    update()
    return update
