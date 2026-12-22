#!/usr/bin/env python
# -*- coding: utf-8 -*-

import filecmp
import logging
import os
import random
import shutil

from bin.beamutils import getBeamConfigPath, getBeamHomePath, getBeamResourcesPath


IMAGE_BACKGROUND_EXTENSIONS = ('.jpg', '.jpeg', '.png')
# Animated backgrounds are decoded by bin/ui/wx/videobackground.py. They are accepted
# anywhere an image background is, because an animated clip is just another
# single-file background as far as the asset layer is concerned. GIF belongs
# here rather than with the still images because an animated GIF has to be
# decoded frame by frame; a one-frame GIF is harmless on the same path.
ANIMATED_BACKGROUND_EXTENSIONS = ('.mp4', '.mov', '.m4v', '.webm', '.gif')
BACKGROUND_EXTENSIONS = IMAGE_BACKGROUND_EXTENSIONS + ANIMATED_BACKGROUND_EXTENSIONS
ASSET_PREFIX = 'asset:'
COLOR_PREFIX = 'color:'
ASSET_SCOPE_BUILTIN = 'builtin'
ASSET_SCOPE_USER = 'user'
ASSET_SCOPE_EXTERNAL = 'external'

# A mood can carry one "sticker": an animated clip composited into a corner of
# the mood's own background, so it changes with the mood (and therefore with the
# genre the mood matches on). A sticker is always decoded by
# bin/ui/wx/videobackground.py, so only the animated family qualifies - a still image
# sticker would have nothing to decode it frame by frame.
STICKER_CORNERS = ('bottom-right', 'bottom-left', 'top-right', 'top-left')
DEFAULT_STICKER_CORNER = 'bottom-right'
# Sticker width as a percentage of the projection width, and its inset from the
# screen edge (also a percentage, so the placement scales with the window).
DEFAULT_STICKER_SIZE = 22
STICKER_SIZE_RANGE = (6, 60)
STICKER_MARGIN_PERCENT = 3.6
# How a multi-entry sticker pool chooses its entry (mood key 'StickerPickMode').
STICKER_PICK_MODES = ('random', 'sequential', 'fixed')
DEFAULT_STICKER_PICK_MODE = 'random'
STICKER_PICK_MODE_LABELS = {
    'random': 'Random each song',
    'sequential': 'In list order',
    'fixed': 'Always the first',
}


def _normalize_slashes(path_value):
    return str(path_value).replace('\\', '/')


def _is_supported_background_file(path_value):
    return os.path.isfile(path_value) and os.path.splitext(path_value)[1].lower() in BACKGROUND_EXTENSIONS


def is_animated_background_file(path_value):
    return os.path.splitext(str(path_value or ''))[1].lower() in ANIMATED_BACKGROUND_EXTENSIONS


def _clean_relative_path(relative_path):
    normalized = _normalize_slashes(relative_path).strip()
    while normalized.startswith('./'):
        normalized = normalized[2:]
    normalized = normalized.lstrip('/')
    raw_parts = normalized.split('/')
    for part in raw_parts:
        if part == '..':
            raise ValueError("Background asset paths cannot contain '..'")

    normalized = os.path.normpath(normalized.replace('/', os.sep))

    parts = []
    for part in normalized.split(os.sep):
        if part in ('', '.'):
            continue
        if part == '..':
            raise ValueError("Background asset paths cannot contain '..'")
        parts.append(part)

    return '/'.join(parts)


def _make_reference(scope, relative_path):
    return '%s%s/%s' % (ASSET_PREFIX, scope, _clean_relative_path(relative_path))


def _is_path_under_root(path_value, root_path):
    try:
        absolute_path = os.path.normcase(os.path.abspath(path_value))
        absolute_root = os.path.normcase(os.path.abspath(root_path))
        return os.path.commonpath([absolute_path, absolute_root]) == absolute_root
    except ValueError:
        return False


