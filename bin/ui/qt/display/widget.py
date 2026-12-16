#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Widgets that show the Beam display. Both paint the current RenderFrame with
# the same QtFrameRenderer:
#   OpenGLDisplayWidget  QOpenGLWidget, GPU-composited (default)
#   RasterDisplayWidget  plain QWidget, for machines without usable OpenGL
#                        (VMs, old drivers) and headless runs
# BEAM_QT_RENDERER=opengl|widget forces one; offscreen/minimal platforms, and
# X11 sessions without a usable GLX config, use the raster widget.
# BEAM_PAINT_STATS=1 logs paint times.

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPainter, QSurfaceFormat
from PySide6.QtWidgets import QWidget

from bin.ui.qt.display.renderer import PaintStats, QtFrameRenderer

RENDERER_ENV = 'BEAM_QT_RENDERER'
PAINT_STATS_ENV = 'BEAM_PAINT_STATS'
_HEADLESS_PLATFORMS = ('offscreen', 'minimal', 'vnc')


_opengl_probe_result = None


def opengl_available():
    """True when the display may use OpenGL; probed once.

    On X11, Qt aborts the whole process (qFatal "Could not initialize GLX")
    when it finds no usable GLX config or visual, for a QOpenGLWidget window
    and for a GLX context alike, so neither the try/except in
    create_display_widget nor a Qt-side probe can catch it. Ask GLX directly
    instead (bin/qtplatformcheck.py), which fails softly.
    """
    global _opengl_probe_result
    if _opengl_probe_result is None:
        _opengl_probe_result = True
        if QGuiApplication.platformName() == 'xcb':
            from bin import qtplatformcheck
            ok, reason = qtplatformcheck.xcb_opengl_usable()
            if not ok:
                logging.warning(
                    "OpenGL unavailable (%s), using the raster renderer. Set %s=opengl to force OpenGL.",
                    reason, RENDERER_ENV)
                _opengl_probe_result = False
    return _opengl_probe_result


def use_opengl():
    choice = str(os.environ.get(RENDERER_ENV, '') or '').strip().lower()
    if choice in ('widget', 'raster', 'software'):
        return False
    if choice in ('opengl', 'gl'):
        return True
    if QGuiApplication.platformName() in _HEADLESS_PLATFORMS:
        return False
    return opengl_available()


class _DisplayPainting:
    """Shared by both widget kinds; the host calls _paint_display()."""

    def _init_display(self, display_data, label):
        self.displayData = display_data
        self.renderer = QtFrameRenderer(display_data)
        self.lastFrame = None
        self._paint_stats = PaintStats(label) if os.environ.get(PAINT_STATS_ENV) else None
        self.setMinimumSize(160, 90)

    def _paint_display(self):
        start = PaintStats.now() if self._paint_stats else None
        painter = QPainter(self)
        try:
            self.lastFrame = self.renderer.paint(painter, self.width(), self.height(), self.devicePixelRatioF())
        except Exception as e:
            logging.error(e, exc_info=True)
        finally:
            painter.end()
        if start is not None:
            self._paint_stats.record(PaintStats.now() - start)

    def reloadFromSettings(self):
        self.renderer.reload_settings()
        self.update()


class RasterDisplayWidget(QWidget, _DisplayPainting):

    def __init__(self, display_data, parent=None, label='display'):
        QWidget.__init__(self, parent)
        self._init_display(display_data, label)
        # Every pixel is painted, so Qt need not clear the background first.
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

    def paintEvent(self, event):
        self._paint_display()


def _opengl_widget_class():
    from PySide6.QtOpenGLWidgets import QOpenGLWidget

    class OpenGLDisplayWidget(QOpenGLWidget, _DisplayPainting):

        def __init__(self, display_data, parent=None, label='display'):
            QOpenGLWidget.__init__(self, parent)
            surface_format = QSurfaceFormat.defaultFormat()
            surface_format.setSwapInterval(1)  # vsync: no tearing during fades
            self.setFormat(surface_format)
            self._init_display(display_data, label)

        def paintGL(self):
            self._paint_display()

    return OpenGLDisplayWidget


def create_display_widget(display_data, parent=None, label='display'):
    if use_opengl():
        try:
            return _opengl_widget_class()(display_data, parent, label)
        except Exception as e:
            logging.warning("OpenGL display unavailable, using the raster renderer: %s", e)
    return RasterDisplayWidget(display_data, parent, label)
