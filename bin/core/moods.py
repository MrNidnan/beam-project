#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Moods, their text items and artist-background mappings as beamconfig.json
# stores them, shared by the mood editors (wx: moodspanel / editmooddialog /
# editlayoutitemdialog / editartistbackgrounddialog; Qt: pages/moods.py).
#
# Moods: Moods[0] is 'Default', the fallback shown when no other mood matches.
# For the others, the condition is
#     Field1 (a %Tag)  Field2 (is | is not | contains)  Field3 (values)
# plus PlayState ('Playing' | 'Not Playing'). When several moods match, the
# last one in the list wins (NowPlayingData.processData), so the editors show
# the list in stored order with Default pinned as the fallback.

from copy import deepcopy

DEFAULT_MOOD_NAME = 'Default'

CONDITION_FIELDS = ('%Artist', '%Album', '%Title', '%Genre', '%Comment', '%Composer', '%Year', '%AlbumArtist',
                    '%Performer', '%Singer', '%IsCortina')
OPERATORS = ('is', 'is not', 'contains')
PLAY_STATES = ('Playing', 'Not Playing')
TRANSITIONS = ('No transition', 'Fade directly', 'Fade to black')

# Text items -----------------------------------------------------------------
FONT_STYLES = ('Italic', 'Normal', 'Slant')
FONT_WEIGHTS = ('Bold', 'Light', 'Normal')
ALIGNMENTS = ('Left', 'Center', 'Right')
TEXT_FLOWS = ('Cut', 'Scale', 'Wrap')
MAX_LINES = (0, 1, 2, 3)          # 0 = Auto
POSITION_MIN = 1
POSITION_MAX = 99
SIZE_MIN = 1
SIZE_MAX = 99

HIDE_TAGS = (
    '', '%Artist', '%Album', '%Title', '%Genre', '%Comment', '%Composer',
    '%Year', '%Singer', '%AlbumArtist', '%Performer', '%IsCortina', '%CoverArt',
    '%PreviousArtist', '%PreviousAlbum', '%PreviousTitle', '%PreviousGenre', '%PreviousComment', '%PreviousComposer',
    '%PreviousYear', '%PreviousSinger', '%PreviousAlbumArtist', '%PreviousPerformer', '%PreviousIsCortina',
    '%NextArtist', '%NextAlbum', '%NextTitle', '%NextGenre', '%NextComment', '%NextComposer',
    '%NextYear', '%NextSinger', '%NextAlbumArtist', '%NextPerformer', '%NextIsCortina',
    '%NextTandaArtist', '%NextTandaAlbum', '%NextTandaTitle', '%NextTandaGenre', '%NextTandaComment',
    '%NextTandaComposer', '%NextTandaYear', '%NextTandaSinger', '%NextTandaAlbumArtist', '%NextTandaPerformer',
)

TAG_LABELS = {
    '%Artist': 'Artist',
    '%AlbumArtist': 'Album Artist',
    '%Title': 'Title',
    '%Album': 'Album',
    '%Genre': 'Genre',
    '%Comment': 'Comment',
    '%Composer': 'Composer',
    '%Year': 'Year',
    '%Singer': 'Singer',
    '%Performer': 'Performer',
    '%IsCortina': 'Cortina Flag',
    '%CoverArt': 'Cover Art',
    '%PreviousTitle': 'Previous Title',
    '%PreviousArtist': 'Previous Artist',
    '%NextTitle': 'Next Title',
    '%NextArtist': 'Next Artist',
}

# Artist backgrounds ---------------------------------------------------------
MAPPING_FIELDS = ('%AlbumArtist', '%Artist', '%Performer', '%Genre', '%Comment', '%Composer', '%Year', '%Album',
                  '%Title')
MAPPING_MODES = ('blend', 'replace', 'off')
MATCH_FIELDS = ('%AlbumArtist', '%Artist', '%Performer')
ARTIST_ASSET_TYPE = 'orchestras'
MOOD_ASSET_TYPE = 'moods'


###############################################################################
# Moods
###############################################################################
def is_default(mood, index=None):
    if index is not None:
        return index == 0
    return str(mood.get('Name', '')) == DEFAULT_MOOD_NAME


def is_active(item):
    return str(item.get('Active', 'yes')).lower() == 'yes'


def set_active(item, active):
    item['Active'] = 'yes' if active else 'no'


def new_mood(moods):
    """A copy of the Default mood as a new, active mood (as wx 'Add' does)."""
    mood = deepcopy(moods[0]) if moods else {}
    mood['Name'] = 'New Mood'
    mood['Type'] = 'Mood'
    return mood


