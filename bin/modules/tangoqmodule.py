# -*- encoding: utf-8 -*-
#    Copyright (C) 2014 Mikael Holber http://www.beam-project.com
#
#    This program is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 2 of the License, or
#    (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with this program; if not, write to the Free Software
#    Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#    or download it from http://www.gnu.org/licenses/gpl.txt
#
#
# TangoQ (https://github.com/seemantadutta/tangoq) is a Mixxx fork for tango
# DJs. It keeps the Mixxx library schema but differs in two ways that matter
# to Beam:
#
#   * Its settings folder and database file are its own (``tangoq.db`` in a
#     ``TangoQ`` folder), so the Mixxx paths never find it.
#   * Its queue runs in "Keep Queue" mode: played tracks stay in the Auto DJ
#     playlist and an in-memory cursor marks the current one. The Mixxx query
#     (which assumes played tracks are removed from the top) would report
#     already-played tracks as upcoming.
#
# The cursor is not stored in the database, but every play is appended to the
# current History session, so Beam takes the current song from History and
# locates it in the queue by matching the recent play sequence.

import logging
import os
import platform

from bin.beamsettings import beamSettings
from bin.modules import mixxxutils
from bin.songclass import SongObject


TANGOQ_ROUTE = 'sqlite'
TANGOQ_DB_FILENAME = 'tangoq.db'
TANGOQ_PROCESS_NAME = 'tangoq.exe'
TANGOQ_STATE_MODEL = 'sqlite-history-cursor'

TANGOQ_PLAYLIST_HISTORY_QUEUE = 'history-plus-queue'
TANGOQ_PLAYLIST_HISTORY_ONLY = 'history-only'
TANGOQ_PLAYLIST_STALE = 'stale-history'

# TangoQ continues a History session only when its last play is less than an
# hour old (SetlogFeature kContinueWithinSecs); older plays belong to a past
# night and must not be shown as playing now.
TANGOQ_SESSION_CONTINUE_SECS = 60 * 60

TANGOQ_STATUS_NO_DATABASE = mixxxutils.MIXXX_STATUS_NO_DATABASE
TANGOQ_STATUS_PLAYING = mixxxutils.MIXXX_STATUS_PLAYING
TANGOQ_STATUS_PLAYER_NOT_RUNNING = mixxxutils.MIXXX_STATUS_PLAYER_NOT_RUNNING
TANGOQ_STATUS_UNKNOWN = mixxxutils.MIXXX_STATUS_UNKNOWN
TANGOQ_STATUS_STOPPED = mixxxutils.MIXXX_STATUS_STOPPED

# Mixxx playlist "hidden" types (PlaylistDAO::HiddenType).
PLAYLIST_HIDDEN_AUTODJ = 1
PLAYLIST_HIDDEN_HISTORY = 2

# How many recent History rows are used to locate the cursor in the queue,
# and how many of them may be skipped when the newest plays are not queue
# entries (a track loaded to a deck by hand).
HISTORY_ALIGNMENT_DEPTH = 32
HISTORY_ALIGNMENT_MAX_SKIP = 3


def run(maxtandalength, lastplaylist=None):
    playlist, playback_status, _ = run_with_details(maxtandalength, lastplaylist)
    return playlist, playback_status


