#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Small shared input widgets for the Qt settings pages.
#
# Convention for every widget here: setters called from code never emit the
# "edited" signal; only user interaction does. Pages can then reload a form
# from the settings without writing anything back (the Qt form of the wx
# _suspendFieldEvents guard).

import os

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QFontMetrics, QImageReader, QPixmap
from PySide6.QtWidgets import (QColorDialog, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSizePolicy, QWidget)

from bin.core.colors import format_rgba, parse_rgba


###############################################################################
# Elided label
###############################################################################
class ElidedLabel(QLabel):
    """A one-line label that elides (middle by default) instead of growing."""

    def __init__(self, text='', parent=None, mode=Qt.ElideMiddle):
        super().__init__(parent)
        self._full_text = ''
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)
        self.setText(text)

    def setText(self, text):
        self._full_text = str(text or '')
        self.setToolTip(self._full_text)
        self._update_elided()

    def text(self):
        return self._full_text

    def fullText(self):
        return self._full_text

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided()

    def _update_elided(self):
        metrics = QFontMetrics(self.font())
        width = max(0, self.width() - 2)
        super().setText(metrics.elidedText(self._full_text, self._mode, width))

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        return QSize(40, hint.height())


###############################################################################
# File / folder picker
###############################################################################
class PathPicker(QWidget):
    """A path with a Browse button.

    mode: 'file' or 'folder'. editable=True shows a line edit the user can
    type into; editable=False shows an elided label (the path is only chosen
    with Browse). pathEdited(str) is emitted for user changes only.
    """

    pathEdited = Signal(str)

    def __init__(self, mode='file', parent=None, editable=True, caption='', file_filter='',
                 placeholder='', clearable=False):
        super().__init__(parent)
        self._mode = mode
        self._caption = caption or ('Choose folder' if mode == 'folder' else 'Choose file')
        self._filter = file_filter
        self._path = ''

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        if editable:
            self.edit = QLineEdit(self)
            self.edit.setPlaceholderText(placeholder)
            self.edit.textEdited.connect(self._on_text_edited)
            layout.addWidget(self.edit, 1)
            self.label = None
        else:
            self.edit = None
            self.label = ElidedLabel(placeholder, self)
            layout.addWidget(self.label, 1)
            self._placeholder = placeholder

        self.browseButton = QPushButton('Browse…', self)
        self.browseButton.clicked.connect(self.browse)
        layout.addWidget(self.browseButton)

        self.clearButton = None
        if clearable:
            self.clearButton = QPushButton('Clear', self)
            self.clearButton.clicked.connect(self._on_clear)
            layout.addWidget(self.clearButton)

    def path(self):
        return self._path

    def setPath(self, path):
        self._path = str(path or '')
        if self.edit is not None:
            if self.edit.text() != self._path:
                self.edit.setText(self._path)
        else:
            self.label.setText(self._path or self._placeholder)

    def _start_directory(self):
        path = self._path
        if not path:
            return ''
        if self._mode == 'folder' or os.path.isdir(path):
            return path
        return path if os.path.isfile(path) else os.path.dirname(path)

    def browse(self):
        if self._mode == 'folder':
            chosen = QFileDialog.getExistingDirectory(self, self._caption, self._start_directory())
        else:
            chosen, _ = QFileDialog.getOpenFileName(self, self._caption, self._start_directory(), self._filter)
        if chosen:
            chosen = os.path.normpath(chosen)
            self.setPath(chosen)
            self.pathEdited.emit(chosen)

    def _on_text_edited(self, text):
        self._path = text
        self.pathEdited.emit(text)

    def _on_clear(self):
        self.setPath('')
        self.pathEdited.emit('')


