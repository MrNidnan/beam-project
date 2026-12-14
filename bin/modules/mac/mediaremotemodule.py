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
# Reads the macOS system-wide "Now Playing" session (the Control Center media
# widget) - the macOS analog to smtcmodule (Windows) and mprismodule (Linux).
# Public API mirrors them exactly (aumid_friendly_name / list_sessions /
# run_with_details / run) so nowplayingsource can swap backends by platform.
#
# Since macOS 15.4 the private MediaRemote framework only answers Apple-signed
# processes. mediaremote-adapter (https://github.com/ungive/mediaremote-adapter,
# BSD-3-Clause) works around that by loading a small framework into the system
# /usr/bin/perl, which macOS still serves. Beam bundles the adapter (built by
# scripts/build_mediaremote_adapter.sh into vendor/mediaremote-adapter, shipped
# by PyInstaller as mediaremote-adapter/), so users install nothing. When
# running from source without that build, the `media-control` CLI (Homebrew,
# same author, same JSON) is used instead if it is installed.
#
# One long-lived `stream` process feeds a cache; run() only reads the cache, so
# the player poll never blocks on a subprocess. A preferred app other than the
# system's now-playing app is read with a one-shot `get --bundle-id=...`.

import atexit
import base64
import glob
import hashlib
import json
import logging
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from types import SimpleNamespace

from bin.songclass import SongObject

ADAPTER_DIRNAME = 'mediaremote-adapter'
ADAPTER_SCRIPT = 'mediaremote-adapter.pl'
ADAPTER_DYLIB = 'MediaRemoteAdapter.dylib'
ADAPTER_TEST_CLIENT = 'MediaRemoteAdapterTestClient'
FRAMEWORK_NAME = 'MediaRemoteAdapter'
PERL = '/usr/bin/perl'
# Overrides the adapter folder (a folder laid out like vendor/mediaremote-adapter).
ENV_ADAPTER_DIR = 'BEAM_MEDIAREMOTE_ADAPTER_DIR'
MEDIA_CONTROL_CANDIDATES = ('/opt/homebrew/bin/media-control', '/usr/local/bin/media-control')

# How long a first read waits for the stream's initial message (Test / Detect).
FIRST_MESSAGE_TIMEOUT = 3.0
# One-shot `get` calls (preferred app, check) are bounded by this.
GET_TIMEOUT = 5.0
# Restart back-off after the stream process exits.
RESTART_DELAY_MIN = 5.0
RESTART_DELAY_MAX = 300.0
STREAM_DEBOUNCE_MS = 250
# A preferred-app reading is reused this long before the poll asks again.
PREFERRED_TTL = 2.0
# Browsers built on WebKit report this helper as the session's bundle id, with
# the browser as its parent; a preferred browser may only be found under it.
WEBKIT_HOSTS = ('com.apple.WebKit.GPU',)

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

# Cover art is written to temp files (the cover pipeline is path-based). All
# share this prefix so they can be swept as a group; distinct from the SMTC and
# MPRIS prefixes so backends never fight over each other's files.
_COVER_PREFIX = 'beam_mediaremote_'
# The framework layout lives in its own temp folder with a prefix the cover
# sweep does not match: another Beam starting must not delete it.
_FRAMEWORK_PREFIX = 'beam_mrfw_'


def _sweep_cover_temp():
    pattern = os.path.join(tempfile.gettempdir(), _COVER_PREFIX + '*')
    for path in glob.glob(pattern):
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            pass


_sweep_cover_temp()
atexit.register(_sweep_cover_temp)


# Diagnostic logging is gated on change so the per-cycle poll does not spam.
_LAST_LOG = {}


def _log_once(tag, level, msg, *args):
    rendered = msg % args if args else msg
    if _LAST_LOG.get(tag) != rendered:
        _LAST_LOG[tag] = rendered
        logging.log(level, "mediaremotemodule: %s", rendered)


def _safe_str(value):
    return '' if value is None else str(value)


###############################################################################
# Locating the adapter
###############################################################################

def _candidate_dirs():
    override = os.environ.get(ENV_ADAPTER_DIR, '').strip()
    if override:
        yield override
    bundle_root = getattr(sys, '_MEIPASS', None)
    if bundle_root:
        yield os.path.join(bundle_root, ADAPTER_DIRNAME)
    yield os.path.join(_REPO_ROOT, 'vendor', ADAPTER_DIRNAME)


