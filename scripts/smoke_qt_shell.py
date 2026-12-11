#!/usr/bin/env python
#
# Start the Qt UI headless (QT_QPA_PLATFORM=offscreen) through the real entry
# point, let the core run (settings, first player update, network service),
# then close and check it exited cleanly.
#
# Runs in a child process with wx blocked, so it also proves --ui=qt never
# imports wx ("one toolkit per process"). Pass --binary PATH to run a packaged
# build instead (used by CI on the PyInstaller artifact).

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

CHILD_CODE = (
    "import sys\n"
    "sys.modules['wx'] = None\n"
    "from bin.app import main\n"
    "sys.exit(main(['--ui=qt', '--smoke-test']))\n"
)

# QtScheduler: timers fire, and a worker's result comes back on the UI thread.
SCHEDULER_CHECK_CODE = (
    "import sys, threading\n"
    "sys.modules['wx'] = None\n"
    "from PySide6.QtWidgets import QApplication\n"
    "from bin.ui.qt.scheduler import QtScheduler\n"
    "app = QApplication([])\n"
    "scheduler = QtScheduler()\n"
    "main_thread = threading.current_thread()\n"
    "seen = {}\n"
    "def work():\n"
    "    seen['worker_thread'] = threading.current_thread() is not main_thread\n"
    "def done():\n"
    "    seen['done_on_ui'] = threading.current_thread() is main_thread\n"
    "ticks = []\n"
    "repeat = scheduler.repeat(10, lambda: ticks.append(1))\n"
    "scheduler.call_later(30, lambda: scheduler.run_in_worker(work, done))\n"
    "scheduler.call_later(500, app.quit)\n"
    "app.exec()\n"
    "repeat.stop()\n"
    "assert seen == {'worker_thread': True, 'done_on_ui': True}, seen\n"
    "assert len(ticks) >= 5, ticks\n"
    "assert not repeat.is_running()\n"
    "print('QtScheduler ok')\n"
)

EXPECTED_LOG_LINES = (
    'Beam UI: qt',
    'Beam started (Qt)',
    'Beam smoke test: closing',
    'Beam closed',
)


# The default UI is Qt (Phase 7); BEAM_UI / --ui=wx still pick wx; without
# PySide6 an unchosen UI falls back to wx, while an explicit --ui=qt fails.
UI_CHOICE_CHECK_CODE = (
    "import os, sys\n"
    "sys.path.insert(0, '.')\n"
    "import bin.app as app\n"
    "os.environ.pop('BEAM_UI', None)\n"
    "assert app.parse_args([]).ui == 'qt', 'default UI is not qt'\n"
    "assert not app.parse_args([]).ui_explicit\n"
    "assert app.parse_args(['--ui=wx']).ui == 'wx'\n"
    "os.environ['BEAM_UI'] = 'wx'\n"
    "assert app.parse_args([]).ui == 'wx' and app.parse_args([]).ui_explicit\n"
    "def fake_loader(name):\n"
    "    if name == 'qt':\n"
    "        raise ImportError('No module named PySide6', name='PySide6')\n"
    "    return 'wx-runner'\n"
    "app._load_ui_runner = fake_loader\n"
    "assert app.resolve_ui('qt', explicit=False) == ('wx', 'wx-runner'), 'no fallback to wx'\n"
    "try:\n"
    "    app.resolve_ui('qt', explicit=True)\n"
    "    raise SystemExit('explicit --ui=qt must not fall back')\n"
    "except ImportError:\n"
    "    pass\n"
    "print('UI choice ok')\n"
)


def _parse_args():
    parser = argparse.ArgumentParser(description='Qt shell smoke test.')
    parser.add_argument('--binary', help='Packaged Beam executable to launch instead of the sources.')
    return parser.parse_args()


def main():
    args = _parse_args()

    if not args.binary:
        try:
            import PySide6  # noqa: F401
        except ImportError:
            print('PySide6 not installed: Qt shell smoke test skipped')
            return 0

    temp_home = tempfile.mkdtemp(prefix='beam-qt-shell-')
    env = dict(os.environ)
    env.update({
        'HOME': temp_home,
        'USERPROFILE': temp_home,
        'LOCALAPPDATA': temp_home,
        'QT_QPA_PLATFORM': 'offscreen',
    })
    env.pop('BEAM_UI', None)

    if args.binary:
        # No --ui: the packaged Qt build must start Qt by default.
        command = [str(Path(args.binary).resolve()), '--smoke-test']
    else:
        check = subprocess.run([sys.executable, '-c', UI_CHOICE_CHECK_CODE], cwd=str(ROOT), env=env,
                               capture_output=True, text=True, timeout=60)
        if check.returncode != 0 or 'UI choice ok' not in check.stdout:
            print('UI choice check failed:')
            print(((check.stdout or '') + (check.stderr or '')).strip())
            return 1
        command = [sys.executable, '-c', CHILD_CODE]
        check = subprocess.run([sys.executable, '-c', SCHEDULER_CHECK_CODE], cwd=str(ROOT), env=env,
                               capture_output=True, text=True, timeout=60)
        if check.returncode != 0 or 'QtScheduler ok' not in check.stdout:
            print('QtScheduler check failed:')
            print(((check.stdout or '') + (check.stderr or '')).strip())
            return 1

    try:
        completed = subprocess.run(command, cwd=str(ROOT), env=env, capture_output=True,
                                   text=True, timeout=120)
    except subprocess.TimeoutExpired:
        print('Qt shell did not exit within 120 s')
        return 1

    output = (completed.stdout or '') + (completed.stderr or '')
    log_path = Path(temp_home) / '.beam' / 'beamlog.txt'
    log_text = log_path.read_text(encoding='utf-8', errors='replace') if log_path.is_file() else ''
    combined = output + log_text

    missing = [line for line in EXPECTED_LOG_LINES if line not in combined]
    if completed.returncode != 0 or missing:
        print('Qt shell smoke test failed: exit code {0}'.format(completed.returncode))
        for line in missing:
            print('  missing log line: ' + line)
        print(output.strip())
        return 1

    print('Qt shell started offscreen, ran the core and exited cleanly')
    return 0


if __name__ == '__main__':
    sys.exit(main())
