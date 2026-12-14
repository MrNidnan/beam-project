#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Decode toolkit-neutral image data from the core into Qt images.

from collections import OrderedDict

import numpy as np
from PySide6.QtGui import QImage

# Decoded cover art keyed by the identity of the core's CoverArt object (a new
# object per song); the object is kept in the value so its id is not reused.
_COVER_ART_CACHE_LIMIT = 4
_cover_art_cache = OrderedDict()


def decode_image_bytes(data):
    """QImage for encoded image bytes (format sniffed), or None."""
    if not data:
        return None
    image = QImage.fromData(bytes(data))
    if image.isNull():
        return None
    return image


def cover_art_to_image(cover_art):
    """QImage for a bin.mutagenutils.CoverArt (cached), or None."""
    if cover_art is None:
        return None
    key = id(cover_art)
    cached = _cover_art_cache.get(key)
    if cached is not None and cached[0] is cover_art:
        _cover_art_cache.move_to_end(key)
        return cached[1]
    image = decode_image_bytes(cover_art.data)
    _cover_art_cache[key] = (cover_art, image)
    while len(_cover_art_cache) > _COVER_ART_CACHE_LIMIT:
        _cover_art_cache.popitem(last=False)
    return image


def load_image(path):
    """QImage for an image file, or None."""
    if not path:
        return None
    image = QImage(path)
    if image.isNull():
        return None
    return image


def alpha8_image(alpha):
    """Format_Alpha8 QImage (a copy) from a (height, width) uint8 array."""
    alpha = np.ascontiguousarray(alpha, dtype=np.uint8)
    height, width = alpha.shape
    return QImage(alpha.tobytes(), width, height, width, QImage.Format_Alpha8).copy()
