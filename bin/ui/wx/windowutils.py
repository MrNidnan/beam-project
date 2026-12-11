#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# wx window/control helpers (moved from bin/beamutils.py so the core stays
# toolkit-free).

import sys

import wx


def keepWindowOnScreen(window):
    # Clamp a top-level window's position to the visible area of its display
    # so the title bar and bottom buttons stay reachable.
    display_index = wx.Display.GetFromWindow(window)
    if display_index == wx.NOT_FOUND:
        display_index = 0
    display_area = wx.Display(display_index).GetClientArea()

    width, height = window.GetSize()
    x, y = window.GetPosition()
    x = max(display_area.GetLeft(), min(x, display_area.GetRight() - width + 1))
    y = max(display_area.GetTop(), min(y, display_area.GetBottom() - height + 1))
    window.SetPosition(wx.Point(x, y))


def normalizeMacControlHeight(control, default_width=-1):
    if sys.platform != 'darwin':
        return control

    best_size = control.GetBestSize()
    width = control.GetSize().GetWidth()
    if width <= 0:
        width = default_width if default_width > 0 else best_size.GetWidth()

    height = max(24, min(best_size.GetHeight(), 27))
    control.SetMinSize((width, height))
    if width > 0:
        control.SetInitialSize((width, height))
    else:
        control.SetInitialSize((-1, height))

    return control