def find_bundled_adapter_dir():
    """The first folder holding the adapter script and dylib, or ''."""
    for folder in _candidate_dirs():
        if (os.path.isfile(os.path.join(folder, ADAPTER_SCRIPT))
                and os.path.isfile(os.path.join(folder, ADAPTER_DYLIB))):
            return os.path.abspath(folder)
    return ''


def find_media_control():
    found = shutil.which('media-control')
    if found:
        return found
    for path in MEDIA_CONTROL_CANDIDATES:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return ''


_FRAMEWORK_DIR = None
_FRAMEWORK_LOCK = threading.Lock()


def _framework_dir(adapter_dir):
    # The adapter script wants FOO.framework/FOO. Beam ships the bare dylib
    # (PyInstaller treats *.framework paths specially, and a flat file survives
    # onefile/.app packaging and ditto/zip unchanged), so build that layout in a
    # private temp folder with a symlink to the shipped dylib.
    global _FRAMEWORK_DIR
    with _FRAMEWORK_LOCK:
        dylib = os.path.join(adapter_dir, ADAPTER_DYLIB)
        if _FRAMEWORK_DIR and os.path.islink(os.path.join(_FRAMEWORK_DIR, FRAMEWORK_NAME)) \
                and os.path.realpath(os.path.join(_FRAMEWORK_DIR, FRAMEWORK_NAME)) == os.path.realpath(dylib):
            return _FRAMEWORK_DIR
        root = tempfile.mkdtemp(prefix=_FRAMEWORK_PREFIX)
        atexit.register(shutil.rmtree, root, True)
        framework = os.path.join(root, FRAMEWORK_NAME + '.framework')
        os.makedirs(framework)
        os.symlink(os.path.realpath(dylib), os.path.join(framework, FRAMEWORK_NAME))
        _FRAMEWORK_DIR = framework
        return framework


