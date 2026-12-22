#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Toolkit-neutral bootstrap: command line, logging, settings, DMX, and the
# core session (display data + network service) that every UI runs on.
#
# One toolkit per process: main() imports exactly one UI package, chosen by
# --ui=wx|qt or the BEAM_UI environment variable. This module never imports
# wx or PySide6 itself (scripts/smoke_core_no_toolkit.py checks it).

import argparse
import logging
import os
import platform
import sys

from bin.beamsettings import beamSettings
from bin.beamutils import getBeamConfigPath, getBeamHomePath, getUserHomePath, setLogLevel

UI_CHOICES = ('wx', 'qt')
# Qt is the default since v1.0.0 (docs/QT_MIGRATION_PLAN.md, Phase 7);
# --ui=wx still starts the wx UI until it is removed in the next release.
# wx remains the default UI in this fork: the mood sticker and animated/video
# background features only exist in the wx interface. Qt is still available
# with --ui=qt when PySide6 is installed.
DEFAULT_UI = 'wx'
UI_TOOLKIT_MODULES = {'wx': 'wx', 'qt': 'PySide6'}

# --smoke-test: start the UI and the core, then close cleanly after this long.
SMOKE_TEST_EXIT_MS = 2000

LOG_FORMAT = "%(asctime)s : %(levelname)s : %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


###############################################################################
# Command line
###############################################################################

def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog='beam', description='Beam - now-playing display for DJs.')
    env_ui = str(os.environ.get('BEAM_UI', '') or '').strip().lower()
    parser.add_argument(
        '--ui',
        choices=UI_CHOICES,
        default=env_ui if env_ui in UI_CHOICES else None,
        help='User interface toolkit (default: BEAM_UI, else %s).' % DEFAULT_UI,
    )
    parser.add_argument(
        '--smoke-test',
        action='store_true',
        help='Start, run the core briefly, then exit cleanly (for CI).',
    )
    parser.add_argument(
        '--check-mediaremote',
        action='store_true',
        help='macOS: check the bundled MediaRemote adapter (Now Playing), print a JSON report and exit.',
    )
    # Ignore unknown arguments, e.g. the -psn_* macOS adds to app bundles.
    options, _ = parser.parse_known_args(argv)
    options.ui_explicit = options.ui is not None
    if options.ui is None:
        options.ui = DEFAULT_UI
    return options


###############################################################################
# Logging
###############################################################################

def setup_preliminary_logging():
    # beam config is not loaded yet; there is a preliminary log level in strings.json
    logging.basicConfig(format=LOG_FORMAT, datefmt=LOG_DATE_FORMAT, level=logging.INFO, stream=sys.stdout)
    setLogLevel("Error")


def configure_logging():
    setLogLevel(beamSettings.getLogLevel())

    logpath = beamSettings.getLogPath()
    try:
        if not os.path.isdir(logpath):
            logging.info("Beam: '" + logpath + "' does not exist, creating it for logging.")
            os.mkdir(logpath)
    except Exception as e:
        logging.error(e, exc_info=True)

    if os.path.isdir(logpath):
        # Additional logging to file, overwritten on each start; level set by the root logger.
        fileHandler = logging.FileHandler(beamSettings.getLogFilePath(), mode='w')
        fileHandler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT))
        logging.getLogger().addHandler(fileHandler)
    else:
        logging.error("Beam: Directory '" + logpath + "' does not exist, logging to stdout only")

    logging.info("Beam V" + beamSettings.getString("version"))
    logging.info("Home dir: '" + getBeamHomePath() + "'")
    logging.info("Config dir: '" + getBeamConfigPath() + "'")
    logging.info("Logfile: '" + logpath + "'")


###############################################################################
# DMX
###############################################################################

def _dmx_supported():
    return platform.system() in ('Linux', 'Darwin')


def _dmx_fixtures_configured():
    return 0 < beamSettings._Universe1.FixtureCount() or 0 < beamSettings._Universe2.FixtureCount()


def start_dmx():
    if _dmx_supported() and _dmx_fixtures_configured():
        from bin.DMX import olamodule
        beamSettings._oladIsRunning = olamodule.startOlad()
    logging.debug("OLAD is running:  " + str(beamSettings._oladIsRunning))


def stop_dmx():
    if not _dmx_supported():
        return
    from bin.DMX import olamodule
    if _dmx_fixtures_configured():
        beamSettings._Universe1.setAllFixtureColours(['None'])
        beamSettings._Universe2.setAllFixtureColours(['None'])
        colourpattern = beamSettings._Universe1.FixturePatterns()
        if 0 < len(colourpattern):
            olamodule.sendDMXrequest(1, colourpattern)
        logging.debug("... U1 DMX colour: " + str(colourpattern))
        colourpattern = beamSettings._Universe2.FixturePatterns()
        if 0 < len(colourpattern):
            olamodule.sendDMXrequest(2, colourpattern)
        logging.debug("... U2 DMX colour: " + str(colourpattern))
    if beamSettings._oladIsRunning:
        olamodule.stopOlad()