def _resolve_root_for_scope(scope):
    if scope == ASSET_SCOPE_BUILTIN:
        return getBeamResourcesPath()
    if scope == ASSET_SCOPE_USER:
        return getBeamConfigPath()
    return None


def _normalize_asset_type(asset_type):
    normalized_type = _normalize_slashes(asset_type or 'moods').strip().lower()
    if normalized_type in ('mood', 'moods', 'backgrounds/moods'):
        return 'backgrounds/moods'
    if normalized_type in ('artist', 'artists', 'orchestra', 'orchestras', 'backgrounds/orchestras'):
        return 'backgrounds/orchestras'
    raise ValueError("Unknown background asset type '%s'" % asset_type)


def _list_supported_backgrounds(directory_path):
    if not os.path.isdir(directory_path):
        return []

    return sorted(
        [
            entry for entry in os.listdir(directory_path)
            if _is_supported_background_file(os.path.join(directory_path, entry))
        ]
    )


def _files_are_identical(source_path, target_path):
    try:
        return filecmp.cmp(source_path, target_path, shallow=False)
    except OSError:
        return False


def _directories_are_identical(source_directory, target_directory):
    source_files = _list_supported_backgrounds(source_directory)
    target_files = _list_supported_backgrounds(target_directory)
    if source_files != target_files:
        return False

    for filename in source_files:
        if not _files_are_identical(
            os.path.join(source_directory, filename),
            os.path.join(target_directory, filename),
        ):
            return False

    return True


def _build_result(kind, scope, raw_value, reference, relative_path, normalized_reference):
    return {
        'kind': kind,
        'scope': scope,
        'rawValue': raw_value,
        'reference': reference,
        'relativePath': relative_path,
        'normalizedReference': normalized_reference,
    }


def _normalize_color_reference(raw_value):
    normalized_value = str(raw_value or '').strip()
    if not normalized_value.lower().startswith(COLOR_PREFIX):
        raise ValueError("Invalid color reference '%s'" % raw_value)

    color_value = normalized_value[len(COLOR_PREFIX):].strip()
    if color_value.startswith('#'):
        color_value = color_value[1:]

    if len(color_value) not in (6, 8):
        raise ValueError("Invalid color reference '%s'" % raw_value)

    if not all(character in '0123456789abcdefABCDEF' for character in color_value):
        raise ValueError("Invalid color reference '%s'" % raw_value)

    return '%s#%s' % (COLOR_PREFIX, color_value.upper())


def get_user_background_root(asset_type):
    return os.path.join(getBeamConfigPath(), *_normalize_asset_type(asset_type).split('/'))


def get_background_asset_roots():
    return {
        ASSET_SCOPE_BUILTIN: getBeamResourcesPath(),
        ASSET_SCOPE_USER: getBeamConfigPath(),
    }


def parse_background_reference(value):
    raw_value = '' if value is None else str(value).strip()
    if raw_value == '':
        return _build_result('empty', None, raw_value, '', '', '')

    if raw_value.lower().startswith(COLOR_PREFIX):
        try:
            normalized_reference = _normalize_color_reference(raw_value)
        except ValueError:
            return _build_result('invalid', None, raw_value, raw_value, '', '')
        return _build_result('color', None, raw_value, normalized_reference, '', normalized_reference)

    if raw_value.startswith(ASSET_PREFIX):
        asset_value = _normalize_slashes(raw_value[len(ASSET_PREFIX):]).strip()
        if '/' not in asset_value:
            return _build_result('invalid', None, raw_value, raw_value, '', '')

        scope, relative_path = asset_value.split('/', 1)
        if scope not in (ASSET_SCOPE_BUILTIN, ASSET_SCOPE_USER):
            return _build_result('invalid', None, raw_value, raw_value, '', '')

        try:
            cleaned_relative_path = _clean_relative_path(relative_path)
        except ValueError:
            return _build_result('invalid', None, raw_value, raw_value, '', '')

        normalized_reference = _make_reference(scope, cleaned_relative_path)
        return _build_result('asset', scope, raw_value, normalized_reference, cleaned_relative_path, normalized_reference)

    normalized_value = _normalize_slashes(raw_value)
    if normalized_value.lower().startswith('resources/'):
        try:
            cleaned_relative_path = _clean_relative_path(normalized_value[len('resources/'):])
        except ValueError:
            return _build_result('invalid', None, raw_value, raw_value, '', '')

        normalized_reference = _make_reference(ASSET_SCOPE_BUILTIN, cleaned_relative_path)
        return _build_result('legacy-resource', ASSET_SCOPE_BUILTIN, raw_value, raw_value, cleaned_relative_path, normalized_reference)

    if os.path.isabs(raw_value):
        absolute_path = os.path.normpath(raw_value)
        return _build_result('absolute', ASSET_SCOPE_EXTERNAL, raw_value, absolute_path, '', absolute_path)

    return _build_result('relative', None, raw_value, raw_value, '', raw_value)


