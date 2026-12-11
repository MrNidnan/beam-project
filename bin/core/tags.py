#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# The %Tokens a layout template can use, grouped as the Tags view shows them,
# with their current values. Shared by the Tags view (Help -> Troubleshooting)
# and the %Token line edit's autocomplete.

import re

SONG_ATTRIBUTES = ('Artist', 'Album', 'AlbumArtist', 'Title', 'Genre', 'Comment', 'Composer',
                   'Year', 'Singer', 'Performer', 'IsCortina')

MISC_TAGS = ('%Hour', '%Min', '%DateDay', '%DateMonth', '%DateYear',
             '%LongDate', '%ShortDate', '%SongsSinceLastCortina',
             '%CurrentTandaSongsRemaining', '%CurrentTandaLength')

# (group label, token prefix); a prefix of None means the misc tags.
TAG_GROUPS = (
    ('Current Song', '%'),
    ('Previous Song', '%Previous'),
    ('Next Song', '%Next'),
    ('Next Tanda', '%NextTanda'),
    ('Misc', None),
)

GROUP_LABELS = tuple(label for label, _ in TAG_GROUPS)


def tokens_for_group(label):
    prefix = dict(TAG_GROUPS)[label]
    if prefix is None:
        return list(MISC_TAGS)
    return [prefix + attribute for attribute in SONG_ATTRIBUTES]


def all_tokens():
    tokens = []
    for label in GROUP_LABELS:
        tokens.extend(tokens_for_group(label))
    return tokens


def tag_value(values, token):
    """Current value of a token from NowPlayingData.convDict (blank if unknown)."""
    try:
        value = values[token]
    except (KeyError, TypeError):
        return ''
    return '' if value is None else str(value)


def tag_rows(values, label):
    """[(token, value)] for one group, in display order."""
    return [(token, tag_value(values, token)) for token in tokens_for_group(label)]


def first_token(template):
    """The first %Token in a template ('' if none): the default for *Hide when*."""
    match = re.search(r'%[A-Za-z0-9]+', str(template or ''))
    return match.group(0) if match else ''
