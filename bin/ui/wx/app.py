#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# wx UI entry point, started by bin/app.py for --ui=wx.

import logging

import wx

from bin.mainframe import MainFrame


def run(options):
    app = wx.App(False)  # Error messages go to terminal

    # MainFrame starts the core session (first update, timers, network).
    main_frame = MainFrame()
    main_frame.Show()

    if getattr(options, 'smoke_test', False):
        from bin.app import SMOKE_TEST_EXIT_MS

        def close_for_smoke_test():
            logging.info("Beam smoke test: closing")
            main_frame.destroyFrame()

        wx.CallLater(SMOKE_TEST_EXIT_MS, close_for_smoke_test)

    app.MainLoop()
    return 0
