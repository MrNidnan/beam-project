#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# "Test connection" for the selected media player: one entry point for every
# module, replacing the per-player "Run test" buttons of the wx Player page.
#
#   run_test(settings) -> PlayerTestResult(ok, summary, details)
#
# It reads the player once, with the same module code the display uses, and
# reports the play state and the current song. Slow (it talks to the player),
# so UIs call it off the UI thread. Never raises.

import logging
import platform
import socket
from dataclasses import dataclass, field
from typing import List


@dataclass
class PlayerTestResult:
    ok: bool
    summary: str                         # one line, e.g. "Playing — Di Sarli · El amanecer"
    details: List[str] = field(default_factory=list)   # extra diagnostic lines


def _song_summary(status, song):
    status = str(status or 'Unknown')
    if song is None:
        return status
    artist = str(getattr(song, 'Artist', '') or '').strip()
    title = str(getattr(song, 'Title', '') or '').strip()
    track = ' · '.join(part for part in (artist, title) if part)
    return status + (' — ' + track if track else '')


def _song_lines(song):
    lines = []
    for label, name in (('Artist', 'Artist'), ('Title', 'Title'), ('Album', 'Album'), ('Album artist', 'AlbumArtist'),
                        ('Genre', 'Genre'), ('Year', 'Year'), ('File path', 'FilePath')):
        value = str(getattr(song, name, '') or '').strip()
        if value:
            lines.append('{0}: {1}'.format(label, value))
    return lines


def _result_from_details(status, playlist, details, lines):
    song = playlist[0] if playlist else None
    if song is not None:
        lines = lines + _song_lines(song)
    elif details.get('error'):
        lines = lines + ['Error: {0}'.format(details['error'])]
    ok = song is not None or str(status) in ('Playing', 'Paused', 'Stopped')
    if details.get('error') and song is None:
        ok = False
    return PlayerTestResult(ok, _song_summary(status, song), lines)


def _mixxx_module():
    system = platform.system()
    if system == 'Windows':
        from bin.modules.win import mixxxmodule
    elif system == 'Darwin':
        from bin.modules.mac import mixxxmodule
    else:
        from bin.modules.lin import mixxxmodule
    return mixxxmodule


def _test_mixxx(settings):
    module = _mixxx_module()
    playlist, status, details = module.run_with_details(settings.getMaxTandaLength(), [])
    lines = ['Database path: {0}'.format(details.get('databasePath', '')),
             'Path source: {0}'.format(details.get('pathSource', '')),
             'Metadata source: {0}'.format(details.get('metadataSource', ''))]
    if details.get('schemaMissingColumns'):
        lines.append('Schema missing columns: {0}'.format(', '.join(details['schemaMissingColumns'])))
    result = _result_from_details(status, playlist, details, lines)
    if not playlist and not details.get('error'):
        try:
            result.details.append(module.mixxxutils.describe_mixxx_status_message(details, include_database_path=True))
        except Exception:
            pass
    return result


def _test_tangoq(settings):
    from bin.modules import tangoqmodule
    playlist, status, details = tangoqmodule.run_with_details(settings.getMaxTandaLength(), [], emit_debug_log=False)
    lines = ['Database path: {0}'.format(details.get('databasePath', '')),
             'Path source: {0}'.format(details.get('pathSource', '')),
             'Metadata source: {0}'.format(details.get('metadataSource', ''))]
    if len(playlist) > 1:
        lines.append('Next in queue: {0} - {1}'.format(playlist[1].Artist, playlist[1].Title))
    if details.get('schemaMissingColumns'):
        lines.append('Schema missing columns: {0}'.format(', '.join(details['schemaMissingColumns'])))
    result = _result_from_details(status, playlist, details, lines)
    if not playlist and not details.get('error'):
        result.details.append(tangoqmodule.describe_tangoq_status_message(details, include_database_path=True))
    return result


def _test_now_playing(settings):
    from bin.modules import nowplayingsource
    if not nowplayingsource.is_available():
        return PlayerTestResult(False, 'Now Playing is only available on Windows (SMTC), Linux (MPRIS) and macOS (MediaRemote).')
    playlist, status, details = nowplayingsource.run_with_details(settings.getMaxTandaLength(),
                                                                  settings.getSMTCPreferredApp())
    lines = ['App: {0}'.format(details.get('appName', '') or details.get('aumid', '') or '(none)'),
             'Sessions detected: {0}'.format(details.get('sessionCount', 0))]
    return _result_from_details(status, playlist, details, lines)


def _test_foobar(settings):
    if platform.system() != 'Windows':
        return PlayerTestResult(False, 'Foobar2000 is only available on Windows.')
    from bin.modules.win import foobar2kmodule
    playlist, status, details = foobar2kmodule.run_with_details(settings.getMaxTandaLength(), emit_debug_log=False)
    lines = ['Base URL: {0}'.format(details.get('baseUrl', '')),
             'Authentication: {0}'.format(details.get('authMode', ''))]
    return _result_from_details(status, playlist, details, lines)


