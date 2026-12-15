#!/usr/bin/env python

import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# track id -> (artist, title, genre)
TRACKS = {
    1: ('Carlos Di Sarli', 'Bahia Blanca', 'Tango'),
    2: ('Carlos Di Sarli', 'Nido Gaucho', 'Tango'),
    3: ('Carlos Di Sarli', 'Comme Il Faut', 'Tango'),
    4: ('Cortina', 'Cortina Song', 'Cortina'),
    5: ('Francisco Canaro', 'Corazon de Oro', 'Vals'),
    6: ('Francisco Canaro', 'Desde el Alma', 'Vals'),
    7: ('Francisco Canaro', 'Tu Olvido', 'Vals'),
    8: ('Ricardo Tanturi', 'Una Emocion', 'Tango'),
    9: ('Hand Loaded', 'Not In Queue', 'Tango'),
}

def utc_minutes_ago(minutes):
    stamp = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    return stamp.strftime('%Y-%m-%d %H:%M:%S')


# The TangoQ queue keeps played tracks: tanda 1, cortina, tanda 2, the same
# cortina again, then the next tango.
QUEUE = [1, 2, 3, 4, 5, 6, 7, 4, 8]


def create_fixture_database(sqlite_path, history, queue=QUEUE, add_older_session=True, add_empty_newer_session=False,
                            last_play_minutes_ago=1):
    connection = sqlite3.connect(sqlite_path)
    try:
        cursor = connection.cursor()
        cursor.execute('create table Playlists (id integer primary key, hidden integer not null)')
        cursor.execute('create table PlaylistTracks (id integer primary key, playlist_id integer not null, '
                       'track_id integer not null, position integer not null, pl_datetime_added text)')
        cursor.execute('create table library (id integer primary key, artist text, album text, title text, '
                       'genre text, comment text, composer text, year text, album_artist text, '
                       'location integer not null)')
        cursor.execute('create table track_locations (id integer primary key, location text not null)')
        cursor.execute('create table tangoq_play (id integer primary key, playlist_id integer, track_id integer, played_at text)')

        for track_id, (artist, title, genre) in TRACKS.items():
            cursor.execute('insert into track_locations (id, location) values (?, ?)',
                           (track_id, '/music/{0}.flac'.format(track_id)))
            cursor.execute('insert into library (id, artist, album, title, genre, comment, composer, year, '
                           'album_artist, location) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                           (track_id, artist, '', title, genre, '', '', '1940', artist, track_id))

        cursor.execute('insert into Playlists (id, hidden) values (1, 1)')  # TangoQ queue (Auto DJ)
        if add_older_session:
            cursor.execute('insert into Playlists (id, hidden) values (5, 2)')  # last week's History
            cursor.execute('insert into PlaylistTracks (playlist_id, track_id, position, pl_datetime_added) '
                           "values (5, 8, 1, ?)", (utc_minutes_ago(7 * 24 * 60),))
        cursor.execute('insert into Playlists (id, hidden) values (6, 2)')  # tonight's History
        cursor.execute('insert into Playlists (id, hidden) values (7, 0)')  # an ordinary playlist
        if add_empty_newer_session:
            cursor.execute('insert into Playlists (id, hidden) values (8, 2)')  # newer, still empty

        for position, track_id in enumerate(queue, start=1):
            cursor.execute('insert into PlaylistTracks (playlist_id, track_id, position) values (1, ?, ?)',
                           (track_id, position))
        for position, track_id in enumerate(history, start=1):
            cursor.execute('insert into PlaylistTracks (playlist_id, track_id, position, pl_datetime_added) '
                           'values (6, ?, ?, ?)',
                           (track_id, position, utc_minutes_ago(last_play_minutes_ago + 3 * (len(history) - position))))
        cursor.execute('insert into PlaylistTracks (playlist_id, track_id, position) values (7, 9, 1)')
        connection.commit()
    finally:
        connection.close()


def titles(playlist):
    return [song.Title for song in playlist]


def fixture(temp_home, name, history, **kwargs):
    path = Path(temp_home) / name / 'tangoq.db'
    path.parent.mkdir(parents=True, exist_ok=True)
    create_fixture_database(str(path), history, **kwargs)
    return str(path)


def run(tangoqmodule, path, max_tanda_length=4):
    return tangoqmodule.run_with_details(max_tanda_length, sqlite_path=path, process_running=True,
                                         emit_debug_log=False)


def assert_cursor_alignment(tangoqmodule):
    locate = tangoqmodule.locate_queue_cursor
    assert locate(QUEUE, [4, 3, 2, 1]) == 3
    assert locate(QUEUE, [4, 7, 6, 5, 4, 3, 2, 1]) == 7
    assert locate(QUEUE, [1]) == 0
    assert locate(QUEUE, [9, 2, 1]) == 1
    assert locate(QUEUE, [9]) is None
    assert locate([], [1]) is None
    # Without the TangoQ cursor model (played tracks removed), the current
    # track is not in the queue and the next older play is not either.
    assert locate([5, 6, 7], [4, 3, 2, 1]) is None


def assert_platform_candidates(tangoqmodule, temp_home):
    with patch('platform.system', return_value='Windows'):
        with patch.dict(os.environ, {'LOCALAPPDATA': str(Path(temp_home) / 'win-local')}, clear=False):
            candidates = tangoqmodule.get_tangoq_database_candidates()
            assert candidates[0] == str(Path(temp_home) / 'win-local' / 'TangoQ' / 'tangoq.db'), candidates

    with patch('platform.system', return_value='Darwin'):
        candidates = tangoqmodule.get_tangoq_database_candidates()
        assert candidates[0] == str(Path(temp_home) / 'Library' / 'Containers' / 'io.github.seemantadutta.tangoq'
                                    / 'Data' / 'Library' / 'Application Support' / 'TangoQ' / 'tangoq.db'), candidates

    with patch('platform.system', return_value='Linux'):
        candidates = tangoqmodule.get_tangoq_database_candidates()
        assert candidates[0] == str(Path(temp_home) / '.tangoq' / 'tangoq.db'), candidates


def assert_now_playing_flow(db_path):
    from bin.beamsettings import beamSettings
    from bin.nowplayingdata import NowPlayingData

    config_data = beamSettings.loadConfigData(beamSettings.getDefaultConfigFilePath())
    config_data['Module'] = 'TangoQ'
    Path(beamSettings.getBeamConfigFilePath()).parent.mkdir(parents=True, exist_ok=True)
    beamSettings.dumpConfigData(beamSettings.getBeamConfigFilePath(), config_data)
    beamSettings.loadConfig()
    assert 'TangoQ' in beamSettings._moduleNames, beamSettings._moduleNames
    beamSettings.setSelectedModuleName('TangoQ')
    assert beamSettings.getSelectedModuleName() == 'TangoQ'
    beamSettings.setTangoQDatabasePath(db_path)

    now_playing = NowPlayingData()
    with patch('bin.modules.tangoqmodule.is_tangoq_running', return_value=True):
        now_playing.readData(beamSettings)

    assert now_playing.PlaybackStatus == 'Playing', now_playing.PlaybackStatus
    assert titles(now_playing.currentPlaylist)[:2] == ['Cortina Song', 'Corazon de Oro'], titles(now_playing.currentPlaylist)

    from bin.core import player_test
    # Windows checks for tangoq.exe, which the CI runner does not have.
    with patch('bin.modules.tangoqmodule.is_tangoq_running', return_value=True):
        result = player_test.run_test(beamSettings, 'TangoQ')
    assert result.ok, result.summary
    assert any('Next in queue' in line for line in result.details), result.details

    # Not running reports PlayerNotRunning, not an error.
    with patch('bin.modules.tangoqmodule.is_tangoq_running', return_value=False):
        result = player_test.run_test(beamSettings, 'TangoQ')
    assert not result.ok
    assert 'PlayerNotRunning' in result.summary, result.summary


def main():
    temp_home = tempfile.mkdtemp(prefix='beam-tangoq-smoke-')
    os.environ['HOME'] = temp_home
    os.environ['USERPROFILE'] = temp_home
    os.environ['LOCALAPPDATA'] = temp_home
    os.environ['APPDATA'] = temp_home

    from bin.modules import tangoqmodule

    assert_cursor_alignment(tangoqmodule)

    # First cortina playing: the cursor must not jump to its later copy.
    path = fixture(temp_home, 'first-cortina', [1, 2, 3, 4])
    playlist, status, details = run(tangoqmodule, path)
    assert status == 'Playing'
    assert details['playlistSource'] == 'history-plus-queue'
    assert titles(playlist) == ['Cortina Song', 'Corazon de Oro', 'Desde el Alma', 'Tu Olvido', 'Cortina Song', 'Una Emocion']

    # Max tanda length caps the upcoming rows.
    playlist, status, details = run(tangoqmodule, path, max_tanda_length=1)
    assert titles(playlist) == ['Cortina Song', 'Corazon de Oro', 'Desde el Alma']

    # Second copy of the cortina playing.
    path = fixture(temp_home, 'second-cortina', [1, 2, 3, 4, 5, 6, 7, 4])
    playlist, status, details = run(tangoqmodule, path)
    assert titles(playlist) == ['Cortina Song', 'Una Emocion']

    # Already-played tracks are never reported as upcoming.
    path = fixture(temp_home, 'mid-tanda', [1, 2])
    playlist, status, details = run(tangoqmodule, path)
    assert titles(playlist)[:2] == ['Nido Gaucho', 'Comme Il Faut']
    assert 'Bahia Blanca' not in titles(playlist)

    # TangoQ continues tonight's session after a restart: a newer, empty
    # History playlist must not hide it.
    path = fixture(temp_home, 'continued-session', [1, 2], add_empty_newer_session=True)
    playlist, status, details = run(tangoqmodule, path)
    assert titles(playlist)[:2] == ['Nido Gaucho', 'Comme Il Faut'], titles(playlist)

    # The playing entry was removed from the queue: continue after the last one still there.
    path = fixture(temp_home, 'hand-loaded', [1, 9])
    playlist, status, details = run(tangoqmodule, path)
    assert titles(playlist)[:2] == ['Not In Queue', 'Nido Gaucho']

    # Nothing from the queue played yet: current song only.
    path = fixture(temp_home, 'history-only', [9])
    playlist, status, details = run(tangoqmodule, path)
    assert status == 'Playing'
    assert titles(playlist) == ['Not In Queue']
    assert details['playlistSource'] == 'history-only'
    assert 'next tanda unknown' in playlist[0].ModuleMessage

    # Fresh session, nothing played yet.
    path = fixture(temp_home, 'fresh', [])
    playlist, status, details = run(tangoqmodule, path)
    assert status == 'Unknown'
    assert playlist == []
    assert 'last hour' in tangoqmodule.describe_tangoq_status_message(details)

    # First install: no History at all.
    path = fixture(temp_home, 'first-install', [], add_older_session=False)
    playlist, status, details = run(tangoqmodule, path)
    assert status == 'Unknown'
    assert 'no track played yet' in tangoqmodule.describe_tangoq_status_message(details)

    # The last play is from a past night (TangoQ's one-hour session rule).
    path = fixture(temp_home, 'stale', [1, 2], last_play_minutes_ago=90)
    playlist, status, details = run(tangoqmodule, path)
    assert status == 'Unknown'
    assert playlist == []
    assert 'last hour' in tangoqmodule.describe_tangoq_status_message(details)

    # Missing database and process not running.
    playlist, status, details = run(tangoqmodule, str(Path(temp_home) / 'missing' / 'tangoq.db'))
    assert status == 'No database'
    assert details['pathSource'] == 'explicit-missing'
    playlist, status, details = tangoqmodule.run_with_details(4, process_running=False, emit_debug_log=False)
    assert status == 'PlayerNotRunning'

    # Auto-detection of the platform default path.
    auto_path = Path(tangoqmodule.get_tangoq_database_candidates()[0])
    auto_path.parent.mkdir(parents=True, exist_ok=True)
    create_fixture_database(str(auto_path), [1, 2, 3, 4])
    playlist, status, details = tangoqmodule.run_with_details(4, process_running=True, emit_debug_log=False)
    assert status == 'Playing'
    assert details['pathSource'] == 'default'
    assert details['databasePath'] == str(auto_path)

    assert_platform_candidates(tangoqmodule, temp_home)
    assert_now_playing_flow(str(auto_path))

    print('TangoQ smoke test passed')


if __name__ == '__main__':
    main()
