#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Declarative description of the form-style settings (docs/QT_MIGRATION_PLAN.md,
# Phase 4.5): the Player page, Sharing & history, Display options and
# Troubleshooting. A UI builds its forms from these descriptors instead of
# hand-writing one control and one handler per setting.
#
# Each Field says where the value lives in beamconfig.json, how it is stored
# (the file keeps its wx-era encodings: booleans as 'True'/'False', 'auto' or
# an int, numbers that are sometimes strings), how to validate it, how to
# label it, when it is visible and how it is applied:
#   live    the value is written as soon as it is valid
#   staged  the value belongs to a StagedGroup (network display, Icecast
#           listener) and is written only by that group's Apply transaction
#           (bin/core/listeners.py)
#
# Writes produce exactly the JSON the BeamSettings setters produce, so files
# stay compatible with the wx UI (checked by scripts/smoke_settings_schema.py).
# Lists (moods, rules, DMX palettes) keep their own models; this covers forms.

from dataclasses import dataclass
from typing import Callable, Optional, Sequence, Tuple, Union

# Field kinds
BOOL = 'bool'          # stored 'True' / 'False'
INT = 'int'            # stored as an int
STRING = 'string'      # stored as a str
CHOICE = 'choice'      # stored as one of `choices`
AUTO_INT = 'auto_int'  # stored 'auto' or an int

LIVE = 'live'
STAGED = 'staged'

# Pages (Phase 4.5 layout)
PAGE_PLAYER = 'player'
PAGE_SHARING = 'sharing'
PAGE_DISPLAY = 'display_options'
PAGE_TROUBLESHOOTING = 'troubleshooting'

# Staged groups
GROUP_NETWORK = 'network_display'
GROUP_ICECAST = 'icecast_listener'

VIRTUALDJ_INTEGRATION_MODES = ('History File', 'Network Control', 'Auto (Network -> History)')
VIRTUALDJ_HISTORY_DECK_MODES = ('-1', 'Deck 1', 'Deck 2')
VIRTUALDJ_QUERY_MODES = ('Master', 'Deck 1', 'Deck 2', 'Left', 'Right')
LOG_LEVELS = ('Critical', 'Error', 'Warning', 'Info', 'Debug')

_MISSING = object()


class ValidationError(ValueError):
    pass


@dataclass(frozen=True)
class Field:
    key: str                              # stable id, e.g. 'network.port'
    path: Tuple[str, ...]                 # location in beamconfig.json
    kind: str
    label: str
    page: str
    default: object = None                # stored value used when the key is missing
    section: str = ''                     # heading inside the page
    help: str = ''
    unit: str = ''
    minimum: Optional[int] = None
    maximum: Optional[int] = None
    choices: Union[Sequence[str], Callable, None] = None  # list, or callable(settings) -> list
    strip: bool = False                   # strip surrounding whitespace on write
    empty_value: Optional[str] = None     # value written instead of '' (after strip)
    secret: bool = False                  # password-style input
    widget: str = ''                      # hint: 'slider', 'folder', 'file', ...
    scale: int = 1                        # display = stored / scale (ms shown as s)
    visible_when: Tuple[Tuple[Tuple[str, ...], Tuple[str, ...]], ...] = ()  # all (path, values) must match
    apply: str = LIVE
    group: str = ''                       # StagedGroup id when apply == STAGED

    def choice_list(self, settings=None):
        if callable(self.choices):
            return list(self.choices(settings))
        return list(self.choices or ())


def _module_names(settings):
    names = settings.getModuleNames() if settings is not None else []
    return names


def _when_module(*names):
    return ((('Module',), tuple(names)),)


