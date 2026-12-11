#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Decode toolkit-neutral image data from the core into wx objects.

import logging
from collections import OrderedDict
from io import BytesIO

import wx

_MIME_TO_BITMAP_TYPE = {
    'image/jpeg': wx.BITMAP_TYPE_JPEG,
    'image/jpg': wx.BITMAP_TYPE_JPEG,
    'image/png': wx.BITMAP_TYPE_PNG,
    'image/gif': wx.BITMAP_TYPE_GIF,
    'image/bmp': wx.BITMAP_TYPE_BMP,
}

# Decoded cover art, keyed by the identity of the CoverArt object the core
# produced (a new object per song). The object is kept in the value so its id
# cannot be reused while cached. Shared by the preview and display panels.
_COVER_ART_CACHE_LIMIT = 4
_cover_art_cache = OrderedDict()


def bitmap_type_from_mime(mime_type):
    mime_type = (mime_type or '').lower()
    bitmap_type = _MIME_TO_BITMAP_TYPE.get(mime_type)
    if bitmap_type is None:
        logging.warning("Unknown mime type: " + mime_type)
        bitmap_type = wx.BITMAP_TYPE_ANY
    return bitmap_type


def decode_image_bytes(data, mime_type=None):
    """Return a wx.Image for encoded image bytes, or None if it cannot be decoded."""
    if not data:
        return None
    log_silencer = wx.LogNull()
    try:
        # Tags sometimes declare the wrong MIME type; fall back to sniffing.
        for bitmap_type in (bitmap_type_from_mime(mime_type or 'image/jpeg'), wx.BITMAP_TYPE_ANY):
            try:
                image = wx.Image(BytesIO(data), bitmap_type)
            except Exception:
                continue
            if image.IsOk():
                return image
        return None
    finally:
        del log_silencer


def cover_art_to_image(cover_art):
    """Return the wx.Image for a bin.mutagenutils.CoverArt (cached), or None."""
    if cover_art is None:
        return None

    key = id(cover_art)
    cached = _cover_art_cache.get(key)
    if cached is not None and cached[0] is cover_art:
        _cover_art_cache.move_to_end(key)
        return cached[1]

    image = decode_image_bytes(cover_art.data, cover_art.mime)
    _cover_art_cache[key] = (cover_art, image)
    while len(_cover_art_cache) > _COVER_ART_CACHE_LIMIT:
        _cover_art_cache.popitem(last=False)
    return image


def load_bitmap(path):
    """Load an image file into a wx.Bitmap without wx log popups. None on failure."""
    if not path:
        return None
    log_silencer = wx.LogNull()
    try:
        bitmap = wx.Bitmap(path)
    finally:
        del log_silencer
    try:
        if not bitmap.IsOk():
            return None
    except Exception:
        pass
    return bitmap


_last_loaded_bitmap = (None, None)


def load_bitmap_cached(path):
    """load_bitmap() that keeps the last decoded file, for the legacy fallback
    background drawn on every repaint by both the preview and display panels."""
    global _last_loaded_bitmap
    cached_path, cached_bitmap = _last_loaded_bitmap
    if path and path == cached_path:
        return cached_bitmap
    bitmap = load_bitmap(path)
    _last_loaded_bitmap = (path, bitmap)
    return bitmap
