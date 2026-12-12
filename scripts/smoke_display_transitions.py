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
    test_update_worker_round_trip()
    print('Display transition smoke test passed')


if __name__ == '__main__':
    main()