FIELDS = (
    # ---------------------------------------------------------------- Player
    Field('player.module', ('Module',), CHOICE, 'Media player', PAGE_PLAYER,
          choices=_module_names, section='Media player',
          help='The application Beam reads the current song from.'),
    Field('player.refresh_interval', ('Updtime',), INT, 'Refresh', PAGE_PLAYER,
          default=4000, minimum=500, maximum=10000, unit='s', scale=1000, widget='slider',
          section='Media player', help='How often Beam asks the player for the current song.'),
    Field('player.max_tanda_length', ('MaxTandaLength',), INT, 'Max tanda length', PAGE_PLAYER,
          default=4, minimum=0, maximum=10, unit='songs', widget='slider', section='Media player'),

    Field('foobar.url', ('Foobar2000', 'BeefwebUrl'), STRING, 'Beefweb URL', PAGE_PLAYER,
          default='http://localhost:8880/api/', strip=True, empty_value='http://localhost:8880/api/',
          section='Foobar2000', help='Example: http://localhost:8880/api/',
          visible_when=_when_module('Foobar2000')),
    Field('foobar.user', ('Foobar2000', 'BeefwebUser'), STRING, 'Username', PAGE_PLAYER,
          default='', section='Foobar2000', visible_when=_when_module('Foobar2000'),
          help='Leave blank unless Beefweb authentication is enabled.'),
    Field('foobar.password', ('Foobar2000', 'BeefwebPassword'), STRING, 'Password', PAGE_PLAYER,
          default='', secret=True, section='Foobar2000', visible_when=_when_module('Foobar2000')),

    Field('jriver.target_zone', ('JRiver', 'TargetZone'), STRING, 'Target zone', PAGE_PLAYER,
          default='-1', strip=True, empty_value='-1', section='JRiver',
          help='-1 follows the current playback zone; or enter a JRiver zone id.',
          visible_when=_when_module('JRiver')),

    Field('mixxx.database_path', ('Mixxx', 'DatabasePath'), STRING, 'Database path', PAGE_PLAYER,
          default='', strip=True, widget='file', section='Mixxx',
          help='Leave blank to use the platform default.',
          visible_when=_when_module('Mixxx')),

    Field('tangoq.database_path', ('TangoQ', 'DatabasePath'), STRING, 'Database path', PAGE_PLAYER,
          default='', strip=True, widget='file', section='TangoQ',
          help='Leave blank to use the platform default (tangoq.db in the TangoQ settings folder).',
          visible_when=_when_module('TangoQ')),

    Field('icecast.port', ('Icecast', 'Port'), INT, 'Listen port', PAGE_PLAYER,
          default=8000, minimum=1, maximum=65535, section='Icecast / Traktor',
          help='Port Beam listens on for Traktor/Icecast stream metadata. Default: 8000.',
          visible_when=_when_module('Icecast'), apply=STAGED, group=GROUP_ICECAST),

    Field('virtualdj.integration_mode', ('VirtualDJ', 'IntegrationMode'), CHOICE, 'Integration', PAGE_PLAYER,
          default='History File', choices=VIRTUALDJ_INTEGRATION_MODES, strip=True, empty_value='History File', section='VirtualDJ',
          visible_when=_when_module('VirtualDJ')),
    Field('virtualdj.history_path', ('VirtualDJ', 'HistoryPath'), STRING, 'History file', PAGE_PLAYER,
          default='', strip=True, widget='file', section='VirtualDJ',
          help='Leave blank for auto-detection.', visible_when=_when_module('VirtualDJ')),
    Field('virtualdj.recent_track_window', ('VirtualDJ', 'RecentTrackWindowSec'), INT, 'Recent track window', PAGE_PLAYER,
          default=300, minimum=0, maximum=86400, unit='s', section='VirtualDJ',
          help='0 disables the staleness check.', visible_when=_when_module('VirtualDJ')),
    Field('virtualdj.history_deck', ('VirtualDJ', 'HistoryDeck'), CHOICE, 'History deck', PAGE_PLAYER,
          default='Deck 1', choices=VIRTUALDJ_HISTORY_DECK_MODES, strip=True, empty_value='Deck 1', section='VirtualDJ',
          help='-1 accepts any deck.', visible_when=_when_module('VirtualDJ')),
    Field('virtualdj.host', ('VirtualDJ', 'Host'), STRING, 'Host', PAGE_PLAYER,
          default='127.0.0.1', strip=True, empty_value='127.0.0.1', section='VirtualDJ',
          visible_when=_when_module('VirtualDJ')),
    Field('virtualdj.port', ('VirtualDJ', 'Port'), INT, 'Port', PAGE_PLAYER,
          default=80, minimum=1, maximum=65535, section='VirtualDJ',
          visible_when=_when_module('VirtualDJ')),
    Field('virtualdj.bearer_token', ('VirtualDJ', 'BearerToken'), STRING, 'Bearer token', PAGE_PLAYER,
          default='', secret=True, section='VirtualDJ',
          help='Optional token from the VirtualDJ Network Control plugin.',
          visible_when=_when_module('VirtualDJ')),
    Field('virtualdj.query_mode', ('VirtualDJ', 'QueryMode'), CHOICE, 'Track source', PAGE_PLAYER,
          default='Master', choices=VIRTUALDJ_QUERY_MODES, strip=True, empty_value='Master', section='VirtualDJ',
          visible_when=_when_module('VirtualDJ')),

    Field('smtc.preferred_app', ('SMTC', 'PreferredApp'), STRING, 'Source app', PAGE_PLAYER,
          default='', strip=True, section='Now Playing',
          help="Follow one app, or leave blank to follow whatever is playing.",
          visible_when=_when_module('Now Playing')),

    # ------------------------------------------------------ Sharing & history
    Field('history.enabled', ('PlayedHistory', 'Enabled'), BOOL, 'Auto-save played songs', PAGE_SHARING,
          default='False', section='Played history'),
    Field('history.folder', ('PlayedHistory', 'Folder'), STRING, 'Save folder', PAGE_SHARING,
          default='', strip=True, widget='folder', section='Played history',
          help='Blank uses the Beam user data folder / history.'),
    Field('history.txt', ('PlayedHistory', 'FormatTxt'), BOOL, 'Text log (.txt)', PAGE_SHARING,
          default='True', section='Played history'),
    Field('history.csv', ('PlayedHistory', 'FormatCsv'), BOOL, 'CSV (.csv)', PAGE_SHARING,
          default='True', section='Played history'),
    Field('history.m3u8', ('PlayedHistory', 'FormatM3u8'), BOOL, 'M3U8 playlist', PAGE_SHARING,
          default='True', section='Played history', help='Only tracks with a local file path.'),

    Field('network.enabled', ('NetworkService', 'Enabled'), BOOL, 'Enable network display', PAGE_SHARING,
          default='False', section='Network display', apply=STAGED, group=GROUP_NETWORK),
    Field('network.host', ('NetworkService', 'Host'), STRING, 'Host', PAGE_SHARING,
          default='0.0.0.0', strip=True, empty_value='0.0.0.0', section='Network display',
          help='0.0.0.0 listens on all interfaces.', apply=STAGED, group=GROUP_NETWORK),
    Field('network.port', ('NetworkService', 'Port'), INT, 'Port', PAGE_SHARING,
          default=8765, minimum=1, maximum=65535, section='Network display',
          help='Default: 8765.', apply=STAGED, group=GROUP_NETWORK),

    # -------------------------------------------------------- Display options
    Field('display.cover_corner_radius', ('DisplayTweaks', 'CoverArtCornerRadius'), AUTO_INT,
          'Cover art corner radius', PAGE_DISPLAY, default='auto', minimum=0, maximum=200, unit='px',
          widget='slider', section='Cover art'),
    Field('display.cover_feather', ('DisplayTweaks', 'CoverArtFeatherAmount'), AUTO_INT,
          'Cover art edge softening', PAGE_DISPLAY, default='auto', minimum=0, maximum=100, unit='px',
          widget='slider', section='Cover art'),
    Field('display.cover_outline', ('DisplayTweaks', 'CoverArtOutlineEnabled'), BOOL,
          'Cover art outline', PAGE_DISPLAY, default='True', section='Cover art'),
    Field('display.cover_outline_alpha', ('DisplayTweaks', 'CoverArtOutlineAlpha'), INT,
          'Outline opacity', PAGE_DISPLAY, default=56, minimum=0, maximum=255, unit='%',
          widget='percent', section='Cover art',
          visible_when=((('DisplayTweaks', 'CoverArtOutlineEnabled'), ('True',)),)),
    Field('display.cover_outline_width', ('DisplayTweaks', 'CoverArtOutlineWidth'), INT,
          'Outline width', PAGE_DISPLAY, default=1, minimum=1, maximum=32, unit='px', section='Cover art',
          visible_when=((('DisplayTweaks', 'CoverArtOutlineEnabled'), ('True',)),)),
    # Kept for wx; the Qt UI sizes its caches itself and hides this.
    Field('display.background_cache_limit', ('DisplayTweaks', 'BackgroundBitmapCacheLimit'), INT,
          'Background cache limit', PAGE_DISPLAY, default=8, minimum=1, maximum=64, section='Advanced',
          widget='hidden'),

    # -------------------------------------------------------- Troubleshooting
    Field('log.level', ('LogLevel',), CHOICE, 'Log level', PAGE_TROUBLESHOOTING,
          default='Info', choices=LOG_LEVELS, section='Logging'),
)

