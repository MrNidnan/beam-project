#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Qt implementation of bin.core.scheduler.Scheduler.

import logging

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from bin.core.scheduler import Scheduler, Timer


class _QtTimer(Timer):

    def __init__(self, callback):
        self._callback = callback
        self._timer = QTimer()
        self._timer.timeout.connect(self._fire)

    def _fire(self):
        try:
            self._callback()
        except Exception as e:
            logging.error(e, exc_info=True)

    def start(self, interval_ms, one_shot=False):
        # QTimer.start restarts a running timer. int() guards config values
        # that arrive as strings.
        interval_ms = max(1, int(interval_ms))
        self._timer.setSingleShot(bool(one_shot))
        # Coarse timers may drift ~5%, enough to make 16 ms animation frames uneven.
        self._timer.setTimerType(Qt.PreciseTimer if interval_ms < 50 else Qt.CoarseTimer)
        self._timer.start(interval_ms)

    def stop(self):
        self._timer.stop()

    def is_running(self):
        return self._timer.isActive()


class _UiThreadInvoker(QObject):
    # Emitting from any thread queues the call to the thread this object
    # lives in (the UI thread, where the scheduler is created).
    invoke = Signal(object)

    def __init__(self):
        super().__init__()
        self.invoke.connect(self._run, Qt.QueuedConnection)

    def _run(self, call):
        try:
            call()
        except Exception as e:
            logging.error(e, exc_info=True)


class QtScheduler(Scheduler):
    """Create on the UI thread, after the QApplication."""

    # Fades repaint at ~60 fps: the Qt display composites with QPainter
    # opacity instead of rebuilding bitmaps, so frames are cheap. The timers
    # only run during a transition; an idle display does not repaint.
    animation_frame_ms = 16

    def __init__(self):
        self._timers = []
        self._invoker = _UiThreadInvoker()

    def create_timer(self, callback):
        timer = _QtTimer(callback)
        self._timers.append(timer)
        return timer

    def call_on_ui_thread(self, callback, *args, **kwargs):
        self._invoker.invoke.emit(lambda: callback(*args, **kwargs))

    def stop_all(self):
        for timer in self._timers:
            try:
                timer.stop()
            except Exception:
                pass
