#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Colour values as the settings store them. Layout items keep FontColor as the
# text of a wx.Colour tuple, e.g. "(255, 255, 255, 255)"; that format stays
# until the Phase 8 schema clean-up.

import ast


def parse_rgba(text, default=(255, 255, 255, 255)):
    """'(r, g, b[, a])' -> (r, g, b, a) clamped to 0-255."""
    try:
        value = ast.literal_eval(str(text).strip())
        parts = [max(0, min(255, int(part))) for part in value]
    except (ValueError, SyntaxError, TypeError):
        return tuple(default)
    if len(parts) == 3:
        parts.append(255)
    if len(parts) != 4:
        return tuple(default)
    return tuple(parts)


def format_rgba(rgba):
    """(r, g, b, a) -> '(r, g, b, a)', the text str(wx.Colour) produces."""
    red, green, blue, alpha = (list(rgba) + [255])[:4]
    return '({0}, {1}, {2}, {3})'.format(int(red), int(green), int(blue), int(alpha))
