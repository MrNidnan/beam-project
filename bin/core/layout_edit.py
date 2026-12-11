#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Selecting and moving text items on the preview (Moods & Layout page).
#
# Hit-testing uses RenderFrame.texts, which already holds every laid-out line;
# `measure(font, text) -> (width, height)` is the renderer's measure callback.
# A drag is turned back into the item's stored Position: [vertical %,
# horizontal %] of the display, whole numbers from 1 to 99.

from bin.core.moods import clamp_position


def text_bounds(positioned_text, measure):
    """(left, top, right, bottom) around all lines of a PositionedText."""
    left = top = right = bottom = None
    for line in positioned_text.lines:
        if not line.text:
            continue
        width, height = measure(positioned_text.font, line.text)
        boxes = (line.x, line.y, line.x + width, line.y + height)
        if left is None:
            left, top, right, bottom = boxes
        else:
            left, top = min(left, boxes[0]), min(top, boxes[1])
            right, bottom = max(right, boxes[2]), max(bottom, boxes[3])
    if left is None:
        return None
    return left, top, right, bottom


def text_item_at(frame, measure, x, y, margin=4):
    """Index (into the shown mood's 'Display') of the text at (x, y), or None.

    Later texts are drawn on top, so they win when texts overlap.
    """
    if frame is None:
        return None
    for positioned_text in reversed(frame.texts):
        bounds = text_bounds(positioned_text, measure)
        if bounds is None:
            continue
        left, top, right, bottom = bounds
        if left - margin <= x <= right + margin and top - margin <= y <= bottom + margin:
            return positioned_text.index
    return None


def dragged_position(position, alignment, dx, dy, width, height):
    """New [vertical, horizontal] after dragging by (dx, dy) pixels.

    Horizontal only changes for left/right aligned items; for right aligned
    ones it is the distance from the right edge, so it moves the other way.
    """
    vertical, horizontal = (list(position) + [50, 50])[:2]
    if height > 0:
        vertical = clamp_position(vertical + dy * 100.0 / height)
    if width > 0 and alignment in ('Left', 'Right'):
        delta = dx * 100.0 / width
        horizontal = clamp_position(horizontal + (delta if alignment == 'Left' else -delta))
    return [int(vertical), int(horizontal)]