###############################################################################
# Core session shared by the UIs
###############################################################################

class BeamSession:
    """Display data, network display and the player-update timer.

    ui: the main window; DisplayData calls ui.refreshDisplay() and
    ui.updateStatusBar(). scheduler: the UI's bin.core.scheduler.Scheduler.
    """

    def __init__(self, ui, scheduler):
        from bin.displaydata import DisplayData
        from bin.network import BeamNetworkService

        self.scheduler = scheduler
        self.displayData = DisplayData(ui, scheduler)
        self.networkService = BeamNetworkService()
        self.updateTimer = None

    def start(self):
        self.networkService.start()
        self.displayData._apply_expired_display_state()
        self.networkService.publish_display_state(self.displayData)

        # First player read now, then every getUpdtime() ms (default 6311).
        self.displayData.updateData()
        self.updateTimer = self.scheduler.repeat(beamSettings.getUpdtime(), self.displayData.updateData)

    def publish(self):
        self.networkService.publish_display_state(self.displayData)

    def persistDirtySettings(self, force=False):
        if force or beamSettings.isDirty():
            beamSettings.dumpConfig()

    def shutdown(self):
        if self.updateTimer is not None:
            self.updateTimer.stop()
        try:
            self.persistDirtySettings()
        except Exception as e:
            logging.error(e, exc_info=True)
        try:
            self.networkService.stop()
        except Exception as e:
            logging.error(e, exc_info=True)


###############################################################################
# UI selection
###############################################################################

def _load_ui_runner(ui_name):
    # Plain import statements (not importlib strings) so PyInstaller sees both
    # UIs; each build excludes the toolkit it does not ship.
    if ui_name == 'qt':
        from bin.ui.qt.app import run
    else:
        from bin.ui.wx.app import run
    return run


class QtPlatformUnavailable(Exception):
    """The Qt UI cannot start: system libraries of its platform plugin are missing."""

    def __init__(self, missing):
        self.missing = missing
        super().__init__("Qt UI unavailable, missing system libraries: "
                         + ", ".join(soname for soname, _ in missing))


def _check_ui_platform(ui_name):
    # Qt aborts the process (no exception, nothing logged) when its xcb
    # platform plugin cannot load, so check its libraries before importing it.
    if ui_name != 'qt':
        return
    from bin import qtplatformcheck
    missing = qtplatformcheck.check()
    if missing:
        raise QtPlatformUnavailable(missing)


def resolve_ui(preferred, explicit=False):
    """Return (ui_name, run) for the preferred UI.

    When the UI was not chosen explicitly and it cannot start (its toolkit is
    not installed, e.g. a Qt-only build, or on Linux the Qt platform libraries
    are missing), fall back to the other one.
    """
    candidates = [preferred]
    if not explicit:
        candidates += [name for name in UI_CHOICES if name != preferred]

    errors = []
    for ui_name in candidates:
        try:
            _check_ui_platform(ui_name)
            return ui_name, _load_ui_runner(ui_name)
        except QtPlatformUnavailable as error:
            logging.warning("Beam: %s", error)
            errors.append(error)
        except ImportError as error:
            missing = str(getattr(error, 'name', '') or '').split('.')[0]
            if missing != UI_TOOLKIT_MODULES[ui_name]:
                raise
            logging.warning("Beam: %s UI unavailable (%s is not installed).", ui_name, missing)
            errors.append(error)
    # Report the platform problem first: it is the one the user can fix.
    for error in errors:
        if isinstance(error, QtPlatformUnavailable):
            raise error
    raise errors[-1]


###############################################################################
# Entry point
###############################################################################

def check_mediaremote():
    # Packaging check for the macOS Now Playing source: no settings, no UI.
    # Exit 0 when the bundled adapter is present and perl loads it.
    import json
    if platform.system() != 'Darwin':
        print(json.dumps({'error': 'macOS only'}))
        return 2
    from bin.modules.mac import mediaremotemodule
    ok, report = mediaremotemodule.self_check(require_bundled=True)
    report['ok'] = ok
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


def main(argv=None):
    options = parse_args(argv)
    if options.check_mediaremote:
        return check_mediaremote()
    setup_preliminary_logging()
    exit_code = 1
    try:
        # Reads beamconfig.json from the config dir, else the home dir.
        beamSettings.loadConfig()
        configure_logging()

        ui_name, run_ui = resolve_ui(options.ui, explicit=options.ui_explicit)
        logging.info("Beam UI: " + ui_name)

        start_dmx()
        try:
            exit_code = run_ui(options)
        finally:
            stop_dmx()

        logging.info("Beam closed")
    except QtPlatformUnavailable as e:
        from bin import qtplatformcheck
        text = qtplatformcheck.missing_message(e.missing)
        logging.error("Beam: " + text)
        qtplatformcheck.show_error('Beam cannot start', text)
    except Exception as e:
        logging.error(e, exc_info=True)
    return exit_code
