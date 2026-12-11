#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# DMX device palettes as dmxdevicedefs.json stores them, shared by the device
# editors (wx: adddmxdevicedialog / editdmxdevicedialog; Qt: pages/dmx.py).
#
# A device is {"Palette": {colour name: [channel values]}}. Every colour has
# one value (0-255) per channel. The wx grid editor stores the values as the
# text it read from its cells, so edited devices hold strings ("255"); the
# bundled ones hold ints. Both are read with int().

PALETTE_ROWS = ('None', 'Red', 'Green', 'Blue', 'White', 'Amber', 'Purple', 'Daylight',
                'Black', 'Sound1', 'Sound2', 'Auto0', 'Auto1', 'Auto2', 'Strobe')
MIN_CHANNELS = 3
MAX_CHANNELS = 30
NEW_DEVICE_NAME = 'Brand: Model'


def channel_count(device):
    palette = (device or {}).get('Palette', {})
    return len(list(palette.get('None', [])))


def empty_palette(channels):
    return {name: [0] * int(channels) for name in PALETTE_ROWS}


def palette_grid(device, channels=None):
    """[[int]] rows x channels, from a device (missing values are 0)."""
    palette = (device or {}).get('Palette', {})
    channels = channel_count(device) if channels is None else int(channels)
    grid = []
    for name in PALETTE_ROWS:
        values = list(palette.get(name, []))
        row = []
        for column in range(channels):
            try:
                row.append(int(values[column]))
            except (IndexError, TypeError, ValueError):
                row.append(0)
        grid.append(row)
    return grid


def parse_channel_value(text):
    """int 0-255 from cell text, or None if it is not one."""
    try:
        value = int(str(text).strip())
    except (TypeError, ValueError):
        return None
    return value if 0 <= value <= 255 else None


def device_from_grid(grid):
    """The device dict the wx editor writes (values as text, like its grid)."""
    return {'Palette': {name: [str(value) for value in grid[row]] for row, name in enumerate(PALETTE_ROWS)}}


def validate_new_device(name, channels_text, existing_names):
    """(channels, error) for the Add-device step; error is '' when valid."""
    name = str(name or '')
    if not name.strip():
        return 0, 'Device name cannot be empty.'
    if name in existing_names:
        return 0, 'Device name already exists.'
    try:
        channels = int(str(channels_text).strip())
    except (TypeError, ValueError):
        channels = 0
    if not MIN_CHANNELS <= channels <= MAX_CHANNELS:
        return 0, 'Palette size must be a whole number between {0} and {1}.'.format(MIN_CHANNELS, MAX_CHANNELS)
    return channels, ''
