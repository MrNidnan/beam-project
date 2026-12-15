#!/usr/bin/env python
#
# Checks for bin/core/settings_schema.py (Phase 4.5):
#   - every field points at a key that exists in the default beamconfig.json
#   - reading and writing back every field leaves the file byte-identical
#   - writing a new value through the schema produces exactly the JSON the
#     BeamSettings setter (used by the wx UI) produces, and changes nothing else
#   - visibility rules, validation, live writes and staged groups

import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print('ok - ' + message)


# Schema key -> (BeamSettings setter, a new valid value as the UI would pass it,
#                the same value as the wx UI passes it to the setter)
LEGACY_SETTERS = {
    'player.module': ('setSelectedModuleName', 'Mixxx', 'Mixxx'),
    'player.refresh_interval': ('setUpdtime', 2500, 2500),
    'player.max_tanda_length': ('setMaxTandaLength', 5, 5),
    'foobar.url': ('setFoobarBeefwebUrl', '  http://10.0.0.2:8880/api/ ', '  http://10.0.0.2:8880/api/ '),
    'foobar.user': ('setFoobarBeefwebUser', ' dj ', ' dj '),
    'foobar.password': ('setFoobarBeefwebPassword', 'p@ss word', 'p@ss word'),
    'jriver.target_zone': ('setJRiverTargetZone', ' ', ' '),
    'mixxx.database_path': ('setMixxxDatabasePath', ' /tmp/mixxxdb.sqlite ', ' /tmp/mixxxdb.sqlite '),
    'tangoq.database_path': ('setTangoQDatabasePath', ' /tmp/tangoq.db ', ' /tmp/tangoq.db '),
    'icecast.port': ('setIcecastPort', 8123, 8123),
    'virtualdj.integration_mode': ('setVirtualDJIntegrationMode', 'Network Control', 'Network Control'),
    'virtualdj.history_path': ('setVirtualDJHistoryPath', ' C:/VDJ/History/tracklist.txt', ' C:/VDJ/History/tracklist.txt'),
    'virtualdj.recent_track_window': ('setVirtualDJRecentTrackWindowSec', 0, 0),
    'virtualdj.history_deck': ('setVirtualDJHistoryDeck', '-1', '-1'),
    'virtualdj.host': ('setVirtualDJHost', '', ''),
    'virtualdj.port': ('setVirtualDJPort', 8080, 8080),
    'virtualdj.bearer_token': ('setVirtualDJBearerToken', ' tok ', ' tok '),
    'virtualdj.query_mode': ('setVirtualDJQueryMode', 'Left', 'Left'),
    'smtc.preferred_app': ('setSMTCPreferredApp', ' Spotify.exe ', ' Spotify.exe '),
    'history.enabled': ('setPlayedHistoryEnabled', False, False),
    'history.folder': ('setPlayedHistoryFolder', ' /tmp/history ', ' /tmp/history '),
    'history.txt': ('setPlayedHistoryTxtEnabled', False, False),
    'history.csv': ('setPlayedHistoryCsvEnabled', False, False),
    'history.m3u8': ('setPlayedHistoryM3u8Enabled', False, False),
    'network.enabled': ('setNetworkServiceEnabled', True, True),
    'network.host': ('setNetworkServiceHost', '   ', '   '),
    'network.port': ('setNetworkServicePort', 9001, 9001),
    'display.cover_corner_radius': ('setCoverArtCornerRadius', '12', '12'),
    'display.cover_feather': ('setCoverArtFeatherAmount', 'AUTO', 'AUTO'),
    'display.cover_outline': ('setCoverArtOutlineEnabled', False, False),
    'display.cover_outline_alpha': ('setCoverArtOutlineAlpha', 128, 128),
    'display.cover_outline_width': ('setCoverArtOutlineWidth', 3, 3),
    'display.background_cache_limit': ('setBackgroundBitmapCacheLimit', 16, 16),
    'log.level': ('setLogLevel', 'Debug', 'Debug'),
}


def dump_bytes(settings, config):
    handle, path = tempfile.mkstemp(suffix='.json')
    os.close(handle)
    try:
        settings.dumpConfigData(path, config)
        return Path(path).read_bytes()
    finally:
        os.remove(path)


def diff_paths(before, after, prefix=()):
    paths = []
    keys = set(before) | set(after) if isinstance(before, dict) and isinstance(after, dict) else None
    if keys is None:
        return [prefix] if before != after else []
    for key in keys:
        paths.extend(diff_paths(before.get(key), after.get(key), prefix + (key,)))
    return paths


