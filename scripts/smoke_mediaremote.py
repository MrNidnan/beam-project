#!/usr/bin/env python

# Smoke test for the macOS MediaRemote "Now Playing" backend
# (bin.modules.mac.mediaremotemodule). Mirrors smoke_smtc.py / smoke_mpris.py:
# the adapter is replaced by a tiny Python script that speaks the adapter's
# command line and JSON (get / stream), so the module's logic - payload
# mapping, stream caching, preferred-app reads, cover files - is tested on any
# platform. The real adapter is checked on macOS CI by `beam --check-mediaremote`.

import base64
import json
import os
import sys
import tempfile
import textwrap
import time
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# A 1x1 PNG.
PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
)

NOW_PLAYING = {
    'bundleIdentifier': 'com.spotify.client',
    'title': 'La Yumba',
    'artist': 'Osvaldo Pugliese',
    'album': 'Ausencia',
    'genre': 'Tango',
    'playing': True,
    'artworkMimeType': 'image/png',
    'artworkData': base64.b64encode(PNG).decode('ascii'),
}

PREFERRED = {
    'bundleIdentifier': 'com.apple.WebKit.GPU',
    'parentApplicationBundleIdentifier': 'com.apple.Safari',
    'title': 'Gallo Ciego',
    'artist': 'Pugliese',
    'playing': True,
}

# Fake adapter: argv[1] is a JSON file with {"now": payload, "apps": [payload, ...]}.
# Like the real one, `get --bundle-id=X` matches a session's own bundle id, not
# its parent app.
FAKE_ADAPTER = textwrap.dedent('''
    import json, sys, time
    state = json.load(open(sys.argv[1]))
    args = sys.argv[2:]
    function = args[0]
    options = args[1:]
    if function == 'get':
        bundle = [o.split('=', 1)[1] for o in options if o.startswith('--bundle-id=')]
        if bundle:
            print(json.dumps([app for app in state['apps'] if app.get('bundleIdentifier') == bundle[0]]))
        else:
            print(json.dumps(state['now']))
    elif function == 'stream':
        assert '--no-diff' in options, options
        print(json.dumps({'type': 'data', 'diff': False, 'payload': state['now'] or {}}), flush=True)
        time.sleep(30)
    elif function == 'test':
        sys.exit(0)
    else:
        sys.exit('bad function ' + function)
''')


def make_fake_adapter(tmp, now, apps=None):
    script = Path(tmp) / 'fake_adapter.py'
    script.write_text(FAKE_ADAPTER, encoding='utf-8')
    state = Path(tmp) / 'state.json'
    state.write_text(json.dumps({'now': now, 'apps': apps or []}), encoding='utf-8')
    return SimpleNamespace(kind='bundled', argv=[sys.executable, str(script), str(state)],
                           description='fake adapter')


def fresh_module(adapter):
    from bin.modules.mac import mediaremotemodule as module
    module._STREAM.stop()
    module._STREAM = module._Stream()
    module.resolve_adapter = lambda: adapter
    module._PREFERRED = module._PreferredCache()
    module._CHILD_IDS.clear()
    return module


# --- pure helpers ---------------------------------------------------------------

def test_friendly_name():
    from bin.modules.mac import mediaremotemodule as module
    assert module.aumid_friendly_name('com.spotify.client') == 'Spotify'
    assert module.aumid_friendly_name('com.foobar2000.mac') == 'foobar2000'
    assert module.aumid_friendly_name('COM.APPLE.MUSIC') == 'Music'
    assert module.aumid_friendly_name('org.example.player') == 'org.example.player'
    assert module.aumid_friendly_name('') == ''
    assert module.aumid_friendly_name(None) == ''


def test_status_and_session_id():
    from bin.modules.mac import mediaremotemodule as module
    assert module._status_of(None) == 'PlayerNotRunning'
    assert module._status_of({}) == 'PlayerNotRunning'
    assert module._status_of({'bundleIdentifier': 'x', 'title': ''}) == 'PlayerNotRunning'
    assert module._status_of({'title': 'A', 'playing': True}) == 'Playing'
    assert module._status_of({'title': 'A', 'playing': False}) == 'Paused'
    assert module._session_id(PREFERRED) == 'com.apple.Safari'
    assert module._session_id(NOW_PLAYING) == 'com.spotify.client'


