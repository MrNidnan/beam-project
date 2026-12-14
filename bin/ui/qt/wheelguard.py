#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# App-wide guard against changing values by scrolling past them.
#
# Settings pages scroll, so the mouse wheel is mostly used to move down the
# page. Qt's spin boxes, combo boxes and sliders take the wheel whenever the
# pointer is over them, so scrolling the page silently changed whatever value
# passed under the pointer (and stopped the page from scrolling).
#
# Rule: the wheel changes a value field only once the user has focused it
# (click, Tab or a shortcut; not the automatic focus a window gives its first
# field when it opens). Otherwise the wheel scrolls the enclosing
# scroll area instead. Fields also no longer take focus from the wheel alone,
# otherwise the first scroll would focus them and the problem would return.
#
# Installed once on the QApplication (bin/ui/qt/app.py), so it covers every
# window, dialog and page, including ones added later.

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (QAbstractScrollArea, QAbstractSlider, QAbstractSpinBox, QApplication, QComboBox,
                               QScrollBar)

# QDateTimeEdit, QTimeEdit and QDoubleSpinBox are QAbstractSpinBox subclasses;
# QSlider and QDial are QAbstractSlider subclasses.
GUARDED_TYPES = (QAbstractSpinBox, QComboBox, QAbstractSlider)


def _is_guarded(obj):
    # Scroll bars are sliders, but scrolling them is the whole point.
    return isinstance(obj, GUARDED_TYPES) and not isinstance(obj, QScrollBar)


def _scroll_area_of(widget):
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, QAbstractScrollArea):
            return parent
        parent = parent.parentWidget()
    return None


# Focus the user gave on purpose: it arms the wheel on that field.
USER_FOCUS_REASONS = (Qt.MouseFocusReason, Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
# Focus that comes and goes without the user choosing this field (switching
# windows, a combo popup opening/closing): keep the field's state as it was.
NEUTRAL_FOCUS_REASONS = (Qt.ActiveWindowFocusReason, Qt.PopupFocusReason)
ARMED_PROPERTY = '_beamWheelArmed'


def _is_inside(widget, ancestor):
    while widget is not None:
        if widget is ancestor:
            return True
        widget = widget.parentWidget()
    return False


def _wheel_allowed(widget):
    # hasFocus() alone is not enough: Qt focuses the first field of a window
    # or dialog when it opens, and the user never chose that field.
    return widget.hasFocus() and bool(widget.property(ARMED_PROPERTY))


class WheelGuard(QObject):
    """Application event filter; see the module comment."""

    def eventFilter(self, obj, event):
        etype = event.type()
        if etype == QEvent.Polish and _is_guarded(obj):
            # WheelFocus = StrongFocus + focus on wheel; drop only the wheel part.
            if obj.focusPolicy() == Qt.WheelFocus:
                obj.setFocusPolicy(Qt.StrongFocus)
        elif etype in (QEvent.FocusIn, QEvent.FocusOut) and _is_guarded(obj):
            # A combo box opening its list moves focus into its own popup
            # (with OtherFocusReason): that is not the user leaving the field.
            moving_inside = etype == QEvent.FocusOut and _is_inside(QApplication.focusWidget(), obj)
            if event.reason() not in NEUTRAL_FOCUS_REASONS and not moving_inside:
                obj.setProperty(ARMED_PROPERTY, etype == QEvent.FocusIn and event.reason() in USER_FOCUS_REASONS)
        elif etype == QEvent.Wheel and _is_guarded(obj) and not _wheel_allowed(obj):
            area = _scroll_area_of(obj)
            if area is not None:
                # The viewport's wheel handling scrolls the area's scroll bars.
                QApplication.sendEvent(area.viewport(), event)
            return True
        return super().eventFilter(obj, event)


def install_wheel_guard(app):
    """Install the guard on the application; call before creating windows."""
    guard = WheelGuard(app)
    app.installEventFilter(guard)
    return guard
