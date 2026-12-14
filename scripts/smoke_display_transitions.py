#!/usr/bin/env python
#
# Drive DisplayData transitions and the player-read worker headlessly through
# bin.core.scheduler.ManualScheduler (no GUI toolkit needed).

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FakeMainFrame:
    def __init__(self):
        self.refresh_count = 0
        self.status_updates = 0

    def refreshDisplay(self, reload_panels=True):
        self.refresh_count += 1

    def updateStatusBar(self):
        self.status_updates += 1


def make_display_data():
    from bin.core.scheduler import ManualScheduler
    from bin.displaydata import DisplayData

    scheduler = ManualScheduler()
    frame = FakeMainFrame()
    return DisplayData(frame, scheduler), scheduler, frame


def test_fade_direct():
    from bin.displaydata import beamSettings

    display_data, scheduler, frame = make_display_data()
    with patch.object(beamSettings, 'getMoodTransitionSpeed', return_value=330):
        display_data.currentTransition = 'FadeDirect'
        display_data.initiateTransition()
    assert display_data.transitionTimer.is_running()
    assert display_data.alpha == 0.0
    assert display_data.textAlpha == 0.0

    scheduler.advance(2000)
    assert display_data.alpha == 1.0
    assert display_data.textAlpha == 1.0
    assert not display_data.transitionTimer.is_running()
    # 330 ms at 33 ms per frame: about 10 repaints, then the timer stops.
    assert 9 <= frame.refresh_count <= 12, frame.refresh_count
    print('ok - fade directly runs to full opacity and stops its timer')


def test_fade_to_black():
    from bin.displaydata import beamSettings

    display_data, scheduler, frame = make_display_data()
    with patch.object(beamSettings, 'getMoodTransitionSpeed', return_value=330), \
         patch.object(beamSettings, 'getMoodTransition', return_value='Fade to black'):
        display_data.startTransition('MoodChange')
        assert display_data.FadeDirection == 'Out'
        assert display_data.transitionTimer.is_running()

        # Darken phase reaches black, then the brighten phase starts itself.
        scheduler.advance(200)
        assert display_data.FadeDirection == 'In'
        assert display_data.transitionTimer.is_running()

        scheduler.advance(2000)
    assert display_data.red == 1.0
    assert display_data.textAlpha == 1.0
    assert display_data.FadeDirection == 'Out'
    assert not display_data.transitionTimer.is_running()
    print('ok - fade to black darkens, brightens and stops its timer')


def test_late_frames_do_not_stretch_fades():
    from bin.displaydata import beamSettings

    # Every tick arrives 3x later than planned (vsync waits, a busy machine):
    # the clock runs 3x faster than the timer schedule.
    display_data, scheduler, frame = make_display_data()
    scheduler.monotonic_ms = lambda: scheduler.now_ms * 3.0
    with patch.object(beamSettings, 'getMoodTransitionSpeed', return_value=990):
        display_data.currentTransition = 'FadeDirect'
        display_data.initiateTransition()
        # 990 ms of real time = 330 ms of ticks; counting ticks would need 990.
        scheduler.advance(340)
    assert display_data.alpha == 1.0, display_data.alpha
    assert not display_data.transitionTimer.is_running()

    display_data, scheduler, frame = make_display_data()
    scheduler.monotonic_ms = lambda: scheduler.now_ms * 3.0
    with patch.object(beamSettings, 'getMoodTransitionSpeed', return_value=990), \
         patch.object(beamSettings, 'getMoodTransition', return_value='Fade to black'):
        display_data.startTransition('MoodChange')
        scheduler.advance(170)  # darken: 495 ms real
        assert display_data.FadeDirection == 'In', display_data.FadeDirection
        scheduler.advance(340)  # brighten: 990 ms real
    assert display_data.red == 1.0, display_data.red
    assert not display_data.transitionTimer.is_running()
    print('ok - late frames do not stretch fades (they follow the clock)')


def _song_change(display_data, old_rows, new_rows):
    settings = [{'Field': '%Artist'}, {'Field': '%Title'}]
    display_data.currentDisplaySettings = settings
    display_data.currentDisplayRows = list(new_rows)
    display_data.currentCoverArt = None
    display_data.startTransition('SongChange', (list(old_rows), settings, None))