def describe_condition(mood):
    """'Genre is Vals, Vals Criollo · Playing' (the mood condition as a sentence)."""
    if str(mood.get('Name', '')) == DEFAULT_MOOD_NAME:
        return 'When no other mood matches'
    field = str(mood.get('Field1', '')).lstrip('%') or '?'
    operator = str(mood.get('Field2', 'is'))
    values = str(mood.get('Field3', ''))
    sentence = 'When {0} {1} {2}'.format(field, operator, values if values.strip() else '(empty)')
    state = str(mood.get('PlayState', 'Playing'))
    return sentence + (' · while playing' if state == 'Playing' else ' · when not playing')


def display_timer(mood):
    try:
        return max(0, int(mood.get('DisplayTimer', 0) or 0))
    except (TypeError, ValueError):
        return 0


def transition_speed_label(milliseconds):
    seconds = round(float(milliseconds) / 1000, 1)
    if seconds < 1.5:
        speed = 'Fast'
    elif seconds < 3:
        speed = 'Medium'
    else:
        speed = 'Slow'
    return '{0} s ({1})'.format(seconds, speed)


def move_mood(moods, source, target):
    """Reorder moods, keeping Default at index 0. Returns the new index."""
    if source <= 0 or source >= len(moods):
        return source
    target = max(1, min(int(target), len(moods) - 1))
    if source == target:
        return source
    mood = moods.pop(source)
    moods.insert(target, mood)
    return target


###############################################################################
# Text items (a mood's 'Display' list)
###############################################################################
def new_text_item():
    """The item the wx 'Add layout item' dialog starts from."""
    return {
        "Field": "%Artist",
        "Font": "Default",
        "Style": "Normal",
        "Weight": "Bold",
        "Size": 20,
        "FontColor": "(255,255,255,255)",
        "HideControl": "",
        "HideControlOperator": "is",
        "HideControlValue": "empty",
        "Position": [50, 50],
        "Alignment": "Center",
        "Active": "yes",
        "TextFlow": "Wrap",
        "MaxLines": 0,
        "AdaptiveSize": "yes",
    }


def complete_text_item(item):
    """Fill keys older items lack, as the wx editor does when it opens one."""
    item.setdefault('HideControlOperator', 'is')
    item.setdefault('HideControlValue', 'empty')
    item.setdefault('MaxLines', 0)
    item.setdefault('AdaptiveSize', 'yes')
    return item


def text_item_label(item):
    """Short list label for a text item (as the wx layout list shows it)."""
    field_value = str(item.get('Field', '')).strip()
    if field_value in TAG_LABELS:
        return TAG_LABELS[field_value]
    if field_value.startswith('%') and ' ' not in field_value:
        return field_value.lstrip('%').replace('_', ' ')
    shortened = field_value if len(field_value) <= 40 else field_value[:37] + '...'
    return 'Custom: ' + shortened


def insert_index_by_position(items, item, exclude=None):
    """Where wx puts an edited item: before the first item lower on screen."""
    others = [other for index, other in enumerate(items) if index != exclude]
    vertical = item['Position'][0]
    for index, other in enumerate(others):
        if vertical < other['Position'][0]:
            return index
    return len(others)


def clamp_position(value):
    return max(POSITION_MIN, min(POSITION_MAX, int(round(value))))


###############################################################################
# DMX colours of a mood
###############################################################################
def fixture_colours(mood, universe_key, fixture_count):
    """Per-fixture colours for U1/U2 (padded with the mood's single colour)."""
    colour = mood.get(universe_key + 'DMXcolour', 'None')
    stored = list(mood.get(universe_key + 'DMXcolours', []) or [])
    return stored[:fixture_count] + [colour] * max(0, fixture_count - len(stored))


###############################################################################
# Artist backgrounds
###############################################################################
def new_artist_background():
    return {
        'Name': 'New artist background',
        'Field': '%AlbumArtist',
        'Operator': 'is',
        'Value': '',
        'Background': '',
        'Mode': 'blend',
        'Opacity': 35,
        'RotateBackground': 'no',
        'RotateTimer': 120,
        'Active': 'yes',
    }


def describe_artist_background(mapping):
    """'Di Sarli | %AlbumArtist is Carlos Di Sarli | blend 35%' (wx list label)."""
    name = str(mapping.get('Name', 'Artist background'))
    row = '{0} | {1} {2} {3}'.format(name, mapping.get('Field', '%AlbumArtist'), mapping.get('Operator', 'is'),
                                     mapping.get('Value', ''))
    mode = str(mapping.get('Mode', 'blend'))
    if mode == 'blend':
        return row + ' | blend {0}%'.format(mapping.get('Opacity', 35))
    return row + ' | ' + mode