FIELDS_BY_KEY = {field.key: field for field in FIELDS}


def field(key):
    return FIELDS_BY_KEY[key]


def fields_for_page(page):
    return [f for f in FIELDS if f.page == page]


def fields_for_group(group):
    return [f for f in FIELDS if f.group == group]


###############################################################################
# Reading and writing the stored values
###############################################################################
def read_stored(config, f):
    node = config
    for part in f.path:
        if not isinstance(node, dict) or part not in node:
            return f.default
        node = node[part]
    return node


def decode(f, stored):
    """Stored value -> UI value (bool, int, str, or 'auto'/int)."""
    if f.kind == BOOL:
        return str(stored).strip().lower() == 'true'
    if f.kind == INT:
        try:
            return int(stored)
        except (TypeError, ValueError):
            return int(f.default) if f.default is not None else 0
    if f.kind == AUTO_INT:
        if str(stored).strip().lower() in ('', 'auto'):
            return 'auto'
        try:
            return max(f.minimum or 0, int(stored))
        except (TypeError, ValueError):
            return 'auto'
    return '' if stored is None else str(stored)


def read(config, f):
    return decode(f, read_stored(config, f))


def is_visible(config, f):
    for path, values in f.visible_when:
        node = config
        for part in path:
            node = node.get(part, _MISSING) if isinstance(node, dict) else _MISSING
        if str(node) not in values:
            return False
    return True