def normalize_background_reference(value):
    parsed_value = parse_background_reference(value)
    if parsed_value['kind'] == 'empty':
        return ''
    if parsed_value['kind'] == 'color':
        return parsed_value['normalizedReference']
    if parsed_value['kind'] in ('asset', 'legacy-resource'):
        return parsed_value['normalizedReference']
    if parsed_value['kind'] in ('absolute', 'relative'):
        return parsed_value['reference']
    raise ValueError("Invalid background reference '%s'" % value)


def resolve_background_reference(value):
    parsed_value = parse_background_reference(value)
    absolute_path = ''
    canonical_reference = ''
    color_value = ''

    if parsed_value['kind'] == 'color':
        canonical_reference = parsed_value['normalizedReference']
        color_value = parsed_value['normalizedReference'][len(COLOR_PREFIX):]
    elif parsed_value['kind'] == 'asset':
        root_path = _resolve_root_for_scope(parsed_value['scope'])
        absolute_path = os.path.normpath(os.path.join(root_path, *parsed_value['relativePath'].split('/')))
        canonical_reference = parsed_value['normalizedReference']
    elif parsed_value['kind'] == 'legacy-resource':
        absolute_path = os.path.normpath(os.path.join(getBeamResourcesPath(), *parsed_value['relativePath'].split('/')))
        canonical_reference = parsed_value['normalizedReference']
    elif parsed_value['kind'] == 'absolute':
        absolute_path = parsed_value['reference']
    elif parsed_value['kind'] == 'relative':
        absolute_path = os.path.normpath(os.path.join(getBeamHomePath(), parsed_value['rawValue']))
    elif parsed_value['kind'] == 'invalid':
        logging.warning("Invalid background reference '%s'", value)

    return {
        'kind': parsed_value['kind'],
        'scope': parsed_value['scope'],
        'reference': parsed_value['reference'],
        'rawValue': parsed_value['rawValue'],
        'relativePath': parsed_value['relativePath'],
        'absolutePath': absolute_path,
        'exists': parsed_value['kind'] == 'color' or (bool(absolute_path) and (os.path.isfile(absolute_path) or os.path.isdir(absolute_path))),
        'canonicalReference': canonical_reference,
        'colorValue': color_value,
    }


def to_persisted_background_reference(absolute_path, asset_type=None):
    if absolute_path is None:
        return ''

    normalized_path = os.path.normpath(os.path.abspath(str(absolute_path)))
    roots = get_background_asset_roots()
    if _is_path_under_root(normalized_path, roots[ASSET_SCOPE_BUILTIN]):
        relative_path = os.path.relpath(normalized_path, roots[ASSET_SCOPE_BUILTIN])
        return _make_reference(ASSET_SCOPE_BUILTIN, relative_path)

    if _is_path_under_root(normalized_path, roots[ASSET_SCOPE_USER]):
        relative_path = os.path.relpath(normalized_path, roots[ASSET_SCOPE_USER])
        return _make_reference(ASSET_SCOPE_USER, relative_path)

    return None


