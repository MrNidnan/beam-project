#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Windows: keep a full-screen OpenGL display window presenting new frames.
#
# A borderless window that covers a whole monitor lets Windows switch it to
# full-screen presentation (DWM bypass). With OpenGL, on some drivers (seen on
# Intel Iris Xe over USB-C) the window then stops showing new frames: Beam
# keeps painting, the preview keeps changing, but the projector stays on the
# old song or the cortina until the window is hidden and shown again.
#
# Qt documents the workaround ("Fullscreen OpenGL Based Windows" in Qt for
# Windows - Specific Issues): give the window a 1-pixel border while it is
# full screen (QWindowsWindow::setHasBorderInFullScreen). PySide6 does not
# expose that call. The Windows platform plugin reads the same setting from
# the QWindow property below, but only when it creates the native window, so
# the property is set before that happens. Qt then adds and removes the
# border itself on every full-screen change. No effect on macOS or Linux.

import sys

HAS_BORDER_IN_FULL_SCREEN_PROPERTY = '_q_has_border_in_fullscreen'

_GWL_STYLE = -16
_WS_BORDER = 0x00800000


def applies():
    """True where the workaround is needed: a real Windows display."""
    if sys.platform != 'win32':
        return False
    from PySide6.QtGui import QGuiApplication
    return QGuiApplication.platformName() == 'windows'


def request_border_in_full_screen(widget):
    """Make a not-yet-shown top-level widget keep a 1-pixel border in full
    screen (Windows only). Call it before the widget is first shown.
    Returns True if the request was made."""
    if not applies() or widget.isVisible():
        return False
    widget.winId()  # creates the QWindow (and its native window)
    window_handle = widget.windowHandle()
    if window_handle is None:
        return False
    window_handle.setProperty(HAS_BORDER_IN_FULL_SCREEN_PROPERTY, True)
    # Drop the native window; showing the widget creates it again, and the
    # platform plugin reads the property then.
    window_handle.destroy()
    return True


def has_border(widget):
    """WS_BORDER on the native window (for tests; Windows only)."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32')
    get_style = getattr(user32, 'GetWindowLongPtrW', None) or user32.GetWindowLongW
    get_style.argtypes = [wintypes.HWND, ctypes.c_int]
    get_style.restype = ctypes.c_ssize_t
    return bool(int(get_style(int(widget.winId()), _GWL_STYLE)) & _WS_BORDER)