def _ensure_executable(path):
    # Data files can lose the executable bit in packaging; the test client must
    # be runnable. Only touches files we own (the bundle's extraction folder).
    try:
        mode = os.stat(path).st_mode
        if not mode & stat.S_IXUSR:
            os.chmod(path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:
        pass


def resolve_adapter():
    """How to run the adapter: SimpleNamespace(kind, argv, description) or None.

    kind is 'bundled' (perl + the shipped framework) or 'media-control'. argv is
    the command prefix; append the function ('get' / 'stream' / 'test') and its
    options.
    """
    adapter_dir = find_bundled_adapter_dir()
    if adapter_dir and os.path.isfile(PERL):
        argv = [PERL, os.path.join(adapter_dir, ADAPTER_SCRIPT), _framework_dir(adapter_dir)]
        test_client = os.path.join(adapter_dir, ADAPTER_TEST_CLIENT)
        if os.path.isfile(test_client):
            _ensure_executable(test_client)
            argv.append(test_client)
        return SimpleNamespace(kind='bundled', argv=argv, description='bundled adapter (%s)' % adapter_dir)
    media_control = find_media_control()
    if media_control:
        return SimpleNamespace(kind='media-control', argv=[media_control], description='media-control (%s)' % media_control)
    return None


def _unavailable_reason():
    if find_bundled_adapter_dir() and not os.path.isfile(PERL):
        return '%s is missing' % PERL
    return ('The MediaRemote adapter is not bundled with this build and media-control is not installed. '
            'Run scripts/build_mediaremote_adapter.sh (from source) or `brew install media-control`.')


###############################################################################
# Payload -> Beam
###############################################################################

# Bundle id -> friendly label. Unknown apps fall back to the bundle id.
_BUNDLE_FRIENDLY = {
    'com.spotify.client': 'Spotify',
    'com.apple.Music': 'Music',
    'com.apple.iTunes': 'iTunes',
    'com.apple.Safari': 'Safari',
    'com.apple.podcasts': 'Podcasts',
    'com.apple.QuickTimePlayerX': 'QuickTime Player',
    'com.google.Chrome': 'Google Chrome',
    'org.mozilla.firefox': 'Firefox',
    'com.microsoft.edgemac': 'Microsoft Edge',
    'com.brave.Browser': 'Brave',
    'company.thebrowser.Browser': 'Arc',
    'com.tidal.desktop': 'TIDAL',
    'com.deezer.deezer-desktop': 'Deezer',
    'com.amazon.music': 'Amazon Music',
    'org.videolan.vlc': 'VLC',
    'com.colliderli.iina': 'IINA',
    'com.swinsian.Swinsian': 'Swinsian',
    'com.coppertino.Vox': 'Vox',
    'com.vandenbe.Embrace': 'Embrace',
    'org.mixxx.mixxx': 'Mixxx',
    'com.atomixproductions.virtualdj': 'VirtualDJ',
    'com.jriver.MediaCenter': 'JRiver Media Center',
    'com.foobar2000.mac': 'foobar2000',
}


def aumid_friendly_name(bundle_id):
    # Named to match the SMTC backend's API; the "aumid" here is a bundle id.
    normalized = _safe_str(bundle_id).strip()
    if normalized == '':
        return ''
    if normalized in _BUNDLE_FRIENDLY:
        return _BUNDLE_FRIENDLY[normalized]
    lowered = normalized.lower()
    for key, name in _BUNDLE_FRIENDLY.items():
        if key.lower() == lowered:
            return name
    return normalized


def _session_id(payload):
    # Browsers and WebKit report a helper process (e.g. com.apple.WebKit.GPU)
    # with the real app as the parent; follow the app the user recognizes.
    return _safe_str(payload.get('parentApplicationBundleIdentifier')).strip() \
        or _safe_str(payload.get('bundleIdentifier')).strip()


def _status_of(payload):
    # The adapter drops media without a title, so no title means nothing to show.
    if not payload or _safe_str(payload.get('title')).strip() == '':
        return 'PlayerNotRunning'
    if payload.get('playing'):
        return 'Playing'
    return 'Paused'


_MIME_EXTENSIONS = {
    'image/jpeg': '.jpg', 'image/jpg': '.jpg', 'image/png': '.png',
    'image/gif': '.gif', 'image/bmp': '.bmp', 'image/tiff': '.tiff',
    'image/heic': '.heic', 'image/webp': '.webp',
}


def _image_extension(data, mime=''):
    if data[:3] == b'\xff\xd8\xff':
        return '.jpg'
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return '.png'
    if data[:2] == b'BM':
        return '.bmp'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return '.gif'
    return _MIME_EXTENSIONS.get(_safe_str(mime).lower(), '')


_LAST_COVER_PATH = None


def _write_cover_temp(artwork_b64, mime, key):
    # Persist cover bytes to a temp file named by a hash of the track key and
    # the artwork itself: a new path when the song or its art changes (Beam
    # compares FilePath), the same path while nothing changed.
    global _LAST_COVER_PATH
    try:
        data = base64.b64decode(artwork_b64, validate=False)
    except Exception:  # noqa: BLE001
        _log_once("cover_path", logging.INFO, "cover skipped: artwork is not base64")
        return ''
    if not data:
        return ''
    extension = _image_extension(data, mime)
    if extension == '':
        _log_once("cover_path", logging.INFO, "cover skipped: unrecognized image format (%s)", mime)
        return ''
    digest = hashlib.md5(key.encode('utf-8', 'replace') + data[:4096] + str(len(data)).encode()).hexdigest()[:12]
    path = os.path.join(tempfile.gettempdir(), '%s%s%s' % (_COVER_PREFIX, digest, extension))
    if path != _LAST_COVER_PATH or not os.path.isfile(path):
        try:
            with open(path, 'wb') as handle:
                handle.write(data)
        except OSError:
            logging.debug("mediaremotemodule: cover write failed", exc_info=True)
            return ''
        if _LAST_COVER_PATH and _LAST_COVER_PATH != path:
            try:
                os.remove(_LAST_COVER_PATH)
            except OSError:
                pass
        _LAST_COVER_PATH = path
    return path


def _payload_to_song(payload):
    song = SongObject()
    song.Title = _safe_str(payload.get('title'))
    song.Artist = _safe_str(payload.get('artist'))
    song.Album = _safe_str(payload.get('album'))
    song.Genre = _safe_str(payload.get('genre'))
    song.Composer = _safe_str(payload.get('composer'))
    artwork = payload.get('artworkData')
    if artwork:
        key = '|'.join((_session_id(payload), song.Title, song.Artist, song.Album))
        song.FilePath = _write_cover_temp(artwork, payload.get('artworkMimeType'), key)
    return song


def _build_reading(payload):
    payload = payload or {}
    status = _status_of(payload)
    song = _payload_to_song(payload) if status == 'Playing' else None
    if song is not None:
        _log_once("props", logging.DEBUG, "app=%r title=%r artist=%r album=%r cover=%s",
                  _session_id(payload), song.Title, song.Artist, song.Album, bool(song.FilePath))
    session_count = 1 if status != 'PlayerNotRunning' else 0
    return SimpleNamespace(status=status, song=song, aumid=_session_id(payload), sessionCount=session_count)


###############################################################################
# One-shot `get`
###############################################################################

def _run_get(adapter, bundle_id='', timeout=GET_TIMEOUT, artwork=True, session=''):
    """(payload or None, error or '') from one `get`.

    session, when given, keeps only an entry whose session id (parent app
    first) or bundle id is that app.
    """
    argv = list(adapter.argv) + ['get']
    if bundle_id:
        argv.append('--bundle-id=%s' % bundle_id)
    if not artwork:
        argv.append('--no-artwork')
    try:
        completed = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                                   stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, 'get timed out after %.0f s' % timeout
    except OSError as error:
        return None, str(error)
    if completed.returncode != 0:
        return None, (completed.stderr or '').strip() or 'get exited with code %d' % completed.returncode
    text = (completed.stdout or '').strip()
    if text in ('', 'null'):
        return None, ''
    try:
        value = json.loads(text)
    except ValueError as error:
        return None, 'unreadable get output: %s' % error
    entries = value if isinstance(value, list) else [value]
    entries = [entry for entry in entries if isinstance(entry, dict)]
    if session:
        entries = [entry for entry in entries
                   if session in (_session_id(entry), _safe_str(entry.get('bundleIdentifier')).strip())]
    # --bundle-id prints a list; prefer a playing entry.
    playing = [entry for entry in entries if entry.get('playing')]
    return (playing or entries or [None])[0], ''


# Parent app -> helper bundle ids seen in the stream (e.g. Safari -> WebKit.GPU).
_CHILD_IDS = {}


def _remember_child(payload):
    parent = _safe_str(payload.get('parentApplicationBundleIdentifier')).strip()
    child = _safe_str(payload.get('bundleIdentifier')).strip()
    if parent and child and parent != child:
        _CHILD_IDS.setdefault(parent, set()).add(child)


def _get_preferred(adapter, preferred):
    # Ask by the app's own id first; a browser whose session runs in a helper
    # is then looked up under the helpers it is known to use, keeping only the
    # entry whose parent is the browser.
    payload, error = _run_get(adapter, bundle_id=preferred, session=preferred)
    if payload is None and not error:
        hosts = sorted(_CHILD_IDS.get(preferred, ())) + [host for host in WEBKIT_HOSTS]
        for host in dict.fromkeys(hosts):
            if host == preferred:
                continue
            payload, error = _run_get(adapter, bundle_id=host, session=preferred)
            if payload is not None or error:
                break
    if error:
        _log_once("preferred_get", logging.INFO, "get --bundle-id=%s failed: %s", preferred, error)
    return payload


class _PreferredCache:
    """Readings of a preferred app that is not the system's now-playing app.

    Each costs a perl `get`, so a reading is reused for PREFERRED_TTL. The poll
    path never waits: it gets the last reading and refreshes in the background.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._entries = {}
        self._pending = set()

    def read(self, adapter, preferred, block):
        with self._lock:
            entry = self._entries.get(preferred)
        if entry and time.monotonic() - entry[0] < PREFERRED_TTL:
            return entry[1]
        if block:
            return self._refresh(adapter, preferred)
        with self._lock:
            if preferred not in self._pending:
                self._pending.add(preferred)
                threading.Thread(target=self._refresh_in_background, args=(adapter, preferred),
                                 name='beam-mediaremote-get', daemon=True).start()
        return entry[1] if entry else None

    def _refresh(self, adapter, preferred):
        payload = _get_preferred(adapter, preferred)
        with self._lock:
            self._entries[preferred] = (time.monotonic(), payload)
        return payload

    def _refresh_in_background(self, adapter, preferred):
        try:
            self._refresh(adapter, preferred)
        except Exception:  # noqa: BLE001
            logging.debug("mediaremotemodule: preferred read failed", exc_info=True)
        finally:
            with self._lock:
                self._pending.discard(preferred)


_PREFERRED = _PreferredCache()


###############################################################################
# Long-lived `stream`
###############################################################################

class _Stream:
    """Runs `ADAPTER stream` and keeps the latest payload.

    Restarts the process with back-off when it exits. Thread-safe reads.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._payload = None
        self._has_message = threading.Event()
        self._process = None
        self._thread = None
        self._stopping = False
        self._stderr = deque(maxlen=20)
        self.last_error = ''
        self.adapter = None
        self.started_at = 0.0

    def ensure_running(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return True
            adapter = resolve_adapter()
            if adapter is None:
                self.last_error = _unavailable_reason()
                return False
            self.adapter = adapter
            self._stopping = False
            self._thread = threading.Thread(target=self._run_loop, name='beam-mediaremote', daemon=True)
            self._thread.start()
            return True

    def _argv(self):
        argv = list(self.adapter.argv) + ['stream', '--no-diff']
        if self.adapter.kind == 'bundled':
            argv.append('--debounce=%d' % STREAM_DEBOUNCE_MS)
        return argv

    def _run_loop(self):
        delay = RESTART_DELAY_MIN
        while not self._stopping:
            started = time.monotonic()
            returncode = self._run_once()
            if self._stopping:
                return
            with self._lock:
                self._payload = None
            # A run that lasted a while was healthy: restart quickly.
            if time.monotonic() - started > 60:
                delay = RESTART_DELAY_MIN
            stderr = ' | '.join(self._stderr)
            self.last_error = 'stream exited with code %s%s' % (returncode, (': ' + stderr) if stderr else '')
            _log_once("stream_exit", logging.WARNING, "%s; restarting in %.0f s", self.last_error, delay)
            self._has_message.set()  # unblock waiters; they see no payload
            time.sleep(delay)
            delay = min(delay * 2, RESTART_DELAY_MAX)

    def _run_once(self):
        argv = self._argv()
        _log_once("stream_start", logging.INFO, "starting %s", self.adapter.description)
        try:
            process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       stdin=subprocess.DEVNULL, text=True, bufsize=1)
        except OSError as error:
            self._stderr.append(str(error))
            return 'spawn-failed'
        # Waiters released by the previous run's exit wait again for this
        # run's first message.
        self._has_message.clear()
        self._process = process
        self.started_at = time.monotonic()
        threading.Thread(target=self._drain_stderr, args=(process,), name='beam-mediaremote-err',
                         daemon=True).start()
        for line in process.stdout:
            self._handle_line(line)
        return process.wait()

    def _drain_stderr(self, process):
        for line in process.stderr:
            line = line.strip()
            if line:
                self._stderr.append(line)
                _log_once("stream_stderr", logging.INFO, "adapter: %s", line)

    def _handle_line(self, line):
        line = line.strip()
        if not line:
            return
        try:
            message = json.loads(line)
        except ValueError:
            _log_once("stream_parse", logging.INFO, "unreadable stream line: %r", line[:200])
            return
        if not isinstance(message, dict):
            return
        payload = message.get('payload')
        if not isinstance(payload, dict):
            payload = {}
        # The stream runs with --no-diff: every message is the full state.
        _remember_child(payload)
        with self._lock:
            self._payload = {key: value for key, value in payload.items() if value is not None}
            self.last_error = ''
        self._has_message.set()

    def snapshot(self, wait=0.0):
        if wait > 0:
            self._has_message.wait(wait)
        with self._lock:
            return dict(self._payload) if self._payload else None

    def has_message(self):
        return self._has_message.is_set()

    def stop(self):
        self._stopping = True
        process = self._process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=2)
            except Exception:  # noqa: BLE001
                try:
                    process.kill()
                except Exception:  # noqa: BLE001
                    pass


