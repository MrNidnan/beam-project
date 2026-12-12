#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Qt UI entry point, started by bin/app.py for --ui=qt.
#
# The network service keeps its own asyncio thread (bin/network/service.py),
# so no asyncio/Qt loop integration (qasync) is needed.

import logging
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from bin.ui.qt.appicon import install_app_icon
from bin.ui.qt.mainwindow import MainWindow
from bin.ui.qt.wheelguard import install_wheel_guard


def run(options):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName('Beam')
    app.setOrganizationName('Beam')
    # Taskbar / Dock icon for every Beam window (bin/ui/qt/appicon.py).
    install_app_icon(app)
    # Wheel only changes a field once it is focused (bin/ui/qt/wheelguard.py).
    install_wheel_guard(app)

    main_window = MainWindow()
    main_window.show()

    if getattr(options, 'smoke_test', False):
        from bin.app import SMOKE_TEST_EXIT_MS

        def close_for_smoke_test():
            logging.info("Beam smoke test: closing")
            main_window.close()

        QTimer.singleShot(SMOKE_TEST_EXIT_MS, close_for_smoke_test)

    return app.exec()