def main():
    temp_home = tempfile.mkdtemp(prefix='beam-schema-')
    for variable in ('HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA'):
        os.environ[variable] = temp_home
    os.chdir(ROOT)

    from bin.beamsettings import beamSettings
    from bin.core import settings_schema as schema

    beamSettings.loadConfig()
    original = deepcopy(beamSettings.getConfigData())
    original_bytes = dump_bytes(beamSettings, original)

    # Every field addresses an existing key.
    for f in schema.FIELDS:
        node = original
        for part in f.path:
            assert isinstance(node, dict) and part in node, '{0}: {1} not in default config'.format(f.key, f.path)
            node = node[part]
    check(True, 'all {0} fields address keys in the default config'.format(len(schema.FIELDS)))
    check(set(LEGACY_SETTERS) == set(schema.FIELDS_BY_KEY), 'every field has a legacy-setter parity case')

    # Unchanged round trip: read and write back every field.
    config = deepcopy(original)
    for f in schema.FIELDS:
        schema.write(config, f, schema.read(config, f), beamSettings)
    check(dump_bytes(beamSettings, config) == original_bytes, 'read + write of every field keeps the file byte-identical')

    # Parity with the wx setters, one field at a time.
    for key, (setter, schema_value, legacy_value) in LEGACY_SETTERS.items():
        f = schema.field(key)
        via_schema = deepcopy(original)
        schema.write(via_schema, f, schema_value, beamSettings)

        beamSettings._beamConfigData = deepcopy(original)
        getattr(beamSettings, setter)(legacy_value)
        via_setter = beamSettings._beamConfigData

        assert dump_bytes(beamSettings, via_schema) == dump_bytes(beamSettings, via_setter), \
            '{0}: schema wrote {1!r}, {2} wrote {3!r}'.format(
                key, schema.read_stored(via_schema, f), setter, schema.read_stored(via_setter, f))
        changed = diff_paths(original, via_schema)
        assert changed in ([], [f.path]), '{0}: also changed {1}'.format(key, changed)
    beamSettings._beamConfigData = deepcopy(original)
    check(True, 'schema writes match the BeamSettings setters for all fields and touch only their key')

    # Visibility.
    config = deepcopy(original)
    config['Module'] = 'Foobar2000'
    check(schema.is_visible(config, schema.field('foobar.url'))
          and not schema.is_visible(config, schema.field('virtualdj.host'))
          and schema.is_visible(config, schema.field('player.refresh_interval')),
          'player sections follow the selected media player')
    config['DisplayTweaks']['CoverArtOutlineEnabled'] = 'False'
    check(not schema.is_visible(config, schema.field('display.cover_outline_alpha')),
          'outline options hide when the outline is off')

    # Validation.
    rejected = []
    for key, value in (('network.port', 0), ('network.port', 70000), ('network.port', 'abc'),
                       ('player.refresh_interval', 100), ('display.cover_corner_radius', 'round'),
                       ('log.level', 'Verbose'), ('virtualdj.query_mode', 'Booth')):
        try:
            schema.validate(schema.field(key), value, beamSettings)
        except schema.ValidationError as error:
            rejected.append(str(error))
    check(len(rejected) == 7, 'invalid values are rejected with a message ({0})'.format(rejected[0]))
    check(bool(beamSettings.getModuleNames())
          and _raises(lambda: schema.validate(schema.field('player.module'), 'Not a player', beamSettings)),
          'media player must be one of the modules for this OS')

    # Live writes.
    access = schema.SettingsAccess(beamSettings)
    beamSettings.clearDirty()
    access.set('history.txt', access.get('history.txt'))
    check(not beamSettings.isDirty(), 'writing an unchanged value does not mark the settings dirty')
    access.set('history.txt', not access.get('history.txt'))
    check(beamSettings.isDirty(), 'a live change marks the settings dirty')
    check(_raises(lambda: access.set('network.port', 9000)), 'staged fields cannot be written live')

    # Staged group.
    beamSettings._beamConfigData = deepcopy(original)
    beamSettings.clearDirty()
    group = schema.StagedGroup(access, schema.GROUP_NETWORK)
    group.set('network.enabled', True)
    group.set('network.port', '9100')
    check(group.has_changes() and beamSettings.getNetworkServicePort() == original['NetworkService']['Port']
          and not beamSettings.isDirty(), 'staged edits are held and do not touch the settings')
    check(_raises(lambda: group.set('network.port', 99999)), 'staged edits are validated when entered')
    group.revert()
    check(not group.has_changes(), 'revert drops held edits')
    group.set('network.port', 9100)
    group.set('network.host', '')
    group.commit()
    check(beamSettings.getNetworkServicePort() == 9100 and beamSettings.getNetworkServiceHost() == '0.0.0.0'
          and beamSettings.isDirty() and not group.has_changes(), 'commit writes the group and marks the settings dirty')

    print('Settings schema smoke test passed')
    return 0


def _raises(call):
    try:
        call()
    except (ValueError, KeyError):
        return True
    return False


if __name__ == '__main__':
    sys.exit(main())
