#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Tag rules as beamconfig.json stores them, shared by the rule editors (wx:
# editruledialog / rulespanel; Qt: bin/ui/qt/pages/rules.py).
#
# A rule is a dict with 'Type', 'Active' ('yes'/'no') and Field1..Field4:
#
#   Copy        Field1 input tag    Field2 output tag
#   Cortina     Field1 input tag    Field2 is|is not|contains   Field3 values
#   Ignore      Field1 input tag    Field2 is|is not|contains   Field3 values
#   Parse       Field1 input tag    Field2 separator   Field3/Field4 output tags
#   Replace     Field1 tag          Field2 replacement Field3 search text
#   Cut / Trim  Field1 tag          Field2 symbol to cut from
#
# The keys and their meaning are unchanged (Phase 8 of the Qt migration plan
# may rename them); this module only describes and edits them.

from copy import deepcopy

RULE_TYPES = ('Copy', 'Cortina', 'Parse', 'Ignore', 'Replace', 'Cut / Trim')
INPUT_FIELDS = ('%Artist', '%Album', '%Title', '%Genre', '%Comment', '%Composer', '%Year', '%AlbumArtist',
                '%Performer')
OUTPUT_FIELDS = INPUT_FIELDS + ('%Singer',)
OPERATORS = ('is', 'is not', 'contains')

# Song attributes shown in the "Try on current song" table.
SONG_FIELDS = ('Artist', 'Album', 'Title', 'Genre', 'Comment', 'Composer', 'Year', 'AlbumArtist', 'Performer',
               'Singer', 'IsCortina', 'IgnoreSong')

# Defaults the wx editor fills in when the type is switched (editruledialog).
TYPE_DEFAULTS = {
    'Copy': {'Field1': '%Comment', 'Field2': '%Singer'},
    'Cortina': {'Field1': '%Genre', 'Field2': 'is', 'Field3': ''},
    'Ignore': {'Field1': '%Genre', 'Field2': 'is', 'Field3': ''},
    'Parse': {'Field1': '%Title', 'Field2': '-', 'Field3': '%Artist', 'Field4': '%Title'},
    'Replace': {'Field1': '%Artist', 'Field2': 'Señor del Tango', 'Field3': 'Sarli'},
    'Cut / Trim': {'Field1': '%Title', 'Field2': '('},
}

# Which Field keys each type writes (any others are dropped on save, as wx does).
TYPE_KEYS = {
    'Copy': ('Field1', 'Field2'),
    'Cortina': ('Field1', 'Field2', 'Field3'),
    'Ignore': ('Field1', 'Field2', 'Field3'),
    'Parse': ('Field1', 'Field2', 'Field3', 'Field4'),
    'Replace': ('Field1', 'Field2', 'Field3'),
    'Cut / Trim': ('Field1', 'Field2'),
}


def new_rule():
    """The rule the wx 'Add rule' dialog starts from."""
    return {'Type': 'Copy', 'Field1': '%Comment', 'Field2': '%Singer', 'Active': 'yes'}


def is_active(rule):
    return str(rule.get('Active', 'yes')) == 'yes'


def set_active(rule, active):
    rule['Active'] = 'yes' if active else 'no'


def describe(rule):
    """One-line sentence for the rule list (same wording as the wx list)."""
    kind = rule.get('Type', '')
    f1, f2, f3, f4 = (str(rule.get('Field' + str(i), '')) for i in range(1, 5))
    if kind == 'Copy':
        return 'Copy {0} to {1}'.format(f1, f2)
    if kind == 'Cortina':
        return "It's a Cortina when: {0} {1} {2}".format(f1, f2, f3)
    if kind == 'Parse':
        return 'Parse/split {0} containing {1} into {2} and {3}'.format(f1, f2, f3, f4)
    if kind == 'Replace':
        return 'Replace {0} containing {1} with {2}'.format(f1, f3, f2)
    if kind == 'Ignore':
        return 'Ignore song if {0} {1} {2}'.format(f1, f2, f3)
    if kind == 'Cut / Trim':
        symbol = f2.strip() or '('
        return "Cut / Trim {0} from '{1}'".format(f1 or '%Title', symbol)
    return '{0} {1}'.format(kind, f1).strip()


def change_type(rule, new_type):
    """A copy of `rule` switched to `new_type`, keeping Field1 and Active.

    Fields the new type does not share get the wx editor's defaults.
    """
    if new_type not in RULE_TYPES:
        raise ValueError('Unknown rule type: {0}'.format(new_type))
    changed = {'Type': new_type, 'Active': rule.get('Active', 'yes')}
    defaults = TYPE_DEFAULTS[new_type]
    same_type = rule.get('Type') == new_type
    for key in TYPE_KEYS[new_type]:
        if same_type and key in rule:
            changed[key] = rule[key]
        elif key == 'Field1' and rule.get('Field1') in INPUT_FIELDS:
            changed[key] = rule['Field1']
        else:
            changed[key] = defaults[key]
    return changed


def normalized(rule):
    """The rule as the wx editor saves it: only the keys its type uses."""
    kind = rule.get('Type', 'Copy')
    if kind not in TYPE_KEYS:
        return deepcopy(rule)
    result = {'Type': kind}
    for key in TYPE_KEYS[kind]:
        result[key] = rule.get(key, TYPE_DEFAULTS[kind][key])
    if kind == 'Cut / Trim':
        result['Field2'] = str(result['Field2']).strip() or '('
    result['Active'] = rule.get('Active', 'yes')
    return result


def validate(rule):
    """Problems that stop a rule from working ('' when it is fine)."""
    kind = rule.get('Type')
    if kind not in RULE_TYPES:
        return 'Unknown rule type.'
    if kind in ('Cortina', 'Ignore') and rule.get('Field2') not in OPERATORS:
        return 'Choose is, is not or contains.'
    if kind == 'Parse' and str(rule.get('Field2', '')) == '':
        return 'Enter the text that separates the two parts.'
    if kind == 'Replace' and str(rule.get('Field3', '')).strip() == '':
        return 'Enter the text to search for.'
    return ''


def move(items, source, target):
    """Move items[source] so it ends up at index `target` (list order)."""
    if not (0 <= source < len(items)):
        return source
    target = max(0, min(int(target), len(items) - 1))
    if source == target:
        return source
    item = items.pop(source)
    items.insert(target, item)
    return target


###############################################################################
# Try on current song
###############################################################################
def song_values(song):
    return {name: '' if getattr(song, name, '') is None else str(getattr(song, name, '')) for name in SONG_FIELDS}


def try_rules(song, rules):
    """(before, after) tag values of `song` with `rules` applied to a copy.

    song is a SongObject as read from the player (before any rule). Uses the
    same code path as the display (SongObject.applySongRules).
    """
    from bin.songclass import SongObject

    if song is None:
        song = SongObject()
    before = song_values(song)
    trial = deepcopy(song)
    trial.applySongRules(deepcopy(list(rules)))
    return before, song_values(trial)