def run_with_details(maxtandalength, lastplaylist=None, sqlite_path=None, process_running=None, emit_debug_log=True):
    _ = lastplaylist
    details = build_tangoq_details()

    if process_running is None:
        process_running = is_tangoq_running()
    if process_running is False:
        return finalize_tangoq_result(TANGOQ_STATUS_PLAYER_NOT_RUNNING, details, emit_debug_log=emit_debug_log)

    resolved_path, path_source = resolve_tangoq_database_path(sqlite_path)
    details['databasePath'] = resolved_path
    details['pathSource'] = path_source

    if resolved_path == '':
        if path_source == 'configured-missing':
            details['error'] = 'Configured TangoQ database path does not exist.'
        elif path_source == 'explicit-missing':
            details['error'] = 'Explicit TangoQ database path does not exist.'
        else:
            details['error'] = 'No TangoQ database file was found in the expected locations.'
        return finalize_tangoq_result(TANGOQ_STATUS_NO_DATABASE, details, emit_debug_log=emit_debug_log)

    try:
        sqliteconn = mixxxutils.open_mixxx_database(resolved_path)
    except Exception as error:
        logging.debug('TangoQ database open failed: %s', error, exc_info=True)
        details['error'] = str(error)
        return finalize_tangoq_result(TANGOQ_STATUS_NO_DATABASE, details, emit_debug_log=emit_debug_log)

    try:
        playlist, playlist_source, schema_details = getplaylist(sqliteconn, maxtandalength)
    except Exception as error:
        logging.debug('TangoQ playlist query failed: %s', error, exc_info=True)
        details['error'] = str(error)
        return finalize_tangoq_result(TANGOQ_STATUS_NO_DATABASE, details, emit_debug_log=emit_debug_log)
    finally:
        sqliteconn.close()

    details['playlistSource'] = playlist_source
    details.update(schema_details)
    details['metadataSource'] = describe_tangoq_metadata_source(playlist_source)
    if playlist:
        playlist[0].ModuleMessage = describe_tangoq_status_message(dict(details, status=TANGOQ_STATUS_PLAYING))
        return finalize_tangoq_result(TANGOQ_STATUS_PLAYING, details, playlist=playlist, emit_debug_log=emit_debug_log)

    if playlist_source == TANGOQ_PLAYLIST_STALE:
        details['metadataSource'] = 'Last TangoQ play is more than an hour old'
    else:
        details['metadataSource'] = 'No track played yet in the current TangoQ session'
    return finalize_tangoq_result(TANGOQ_STATUS_UNKNOWN, details, emit_debug_log=emit_debug_log)


###############################################################
#
# Queue reading
#
###############################################################

def getplaylist(sqliteconn, maxtandalength):
    schema_details = mixxxutils.inspect_mixxx_schema(sqliteconn)
    missing_columns = schema_details.get('schemaMissingColumns', [])

    history_rows = fetch_history_rows(sqliteconn, missing_columns)
    if not history_rows:
        return [], '', schema_details
    last_play_age = history_rows[0]['last_play_age_secs']
    if last_play_age is not None and last_play_age >= TANGOQ_SESSION_CONTINUE_SECS:
        return [], TANGOQ_PLAYLIST_STALE, schema_details

    queue_rows = fetch_queue_rows(sqliteconn, missing_columns)
    history_ids = [row['track_id'] for row in history_rows]
    cursor_index = locate_queue_cursor([row['track_id'] for row in queue_rows], history_ids)

    upcoming_limit = max(0, int(maxtandalength)) + 1
    if cursor_index is None:
        upcoming_rows = []
        playlist_source = TANGOQ_PLAYLIST_HISTORY_ONLY
    else:
        upcoming_rows = queue_rows[cursor_index + 1:cursor_index + 1 + upcoming_limit]
        playlist_source = TANGOQ_PLAYLIST_HISTORY_QUEUE

    playlist = [row_to_song(history_rows[0])]
    playlist.extend(row_to_song(row) for row in upcoming_rows)
    return playlist, playlist_source, schema_details


def locate_queue_cursor(queue_ids, history_ids):
    """Index in queue_ids of the entry that played last, or None.

    history_ids is newest first. TangoQ keeps played tracks in the queue, so
    the playing entry is the one whose predecessors in the queue best match
    the play history. Matching the sequence, not only the track, keeps a
    reused cortina from resolving to its other copy. When the newest plays
    are not in the queue at all (the entry was removed after it played), the
    next older play is used.
    """
    if not queue_ids or not history_ids:
        return None

    for skip in range(0, min(HISTORY_ALIGNMENT_MAX_SKIP, len(history_ids) - 1) + 1):
        recent = history_ids[skip:]
        best_index = None
        best_score = -1
        for index, track_id in enumerate(queue_ids):
            if track_id != recent[0]:
                continue
            score = 0
            while (score + 1 < len(recent) and index - score - 1 >= 0
                   and queue_ids[index - score - 1] == recent[score + 1]):
                score += 1
            # Ties keep the earliest copy: the set walks the queue top down.
            if score > best_score:
                best_index = index
                best_score = score
        if best_index is not None:
            return best_index

    return None


