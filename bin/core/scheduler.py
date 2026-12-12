#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Toolkit-neutral timer / UI-thread scheduling.
#
# Core code (display data, transitions, background rotation) needs timers and
# a way to hand results from worker threads back to the UI thread, but must
# not import a GUI toolkit. It talks to a Scheduler instead; each UI provides
# an implementation (bin/ui/wx/scheduler.py today, a QTimer-based one later).

import logging
import threading
import time


class Timer:
    """A restartable timer created by Scheduler.create_timer().

    The callback runs on the UI thread with no arguments. start() on a running
    timer restarts it with the new interval.
    """

    def start(self, interval_ms, one_shot=False):
        raise NotImplementedError

    def stop(self):
        raise NotImplementedError

    def is_running(self):
        raise NotImplementedError


class Scheduler:
    """What core code may ask of the UI event loop."""

    # Interval of animation timers (display fades). 33 ms (~30 fps) suits the
    # wx renderer, which rebuilds bitmaps per frame; a UI that composites on
    # the GPU can lower it.
    animation_frame_ms = 33

    def monotonic_ms(self):
        """A clock for animations, in ms. Fades follow it rather than counting
        timer ticks, so a fade lasts its configured time even when frames are
        late (vsync waits, a busy machine)."""
        return time.monotonic() * 1000.0

    def create_timer(self, callback):
        """Return a stopped Timer that calls callback() on the UI thread."""
        raise NotImplementedError

    def call_on_ui_thread(self, callback, *args, **kwargs):
        """Queue callback(*args, **kwargs) to run on the UI thread. Thread-safe."""
        raise NotImplementedError

    def call_later(self, delay_ms, callback):
        """Run callback() once on the UI thread after delay_ms. Returns the Timer."""
        timer = self.create_timer(callback)
        timer.start(delay_ms, one_shot=True)
        return timer

    def repeat(self, interval_ms, callback):
        """Run callback() on the UI thread every interval_ms. Returns the Timer."""
        timer = self.create_timer(callback)
        timer.start(interval_ms)
        return timer

    def run_in_worker(self, work, on_done=None):
        """Run work() on a daemon thread, then on_done() on the UI thread.

        Replaces wx.lib.delayedresult.startWorker. Exceptions raised by work()
        are logged and on_done() still runs, as before. Daemon threads keep a
        player read that hangs from blocking application exit.
        """
        def runner():
            try:
                work()
            except Exception as e:
                logging.error(e, exc_info=True)
            if on_done is not None:
                self.call_on_ui_thread(on_done)

        thread = threading.Thread(target=runner, name='beam-worker', daemon=True)
        thread.start()
        return thread


class ManualTimer(Timer):
    def __init__(self, scheduler, callback):
        self._scheduler = scheduler
        self._callback = callback
        self.interval_ms = None
        self.one_shot = False
        self.due_at_ms = None

    def start(self, interval_ms, one_shot=False):
        self.interval_ms = max(0, int(interval_ms))
        self.one_shot = bool(one_shot)
        self.due_at_ms = self._scheduler.now_ms + self.interval_ms

    def stop(self):
        self.due_at_ms = None

    def is_running(self):
        return self.due_at_ms is not None

    def _fire(self):
        if self.one_shot:
            self.due_at_ms = None
        else:
            self.due_at_ms += max(1, self.interval_ms)
        self._callback()


class ManualScheduler(Scheduler):
    """Deterministic scheduler for headless tests.

    Nothing runs until the test calls advance() (timers) or run_pending()
    (queued UI-thread calls). run_in_worker() runs the work synchronously.
    """

    def __init__(self):
        self.now_ms = 0
        self._timers = []
        self._pending = []
        self._lock = threading.Lock()

    def monotonic_ms(self):
        return float(self.now_ms)

    def create_timer(self, callback):
        timer = ManualTimer(self, callback)
        self._timers.append(timer)
        return timer

    def call_on_ui_thread(self, callback, *args, **kwargs):
        with self._lock:
            self._pending.append((callback, args, kwargs))

    def run_in_worker(self, work, on_done=None):
        try:
            work()
        except Exception as e:
            logging.error(e, exc_info=True)
        if on_done is not None:
            self.call_on_ui_thread(on_done)
        return None

    def run_pending(self):
        while True:
            with self._lock:
                if not self._pending:
                    return
                callback, args, kwargs = self._pending.pop(0)
            callback(*args, **kwargs)

    def advance(self, ms):
        target = self.now_ms + int(ms)
        while True:
            self.run_pending()
            due = [t for t in self._timers if t.due_at_ms is not None and t.due_at_ms <= target]
            if not due:
                break
            timer = min(due, key=lambda t: t.due_at_ms)
            self.now_ms = max(self.now_ms, timer.due_at_ms)
            timer._fire()
        self.now_ms = target
        self.run_pending()