def test_payload_to_song_writes_cover():
    from bin.modules.mac import mediaremotemodule as module
    song = module._payload_to_song(NOW_PLAYING)
    assert song.Title == 'La Yumba'
    assert song.Artist == 'Osvaldo Pugliese'
    assert song.Album == 'Ausencia'
    assert song.Genre == 'Tango'
    assert song.FilePath.endswith('.png'), song.FilePath
    assert os.path.basename(song.FilePath).startswith('beam_mediaremote_')
    assert Path(song.FilePath).read_bytes() == PNG
    # Same song, same art: same file. No art: no cover.
    assert module._payload_to_song(NOW_PLAYING).FilePath == song.FilePath
    assert module._payload_to_song(PREFERRED).FilePath == ''


def test_stream_messages_replace_state():
    from bin.modules.mac import mediaremotemodule as module
    stream = module._Stream()
    stream._handle_line(json.dumps({'type': 'data', 'diff': False, 'payload': {'title': 'A', 'artist': 'B', 'playing': True}}))
    stream._handle_line(json.dumps({'type': 'data', 'diff': False, 'payload': {'title': 'A', 'artist': None, 'playing': False}}))
    stream._handle_line('not json')
    assert stream.snapshot() == {'title': 'A', 'playing': False}, stream.snapshot()
    # A browser's helper id is remembered under the browser.
    stream._handle_line(json.dumps({'type': 'data', 'diff': False, 'payload': PREFERRED}))
    assert 'com.apple.WebKit.GPU' in module._CHILD_IDS.get('com.apple.Safari', ())
    stream._handle_line(json.dumps({'type': 'data', 'diff': False, 'payload': {}}))
    assert stream.snapshot() is None


# --- through the fake adapter ------------------------------------------------------

def test_run_with_details_playing(tmp):
    module = fresh_module(make_fake_adapter(tmp, NOW_PLAYING))
    playlist, status, details = module.run_with_details(4, '')
    assert status == 'Playing', (status, details)
    assert details['route'] == 'mediaremote (bundled)', details
    assert details['appName'] == 'Spotify'
    assert details['sessionCount'] == 1
    assert len(playlist) == 1 and playlist[0].Title == 'La Yumba'
    # The poll path reads the same cache without waiting.
    playlist, status = module.run(4, '')
    assert status == 'Playing' and playlist[0].Artist == 'Osvaldo Pugliese'
    assert module.list_sessions() == [{'aumid': 'com.spotify.client', 'name': 'Spotify', 'status': 'Playing'}]
    module._STREAM.stop()


def test_paused_returns_empty_playlist(tmp):
    paused = dict(NOW_PLAYING, playing=False)
    module = fresh_module(make_fake_adapter(tmp, paused))
    playlist, status, details = module.run_with_details(4, '')
    assert status == 'Paused', status
    assert playlist == []
    module._STREAM.stop()


def test_nothing_playing(tmp):
    module = fresh_module(make_fake_adapter(tmp, None))
    playlist, status, details = module.run_with_details(4, '')
    assert status == 'PlayerNotRunning', status
    assert playlist == []
    assert module.list_sessions() == []
    module._STREAM.stop()


def test_preferred_app_uses_bundle_id_get(tmp):
    foobar = {'bundleIdentifier': 'com.foobar2000.mac', 'title': 'Recuerdo', 'artist': 'Pugliese', 'playing': True}
    module = fresh_module(make_fake_adapter(tmp, NOW_PLAYING, [PREFERRED, foobar]))
    # A plain app is found under its own bundle id.
    playlist, status, details = module.run_with_details(4, 'com.foobar2000.mac')
    assert status == 'Playing', (status, details)
    assert details['appName'] == 'foobar2000'
    assert playlist[0].Title == 'Recuerdo'
    # Safari's session runs in a WebKit helper: found under the helper's id.
    playlist, status, details = module.run_with_details(4, 'com.apple.Safari')
    assert status == 'Playing', (status, details)
    assert details['appName'] == 'Safari'
    assert playlist[0].Title == 'Gallo Ciego'
    # A preferred app with no session is reported as not running.
    playlist, status, details = module.run_with_details(4, 'org.example.missing')
    assert status == 'PlayerNotRunning' and playlist == []
    module._STREAM.stop()