def fetch_history_rows(sqliteconn, missing_columns):
    # pl_datetime_added is UTC (CURRENT_TIMESTAMP), as is sqlite's 'now'.
    age_column = "(julianday('now') - julianday(pt.pl_datetime_added)) * 86400.0 as last_play_age_secs"
    sql = (
        'select ' + ', '.join(song_select_columns(missing_columns) + [age_column]) +
        ' from PlaylistTracks pt' +
        ' join library li ON pt.track_id = li.id' +
        ' join track_locations tl ON tl.id = li.location' +
        # The session holding the latest play, as TangoQ picks it
        # (SetlogFeature::tangoSessionToContinue): after a restart TangoQ
        # keeps logging to the night's session, so the newest History id can
        # be an empty or older session.
        ' where pt.playlist_id = (' +
        '     select hp.playlist_id from PlaylistTracks hp' +
        '     join Playlists hpl ON hpl.id = hp.playlist_id' +
        '     where hpl.hidden = ?' +
        '     order by hp.pl_datetime_added desc, hp.id desc' +
        '     limit 1)' +
        ' order by pt.position desc' +
        ' limit ?'
    )
    return execute_rows(sqliteconn, sql, (PLAYLIST_HIDDEN_HISTORY, HISTORY_ALIGNMENT_DEPTH))


def fetch_queue_rows(sqliteconn, missing_columns):
    sql = (
        'select ' + ', '.join(song_select_columns(missing_columns)) +
        ' from PlaylistTracks pt' +
        ' join library li ON pt.track_id = li.id' +
        ' join track_locations tl ON tl.id = li.location' +
        ' where pt.playlist_id = (select min(id) from Playlists where hidden = ?)' +
        ' order by pt.position'
    )
    return execute_rows(sqliteconn, sql, (PLAYLIST_HIDDEN_AUTODJ,))


def song_select_columns(missing_columns):
    return [
        'li.id as track_id',
        'li.artist as artist',
        'li.album as album',
        'li.title as title',
        'li.genre as genre',
        mixxxutils.get_library_column_sql('comment', missing_columns),
        mixxxutils.get_library_column_sql('composer', missing_columns),
        'li.year as year',
        mixxxutils.get_library_column_sql('album_artist', missing_columns),
        'tl.location as file_path',
    ]


def execute_rows(sqliteconn, sql, parameters):
    cursor = sqliteconn.cursor()
    try:
        cursor.execute(sql, parameters)
        return cursor.fetchall()
    finally:
        cursor.close()


def row_to_song(row):
    song = SongObject()
    song.Artist = row['artist']
    song.Album = row['album']
    song.Title = row['title']
    song.Genre = row['genre']
    song.Comment = row['comment']
    song.Composer = row['composer']
    song.Year = row['year']
    song.AlbumArtist = row['album_artist']
    song.FilePath = row['file_path']
    song.sanitizeFields()
    return song


###############################################################
#
# Database location and process detection
#
###############################################################

def is_tangoq_running():
    """True/False on Windows; None (unknown) elsewhere, like the Mixxx module."""
    if platform.system() != 'Windows':
        return None
    try:
        from bin.modules.win import winutils
        return bool(winutils.applicationrunning(TANGOQ_PROCESS_NAME))
    except Exception as error:
        logging.debug('TangoQ process check failed: %s', error, exc_info=True)
        return None


def get_configured_tangoq_database_path():
    if not hasattr(beamSettings, '_beamConfigData'):
        return ''
    path_getter = getattr(beamSettings, 'getTangoQDatabasePath', None)
    if callable(path_getter):
        return mixxxutils.normalize_mixxx_path(path_getter())
    return ''


def resolve_tangoq_database_path(explicit_path=None):
    normalized_explicit_path = mixxxutils.normalize_mixxx_path(explicit_path)
    if normalized_explicit_path:
        if os.path.isfile(normalized_explicit_path):
            return normalized_explicit_path, 'explicit'
        return '', 'explicit-missing'

    configured_path = get_configured_tangoq_database_path()
    if configured_path:
        if os.path.isfile(configured_path):
            return configured_path, 'configured'
        return '', 'configured-missing'

    candidates = get_tangoq_database_candidates()
    for index, candidate_path in enumerate(candidates):
        if os.path.isfile(candidate_path):
            return candidate_path, 'default' if index == 0 else 'auto'

    return '', 'auto'


