#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# How a mood or an artist background stores its background, shared by the
# background editors (wx: editmooddialog / editartistbackgrounddialog; Qt: the
# shared background picker, bin/ui/qt/widgets/backgroundpicker.py).
#
# Keys written (unchanged from the wx editors):
#   Background        'color:#RRGGBB', an image file, or a folder (reference
#                     as produced by bin/backgroundassets.py)
#   BackgroundMode    'keep' | 'color' | 'image' | 'slideshow'   (moods only)
#   RotateBackground  'no' | 'linear' | 'random'
#   RotateTimer       seconds between slideshow images
#   Readability       0-100 blur + dim over an inherited background (moods only)

import os

from bin.backgroundassets import resolve_background_reference

MODE_KEEP = 'keep'
MODE_COLOR = 'color'
MODE_IMAGE = 'image'
MODE_SLIDESHOW = 'slideshow'

MODE_LABELS = {
    MODE_KEEP: 'Keep existing',
    MODE_COLOR: 'Color',
    MODE_IMAGE: 'Single image',
    MODE_SLIDESHOW: 'Image slideshow',
}

MOOD_MODES = (MODE_KEEP, MODE_COLOR, MODE_IMAGE, MODE_SLIDESHOW)
ARTIST_MODES = (MODE_IMAGE, MODE_SLIDESHOW)

IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png')

# "Change image every" choices (index aligned).
INTERVAL_LABELS = ('Every 15 seconds', 'Every 30 seconds', 'Every 1 minute',
                   'Every 2 minutes', 'Every 3 minutes', 'Every 5 minutes',
                   'Every 10 minutes', 'Every 20 minutes')
INTERVAL_SECONDS = (15, 30, 60, 120, 180, 300, 600, 1200)
DEFAULT_INTERVAL_SECONDS = 30


def is_color_reference(reference):
    return resolve_background_reference(reference).get('kind') == 'color'


def color_from_reference(reference):
    """(r, g, b, a) of a 'color:#RRGGBB[AA]' reference; black if it is not one."""
    resolved = resolve_background_reference(reference)
    value = str(resolved.get('colorValue', '') or '').strip().lstrip('#')
    if len(value) not in (6, 8):
        return (0, 0, 0, 255)
    try:
        alpha = int(value[6:8], 16) if len(value) == 8 else 255
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), alpha)
    except ValueError:
        return (0, 0, 0, 255)


def color_reference(red, green, blue):
    return 'color:#%02X%02X%02X' % (int(red), int(green), int(blue))


def picker_path(reference):
    """Absolute path to start a file/folder dialog from ('' for colours)."""
    resolved = resolve_background_reference(reference)
    if resolved.get('kind') == 'color':
        return ''
    return resolved['absolutePath'] or str(reference or '')


def label_path(reference):
    resolved = resolve_background_reference(reference)
    if resolved.get('kind') == 'color':
        return resolved.get('colorValue', '') or str(reference or '')
    return resolved['absolutePath'] or resolved['relativePath'] or str(reference or '')


def is_image_path(path):
    return os.path.splitext(str(path or ''))[1].lower() in IMAGE_EXTENSIONS


def image_and_folder_names(reference):
    """(image file name, slideshow folder name) shown next to the pickers."""
    if is_color_reference(reference):
        return '', ''
    path = label_path(reference)
    if not path:
        return '', ''
    parent, name = os.path.split(os.path.normpath(path))
    if is_image_path(name):
        return name, os.path.split(parent)[1]
    return '', name


def resolve_mode(settings, modes=MOOD_MODES):
    """The background mode an editor shows for a stored mood/mapping."""
    if MODE_KEEP in modes:
        stored = str(settings.get('BackgroundMode', '')).strip().lower()
        if stored in ('keep', 'readability'):
            return MODE_KEEP
    reference = settings.get('Background', '')
    if MODE_COLOR in modes and is_color_reference(reference):
        return MODE_COLOR
    rotate = str(settings.get('RotateBackground', 'no')).strip().lower()
    if rotate in ('linear', 'random'):
        return MODE_SLIDESHOW
    if str(reference or '').strip() or MODE_KEEP not in modes:
        return MODE_IMAGE
    return MODE_KEEP


def interval_seconds(settings):
    try:
        seconds = int(settings.get('RotateTimer', DEFAULT_INTERVAL_SECONDS))
    except (TypeError, ValueError):
        return DEFAULT_INTERVAL_SECONDS
    return seconds if seconds in INTERVAL_SECONDS else DEFAULT_INTERVAL_SECONDS


def is_random(settings):
    return str(settings.get('RotateBackground', 'no')).strip().lower() == 'random'


def apply_mode(settings, mode, writes_mode_key=True, random_order=None, seconds=None):
    """Write the keys for `mode` into settings (in place), as the wx editors do."""
    if writes_mode_key:
        settings['BackgroundMode'] = mode
    if mode == MODE_SLIDESHOW:
        if random_order is None:
            random_order = is_random(settings)
        settings['RotateBackground'] = 'random' if random_order else 'linear'
        settings['RotateTimer'] = int(seconds) if seconds is not None else interval_seconds(settings)
    else:
        settings['RotateBackground'] = 'no'