def _test_virtualdj_windows(settings):
    from bin.modules import virtualdjmodule
    playlist, status, details = virtualdjmodule.run_with_details(settings.getMaxTandaLength(), [],
                                                                 emit_debug_log=False)
    lines = ['Integration: {0}'.format(details.get('integrationMode', '')),
             'Route: {0}'.format(details.get('route', 'unknown'))]
    if details.get('route') in ('history', 'fallback-history'):
        lines.append('History file: {0}'.format(details.get('historyFilePath', '')))
    else:
        lines.append('Base URL: {0}'.format(details.get('baseUrl', '')))
    return _result_from_details(status, playlist, details, lines)


def probe_port(port, host='0.0.0.0'):
    """None if `port` can be bound now, else the OSError."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind((host, int(port)))
    except OSError as error:
        return error
    finally:
        probe.close()
    return None


def _test_icecast(settings):
    from bin.modules import icecastmodule
    port = settings.getIcecastPort()
    active = icecastmodule.active_listener()
    if active is not None:
        return PlayerTestResult(True, 'Listening on port {0} for Traktor/Icecast metadata.'.format(active.port))
    error = probe_port(port)
    if error is None:
        return PlayerTestResult(True, 'Port {0} is free; Beam will listen on it.'.format(port))
    return PlayerTestResult(False, 'Port {0} is not available: {1}'.format(port, error),
                            ['Another program may hold the port. Choose a different port.'])


def _test_generic(settings):
    # Every other module: read once through the same dispatch as the display.
    from bin.nowplayingdata import NowPlayingData
    reader = NowPlayingData()
    reader.readData(settings)
    song = reader.currentPlaylist[0] if reader.currentPlaylist else None
    status = reader.PlaybackStatus or 'No answer'
    lines = _song_lines(song) if song is not None else []
    if reader.StatusMessage and reader.StatusMessage != status:
        lines.insert(0, 'Status: {0}'.format(reader.StatusMessage))
    ok = song is not None or status in ('Playing', 'Paused', 'Stopped')
    return PlayerTestResult(ok, _song_summary(status, song), lines)


def run_test(settings, module_name=None):
    module_name = module_name or settings.getSelectedModuleName()
    try:
        if module_name == 'Mixxx':
            result = _test_mixxx(settings)
        elif module_name == 'TangoQ':
            result = _test_tangoq(settings)
        elif module_name == 'Now Playing':
            result = _test_now_playing(settings)
        elif module_name == 'Foobar2000':
            result = _test_foobar(settings)
        elif module_name == 'VirtualDJ' and platform.system() == 'Windows':
            result = _test_virtualdj_windows(settings)
        elif module_name == 'Icecast':
            result = _test_icecast(settings)
        else:
            result = _test_generic(settings)
    except Exception as error:
        logging.error('Player test (%s) failed: %s', module_name, error, exc_info=True)
        return PlayerTestResult(False, '{0} test failed: {1}'.format(module_name, error))
    logging.info('Player test (%s): %s', module_name, result.summary)
    return result


###############################################################################
# Now Playing (SMTC / MPRIS / MediaRemote) source choices
###############################################################################
ACTIVE_SESSION_LABEL = 'Active session'


def smtc_choices(preferred_app, sessions=None):
    """[(label, aumid)] for the Now Playing source dropdown.

    Always offers 'Active session' (''). The configured app stays listed even
    when it has no live session, so its setting is not lost.
    """
    choices = [(ACTIVE_SESSION_LABEL, '')]
    for session in (sessions or []):
        aumid = str(session.get('aumid') or '').strip()
        if not aumid or any(existing == aumid for _, existing in choices):
            continue
        label = session.get('name') or aumid
        if session.get('status'):
            label = '{0} ({1})'.format(label, session['status'])
        choices.append((label, aumid))
    preferred_app = str(preferred_app or '').strip()
    if preferred_app and not any(aumid == preferred_app for _, aumid in choices):
        try:
            from bin.modules import nowplayingsource
            label = nowplayingsource.aumid_friendly_name(preferred_app) or preferred_app
        except Exception:
            label = preferred_app
        choices.append((label, preferred_app))
    return choices


def list_now_playing_sessions():
    """(sessions, error message or '')."""
    try:
        from bin.modules import nowplayingsource
        if not nowplayingsource.is_available():
            return [], 'Now Playing is only available on Windows (SMTC), Linux (MPRIS) and macOS (MediaRemote).'
        return nowplayingsource.list_sessions(), ''
    except Exception as error:
        return [], str(error)