def get_tangoq_database_candidates():
    home_directory = os.path.expanduser('~')
    folders = []

    system = platform.system()
    if system == 'Windows':
        local_app_data = os.environ.get('LOCALAPPDATA', '').strip()
        roaming_app_data = os.environ.get('APPDATA', '').strip()
        if local_app_data:
            folders.append(os.path.join(local_app_data, 'TangoQ'))
        if roaming_app_data:
            folders.append(os.path.join(roaming_app_data, 'TangoQ'))
        folders.append(os.path.join(home_directory, 'AppData', 'Local', 'TangoQ'))
    elif system == 'Darwin':
        folders.append(os.path.join(home_directory, 'Library', 'Containers', 'io.github.seemantadutta.tangoq',
                                    'Data', 'Library', 'Application Support', 'TangoQ'))
        folders.append(os.path.join(home_directory, 'Library', 'Application Support', 'TangoQ'))
    else:
        folders.append(os.path.join(home_directory, '.tangoq'))
        folders.append(os.path.join(home_directory, '.local', 'share', 'tangoq'))

    candidates = []
    # tangoq.db everywhere first; an older build may still name it mixxxdb.sqlite.
    for filename in (TANGOQ_DB_FILENAME, mixxxutils.MIXXX_DB_FILENAME):
        for folder in folders:
            candidate = mixxxutils.normalize_mixxx_path(os.path.join(folder, filename))
            if candidate and candidate not in candidates:
                candidates.append(candidate)
    return candidates


###############################################################
#
# Diagnostics
#
###############################################################

def build_tangoq_details():
    return {
        'route': TANGOQ_ROUTE,
        'status': TANGOQ_STATUS_STOPPED,
        'databasePath': '',
        'pathSource': '',
        'playlistSource': '',
        'metadataSource': '',
        'stateModel': TANGOQ_STATE_MODEL,
        'schemaFlavor': mixxxutils.MIXXX_SCHEMA_CURRENT,
        'schemaMissingColumns': [],
        'candidatePaths': get_tangoq_database_candidates(),
    }


def finalize_tangoq_result(status, details, playlist=None, emit_debug_log=True):
    details['status'] = status
    if emit_debug_log:
        logging.debug(
            'TangoQ poll status=%s pathSource=%s databasePath=%s playlistSource=%s metadataSource=%s',
            details.get('status', ''),
            details.get('pathSource', ''),
            details.get('databasePath', ''),
            details.get('playlistSource', ''),
            details.get('metadataSource', ''),
        )
    return playlist or [], status, details


def describe_tangoq_metadata_source(playlist_source):
    if playlist_source == TANGOQ_PLAYLIST_HISTORY_QUEUE:
        return 'History row plus TangoQ queue after it'
    if playlist_source == TANGOQ_PLAYLIST_HISTORY_ONLY:
        return 'History row only (playing track not found in the TangoQ queue)'
    return 'TangoQ sqlite library metadata'


def describe_tangoq_status_message(details, include_database_path=False):
    message_parts = []
    status = details.get('status', '')

    if status == TANGOQ_STATUS_PLAYER_NOT_RUNNING:
        message_parts.append('TangoQ player process not running')
    elif status == TANGOQ_STATUS_NO_DATABASE:
        message_parts.append('TangoQ database unavailable')
    elif status == TANGOQ_STATUS_UNKNOWN and details.get('playlistSource') == TANGOQ_PLAYLIST_STALE:
        message_parts.append('no TangoQ track started in the last hour')
    elif status == TANGOQ_STATUS_UNKNOWN:
        message_parts.append('no track played yet in this TangoQ session')
    elif details.get('playlistSource') == TANGOQ_PLAYLIST_HISTORY_ONLY:
        message_parts.append('playing track not in queue, next tanda unknown')

    if details.get('pathSource'):
        message_parts.append('path=' + str(details.get('pathSource')))

    if details.get('schemaFlavor') == mixxxutils.MIXXX_SCHEMA_LEGACY:
        message_parts.append('legacy schema missing ' + '/'.join(details.get('schemaMissingColumns', [])))

    if include_database_path and details.get('databasePath'):
        message_parts.append('db=' + str(details.get('databasePath')))

    if details.get('error'):
        message_parts.append(str(details.get('error')))

    return ', '.join(message_parts)
