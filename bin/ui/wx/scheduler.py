#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# wx implementation of bin.core.scheduler.Scheduler.

import logging

import wx

from bin.core.scheduler import Scheduler, Timer


class _WxTimer(wx.Timer, Timer):
    # Owner-less wx.Timer: wx calls Notify() directly, so no Bind/owner window
    # is needed and the timer can be created before any frame exists.

    def __init__(self, callback):
        wx.Timer.__init__(self)
        self._callback = callback

    def Notify(self):
        try:
            self._callback()
        except Exception as e:
            logging.error(e, exc_info=True)

    def start(self, interval_ms, one_shot=False):
        # wx.Timer.Start restarts a running timer. int() matters: PyInstaller
        # builds raised "argument 1 has unexpected type 'str'" for config values.
        wx.Timer.Start(self, max(1, int(interval_ms)), oneShot=bool(one_shot))

    def stop(self):
        wx.Timer.Stop(self)

    def is_running(self):
        return wx.Timer.IsRunning(self)


class WxScheduler(Scheduler):

    def __init__(self):
        self._timers = []

    def create_timer(self, callback):
        timer = _WxTimer(callback)
        self._timers.append(timer)
        return timer

    def call_on_ui_thread(self, callback, *args, **kwargs):
        wx.CallAfter(callback, *args, **kwargs)

    def stop_all(self):
        for timer in self._timers:
            try:
                timer.stop()
            except Exception:
                pass