_STREAM = _Stream()
atexit.register(lambda: _STREAM.stop())


def _current_payload(wait):
    if not _STREAM.ensure_running():
        return None, False
    payload = _STREAM.snapshot(wait=wait if not _STREAM.has_message() else 0.0)
    return payload, True


###############################################################################
# Public API
###############################################################################

def _read(preferred_bundle_id, wait):
    """(reading or None, error)."""
    payload, running = _current_payload(wait)
    if not running:
        return None, _STREAM.last_error
    preferred = _safe_str(preferred_bundle_id).strip()
    if preferred and (payload is None or preferred not in (_session_id(payload), _safe_str(payload.get('bundleIdentifier')))):
        # The system's now-playing app is a different one: ask for the
        # preferred app directly (cached; the poll path never waits on it).
        if _STREAM.adapter.kind == 'bundled':
            payload = _PREFERRED.read(_STREAM.adapter, preferred, block=wait > 0)
        else:
            payload = None  # media-control: no per-app read; preferred app is not the active one
        if payload is None:
            return SimpleNamespace(status='PlayerNotRunning', song=None, aumid=preferred, sessionCount=0), ''
    return _build_reading(payload), ''


def list_sessions(timeout=5):
    # MediaRemote exposes one system-wide now-playing app; list that one.
    payload, running = _current_payload(min(float(timeout), FIRST_MESSAGE_TIMEOUT))
    if not running or not payload:
        return []
    session_id = _session_id(payload)
    if not session_id:
        return []
    return [{'aumid': session_id, 'name': aumid_friendly_name(session_id), 'status': _status_of(payload)}]


