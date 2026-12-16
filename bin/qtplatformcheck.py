#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Linux pre-flight check for the Qt UI, run before QApplication is created.
#
# PySide6 bundles Qt but not the X11 libraries its xcb platform plugin links
# against. When one is missing (most often libxcb-cursor0, required since Qt
# 6.5), Qt prints "Could not load the Qt platform plugin" to stderr and aborts
# the process: nothing reaches beamlog.txt and, started from a file manager,
# Beam silently does not open. This module finds the missing libraries first,
# so Beam can log them, fall back to the wx UI or tell the user what to install.
#
# xcb_opengl_usable() does the same for OpenGL: Qt also aborts ("Could not
# initialize GLX") when the X server offers no usable GLX config, for example
# when the Mesa driver cannot load inside the packaged build. The Qt display
# then uses its raster renderer instead (bin/ui/qt/display/widget.py).
#
# Toolkit-free: it never imports wx or PySide6 (scripts/smoke_core_no_toolkit.py).

import ctypes
import logging
import os
import shutil
import subprocess
import sys

# Libraries the Qt xcb platform plugin (and QtGui) load at startup that a
# desktop install may lack, with the Debian/Ubuntu package that provides each.
# Keep in sync with .github/actions/build-qt/action.yml.
QT_XCB_LIBRARIES = (
    ('libxcb-cursor.so.0', 'libxcb-cursor0'),
    ('libxkbcommon.so.0', 'libxkbcommon0'),
    ('libxkbcommon-x11.so.0', 'libxkbcommon-x11-0'),
    ('libxcb-icccm.so.4', 'libxcb-icccm4'),
    ('libxcb-image.so.0', 'libxcb-image0'),
    ('libxcb-keysyms.so.1', 'libxcb-keysyms1'),
    ('libxcb-randr.so.0', 'libxcb-randr0'),
    ('libxcb-render-util.so.0', 'libxcb-render-util0'),
    ('libxcb-shape.so.0', 'libxcb-shape0'),
    ('libxcb-xkb.so.1', 'libxcb-xkb1'),
    ('libEGL.so.1', 'libegl1'),
    ('libGL.so.1', 'libgl1'),
    ('libfontconfig.so.1', 'libfontconfig1'),
)

SKIP_ENV = 'BEAM_SKIP_QT_CHECK'
TROUBLESHOOTING_URL = 'https://mrnidnan.github.io/beam-project/troubleshooting'


def _default_loader(soname):
    ctypes.CDLL(soname)


def xcb_expected(env=None, system=None):
    """True when Qt will start on the xcb (X11) platform plugin."""
    env = os.environ if env is None else env
    system = sys.platform if system is None else system
    if not system.startswith('linux'):
        return False
    if str(env.get(SKIP_ENV, '') or '').strip() not in ('', '0'):
        return False
    platform = str(env.get('QT_QPA_PLATFORM', '') or '').strip().lower()
    if platform:
        # Explicit choice: only xcb (optionally with ";fallback" or ":args").
        return platform.split(';')[0].split(':')[0] == 'xcb'
    if not env.get('DISPLAY'):
        return False
    # A Wayland session starts the wayland plugin first; do not second-guess it.
    if env.get('WAYLAND_DISPLAY') and str(env.get('XDG_SESSION_TYPE', '')).lower() == 'wayland':
        return False
    return True


def missing_libraries(loader=None):
    """Return [(soname, package)] for each library that cannot be loaded."""
    loader = _default_loader if loader is None else loader
    missing = []
    for soname, package in QT_XCB_LIBRARIES:
        try:
            loader(soname)
        except OSError:
            missing.append((soname, package))
    return missing


def install_command(missing):
    return 'sudo apt install ' + ' '.join(package for _, package in missing)


def missing_message(missing):
    names = ', '.join(soname for soname, _ in missing)
    return (
        "Beam cannot start its interface: these system libraries are missing:\n"
        "%s\n\n"
        "On Ubuntu, Debian, Linux Mint and similar, install them with:\n"
        "%s\n\n"
        "Then start Beam again. See %s#linux-beam-does-not-start"
        % (names, install_command(missing), TROUBLESHOOTING_URL)
    )


def check():
    """Return the missing libraries, or [] when Qt is expected to start."""
    if not xcb_expected():
        return []
    return missing_libraries()


