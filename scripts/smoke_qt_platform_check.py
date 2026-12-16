#!/usr/bin/env python
#
# Linux Qt pre-flight check (bin/qtplatformcheck.py) and how bin/app.py uses it:
# when the Qt xcb platform libraries are missing, Beam must not start Qt (which
# would abort silently) but fall back to wx, or report what to install.
# Runs on any OS: the environment and the library loader are faked.

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bin import app, qtplatformcheck  # noqa: E402


def check_xcb_expected():
    expected = qtplatformcheck.xcb_expected
    x11 = {'DISPLAY': ':0'}
    assert expected(x11, 'linux')
    assert not expected(x11, 'win32')
    assert not expected(x11, 'darwin')
    assert not expected({}, 'linux'), 'no display: Qt fails for another reason'
    assert not expected(dict(x11, QT_QPA_PLATFORM='offscreen'), 'linux')
    assert not expected(dict(x11, QT_QPA_PLATFORM='wayland'), 'linux')
    assert expected(dict(x11, QT_QPA_PLATFORM='xcb'), 'linux')
    assert expected({'QT_QPA_PLATFORM': 'xcb;wayland'}, 'linux')
    wayland = dict(x11, WAYLAND_DISPLAY='wayland-0', XDG_SESSION_TYPE='wayland')
    assert not expected(wayland, 'linux')
    assert expected(dict(x11, XDG_SESSION_TYPE='x11'), 'linux')
    assert not expected(dict(x11, BEAM_SKIP_QT_CHECK='1'), 'linux')
    assert expected(dict(x11, BEAM_SKIP_QT_CHECK='0'), 'linux')


def check_missing_libraries():
    def loader(soname):
        if soname in ('libxcb-cursor.so.0', 'libxcb-icccm.so.4'):
            raise OSError(soname + ': cannot open shared object file')

    missing = qtplatformcheck.missing_libraries(loader)
    assert missing == [('libxcb-cursor.so.0', 'libxcb-cursor0'),
                       ('libxcb-icccm.so.4', 'libxcb-icccm4')], missing
    assert qtplatformcheck.install_command(missing) == 'sudo apt install libxcb-cursor0 libxcb-icccm4'
    text = qtplatformcheck.missing_message(missing)
    assert 'libxcb-cursor.so.0' in text and 'sudo apt install libxcb-cursor0 libxcb-icccm4' in text
    assert qtplatformcheck.missing_libraries(lambda soname: None) == []


def check_resolve_ui():
    original_check = qtplatformcheck.check
    original_loader = app._load_ui_runner
    loaded = []

    def fake_loader(ui_name, available=('qt', 'wx')):
        if ui_name not in available:
            error = ImportError("No module named '%s'" % app.UI_TOOLKIT_MODULES[ui_name])
            error.name = app.UI_TOOLKIT_MODULES[ui_name]
            raise error
        loaded.append(ui_name)
        return lambda options: 0

    try:
        missing = [('libxcb-cursor.so.0', 'libxcb-cursor0')]
        qtplatformcheck.check = lambda: missing

        # Default UI, wx installed: fall back to wx without touching Qt.
        app._load_ui_runner = fake_loader
        name, _ = app.resolve_ui('qt', explicit=False)
        assert name == 'wx' and loaded == ['wx'], (name, loaded)

        # Qt-only build: report the missing libraries, not "wx not installed".
        app._load_ui_runner = lambda ui_name: fake_loader(ui_name, available=('qt',))
        try:
            app.resolve_ui('qt', explicit=False)
        except app.QtPlatformUnavailable as error:
            assert error.missing == missing
        else:
            raise AssertionError('expected QtPlatformUnavailable')

        # --ui=qt: no fallback, same report.
        app._load_ui_runner = fake_loader
        try:
            app.resolve_ui('qt', explicit=True)
        except app.QtPlatformUnavailable:
            pass
        else:
            raise AssertionError('expected QtPlatformUnavailable')

        # Libraries present: Qt as usual; wx never runs the check.
        qtplatformcheck.check = lambda: []
        loaded.clear()
        assert app.resolve_ui('qt')[0] == 'qt' and loaded == ['qt']
        qtplatformcheck.check = lambda: (_ for _ in ()).throw(AssertionError('checked for wx'))
        assert app.resolve_ui('wx', explicit=True)[0] == 'wx'
    finally:
        qtplatformcheck.check = original_check
        app._load_ui_runner = original_loader


def main():
    check_xcb_expected()
    check_missing_libraries()
    check_resolve_ui()
    print('Qt platform check smoke test passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