def test_poll_does_not_wait_for_preferred_get(tmp):
    foobar = {'bundleIdentifier': 'com.foobar2000.mac', 'title': 'Recuerdo', 'playing': True}
    module = fresh_module(make_fake_adapter(tmp, NOW_PLAYING, [foobar]))
    module.run_with_details(4, '')  # stream has its first message
    calls = []
    real_get = module._get_preferred

    def slow_get(adapter, preferred):
        calls.append(preferred)
        time.sleep(0.5)
        return real_get(adapter, preferred)

    module._get_preferred = slow_get
    try:
        started = time.monotonic()
        playlist, status = module.run(4, 'com.foobar2000.mac')
        assert time.monotonic() - started < 0.3, 'run() waited on the preferred get'
        assert status == 'PlayerNotRunning' and playlist == []
        # Polls while the get runs start no second one.
        module.run(4, 'com.foobar2000.mac')
        deadline = time.monotonic() + 10
        while status != 'Playing' and time.monotonic() < deadline:
            time.sleep(0.1)
            playlist, status = module.run(4, 'com.foobar2000.mac')
        assert status == 'Playing' and playlist[0].Title == 'Recuerdo', status
        # Within the TTL the cached reading is reused.
        module.run(4, 'com.foobar2000.mac')
        assert calls == ['com.foobar2000.mac'], calls
    finally:
        module._get_preferred = real_get
        module._STREAM.stop()


def test_framework_dir_survives_cover_sweep(tmp):
    if os.name == 'nt':
        return  # symlinks need privileges on Windows; the layout is macOS-only
    from bin.modules.mac import mediaremotemodule as module
    folder = Path(tmp) / 'fw-adapter'
    folder.mkdir()
    (folder / module.ADAPTER_DYLIB).write_bytes(b'')
    module._FRAMEWORK_DIR = None
    framework = module._framework_dir(str(folder))
    module._sweep_cover_temp()  # what another Beam does when it starts
    assert os.path.islink(os.path.join(framework, module.FRAMEWORK_NAME)), framework
    module._FRAMEWORK_DIR = None


def test_unavailable():
    from bin.modules.mac import mediaremotemodule as module
    module._STREAM.stop()
    module._STREAM = module._Stream()
    module.resolve_adapter = lambda: None
    # The adapter is committed in vendor/, so the reason depends on the host
    # (no /usr/bin/perl off macOS): pin both cases instead of reading the repo.
    real_find = module.find_bundled_adapter_dir
    try:
        module.find_bundled_adapter_dir = lambda: ''
        playlist, status, details = module.run_with_details(4, '')
        assert status == 'PlayerNotRunning' and playlist == []
        assert details['route'] == 'unavailable'
        assert 'media-control' in details['error'], details['error']
        assert module.run(4, '') == ([], 'PlayerNotRunning')

        module.find_bundled_adapter_dir = lambda: '/somewhere/mediaremote-adapter'
        real_perl = module.PERL
        module.PERL = os.path.join(tempfile.gettempdir(), 'beam-no-such-perl')
        try:
            playlist, status, details = module.run_with_details(4, '')
            assert details['route'] == 'unavailable'
            assert 'is missing' in details['error'], details['error']
        finally:
            module.PERL = real_perl
    finally:
        module.find_bundled_adapter_dir = real_find


def test_bundled_adapter_layout(tmp):
    # find_bundled_adapter_dir honours the override folder.
    from bin.modules.mac import mediaremotemodule as module
    folder = Path(tmp) / 'adapter'
    folder.mkdir()
    previous = os.environ.get(module.ENV_ADAPTER_DIR)
    os.environ[module.ENV_ADAPTER_DIR] = str(folder)
    try:
        if module.find_bundled_adapter_dir() == str(folder.resolve()):
            raise AssertionError('empty folder must not count as an adapter')
        (folder / module.ADAPTER_SCRIPT).write_text('', encoding='utf-8')
        (folder / module.ADAPTER_DYLIB).write_bytes(b'')
        assert module.find_bundled_adapter_dir() == os.path.abspath(str(folder))
    finally:
        if previous is None:
            os.environ.pop(module.ENV_ADAPTER_DIR, None)
        else:
            os.environ[module.ENV_ADAPTER_DIR] = previous


def main():
    test_friendly_name()
    test_status_and_session_id()
    test_payload_to_song_writes_cover()
    test_stream_messages_replace_state()
    with tempfile.TemporaryDirectory(prefix='beam-mediaremote-smoke-') as tmp:
        test_run_with_details_playing(tmp)
        test_paused_returns_empty_playlist(tmp)
        test_nothing_playing(tmp)
        test_preferred_app_uses_bundle_id_get(tmp)
        test_poll_does_not_wait_for_preferred_get(tmp)
        test_framework_dir_survives_cover_sweep(tmp)
        test_bundled_adapter_layout(tmp)
        test_unavailable()
        time.sleep(0.2)  # let terminated fake adapters release the temp folder (Windows)

    print('MediaRemote smoke test passed')


if __name__ == '__main__':
    main()