def _copy_file_into_directory(source_path, destination_directory):
    filename = os.path.basename(source_path)
    stem, extension = os.path.splitext(filename)
    candidate_path = os.path.join(destination_directory, filename)
    suffix = 1

    while os.path.exists(candidate_path):
        if _files_are_identical(source_path, candidate_path):
            return candidate_path, False
        candidate_path = os.path.join(destination_directory, '%s-%s%s' % (stem, suffix, extension))
        suffix += 1

    shutil.copy2(source_path, candidate_path)
    return candidate_path, True


def _copy_directory_contents(source_directory, destination_root):
    source_name = os.path.basename(os.path.normpath(source_directory)) or 'backgrounds'
    candidate_directory = os.path.join(destination_root, source_name)
    suffix = 1

    while os.path.exists(candidate_directory):
        if os.path.isdir(candidate_directory) and _directories_are_identical(source_directory, candidate_directory):
            return candidate_directory, 0, False
        candidate_directory = os.path.join(destination_root, '%s-%s' % (source_name, suffix))
        suffix += 1

    os.makedirs(candidate_directory)
    copied_files = 0
    for filename in _list_supported_backgrounds(source_directory):
        shutil.copy2(os.path.join(source_directory, filename), os.path.join(candidate_directory, filename))
        copied_files += 1

    return candidate_directory, copied_files, True


def import_background_asset(source_path, asset_type, copy_mode='copy'):
    del copy_mode

    source_absolute_path = os.path.normpath(os.path.abspath(str(source_path)))
    existing_reference = to_persisted_background_reference(source_absolute_path, asset_type)
    if existing_reference:
        resolved_asset = resolve_background_reference(existing_reference)
        return {
            'status': 'reused',
            'reference': existing_reference,
            'absolutePath': resolved_asset['absolutePath'],
            'copiedFiles': 0,
            'message': '',
        }

    destination_root = get_user_background_root(asset_type)
    os.makedirs(destination_root, exist_ok=True)

    if os.path.isfile(source_absolute_path):
        if not _is_supported_background_file(source_absolute_path):
            return {
                'status': 'failed',
                'reference': '',
                'absolutePath': '',
                'copiedFiles': 0,
                'message': 'Unsupported background file type.',
            }

        target_path, copied = _copy_file_into_directory(source_absolute_path, destination_root)
        reference = to_persisted_background_reference(target_path, asset_type)
        return {
            'status': 'imported' if copied else 'reused',
            'reference': reference,
            'absolutePath': target_path,
            'copiedFiles': 1 if copied else 0,
            'message': '',
        }

    if os.path.isdir(source_absolute_path):
        supported_files = _list_supported_backgrounds(source_absolute_path)
        if not supported_files:
            return {
                'status': 'failed',
                'reference': '',
                'absolutePath': '',
                'copiedFiles': 0,
                'message': 'The selected folder does not contain supported background images.',
            }

        target_path, copied_files, copied = _copy_directory_contents(source_absolute_path, destination_root)
        reference = to_persisted_background_reference(target_path, asset_type)
        return {
            'status': 'imported' if copied else 'reused',
            'reference': reference,
            'absolutePath': target_path,
            'copiedFiles': copied_files,
            'message': '',
        }

    return {
        'status': 'failed',
        'reference': '',
        'absolutePath': '',
        'copiedFiles': 0,
        'message': 'Selected background path does not exist.',
    }


########################################################
# Per-mood sticker
########################################################

def normalize_sticker_corner(value):
    corner = _normalize_slashes(value or '').strip().lower().replace('_', '-').replace(' ', '-')
    if corner in STICKER_CORNERS:
        return corner
    return DEFAULT_STICKER_CORNER


def normalize_sticker_size(value):
    try:
        size = int(round(float(value)))
    except (TypeError, ValueError):
        return DEFAULT_STICKER_SIZE
    return max(STICKER_SIZE_RANGE[0], min(STICKER_SIZE_RANGE[1], size))