def run_with_details(MaxTandaLength, preferred_aumid=''):
    adapter = _STREAM.adapter or resolve_adapter()
    details = {'route': 'mediaremote (%s)' % (adapter.kind if adapter else 'none'),
               'aumid': '', 'appName': '', 'sessionCount': 0}
    if adapter is None:
        details['route'] = 'unavailable'
        details['error'] = _unavailable_reason()
        return [], 'PlayerNotRunning', details

    reading, error = _read(preferred_aumid, FIRST_MESSAGE_TIMEOUT)
    if reading is None:
        details['error'] = error or 'No media session could be read.'
        return [], 'PlayerNotRunning', details
    if _STREAM.last_error:
        details['error'] = _STREAM.last_error

    details['aumid'] = reading.aumid
    details['appName'] = aumid_friendly_name(reading.aumid)
    details['sessionCount'] = reading.sessionCount

    # Only surface a playlist while actually playing; Paused/Stopped return an
    # empty list so nowplayingdata keeps the previous reading.
    playlist = [reading.song] if (reading.status == 'Playing' and reading.song is not None) else []
    return playlist, reading.status, details


def run(MaxTandaLength, preferred_aumid=''):
    # The poll path never waits for the stream's first message: it returns
    # PlayerNotRunning until the cache fills (one poll later at most).
    try:
        reading, _error = _read(preferred_aumid, 0.0)
    except Exception:  # noqa: BLE001
        logging.debug("mediaremotemodule: read failed", exc_info=True)
        return [], 'PlayerNotRunning'
    if reading is None:
        return [], 'PlayerNotRunning'
    playlist = [reading.song] if (reading.status == 'Playing' and reading.song is not None) else []
    return playlist, reading.status


