#!/usr/bin/env python
#
# Headless checks for the Phase 5 Qt main window, dialogs and shared widgets
# (docs/QT_MIGRATION_PLAN.md), on the offscreen platform with wx blocked:
#
#   - the Phase 4.5 layout: live bar, five pages (four on Windows), preview
#     in a splitter, View and Help -> Troubleshooting menus, status bar
#   - a full session: choose a player, open the display, blackout, message,
#     close
#   - schema forms: reload writes nothing; live edits write the same JSON as
#     the wx setters; invalid input is shown and never stored; staged
#     network-display edits reach the settings only through a successful
#     Apply, a failed Apply keeps the old listener and settings
#   - dialogs (message, about, help, log viewer, tags) and widgets (timer
#     combo, font/colour pickers, %Token edit, background picker)

import os
import socket
import sys
import tempfile
import time
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print('ok - ' + message)


def free_port():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(('127.0.0.1', 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def pump(app, ms=50):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_for(app, condition, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        pump(app, 50)
    return condition()


def user_choose(combo, text):
    """Pick a combo entry as a user would (activated is user-only)."""
    index = combo.findText(text)
    assert index >= 0, text
    combo.setCurrentIndex(index)
    combo.activated.emit(index)


###############################################################################
def check_layout(window):
    from bin.ui.qt.mainwindow import dmx_supported

    titles = [page.title for page in window.pages]
    expected = ['Player', 'Moods & Layout', 'Rules', 'Profiles'] + (['DMX'] if dmx_supported() else [])
    check(titles == expected, 'pages: ' + ', '.join(titles))
    check(window.pageList.count() == len(expected), 'page list matches the pages')
    check(window.splitter.indexOf(window.sidebar) == 0 and window.splitter.indexOf(window.pageStack) == 1
          and window.sidebar.isAncestorOf(window.previewBox) and window.sidebar.isAncestorOf(window.pageList),
          'preview sits under the page list; the page gets the rest of the window')
    for row in range(window.pageList.count()):
        window.pageList.setCurrentRow(row)
        check(window.liveBar.isVisibleTo(window) and window.previewWidget.isVisibleTo(window),
              'live bar and preview stay visible on page ' + titles[row])
    window.pageList.setCurrentRow(0)

    def menu_items(*path):
        # Look menus up fresh each time: cached PySide wrappers of QMenus
        # owned by the menu bar can go stale.
        actions = window.menuBar().actions()
        for name in path:
            action = next(a for a in actions if a.text().replace('&', '') == name)
            actions = action.menu().actions()
        return [a.text().replace('&&', '\0').replace('&', '').replace('\0', '&') for a in actions]

    top = [a.text().replace('&', '') for a in window.menuBar().actions()]
    check(set(top) >= {'File', 'View', 'Help'}, 'File, View and Help menus')
    view_items = menu_items('View')
    check('Display options…' in view_items and 'Sharing & history…' in view_items,
          'View has Display options and Sharing & history')
    check(menu_items('Help', 'Troubleshooting')[:3] == ['Tags…', 'Log viewer…', 'Log level'],
          'Help -> Troubleshooting: Tags, Log viewer, Log level')

    window.resize(700, 700)
    window._apply_orientation()
    from PySide6.QtCore import Qt
    check(window.splitter.orientation() == Qt.Vertical, 'narrow window puts the page list and preview above the page')
    window.resize(1200, 720)
    window._apply_orientation()
    check(window.splitter.orientation() == Qt.Horizontal, 'wide window puts the page list and preview beside the page')


def check_app_icon(app, window):
    import tempfile
    from PySide6.QtCore import QSize
    from bin.ui.qt import appicon

    icon = appicon.app_icon()
    check(not icon.isNull() and not window.windowIcon().isNull(), 'the main window has the Beam icon')
    check(not icon.pixmap(QSize(16, 16)).isNull() and not icon.pixmap(QSize(256, 256)).isNull(),
          'the icon has small and large sizes for taskbars and docks')
    appicon.install_app_icon(app)
    check(not app.windowIcon().isNull() and not window.displayWindow.windowIcon().isNull(),
          'the application icon covers every window, the display window included')

    data_home = tempfile.mkdtemp(prefix='beam-desktop-')
    check(appicon.ensure_linux_desktop_entry(data_home), 'the Linux desktop entry is written')
    entry = open(os.path.join(data_home, 'applications', 'beam.desktop'), encoding='utf-8').read()
    check('Icon=beam' in entry and 'NoDisplay=true' in entry and 'Exec=' in entry,
          'the desktop entry names the beam icon and stays out of the menus')
    check(os.path.isfile(os.path.join(data_home, 'icons', 'hicolor', '256x256', 'apps', 'beam.png')),
          'the hicolor icons are installed')
    check(not appicon.ensure_linux_desktop_entry(data_home), 'an up-to-date desktop entry is not rewritten')


def check_session(app, window, beamSettings):
    data = window.displayData
    bar = window.liveBar

    # Choose a player.
    form = window.playerPage.form
    names = beamSettings.getModuleNames()
    target = 'Mixxx' if 'Mixxx' in names else names[-1]
    reference = deepcopy(beamSettings.getConfigData())
    reference['Module'] = target
    user_choose(form.editor('player.module').widget, target)
    check(beamSettings.getSelectedModuleName() == target, 'choosing a player writes Module')
    check(beamSettings.getConfigData() == reference, 'only Module changed')
    if target == 'Mixxx':
        check(form.row('mixxx.database_path').container.isVisibleTo(form)
              and not form.row('foobar.url').container.isVisibleTo(form),
              "only the selected player's settings are shown")
    window.updateStatusBar()
    check(bar.stateLabel.text().startswith(target), 'live bar names the player')

    # Display.
    window.onDisplay()
    pump(app)
    check(window.displayWindow.isVisible() and bar.displayButton.text() == 'Hide display', 'Display opens the display window')
    window.onDisplay()
    pump(app)
    check(not window.displayWindow.isVisible() and bar.displayButton.text() == 'Display', 'Display hides it again')

    # Blackout.
    window.onBlackout()
    check(data.isBlackoutActive() and bar.blackoutButton.isChecked() and bar.blackoutButton.text() == 'Resume',
          'Blackout turns the display black')
    window.onBlackout()
    check(not data.isBlackoutActive() and bar.blackoutButton.text() == 'Blackout', 'Resume ends the blackout')

    # Message.
    window.showTempMessage('Last tanda', 5)
    check(data.isTempMessageActive() and bar.messageButton.text().startswith('Clear message'),
          'Message shows on the display with a countdown')
    check(window.statusTimer.is_running() and window.messageTimer.is_running(), 'message timers run')
    window.clearTempMessage()
    check(not data.isTempMessageActive() and bar.messageButton.text() == 'Message', 'Clear message removes it')
    check(not window.statusTimer.is_running(), 'countdown stops')

    # Status bar.
    check(window.profileLabel.text().startswith('Profile: '), 'status bar shows the profile and save state')
    beamSettings.markDirty()
    window.autosave()
    check(not beamSettings.isDirty() and 'saved automatically' in window.profileLabel.text(),
          'dirty settings are saved automatically')


def check_forms(app, window, beamSettings):
    from bin.core import settings_schema as schema

    config = beamSettings.getConfigData()

    # Reload never writes.
    beamSettings.clearDirty()
    before = deepcopy(config)
    window.reloadPreferencesPanels()
    window.playerPage.form.reload()
    check(config == before and not beamSettings.isDirty(), 'reloading the forms writes nothing')

    # Invalid input is shown on the field and never stored.
    form = window.playerPage.form
    form.editor('player.module').edited.emit('NoSuchPlayer')
    check(beamSettings.getSelectedModuleName() != 'NoSuchPlayer', 'an invalid value is not stored')
    check(form.row('player.module').errorLabel.text() != '', 'the error is shown on the field')
    form.reload()
    check(form.row('player.module').errorLabel.text() == '', 'reload clears the error')

    # Refresh interval: the slider writes ms and restarts the update timer.
    editor = form.editor('player.refresh_interval')
    editor.slider.setValue(6)  # 6 steps of 0.5 s
    check(config['Updtime'] == 3000 and editor.valueLabel.text() == '3 s', 'refresh slider writes 3000 ms, shows 3 s')

    # Display options: percent and auto editors keep the stored encodings.
    window.openFormDialog(schema.PAGE_DISPLAY)
    display_form = window._formDialogs[schema.PAGE_DISPLAY].form
    display_form.editor('display.cover_outline_alpha').widget.setValue(50)
    check(config['DisplayTweaks']['CoverArtOutlineAlpha'] == 128, 'outline opacity 50 % is stored as 128')
    radius = display_form.editor('display.cover_corner_radius')
    radius.autoCheck.setChecked(False)
    check(isinstance(config['DisplayTweaks']['CoverArtCornerRadius'], int), 'unticking Auto stores a number')
    radius.autoCheck.setChecked(True)
    check(config['DisplayTweaks']['CoverArtCornerRadius'] == 'auto', "ticking Auto stores 'auto'")
    check('display.background_cache_limit' not in display_form._rows, 'the background cache limit is hidden')
    window._formDialogs[schema.PAGE_DISPLAY].close()

    # Log level from Help -> Troubleshooting.
    import logging
    window.setLogLevel('Debug')
    check(config['LogLevel'] == 'Debug' and logging.getLogger().level == logging.DEBUG, 'log level applies live')
    window.setLogLevel('Info')

    # Network display: staged until Apply.
    window.openFormDialog(schema.PAGE_SHARING)
    sharing = window._formDialogs[schema.PAGE_SHARING].form
    service = window.session.networkService
    if not service._available:
        print('aiohttp not installed: network apply checks skipped')
        return
    old_network = deepcopy(config['NetworkService'])
    port = free_port()
    sharing.editor('network.enabled').widget.setChecked(True)
    sharing.editor('network.host').widget.textEdited.emit('127.0.0.1')
    sharing.editor('network.port').widget.setValue(port)
    check(config['NetworkService'] == old_network, 'staged edits do not touch the settings')
    check(sharing.has_unapplied_changes() and sharing._bars[schema.GROUP_NETWORK].pendingLabel.isVisibleTo(sharing),
          '"Unapplied changes" is shown')
    sharing.apply_group(schema.GROUP_NETWORK)
    check(wait_for(app, lambda: schema.GROUP_NETWORK not in sharing._busy), 'Apply finishes')
    active = service.active_listener()
    check(active is not None and active.port == port, 'Apply starts the network display on the new port')
    check(config['NetworkService']['Port'] == port and config['NetworkService']['Enabled'] == 'True',
          'Apply writes the settings after the bind')
    check(not sharing.has_unapplied_changes(), 'nothing left to apply')
    window.updateStatusBar()
    check(str(port) in window.networkLabel.text(), 'status bar shows the network address')

    # A port in use: the old listener and the settings survive.
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind(('127.0.0.1', 0))
    blocker.listen(1)
    busy_port = blocker.getsockname()[1]
    try:
        sharing.editor('network.port').widget.setValue(busy_port)
        sharing.apply_group(schema.GROUP_NETWORK)
        check(wait_for(app, lambda: schema.GROUP_NETWORK not in sharing._busy), 'failed Apply finishes')
        result = sharing._bars[schema.GROUP_NETWORK].resultLabel.text()
        check('in use' in result, 'the error is reported inline: ' + result)
        check(service.active_listener() is not None and service.active_listener().port == port,
              'the previous listener keeps running')
        check(config['NetworkService']['Port'] == port, 'the settings are unchanged after a failure')
        check(sharing.has_unapplied_changes(), 'the failed edit stays pending')
    finally:
        blocker.close()
    sharing.revert_group(schema.GROUP_NETWORK)
    check(not sharing.has_unapplied_changes() and
          sharing.editor('network.port').widget.value() == port, 'Revert restores the applied values')

    sharing.editor('network.enabled').widget.setChecked(False)
    sharing.apply_group(schema.GROUP_NETWORK)
    check(wait_for(app, lambda: schema.GROUP_NETWORK not in sharing._busy), 'disable Apply finishes')
    check(service.active_listener() is None and config['NetworkService']['Enabled'] == 'False',
          'disabling stops the network display')
    window._formDialogs[schema.PAGE_SHARING].close()


def check_dialogs(app, window, beamSettings, temp_dir):
    from bin.ui.qt.dialogs.htmldialogs import about_dialog, help_dialog
    from bin.ui.qt.dialogs.logviewer import LogViewerWindow
    from bin.ui.qt.dialogs.messagedialog import ShowMessageDialog
    from bin.ui.qt.dialogs.tagsview import TagsWindow

    dialog = ShowMessageDialog(window)
    check(not dialog.showButton.isEnabled(), 'Show is disabled for an empty message')
    dialog.messageInput.setPlainText('Hello')
    check(dialog.showButton.isEnabled() and dialog.getDurationSeconds() == 15, 'message dialog defaults to 15 s')

    about = about_dialog(window)
    check(beamSettings.getString('version') in about.browser.toPlainText(), 'About shows the version')
    check(about.browser.openExternalLinks(), 'About links open in the browser')
    help_text = help_dialog(window).browser.toPlainText()
    check(len(help_text) > 20, 'Help shows docs/Help.html')

    log_path = os.path.join(temp_dir, 'viewer.log')
    viewer = LogViewerWindow(log_path, window)
    check('not found' in viewer.logText.toPlainText(), 'log viewer: missing file message')
    with open(log_path, 'w', encoding='utf-8') as handle:
        handle.write('first line\n')
    viewer.poll()
    with open(log_path, 'a', encoding='utf-8') as handle:
        handle.write('second line\n')
    viewer.poll()
    check(viewer.logText.toPlainText().splitlines()[-2:] == ['first line', 'second line'], 'log viewer tails new lines')
    with open(log_path, 'w', encoding='utf-8') as handle:
        handle.write('after truncation\n')
    viewer.poll()
    check(viewer.logText.toPlainText().endswith('after truncation\n'), 'log viewer follows truncation')
    viewer.close()

    window.onOpenTags()
    tags = window._tagsWindow
    check(isinstance(tags, TagsWindow) and tags.table.rowCount() == 11, 'Tags view lists the current-song tags')
    tags.groupCombo.setCurrentText('Misc')
    check(tags.table.item(0, 0).text() == '%Hour', 'Tags view switches group')
    tags.close()


def check_widgets(app):
    from PySide6.QtGui import QColor

    from bin.core import background_options as bg
    from bin.core.tags import first_token
    from bin.ui.qt.widgets.backgroundpicker import BackgroundPicker
    from bin.ui.qt.widgets.pickers import ColourButton, FontPicker, PathPicker
    from bin.ui.qt.widgets.timercombobox import TimerComboBox
    from bin.ui.qt.widgets.tokenedit import TokenLineEdit

    combo = TimerComboBox()
    combo.setTimeSelection(300)
    check(combo.getTimeSelection() == 300, 'timer combo selects 5 minutes')
    combo.setTimeSelection(999)
    check(combo.getTimeSelection() == 60, 'unknown interval falls back to 1 minute, as in wx')

    fonts = FontPicker()
    edits = []
    fonts.fontEdited.connect(edits.append)
    fonts.setFamily('')
    check(fonts.family() == '' and fonts.currentText() == 'Default (serif)', "empty font shows 'Default (serif)'")
    fonts.setFamily('No Such Font 123')
    check(fonts.family() == 'No Such Font 123', 'a missing font is kept, not replaced')
    check(edits == [], 'programmatic font changes emit nothing')

    colour = ColourButton()
    colour.setRgbaText('(10, 20, 30, 40)')
    check(colour.rgbaText() == '(10, 20, 30, 40)', 'colour button round-trips FontColor text')

    picker = PathPicker('folder', editable=False, placeholder='None')
    picker.setPath('/tmp/some/long/path')
    check(picker.path() == '/tmp/some/long/path' and picker.label.fullText() == '/tmp/some/long/path',
          'path picker shows the full path (elided on screen)')

    token_values = {'%Artist': 'Di Sarli', '%Title': 'El amanecer'}
    edit = TokenLineEdit(values=lambda: token_values)
    templates = []
    edit.templateEdited.connect(templates.append)
    edit.setText('c. %Ar')
    edit.setCursorPosition(len(edit.text()))
    edit._on_text_edited(edit.text())
    check(edit._completer.completionCount() >= 1, 'typing %Ar offers matching tokens')
    edit._insert_token('%Artist')
    check(edit.text() == 'c. %Artist' and templates[-1] == 'c. %Artist', 'choosing a token completes it')
    check(first_token('c. %Artist and %Title') == '%Artist', 'Hide when defaults to the first token')

    mood = {'Background': 'resources/backgrounds/bg1920x1080px.jpg', 'BackgroundMode': 'image',
            'RotateBackground': 'no', 'RotateTimer': 1200, 'Readability': 0}
    original = deepcopy(mood)
    background = BackgroundPicker()
    changes = []
    background.edited.connect(lambda: changes.append(1))
    background.setSettings(mood)
    check(mood == original and changes == [] and background.mode() == bg.MODE_IMAGE,
          'background picker loads a mood without writing')
    index = background.modeCombo.findData(bg.MODE_SLIDESHOW)
    background.modeCombo.setCurrentIndex(index)
    background.modeCombo.activated.emit(index)
    check(mood['BackgroundMode'] == 'slideshow' and mood['RotateBackground'] == 'linear' and mood['RotateTimer'] == 1200,
          'slideshow writes the wx keys and keeps the interval')
    background.randomCheck.setChecked(True)
    check(mood['RotateBackground'] == 'random', 'random order writes RotateBackground=random')
    background._on_colour(QColor(10, 20, 30))
    check(mood['Background'] == 'color:#0A141E' and mood['BackgroundMode'] == 'color' and mood['RotateBackground'] == 'no',
          'colour writes a color: reference')
    index = background.modeCombo.findData(bg.MODE_KEEP)
    background.modeCombo.setCurrentIndex(index)
    background.modeCombo.activated.emit(index)
    background.readabilitySlider.setValue(40)
    check(mood['BackgroundMode'] == 'keep' and mood['Readability'] == 40, 'keep existing with readability')
    check(len(changes) >= 4, 'every user change emits edited')

    artist = {'Background': '', 'RotateBackground': 'no', 'RotateTimer': 120}
    artist_picker = BackgroundPicker(modes=bg.ARTIST_MODES, asset_type='artists', writes_mode_key=False)
    artist_picker.setSettings(artist)
    index = artist_picker.modeCombo.findData(bg.MODE_SLIDESHOW)
    artist_picker.modeCombo.setCurrentIndex(index)
    artist_picker.modeCombo.activated.emit(index)
    check('BackgroundMode' not in artist and artist['RotateBackground'] == 'linear' and artist['RotateTimer'] == 120,
          'artist backgrounds never get a BackgroundMode key')


###############################################################################
def child():
    sys.modules['wx'] = None
    temp_dir = os.environ['BEAM_SMOKE_TEMP']

    from PySide6.QtWidgets import QApplication

    from bin.app import setup_preliminary_logging
    from bin.beamsettings import beamSettings

    setup_preliminary_logging()
    beamSettings.loadConfig()
    app = QApplication.instance() or QApplication(['beam-smoke'])

    from bin.ui.qt.mainwindow import MainWindow
    window = MainWindow()
    window.resize(1200, 720)
    window.show()
    pump(app, 100)

    try:
        check_layout(window)
        check_app_icon(app, window)
        check_session(app, window, beamSettings)
        check_forms(app, window, beamSettings)
        check_dialogs(app, window, beamSettings, temp_dir)
        check_widgets(app)
    finally:
        window.close()
    check(window._closed, 'the main window closes cleanly')
    check(window.session.networkService.active_listener() is None, 'closing stops the network display')
    print('Qt main window smoke test passed')
    return 0


def main():
    if '--child' in sys.argv:
        return child()

    import importlib.util
    if importlib.util.find_spec('PySide6') is None:
        print('PySide6 not installed: Qt main window smoke test skipped')
        return 0

    import subprocess
    temp_home = tempfile.mkdtemp(prefix='beam-qt-main-')
    env = dict(os.environ)
    for variable in ('HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA'):
        env[variable] = temp_home
    env['QT_QPA_PLATFORM'] = 'offscreen'
    env['BEAM_SMOKE_TEMP'] = temp_home
    completed = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--child'], cwd=str(ROOT), env=env,
                               timeout=180)
    return completed.returncode


if __name__ == '__main__':
    sys.exit(main())