def normalize_sticker_percent(value):
    """Optional exact position as an integer percent 0..100.

    Returns None for every "not set" shape ('', 'auto', missing key, garbage),
    which means the sticker falls back to its corner on that axis.
    """
    if value is None:
        return None
    text = str(value).strip().rstrip('%')
    if text == '' or text.lower() in ('auto', 'none'):
        return None
    try:
        percent = int(round(float(text)))
    except (TypeError, ValueError):
        return None
    return max(0, min(100, percent))


def sticker_placement(mood):
    """Corner, size and optional exact position for a mood's sticker.

    Returned even when the mood has no sticker, so the mood editor can show the
    placement controls before a sticker has been chosen. 'x'/'y' are the
    sticker's top-left corner as a percent of the projection width/height, or
    None on an axis to keep the corner behaviour for that axis.
    """
    mood = mood if isinstance(mood, dict) else {}
    return {
        'corner': normalize_sticker_corner(mood.get('StickerCorner', DEFAULT_STICKER_CORNER)),
        'size': normalize_sticker_size(mood.get('StickerSize', DEFAULT_STICKER_SIZE)),
        'x': normalize_sticker_percent(mood.get('StickerX', '')),
        'y': normalize_sticker_percent(mood.get('StickerY', '')),
    }


def resolve_mood_sticker(mood):
    """Resolve a mood's sticker to an absolute file path, or None.

    None covers every "nothing to draw" case: no sticker configured, an
    unreadable reference, a missing file, or a still image (which cannot be
    decoded frame by frame). Callers can therefore treat None as "behave as if
    the feature did not exist".

    A mood may carry a whole *pool* of stickers ('StickerPool' - a list of
    background references; a legacy single 'Sticker' value is treated as a
    one-entry pool). Which pool entry is active is runtime state, keyed by
    mood name and deliberately NOT persisted: the display rotates the pick
    every time the song changes (see rotate_mood_sticker).
    """
    if not isinstance(mood, dict):
        return None

    raw_reference = _current_pool_pick(mood)
    if not raw_reference:
        return None

    resolved = resolve_background_reference(raw_reference)
    absolute_path = resolved['absolutePath']
    if not absolute_path or not os.path.isfile(absolute_path):
        logging.warning("Mood sticker '%s' was not found", raw_reference)
        return None
    if not is_animated_background_file(absolute_path):
        logging.warning("Mood sticker '%s' is not an animated file", absolute_path)
        return None

    placement = sticker_placement(mood)
    return {
        'path': absolute_path,
        'corner': placement['corner'],
        'size': placement['size'],
        'x': placement['x'],
        'y': placement['y'],
        'reference': resolved['canonicalReference'] or resolved['reference'],
        'name': os.path.basename(absolute_path),
    }


########################################################
# Sticker pool (per-song random rotation)
########################################################

# Runtime-only picks, keyed by mood name. Nothing here is ever written to the
# settings file; a stale pick (pool edited, mood deleted) is harmless because
# every read validates the pick against the mood's current pool.
_STICKER_POOL_PICKS = {}


def mood_sticker_pool(mood):
    """The mood's sticker references as a list, newest config shape first.

    'StickerPool' (list of references) is the source of truth. Moods that
    predate the pool keep working: a plain 'Sticker' value is treated as a
    one-entry pool.
    """
    if not isinstance(mood, dict):
        return []

    pool = mood.get('StickerPool')
    if isinstance(pool, list):
        references = [str(entry or '').strip() for entry in pool]
        # Deduplicate while keeping order; blanks carry no information.
        seen = set()
        unique_references = []
        for reference in references:
            if reference and reference not in seen:
                seen.add(reference)
                unique_references.append(reference)
        if unique_references:
            return unique_references

    legacy_reference = str(mood.get('Sticker', '') or '').strip()
    return [legacy_reference] if legacy_reference else []