def validate(f, value, settings=None):
    """UI value -> stored value; raises ValidationError with a message."""
    if f.kind == BOOL:
        if isinstance(value, str):
            value = value.strip().lower() in ('true', '1', 'yes', 'on')
        return 'True' if value else 'False'

    if f.kind == INT:
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            raise ValidationError('{0} must be a whole number.'.format(f.label))
        if f.minimum is not None and number < f.minimum:
            raise ValidationError('{0} must be at least {1}.'.format(f.label, f.minimum))
        if f.maximum is not None and number > f.maximum:
            raise ValidationError('{0} must be at most {1}.'.format(f.label, f.maximum))
        return number

    if f.kind == AUTO_INT:
        text = str(value).strip()
        if text == '' or text.lower() == 'auto':
            return 'auto'
        try:
            number = int(text)
        except (TypeError, ValueError):
            raise ValidationError("{0} must be 'auto' or a whole number.".format(f.label))
        if f.minimum is not None and number < f.minimum:
            raise ValidationError('{0} must be at least {1}.'.format(f.label, f.minimum))
        if f.maximum is not None and number > f.maximum:
            raise ValidationError('{0} must be at most {1}.'.format(f.label, f.maximum))
        return number

    text = '' if value is None else str(value)
    if f.strip:
        text = text.strip()
    if text == '' and f.empty_value is not None:
        text = f.empty_value

    if f.kind == CHOICE:
        choices = f.choice_list(settings)
        if choices and text not in choices:
            raise ValidationError("'{0}' is not a valid {1}.".format(text, f.label.lower()))
    return text


def write_stored(config, f, stored):
    node = config
    for part in f.path[:-1]:
        child = node.get(part)
        if not isinstance(child, dict):
            child = {}
            node[part] = child
        node = child
    node[f.path[-1]] = stored


def write(config, f, value, settings=None):
    """Validate and write a UI value. Returns the stored value."""
    stored = validate(f, value, settings)
    write_stored(config, f, stored)
    return stored


###############################################################################
# Live settings and staged groups
###############################################################################
class SettingsAccess:
    """Read and write schema fields on the live BeamSettings."""

    def __init__(self, settings):
        self.settings = settings

    @property
    def config(self):
        return self.settings.getConfigData()

    def get(self, key):
        return read(self.config, field(key))

    def is_visible(self, key):
        return is_visible(self.config, field(key))

    def set(self, key, value):
        """Write a live field (a staged one raises: use its StagedGroup)."""
        f = field(key)
        if f.apply == STAGED:
            raise ValueError("'{0}' is staged; apply it through its group".format(key))
        stored = validate(f, value, self.settings)
        if read_stored(self.config, f) != stored:
            write_stored(self.config, f, stored)
            self.settings.markDirty()
        return stored


class StagedGroup:
    """Edits to a staged group, held until Apply.

    The UI edits values here; nothing reaches the settings until the group's
    apply transaction (bin/core/listeners.py) calls commit(). load() refills
    the values from the settings (programmatic: never counts as an edit).
    """

    def __init__(self, access, group):
        self.access = access
        self.group = group
        self.fields = fields_for_group(group)
        self._values = {}
        self.load()

    def load(self):
        self._values = {f.key: self.access.get(f.key) for f in self.fields}

    def get(self, key):
        return self._values[key]

    def set(self, key, value):
        """Hold an edit; raises ValidationError if it could never be applied."""
        f = field(key)
        if f.group != self.group:
            raise KeyError(key)
        stored = validate(f, value, self.access.settings)
        self._values[key] = decode(f, stored)

    def has_changes(self):
        return any(self._values[f.key] != self.access.get(f.key) for f in self.fields)

    def revert(self):
        self.load()

    def values(self):
        return dict(self._values)

    def commit(self, values=None):
        """Write held (or given) values to the settings; called by Apply on success."""
        values = self._values if values is None else values
        changed = False
        for f in self.fields:
            stored = validate(f, values[f.key], self.access.settings)
            if read_stored(self.access.config, f) != stored:
                write_stored(self.access.config, f, stored)
                changed = True
        if changed:
            self.access.settings.markDirty()
        self.load()