# GLX tokens (GL/glx.h).
_GLX_RED_SIZE = 8
_GLX_GREEN_SIZE = 9
_GLX_BLUE_SIZE = 10
_GLX_DRAWABLE_TYPE = 0x8010
_GLX_RENDER_TYPE = 0x8011
_GLX_WINDOW_BIT = 0x1
_GLX_RGBA_BIT = 0x1


def xcb_opengl_usable(env=None):
    """Return (ok, reason): can Qt's xcb plugin get an OpenGL window via GLX?

    Asks GLX for an RGBA window config the way Qt does, through libX11 and
    libGL with ctypes, so a broken setup returns False instead of aborting.
    Errors in the probe itself count as usable: Qt decides then, as before.
    """
    env = os.environ if env is None else env
    integration = str(env.get('QT_XCB_GL_INTEGRATION', '') or '').strip().lower()
    if integration == 'none':
        return False, 'QT_XCB_GL_INTEGRATION=none'
    if integration and integration != 'xcb_glx':
        return True, ''  # EGL: not what this probe checks
    try:
        x11 = ctypes.CDLL('libX11.so.6')
    except OSError as error:
        return True, 'probe skipped: %s' % error
    try:
        gl = ctypes.CDLL('libGL.so.1')
    except OSError as error:
        return False, 'libGL.so.1 cannot be loaded: %s' % error
    try:
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XDefaultScreen.argtypes = [ctypes.c_void_p]
        x11.XFree.argtypes = [ctypes.c_void_p]
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        gl.glXQueryExtension.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
                                         ctypes.POINTER(ctypes.c_int)]
        gl.glXChooseFBConfig.restype = ctypes.c_void_p
        gl.glXChooseFBConfig.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                         ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
    except AttributeError as error:
        return False, 'GLX entry points missing: %s' % error

    display = x11.XOpenDisplay(None)
    if not display:
        return True, 'probe skipped: cannot open the X display'
    try:
        error_base, event_base = ctypes.c_int(), ctypes.c_int()
        if not gl.glXQueryExtension(display, ctypes.byref(error_base), ctypes.byref(event_base)):
            return False, 'the X server has no GLX extension'
        attributes = (ctypes.c_int * 11)(
            _GLX_DRAWABLE_TYPE, _GLX_WINDOW_BIT,
            _GLX_RENDER_TYPE, _GLX_RGBA_BIT,
            _GLX_RED_SIZE, 1, _GLX_GREEN_SIZE, 1, _GLX_BLUE_SIZE, 1,
            0)
        count = ctypes.c_int(0)
        configs = gl.glXChooseFBConfig(display, x11.XDefaultScreen(display), attributes, ctypes.byref(count))
        if configs:
            x11.XFree(configs)
        if not configs or count.value <= 0:
            return False, 'no GLX framebuffer config for an RGBA window'
        return True, ''
    finally:
        x11.XCloseDisplay(display)


def _host_env():
    # A PyInstaller one-file build points LD_LIBRARY_PATH at its bundle; give
    # the dialog tools the user's own environment so they load system libs.
    env = dict(os.environ)
    if getattr(sys, 'frozen', False):
        original = env.pop('LD_LIBRARY_PATH_ORIG', None)
        if original is not None:
            env['LD_LIBRARY_PATH'] = original
        else:
            env.pop('LD_LIBRARY_PATH', None)
    return env


def show_error(title, text):
    """Show text in a desktop dialog without Qt; return True if one was shown."""
    print(text, file=sys.stderr)
    candidates = (
        ('zenity', ['zenity', '--error', '--no-wrap', '--title', title, '--text', text]),
        ('kdialog', ['kdialog', '--title', title, '--error', text]),
        ('yad', ['yad', '--error', '--title', title, '--text', text, '--button=OK:0']),
        ('xmessage', ['xmessage', '-center', text]),
        ('notify-send', ['notify-send', '-u', 'critical', title, text]),
    )
    env = _host_env()
    for tool, command in candidates:
        if not shutil.which(tool, path=env.get('PATH')):
            continue
        try:
            subprocess.run(command, env=env, check=False, timeout=600,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            return True
        except (OSError, subprocess.SubprocessError) as error:
            logging.debug("Beam: %s failed: %s", tool, error)
    return False
