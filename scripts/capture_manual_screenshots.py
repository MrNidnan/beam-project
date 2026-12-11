#!/usr/bin/env python
#
# Regenerate the Qt screenshots in docs/images/user-manual/.
#
#   .venv/bin/python scripts/capture_manual_screenshots.py OUTPUT_DIR
#
# Runs the real Qt UI on the desktop (not offscreen: the manual should show
# the platform's real fonts and widgets), with a throwaway HOME so your own
# settings are never touched, and a sample tanda instead of a media player.
# Written for macOS (the iTunes module is patched to return the sample songs);
# window shots are taken at 1280 x 800. Images from a Retina screen come out
# at 2x; scale them down by half before copying them into the manual, e.g.
#   sips -Z 1280 OUTPUT_DIR/*.png
# Set SHOT_EMPTY=1 for the "no song" shot (beam_empty_preview.png) only.
#
# Shots that need another OS (Now Playing / SMTC / MPRIS) are not produced.

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SAMPLE_TANDA = [
    ('Lucio Demare', 'Una emoción', '1943', 'Raúl Berón'),
    ('Lucio Demare', 'Malena', '1942', 'Juan Carlos Miranda'),
    ('Lucio Demare', 'Tal vez será su voz', '1943', 'Raúl Berón'),
]


def main():
    if len(sys.argv) < 2:
        print(__doc__ or 'usage: capture_manual_screenshots.py OUTPUT_DIR')
        return 2
    out = os.path.abspath(sys.argv[1])
    os.makedirs(out, exist_ok=True)
    if '--child' not in sys.argv:
        import subprocess
        env = dict(os.environ)
        env['HOME'] = tempfile.mkdtemp(prefix='beam-manual-')
        return subprocess.run([sys.executable, __file__, out, '--child'], cwd=str(ROOT), env=env).returncode
    return capture(out)


def capture(out):
    sys.path.insert(0, str(ROOT))
    sys.modules['wx'] = None
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    import bin.nowplayingdata as npd
    from bin.app import setup_preliminary_logging
    from bin.beamsettings import beamSettings
    from bin.core import settings_schema as schema
    from bin.songclass import SongObject

    empty = os.environ.get('SHOT_EMPTY') == '1'
    songs = [SongObject(p_artist=artist, p_title=title, p_genre='Tango', p_year=year, p_singer=singer,
                        p_albumArtist=artist) for artist, title, year, singer in SAMPLE_TANDA]
    if empty:
        npd.itunesmodule.run = lambda max_tanda, raw=None: ([], 'PlayerNotRunning')
    else:
        npd.itunesmodule.run = lambda max_tanda, raw=None: (list(songs), 'Playing')

    setup_preliminary_logging()
    beamSettings.loadConfig()
    beamSettings.getConfigData()['Module'] = 'iTunes'
    app = QApplication.instance() or QApplication(['Beam'])
    from bin.ui.qt.mainwindow import MainWindow

    def pump(ms=300):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def save(widget, name):
        widget.grab().save(os.path.join(out, name))
        print('saved', name)

    w = MainWindow()
    w.resize(1280, 800)
    w.show()
    w.session.updateTimer.start(500)
    pump(4000)
    pages = {page.title: index for index, page in enumerate(w.pages)}

    try:
        if empty:
            save(w, 'beam_empty_preview.png')
            return 0

        # The display itself.
        w.displayWindow.show()
        w.displayWindow.resize(1280, 720)
        pump(1500)
        display = w.displayWindow.display
        image = display.grabFramebuffer() if hasattr(display, 'grabFramebuffer') else display.grab()
        image.save(os.path.join(out, 'beam_5_preview.png'))
        print('saved beam_5_preview.png')
        w.displayWindow.hide()
        pump()

        # Player page, then the JRiver and VirtualDJ settings.
        w.pageList.setCurrentRow(pages['Player'])
        pump()
        save(w, 'beam_1_media_selector.png')
        player = w.playerPage
        combo = player.form.editor('player.module').widget
        for module, name in (('JRiver', 'beam_jriver.png'), ('VirtualDJ', 'beam_virtualdj.png')):
            index = combo.findText(module)
            if index < 0:
                continue
            combo.setCurrentIndex(index)
            combo.activated.emit(index)
            pump(600)
            save(player, name)
        index = combo.findText('iTunes')
        combo.setCurrentIndex(index)
        combo.activated.emit(index)
        pump(1500)

        # Moods & Layout.
        w.pageList.setCurrentRow(pages['Moods & Layout'])
        pump()
        moods = w.moodsPage
        moods.moodTable.selectRow(0)
        moods._open_mood(0)
        pump()
        save(w, 'beam_2_moods_and_layout.png')
        moods.moodEditor.selectTextItem(2)
        pump()
        save(moods.moodEditor, 'beam_mood_editor.png')
        save(moods.moodEditor.textTable.parentWidget(), 'beam_edit_layout_item.png')

        # Artist backgrounds, with one sample mapping.
        moods.tabs.setCurrentIndex(1)
        pump()
        if moods.artistModel.rowCount() == 0:
            moods.addArtistBackground()
            mapping = beamSettings.getArtistBackgroundMappings()[-1]
            mapping.update({'Name': 'Di Sarli', 'Field': '%AlbumArtist', 'Operator': 'contains',
                            'Value': 'di sarli', 'Opacity': 35})
            moods.reloadFromSettings()
            pump()
        moods.artistTable.selectRow(0)
        moods._open_artist(0)
        pump()
        save(w, 'beam_background_orchestra.png')
        moods.tabs.setCurrentIndex(0)

        # Rules.
        w.pageList.setCurrentRow(pages['Rules'])
        pump()
        w.rulesPage.table.selectRow(2)
        pump()
        w.rulesPage.refreshTry()
        pump()
        save(w, 'beam_rules.png')
        save(w.rulesPage.editor.parentWidget(), 'beam_rules_edit.png')

        # Profiles.
        w.pageList.setCurrentRow(pages['Profiles'])
        pump()
        save(w, 'beam_profiles.png')

        # View menu dialogs.
        for page, name in ((schema.PAGE_SHARING, 'beam_network_settings.png'),
                           (schema.PAGE_DISPLAY, 'beam_advanced.png')):
            w.openFormDialog(page)
            pump(600)
            dialog = w._formDialogs[page]
            save(dialog, name)
            dialog.close()

        # A temporary message on the preview.
        w.pageList.setCurrentRow(pages['Player'])
        pump()
        w.showTempMessage('Last tanda before the break', 30)
        pump(1200)
        save(w, 'beam_mood_temporal_message.png')
        w.clearTempMessage()
        pump(800)
        return 0
    finally:
        w.displayWindow.hide()
        beamSettings.clearDirty()
        w.close()


if __name__ == '__main__':
    sys.exit(main())