def normalize_sticker_pick_mode(value):
    mode = str(value or '').strip().lower()
    return mode if mode in STICKER_PICK_MODES else DEFAULT_STICKER_PICK_MODE


def sticker_pick_mode(mood):
    """The mood's sticker pool pick mode, with the default filled in."""
    mood = mood if isinstance(mood, dict) else {}
    return normalize_sticker_pick_mode(mood.get('StickerPickMode'))


def _current_pool_pick(mood):
    """Which pool entry is active right now (mode-dependent on first sight)."""
    pool = mood_sticker_pool(mood)
    if not pool:
        return ''
    if len(pool) == 1:
        return pool[0]

    mode = sticker_pick_mode(mood)
    if mode == 'fixed':
        return pool[0]

    mood_name = str(mood.get('Name', '') or '')
    pick = _STICKER_POOL_PICKS.get(mood_name, '')
    if pick not in pool:
        # No runtime state yet (first song, or the pick was edited away).
        # Sequential starts at the top; random starts anywhere.
        pick = pool[0] if mode == 'sequential' else _pick_from_pool(pool)
        _STICKER_POOL_PICKS[mood_name] = pick
    return pick


def _pick_from_pool(pool, avoid=''):
    """Random pool entry, preferring one that differs from 'avoid'."""
    candidates = [reference for reference in pool if reference != avoid]
    if not candidates:
        candidates = pool
    return random.choice(candidates)


def refresh_mood_sticker_pick(mood):
    """Revalidate the runtime pick after a pool edit (add/remove/reorder).

    Returns the active pick. When the stored pick is no longer in the pool a
    new one is chosen immediately, so the display reflects the edit on its
    next repaint instead of waiting for the next song change. A pick that is
    still valid stays: reordering updates where it sits in the sequence
    without changing which sticker is on screen.
    """
    pool = mood_sticker_pool(mood)
    mood_name = str(mood.get('Name', '') or '') if isinstance(mood, dict) else ''
    if not pool:
        _STICKER_POOL_PICKS.pop(mood_name, None)
        return ''
    if len(pool) == 1 or sticker_pick_mode(mood) == 'fixed':
        _STICKER_POOL_PICKS[mood_name] = pool[0]
        return pool[0]
    pick = _STICKER_POOL_PICKS.get(mood_name, '')
    if pick not in pool:
        mode = sticker_pick_mode(mood)
        pick = pool[0] if mode == 'sequential' else _pick_from_pool(pool)
        _STICKER_POOL_PICKS[mood_name] = pick
    return pick


def rotate_mood_sticker(mood):
    """Advance this mood's sticker pool pick (per-song rotation).

    Called by the display when the current song changes. The behaviour follows
    the mood's 'StickerPickMode': 'random' (default) picks a new random entry
    that never repeats the previous one, 'sequential' walks the pool in list
    order, 'fixed' always keeps the first entry. With a pool of one every mode
    is a no-op. Returns the new pick ('' when the mood has no sticker at all).
    """
    pool = mood_sticker_pool(mood)
    if not pool:
        if isinstance(mood, dict):
            _STICKER_POOL_PICKS.pop(str(mood.get('Name', '') or ''), None)
        return ''

    mood_name = str(mood.get('Name', '') or '') if isinstance(mood, dict) else ''
    if len(pool) == 1 or sticker_pick_mode(mood) == 'fixed':
        _STICKER_POOL_PICKS[mood_name] = pool[0]
        return pool[0]

    previous_pick = _STICKER_POOL_PICKS.get(mood_name, '')
    mode = sticker_pick_mode(mood)
    if mode == 'sequential':
        if previous_pick in pool:
            new_pick = pool[(pool.index(previous_pick) + 1) % len(pool)]
        else:
            new_pick = pool[0]
    else:
        new_pick = _pick_from_pool(pool, avoid=previous_pick)
    _STICKER_POOL_PICKS[mood_name] = new_pick
    return new_pick
