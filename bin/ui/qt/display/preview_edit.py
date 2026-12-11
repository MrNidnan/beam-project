#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Click a text on the preview to select it in the mood editor, drag it to move
# it. Active only while the Moods & Layout page edits the mood the preview
# shows (the preview always shows the live display, so the text indexes of its
# frame are the indexes of that mood's 'Display' list).

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QCursor

from bin.core.layout_edit import dragged_position, text_item_at


class PreviewTextDragger(QObject):
    """target: callable() -> (mood, mood_editor) when editing is possible, else None."""

    def __init__(self, preview, display_data, target, parent=None):
        super().__init__(parent or preview)
        self.preview = preview
        self.displayData = display_data
        self._target = target
        self._drag = None
        preview.setMouseTracking(True)
        preview.installEventFilter(self)

    def _editable(self):
        target = self._target()
        if target is None:
            return None
        mood, editor = target
        if mood is None or getattr(self.displayData, 'currentDisplaySettings', None) is not mood.get('Display'):
            return None
        return mood, editor

    def hit(self, x, y):
        if self._editable() is None:
            return None
        return text_item_at(self.preview.lastFrame, self.preview.renderer.measure, x, y)

    # ------------------------------------------------------------ actions
    def press(self, x, y):
        target = self._editable()
        index = self.hit(x, y)
        if target is None or index is None:
            return False
        mood, editor = target
        items = mood.get('Display', [])
        if not 0 <= index < len(items):
            return False
        editor.selectTextItem(index)
        self._drag = {'index': index, 'x': x, 'y': y, 'position': list(items[index].get('Position', [50, 50])),
                      'alignment': items[index].get('Alignment', 'Center'), 'editor': editor}
        return True

    def move(self, x, y):
        drag = self._drag
        if drag is None:
            return False
        position = dragged_position(drag['position'], drag['alignment'], x - drag['x'], y - drag['y'],
                                    self.preview.width(), self.preview.height())
        drag['editor'].moveTextItem(drag['index'], position[0], position[1])
        return True

    def release(self):
        dragging = self._drag is not None
        self._drag = None
        return dragging

    # ------------------------------------------------------------ events
    def eventFilter(self, watched, event):
        if watched is not self.preview:
            return False
        kind = event.type()
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            point = event.position()
            return self.press(point.x(), point.y())
        if kind == QEvent.MouseMove:
            point = event.position()
            if self._drag is not None:
                return self.move(point.x(), point.y())
            hovering = self.hit(point.x(), point.y()) is not None
            self.preview.setCursor(QCursor(Qt.OpenHandCursor if hovering else Qt.ArrowCursor))
            return False
        if kind == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            return self.release()
        return False
