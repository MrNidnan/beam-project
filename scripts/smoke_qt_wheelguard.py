#!/usr/bin/env python
#
# Check the app-wide wheel guard (bin/ui/qt/wheelguard.py) headless:
# - over an unfocused spin box / combo box / slider, the wheel leaves the value
#   alone, does not focus the field, and scrolls the page instead;
# - a field focused automatically when its window opens is still guarded;
# - once the user focused the field (click or Tab), the wheel changes it;
# - scroll bars still scroll.

import os
import sys
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules['wx'] = None

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QApplication, QComboBox, QScrollArea, QSlider, QSpinBox, QVBoxLayout,  # noqa: E402
                               QWidget)

from bin.ui.qt.wheelguard import install_wheel_guard  # noqa: E402

failures = []


def check(condition, message):
    print(('ok    ' if condition else 'FAIL  ') + message)
    if not condition:
        failures.append(message)


def wheel(widget, steps=-1):
    """Deliver a wheel event (one notch down for -1) the way Qt does."""
    pos = QPointF(widget.rect().center())
    event = QWheelEvent(pos, QPointF(widget.mapToGlobal(pos.toPoint())), QPoint(),
                        QPoint(0, 120 * steps), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)


app = QApplication([])
install_wheel_guard(app)

area = QScrollArea()
page = QWidget()
layout = QVBoxLayout(page)
spin = QSpinBox()
spin.setRange(0, 100)
spin.setValue(50)
combo = QComboBox()
combo.addItems(['a', 'b', 'c'])
editable = QComboBox()
editable.setEditable(True)
editable.addItems(['a', 'b', 'c'])
slider = QSlider(Qt.Horizontal)
slider.setRange(0, 100)
slider.setValue(50)
for widget in (spin, combo, editable, slider):
    layout.addWidget(widget)
layout.addSpacing(3000)  # tall page, so the area can scroll
area.setWidget(page)
area.resize(300, 200)
area.show()
app.processEvents()

scrollbar = area.verticalScrollBar()
check(spin.hasFocus(), 'the first field gets focus automatically when the window opens')
before = spin.value()
wheel(spin)
app.processEvents()
check(spin.value() == before, 'auto-focused first field: the wheel keeps the value')
scrollbar.setValue(0)
area.setFocus()
app.processEvents()

for name, widget, value in (('spin box', spin, spin.value),
                            ('combo box', combo, combo.currentIndex),
                            ('editable combo box', editable, editable.currentIndex),
                            ('slider', slider, slider.value)):
    check(widget.focusPolicy() != Qt.WheelFocus, name + ': the wheel alone does not focus it')
    before, scrolled_before = value(), scrollbar.value()
    wheel(widget)
    app.processEvents()
    check(value() == before, name + ': unfocused, the wheel keeps the value')
    check(not widget.hasFocus(), name + ': unfocused, the wheel does not focus it')
    check(scrollbar.value() > scrolled_before, name + ': unfocused, the wheel scrolls the page')

    scrollbar.setValue(0)
    widget.setFocus(Qt.OtherFocusReason)
    app.processEvents()
    before = value()
    wheel(widget)
    app.processEvents()
    check(value() == before, name + ': focused by code, the wheel keeps the value')

    area.setFocus()
    if name == 'slider':
        widget.setFocus(Qt.TabFocusReason)  # a click on a slider would move it
    else:
        QTest.mouseClick(widget, Qt.LeftButton, Qt.NoModifier, widget.rect().center() - QPoint(20, 0))
    app.processEvents()
    if isinstance(widget, QComboBox) and widget.view().isVisible():
        # Clicking a non-editable combo opens its list; close it as a user
        # picking an item would (focus returns to the combo).
        widget.hidePopup()
        app.processEvents()
    check(widget.hasFocus(), name + ': focused by the user')
    before = value()
    wheel(widget)
    app.processEvents()
    check(value() != before, name + ': focused by the user, the wheel changes the value')
    scrollbar.setValue(0)
    area.setFocus()
    app.processEvents()

before = scrollbar.value()
wheel(scrollbar)
app.processEvents()
check(scrollbar.value() > before, 'scroll bar: the wheel still scrolls')

if failures:
    print('\n%d check(s) failed' % len(failures))
    sys.exit(1)
print('\nall checks passed')
