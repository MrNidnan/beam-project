#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Toolkit-neutral image helpers (arrays in, arrays out) shared by the wx and
# Qt renderers.

import numpy as np


def cover_art_corner_radius(configured_radius, size):
    """Corner radius for a cover of `size` px ('auto' = ~8% of the size)."""
    try:
        radius = int(configured_radius)
    except (TypeError, ValueError):
        radius = max(4, int(round(size * 0.08)))
    return min(max(0, radius), max(0, size // 2))


def cover_art_feather_amount(configured_feather, radius):
    """Width of the soft edge ('auto' = ~35% of the radius)."""
    try:
        feather = int(configured_feather)
    except (TypeError, ValueError):
        feather = max(1, int(round(radius * 0.35)))
    return min(max(0, feather), max(0, radius))


def rounded_corner_alpha(alpha, radius, feather):
    """Apply a rounded-rectangle mask with a feathered edge to an alpha channel.

    alpha: (height, width) uint8 array, the image's current alpha.
    Pixels deeper than `feather` inside the rounded rectangle keep their
    alpha; the edge band ramps 255 -> 0 over `feather` px; outside is 0.
    Returns a new uint8 array. Vectorised form of the per-pixel loop the wx
    renderer used, with the same arithmetic (identical output).
    """
    height, width = alpha.shape
    r = max(0, min(int(radius), width // 2, height // 2))
    if int(radius) <= 0:
        return alpha.copy()
    f = max(1, int(feather))

    half_w = width / 2.0
    half_h = height / 2.0
    px = (np.arange(width, dtype=np.float64) + 0.5) - half_w
    py = (np.arange(height, dtype=np.float64) + 0.5) - half_h

    # Signed distance to the rounded rectangle (<= 0 inside).
    qx = np.abs(px)[np.newaxis, :] - (half_w - r)
    qy = np.abs(py)[:, np.newaxis] - (half_h - r)
    ox = np.maximum(qx, 0.0)
    oy = np.maximum(qy, 0.0)
    outside_dist = np.power(ox * ox + oy * oy, 0.5)
    inside_dist = np.minimum(np.maximum(qx, qy), 0.0)
    dist = outside_dist + inside_dist - r

    edge = np.clip((255 * (-dist / f)).astype(np.int64), 0, 255)
    edge = np.where(dist >= 0, 0, edge)
    return np.where(dist <= -f, alpha, edge).astype(np.uint8)