###############################################################################
# Self-check (CI / support): `beam --check-mediaremote`
###############################################################################

def self_check(require_bundled=True):
    """Verify the adapter is present and loads. Returns (ok, report dict).

    ok is False when the bundled adapter is missing (require_bundled) or perl
    cannot load it. Whether MediaRemote actually answers depends on the macOS
    session (a headless CI runner may have nothing playing), so `get` returning
    null is a pass, and `test` is reported but never fails the check.
    """
    report = {'adapterDir': find_bundled_adapter_dir(), 'perl': os.path.isfile(PERL)}
    adapter = resolve_adapter()
    report['adapter'] = adapter.description if adapter else ''
    if adapter is None or (require_bundled and adapter.kind != 'bundled'):
        report['error'] = _unavailable_reason() if adapter is None else 'bundled adapter not found'
        return False, report

    payload, error = _run_get(adapter, timeout=15, artwork=False)
    report['get'] = 'error' if error else ('null' if payload is None else 'payload')
    if payload is not None:
        report['nowPlaying'] = {'app': _session_id(payload), 'title': _safe_str(payload.get('title')),
                                'playing': bool(payload.get('playing'))}
    if error:
        report['getError'] = error
    load_failures = ('Failed to load framework', 'Framework not found', 'not found in', 'Provided path is not')
    if error and any(marker in error for marker in load_failures):
        return False, report

    if adapter.kind == 'bundled':
        try:
            completed = subprocess.run(list(adapter.argv) + ['test'], capture_output=True, text=True,
                                       timeout=20, stdin=subprocess.DEVNULL)
            report['test'] = 'entitled' if completed.returncode == 0 else 'not entitled (exit %d)' % completed.returncode
            if completed.returncode != 0 and completed.stderr:
                report['testError'] = completed.stderr.strip()[-500:]
        except subprocess.TimeoutExpired:
            report['test'] = 'timed out'
    return True, report