###############################################################################
# Colour button
###############################################################################
class ColourButton(QPushButton):
    """A button showing a colour swatch; clicking opens QColorDialog.

    colourEdited(QColor) is emitted when the user picks a colour.
    """

    colourEdited = Signal(QColor)

    def __init__(self, colour=None, parent=None, alpha=False, title='Choose colour'):
        super().__init__(parent)
        self._alpha = alpha
        self._title = title
        self._colour = QColor(colour) if colour is not None else QColor(0, 0, 0)
        self.setMinimumWidth(64)
        self.clicked.connect(self._choose)
        self._update_swatch()

    def colour(self):
        return QColor(self._colour)

    def setColour(self, colour):
        self._colour = QColor(colour)
        self._update_swatch()

    # Stored formats --------------------------------------------------------
    def rgbaText(self):
        """'(r, g, b, a)' as layout items store FontColor."""
        c = self._colour
        return format_rgba((c.red(), c.green(), c.blue(), c.alpha()))

    def setRgbaText(self, text):
        self.setColour(QColor(*parse_rgba(text)))

    def _choose(self):
        options = QColorDialog.ShowAlphaChannel if self._alpha else QColorDialog.ColorDialogOption(0)
        chosen = QColorDialog.getColor(self._colour, self, self._title, options)
        if chosen.isValid():
            self.setColour(chosen)
            self.colourEdited.emit(QColor(chosen))

    def _update_swatch(self):
        c = self._colour
        border = '#888' if c.lightness() > 200 else '#444'
        self.setStyleSheet(
            'QPushButton {{ background-color: rgba({0}, {1}, {2}, {3}); border: 1px solid {4};'
            ' border-radius: 3px; min-height: 20px; }}'.format(c.red(), c.green(), c.blue(), c.alpha(), border))
        self.setToolTip('#%02X%02X%02X' % (c.red(), c.green(), c.blue()))
        self.setAccessibleName('Colour ' + self.toolTip())


###############################################################################
# Font picker
###############################################################################
DEFAULT_FONT_LABEL = 'Default (serif)'


class FontPicker(QComboBox):
    """Font family chooser with an explicit default entry.

    The default entry stands for an empty Font setting, which the renderers
    draw with a serif font. fontEdited(str) emits '' for the default entry.
    """

    fontEdited = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(False)
        self.addItem(DEFAULT_FONT_LABEL, '')
        for family in sorted(set(QFontDatabase.families()), key=str.lower):
            self.addItem(family, family)
        self.setMaxVisibleItems(20)
        self.activated.connect(self._on_activated)

    def family(self):
        return self.currentData() or ''

    def setFamily(self, family):
        family = str(family or '')
        index = self.findData(family)
        if index < 0 and family:
            # A font that is not installed here: keep it, so a reload does not
            # silently replace the stored value.
            self.addItem(family + ' (not installed)', family)
            index = self.count() - 1
        self.setCurrentIndex(max(0, index))

    def _on_activated(self, index):
        self.fontEdited.emit(self.itemData(index) or '')


###############################################################################
# Image preview
###############################################################################
class ImagePreviewLabel(QLabel):
    """Shows an image file scaled to fit (keeping its aspect), or a placeholder."""

    def __init__(self, parent=None, placeholder='No image', minimum=QSize(160, 90)):
        super().__init__(parent)
        self._path = ''
        self._source = QPixmap()
        self._placeholder = placeholder
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(minimum)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFrameShape(QLabel.StyledPanel)
        self.setText(placeholder)

    def path(self):
        return self._path

    def setPath(self, path):
        path = str(path or '')
        if path == self._path and (not path or not self._source.isNull()):
            return
        self._path = path
        self._source = QPixmap()
        if path and os.path.isfile(path):
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            # Decode at most a little larger than the preview needs.
            size = reader.size()
            limit = QSize(1280, 1280)
            if size.isValid() and (size.width() > limit.width() or size.height() > limit.height()):
                reader.setScaledSize(size.scaled(limit, Qt.KeepAspectRatio))
            image = reader.read()
            if not image.isNull():
                self._source = QPixmap.fromImage(image)
        self._rescale()

    def setColour(self, colour):
        """Show a solid colour instead of an image."""
        self._path = ''
        self._source = QPixmap()
        c = QColor(colour)
        self.clear()
        self.setStyleSheet('background-color: rgb({0}, {1}, {2});'.format(c.red(), c.green(), c.blue()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()

    def _rescale(self):
        if self._source.isNull():
            self.setStyleSheet('')
            self.setPixmap(QPixmap())
            self.setText(self._placeholder)
            return
        self.setStyleSheet('')
        ratio = self.devicePixelRatioF()
        target = self.contentsRect().size() * ratio
        scaled = self._source.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        scaled.setDevicePixelRatio(ratio)
        self.setPixmap(scaled)
