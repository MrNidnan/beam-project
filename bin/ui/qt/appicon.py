#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Beam's icon in the taskbar / Dock.
#
# - Every window (the main window and the display window) and the Dock use the
#   application icon, so it is set on the QApplication, with every size we
#   ship so each place picks a sharp one. macOS gets the rounded .icns tile the
#   packaged app uses; unbundled (from source) the Dock otherwise shows Python.
# - Linux: X11 taskbars read the window icon, but Wayland compositors (GNOME,
#   KDE) never do: they look up a desktop entry whose name matches the
#   window's app id. Beam sets the app id to "beam" and keeps a hidden
#   (NoDisplay) ~/.local/share/applications/beam.desktop plus hicolor icons
#   up to date, so the dock/taskbar shows the Beam icon. Nothing is added to
#   the application menu.
# - Windows: the taskbar picks its icon by AppUserModelID, so Beam sets its own
#   ("BeamProject.Beam"); otherwise `python beam.py` shows the Python icon.

import logging
import os
import platform
import shlex
import sys

from PySide6.QtCore import QSize
from PySide6.QtGui import QGuiApplication, QIcon

from bin.beamutils import getBeamHomePath

APP_ID = 'beam'
SQUARE_SIZES = (16, 32, 64, 128, 256, 512)
_HEADLESS_PLATFORMS = ('offscreen', 'minimal', 'vnc')


def _icons_dir():
    return os.path.join(getBeamHomePath(), 'resources', 'icons')


def _square_icon_path(size):
    return os.path.join(_icons_dir(), 'icon_square', 'icon_square_{0}px.png'.format(size))


def app_icon():
    """The Beam icon with every shipped size (the .icns tile on macOS)."""
    if platform.system() == 'Darwin':
        icns = os.path.join(_icons_dir(), 'installer_icon', 'icon_MacOS.icns')
        if os.path.isfile(icns):
            icon = QIcon(icns)
            if not icon.isNull():
                return icon
    icon = QIcon()
    for size in SQUARE_SIZES:
        path = _square_icon_path(size)
        if os.path.isfile(path):
            icon.addFile(path, QSize(size, size))
    return icon


def install_app_icon(app):
    """Set the application icon and app id; on Linux also the desktop entry."""
    if platform.system() == 'Windows':
        set_windows_app_user_model_id()
    icon = app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    if platform.system() == 'Linux':
        # Wayland app id (and the X11 desktop-file hint) -> beam.desktop.
        QGuiApplication.setDesktopFileName(APP_ID)
        if QGuiApplication.platformName() not in _HEADLESS_PLATFORMS:
            try:
                ensure_linux_desktop_entry()
            except Exception as e:  # never stop Beam for an icon
                logging.warning("Beam: could not install the desktop entry for the taskbar icon: %s", e)
    return icon


###############################################################################
# Windows taskbar
###############################################################################

WINDOWS_APP_USER_MODEL_ID = 'BeamProject.Beam'


def set_windows_app_user_model_id():
    """Give the process its own AppUserModelID so the taskbar shows Beam.

    The Windows taskbar groups buttons, and picks their icon, by
    AppUserModelID. Without an explicit one, a Beam started as
    `python beam.py` inherits python.exe's id and shows the Python icon even
    though the window icon is set. Must run before the first window exists.
    """
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_USER_MODEL_ID)
    except Exception as e:  # never stop Beam for an icon
        logging.warning("Beam: could not set the Windows AppUserModelID for the taskbar icon: %s", e)


###############################################################################
# Linux desktop entry
###############################################################################
def _data_home():
    return os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')


def _exec_line():
    if getattr(sys, 'frozen', False):
        return shlex.quote(sys.executable)
    beam_py = os.path.join(getBeamHomePath(), 'beam.py')
    return '{0} {1}'.format(shlex.quote(sys.executable), shlex.quote(beam_py))


def desktop_entry_text():
    return '\n'.join([
        '[Desktop Entry]',
        'Type=Application',
        'Name=Beam',
        'Comment=Now-playing display for DJs',
        'Exec=' + _exec_line(),
        'Icon=' + APP_ID,
        'Terminal=false',
        'Categories=AudioVideo;Audio;',
        'StartupWMClass=Beam',
        # Only there so the taskbar/dock can match Beam's windows to an icon.
        'NoDisplay=true',
        '',
    ])


def _write_if_changed(path, data):
    mode = 'wb' if isinstance(data, bytes) else 'w'
    if os.path.isfile(path):
        with open(path, 'rb' if isinstance(data, bytes) else 'r') as handle:
            if handle.read() == data:
                return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as handle:
        handle.write(data)
    return True


def ensure_linux_desktop_entry(data_home=None):
    """Install/refresh beam.desktop and the hicolor icons. Returns True if anything changed."""
    data_home = data_home or _data_home()
    changed = False
    for size in SQUARE_SIZES:
        source = _square_icon_path(size)
        if not os.path.isfile(source):
            continue
        with open(source, 'rb') as handle:
            data = handle.read()
        target = os.path.join(data_home, 'icons', 'hicolor', '{0}x{0}'.format(size), 'apps', APP_ID + '.png')
        changed |= _write_if_changed(target, data)
    entry = os.path.join(data_home, 'applications', APP_ID + '.desktop')
    changed |= _write_if_changed(entry, desktop_entry_text())
    if changed:
        logging.info("Beam: desktop entry for the taskbar icon written to %s", entry)
    return changed