def test_song_change_fades_text_only():
    from bin.displaydata import beamSettings

    display_data, scheduler, frame = make_display_data()
    seen = []
    frame.refreshDisplay = lambda reload_panels=True: seen.append(
        (display_data.alpha, display_data.red, display_data.textAlpha, list(display_data.currentDisplayRows)))
    with patch.object(beamSettings, 'getSongTransition', return_value='Fade text'):
        _song_change(display_data, ['Di Sarli', 'Bahia Blanca'], ['Di Sarli', 'Comme il faut'])
        assert display_data.currentTransition == 'FadeText'
        assert display_data.currentDisplayRows == ['Di Sarli', 'Bahia Blanca'], 'old text shows while it fades out'
        scheduler.advance(2000)
    assert not display_data.transitionTimer.is_running()
    assert display_data.currentTransition == ''
    assert display_data.textAlpha == 1.0
    assert display_data.currentDisplayRows == ['Di Sarli', 'Comme il faut']
    assert all(alpha == 1.0 and red == 1.0 for alpha, red, _t, _r in seen), 'the background is never faded or darkened'
    old_alphas = [t for _a, _r, t, rows in seen if rows[1] == 'Bahia Blanca']
    new_alphas = [t for _a, _r, t, rows in seen if rows[1] == 'Comme il faut']
    assert old_alphas == sorted(old_alphas, reverse=True) and old_alphas[-1] < 0.2, old_alphas
    assert new_alphas == sorted(new_alphas) and new_alphas[0] < 0.2, new_alphas
    # The whole text fade takes about a second (350 ms out, 700 ms in).
    assert 25 <= len(seen) <= 40, len(seen)
    print('ok - between songs only the text fades: old out, new in; the background stays')

    display_data, scheduler, frame = make_display_data()
    with patch.object(beamSettings, 'getSongTransition', return_value='Fade text'):
        _song_change(display_data, ['Di Sarli', 'Bahia Blanca'], ['Di Sarli', 'Bahia Blanca'])
    assert not display_data.transitionTimer.is_running() and display_data.textAlpha == 1.0
    print('ok - the same text does not fade again')

    display_data, scheduler, frame = make_display_data()
    with patch.object(beamSettings, 'getSongTransition', return_value='Fade text'):
        display_data.textAlpha = 0.0
        _song_change(display_data, [], ['Pugliese', 'La yumba'])
        assert display_data._textFadePhase == 'In', 'no old text: fade the new text straight in'
        scheduler.advance(2000)
    assert display_data.textAlpha == 1.0 and display_data.currentDisplayRows == ['Pugliese', 'La yumba']
    print('ok - with no old text the new text fades straight in')


def test_song_change_settings():
    from bin.displaydata import beamSettings

    display_data, scheduler, frame = make_display_data()
    with patch.object(beamSettings, 'getSongTransition', return_value='No transition'), \
         patch.object(beamSettings, 'getMoodTransitionSpeed', return_value=330):
        _song_change(display_data, ['A', 'B'], ['A', 'C'])
    assert not display_data.transitionTimer.is_running()
    assert display_data.textAlpha == 1.0 and display_data.alpha == 1.0
    assert display_data.currentDisplayRows == ['A', 'C']
    print('ok - Between songs: No transition swaps the text at once')

    display_data, scheduler, frame = make_display_data()
    with patch.object(beamSettings, 'getSongTransition', return_value='Same as moods'), \
         patch.object(beamSettings, 'getMoodTransition', return_value='Fade to black'), \
         patch.object(beamSettings, 'getMoodTransitionSpeed', return_value=330):
        _song_change(display_data, ['A', 'B'], ['A', 'C'])
        assert display_data.currentTransition == 'FadeToBlack'
        scheduler.advance(100)
        assert display_data.red < 1.0, 'Same as moods darkens like a mood change'
        scheduler.advance(2000)
    assert display_data.red == 1.0 and not display_data.transitionTimer.is_running()
    print('ok - Between songs: Same as moods uses the mood transition')

    display_data, scheduler, frame = make_display_data()
    with patch.object(beamSettings, 'getMoodTransition', return_value='Fade to black'), \
         patch.object(beamSettings, 'getMoodTransitionSpeed', return_value=330), \
         patch.object(beamSettings, 'getSongTransition', return_value='Fade text'):
        display_data.startTransition('MoodChange')
        scheduler.advance(50)
        _song_change(display_data, ['A', 'B'], ['A', 'C'])
        assert display_data.currentTransition == 'FadeToBlack', 'a song change does not cut a mood fade short'
        scheduler.advance(2000)
    assert display_data.red == 1.0 and display_data.currentDisplayRows == ['A', 'C']
    print('ok - a song change during a mood fade lets the mood fade finish')

    display_data, scheduler, frame = make_display_data()
    with patch.object(beamSettings, 'getSongTransition', return_value='Fade text'):
        _song_change(display_data, ['A', 'B'], ['A', 'C'])
        display_data.currentDisplayRows = ['A', 'D']  # what an edit computes
        display_data._show_settings_edit()
    assert not display_data.transitionTimer.is_running() and display_data.textAlpha == 1.0
    assert display_data.currentDisplayRows == ['A', 'D'] and display_data._textFadeNext is None
    print('ok - a settings edit shows at once and drops a pending text fade')


def test_update_worker_round_trip():
    display_data, scheduler, frame = make_display_data()
    reads = []

    def fake_read(settings):
        reads.append(settings)
        display_data.nowPlayingData.playlistChanged = False

    with patch.object(display_data.nowPlayingData, 'readData', side_effect=fake_read), \
         patch.object(display_data.nowPlayingData, 'isDisplayTimeExpired', return_value=False):
        display_data.updateData()
        assert display_data.currentlyUpdating is True
        # A second tick while the read is pending must not start another worker.
        display_data.updateData()
        scheduler.run_pending()
    assert len(reads) == 1
    assert display_data.currentlyUpdating is False
    print('ok - player read runs in the worker and finishes on the UI thread')


def main():
    os.chdir(ROOT)
    temp_home = tempfile.mkdtemp(prefix='beam-display-transitions-')
    os.environ['HOME'] = temp_home
    os.environ['USERPROFILE'] = temp_home
    os.environ['LOCALAPPDATA'] = temp_home

    test_fade_direct()
    test_fade_to_black()
    test_late_frames_do_not_stretch_fades()
    test_song_change_fades_text_only()
    test_song_change_settings()
    test_update_worker_round_trip()
    print('Display transition smoke test passed')


if __name__ == '__main__':
    main()
