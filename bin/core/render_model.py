#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Toolkit-neutral description of what the display shows at one moment.
#
# Two stages, both pure (no toolkit imports):
#
#   build_scene(display_data)                    -> DisplayScene
#       What is on screen, independent of output size: background layers to
#       draw (resolved paths, opacity, blend), fade multipliers, the text and
#       cover-art items, blackout and the temporary message. The network
#       snapshot (bin/network/schema.py) is built from the same scene, so the
#       browser and native displays cannot disagree on what they show.
#
#   layout_render_frame(scene, width, height, measure, cover_art_size)
#                                                -> RenderFrame
#       Where everything goes for one output size: fitted and positioned text
#       lines, cover-art rectangle, message panel. Text is measured through
#       the `measure(font_spec, text) -> (width, height)` callback, so each UI
#       passes in its own font metrics.
#
# A renderer (wx DisplayPanel today, Qt later) draws a RenderFrame and makes no
# layout decisions of its own.

import ast
from dataclasses import asdict, dataclass, field
from typing import List, Optional, Tuple

from bin import textfit


# Layout constants (moved from the wx DisplayPanel).
DEFAULT_CENTER_MAX_WIDTH_PERCENT = 85
# Text must keep at least a 5% margin at the top and bottom of the screen.
VERTICAL_SAFE_TOP_RATIO = 0.05
VERTICAL_SAFE_BOTTOM_RATIO = 0.95
BLOCK_FIT_MAX_ITERATIONS = 60

MESSAGE_FONT_FACE = 'Liberation Sans'
FALLBACK_FONT_FACE = 'Liberation Sans'

WHITE = (255, 255, 255, 255)


###############################################################################
# Data
###############################################################################

@dataclass(frozen=True)
class FontSpec:
    """Font request, using the names stored in beamconfig.json. An empty face
    means the toolkit default; each UI maps style/weight names to constants."""
    face: str
    size_px: int
    style: str = 'Normal'
    weight: str = 'Normal'


@dataclass
class BackgroundLayerDraw:
    name: str                 # 'base' or 'overlay'
    kind: str                 # 'color', 'image' or 'coverart'
    color: Optional[Tuple[int, int, int, int]] = None   # 'color': RGBA, opacity applied
    path: str = ''            # 'image': file to draw; 'coverart': file to read cover art from
    cache_key: str = ''       # 'coverart': stable key for scaled-bitmap caches
    opacity: float = 1.0      # image/coverart opacity (artist overlay blend)
    clear_first: bool = False  # 'replace' overlay: clear to black before drawing
    readability: int = 0      # 0..100 blur strength (base layer only)


@dataclass
class TextItem:
    index: int
    settings: dict
    text: str


@dataclass
class CoverArtItem:
    index: int
    settings: dict


@dataclass
class DisplayScene:
    blackout: bool
    background_layers: dict           # raw runtime layer dicts ('base', 'overlay')
    background_draws: List[BackgroundLayerDraw]
    effective_background_path: str    # path of the background shown (base, or replace overlay)
    fallback_background_path: Optional[str]  # legacy image when no layer draws
    readability_dim: float            # 0..1 black dim drawn over the background
    fade: Tuple[float, float, float, float]  # red, green, blue, alpha multipliers
    text_alpha: float
    texts_visible: bool
    cover_art_items: List[CoverArtItem]
    text_items: List[TextItem]        # sorted in draw/reflow order
    message_text: Optional[str]
    message_until: float


@dataclass
class TextLine:
    text: str
    x: int
    y: int


@dataclass
class PositionedText:
    index: int
    font: FontSpec
    color: Tuple[int, int, int, int]
    lines: List[TextLine]


@dataclass
class CoverArtPlacement:
    index: int
    x: int
    y: int
    width: int
    height: int
    box_size: int           # requested square size (cover-art bitmap cache key)
    opacity: float


@dataclass
class MessageOverlay:
    font: FontSpec
    panel: Tuple[int, int, int, int]   # x, y, width, height
    panel_color: Tuple[int, int, int, int]
    corner_radius: int
    color: Tuple[int, int, int, int]
    lines: List[TextLine]


@dataclass
class RenderFrame:
    width: int
    height: int
    blackout: bool
    background: List[BackgroundLayerDraw] = field(default_factory=list)
    fallback_background_path: Optional[str] = None
    readability_dim: float = 0.0
    fade: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    cover_art: List[CoverArtPlacement] = field(default_factory=list)
    texts: List[PositionedText] = field(default_factory=list)
    message: Optional[MessageOverlay] = None

    def to_dict(self):
        return asdict(self)


###############################################################################
# Stage 1: scene
###############################################################################

def readability_to_blur_dim(readability):
    # "Improve readability": map a single 0..100 value to blur radius and dim opacity.
    # blur radius = readability * 0.20 (0->0px, 50->10px, 100->20px)
    # dim opacity = readability * 0.005 (0->0.00, 50->0.25, 100->0.50)
    readability = max(0, min(100, int(readability or 0)))
    blur_radius = int(round(readability * 0.20))
    dim_opacity = readability * 0.005
    return blur_radius, dim_opacity


def parse_background_colour(layer, opacity=1.0):
    """RGBA for a 'color' layer ('#RRGGBB' or '#RRGGBBAA'), alpha scaled by
    opacity; None for other layer kinds or malformed values."""
    if str(layer.get('kind', '')).lower() != 'color':
        return None

    color_value = str(layer.get('colorValue', '') or '').strip()
    if color_value.startswith('#'):
        color_value = color_value[1:]
    if len(color_value) not in (6, 8):
        return None

    try:
        red = int(color_value[0:2], 16)
        green = int(color_value[2:4], 16)
        blue = int(color_value[4:6], 16)
        alpha = int(color_value[6:8], 16) if len(color_value) == 8 else 255
    except ValueError:
        return None

    scaled_alpha = max(0, min(255, int(round(alpha * float(opacity)))))
    return (red, green, blue, scaled_alpha)


def parse_font_colour(value):
    # literal_eval only accepts plain tuples/numbers, so a malformed profile
    # value cannot execute code.
    try:
        parsed = ast.literal_eval(value)
        channels = [int(channel) for channel in parsed]
    except (ValueError, SyntaxError, TypeError):
        return WHITE
    if len(channels) == 3:
        channels.append(255)
    if len(channels) != 4:
        return WHITE
    return tuple(max(0, min(255, channel)) for channel in channels)


def layer_draw_path(layer, resolve_background_path=None):
    if str(layer.get('kind', '')).lower() == 'color':
        return ''

    current_path = layer.get('currentPath', '')
    if current_path:
        return current_path

    source_path = layer.get('sourcePath', '')
    if not source_path or resolve_background_path is None:
        return ''

    rotate_mode = str(layer.get('rotate', 'no')).lower()
    return resolve_background_path(source_path, prefer_random=rotate_mode == 'random') or ''


def effective_background_path(background_layers):
    # The background "on screen": a replace-mode overlay, else the base layer.
    background_layers = background_layers or {}
    overlay_layer = background_layers.get('overlay', {}) or {}
    if overlay_layer.get('available') and str(overlay_layer.get('mode', '')).lower() == 'replace':
        return overlay_layer.get('currentPath') or overlay_layer.get('sourcePath') or ''
    base_layer = background_layers.get('base', {}) or {}
    return base_layer.get('currentPath') or base_layer.get('sourcePath') or ''


def build_background_draws(background_layers, resolve_background_path=None):
    background_layers = background_layers or {}
    base_layer = background_layers.get('base') or {}
    overlay_layer = background_layers.get('overlay') or {}
    draws = []

    if base_layer.get('available'):
        base_colour = parse_background_colour(base_layer, 1.0)
        if base_colour is not None:
            draws.append(BackgroundLayerDraw(name='base', kind='color', color=base_colour))
        else:
            base_readability = int(base_layer.get('readability', 0) or 0) if base_layer.get('improveReadability') else 0
            draws.append(BackgroundLayerDraw(
                name='base',
                kind='image',
                path=layer_draw_path(base_layer, resolve_background_path),
                readability=max(0, min(100, base_readability)),
            ))

    if overlay_layer.get('available'):
        replace = str(overlay_layer.get('mode', '')).lower() == 'replace'
        overlay_opacity = max(0.0, min(1.0, float(overlay_layer.get('opacity', 100)) / 100.0))
        opacity = 1.0 if replace else overlay_opacity
        overlay_colour = parse_background_colour(overlay_layer, opacity)
        if overlay_colour is not None:
            draws.append(BackgroundLayerDraw(
                name='overlay', kind='color', color=overlay_colour, clear_first=replace,
            ))
        else:
            is_cover_art = str(overlay_layer.get('kind', '')).lower() == 'coverart'
            draws.append(BackgroundLayerDraw(
                name='overlay',
                kind='coverart' if is_cover_art else 'image',
                path=layer_draw_path(overlay_layer, resolve_background_path),
                cache_key=(overlay_layer.get('sourcePath', '') or overlay_layer.get('reference', 'coverArt:current')) if is_cover_art else '',
                opacity=opacity,
                clear_first=replace,
            ))

    return draws


def _render_state_snapshot(display_data):
    display_settings = list(getattr(display_data, 'currentDisplaySettings', []) or [])
    display_rows = list(getattr(display_data, 'currentDisplayRows', []) or [])
    render_count = min(len(display_settings), len(display_rows))
    return display_settings[:render_count], display_rows[:render_count]


def _call(display_data, name, default):
    method = getattr(display_data, name, None)
    return method() if callable(method) else default


def build_scene(display_data, for_network=False):
    """Describe what display_data shows right now (no sizes, no measurement).

    for_network: use the background the network display shows, which switches
    straight to the new mood while the native display fades to black.
    """
    if for_network:
        background_layers = _call(display_data, 'getNetworkBackgroundLayers', None)
        if background_layers is None:
            background_layers = getattr(display_data, 'backgroundLayers', {})
    else:
        background_layers = getattr(display_data, 'backgroundLayers', {})
    background_layers = background_layers or {}

    resolve_background_path = getattr(display_data, '_resolve_background_path', None)
    base_layer = background_layers.get('base') or {}
    readability_dim = 0.0
    if base_layer.get('improveReadability'):
        _, readability_dim = readability_to_blur_dim(base_layer.get('readability', 0))

    display_settings, display_rows = _render_state_snapshot(display_data)
    cover_art_items = []
    text_items = []
    for index, settings in enumerate(display_settings):
        if str(settings.get('Field', '')).strip() == '%CoverArt':
            if display_rows[index] != '':
                cover_art_items.append(CoverArtItem(index=index, settings=settings))
        else:
            text_items.append(TextItem(index=index, settings=settings, text=display_rows[index]))
    # Wrapped rows reserve extra vertical space for later rows, so lay out in
    # vertical, then horizontal, then configured order.
    text_items.sort(key=lambda item: (item.settings['Position'][0], item.settings['Position'][1], item.index))

    message_text = _call(display_data, 'getTempMessageText', None) or None
    message_until = 0
    if message_text:
        message_until = getattr(display_data, 'tempMessageUntil', 0) or 0

    return DisplayScene(
        blackout=bool(_call(display_data, 'isBlackoutActive', False)),
        background_layers=background_layers,
        background_draws=build_background_draws(background_layers, resolve_background_path),
        effective_background_path=effective_background_path(background_layers),
        fallback_background_path=_call(display_data, 'getLegacyBackgroundImagePath', None),
        readability_dim=readability_dim,
        fade=(
            float(getattr(display_data, 'red', 1.0)),
            float(getattr(display_data, 'green', 1.0)),
            float(getattr(display_data, 'blue', 1.0)),
            float(getattr(display_data, 'alpha', 1.0)),
        ),
        text_alpha=max(0.0, min(1.0, float(getattr(display_data, 'textAlpha', 1.0)))),
        texts_visible=bool(getattr(display_data, 'textsAreVisible', True)),
        cover_art_items=cover_art_items,
        text_items=text_items,
        message_text=message_text,
        message_until=message_until,
    )


###############################################################################
# Stage 2: layout
###############################################################################

def item_font(settings, size_px):
    return FontSpec(
        face=settings.get('Font', '') or '',
        size_px=int(size_px),
        style=settings.get('Style', 'Normal'),
        weight=settings.get('Weight', 'Normal'),
    )


def resolve_fit_settings(settings, height):
    adaptive = settings.get('AdaptiveSize', 'yes') == 'yes'
    min_size_setting = int(settings.get('MinSize', 0) or 0)
    if min_size_setting <= 0:
        min_size_setting = max(1, int(round(settings['Size'] * 0.75)))
    min_size_px = max(1, int(min_size_setting * height / 100))
    max_lines = int(settings.get('MaxLines', 0) or 0)
    max_width_percent = int(settings.get('MaxWidthPercent', 0) or 0)
    return adaptive, min_size_px, max_lines, max_width_percent


def text_space_available(settings, width, max_width_percent):
    if max_width_percent > 0:
        return int(width * max_width_percent / 100)
    if settings['Alignment'] == 'Center':
        return int(width * DEFAULT_CENTER_MAX_WIDTH_PERCENT / 100)
    return int((100 - settings['Position'][1]) * width / 100)


def text_x_position(alignment, horizontal_setting, width, text_width):
    if alignment == 'Left':
        return int(horizontal_setting * width / 100)
    if alignment == 'Right':
        return width - (int(horizontal_setting * width / 100) + text_width)
    if alignment == 'Center':
        return (width - text_width) / 2
    raise Exception("Unknown alignment" + alignment)


def layout_text_item(measure, width, height, item, forced_size_px=None,
                     forced_max_lines=None, tight_spacing=False):
    settings = item.settings
    text = item.text
    base_size = int(settings['Size'] * height / 100)
    top_px = max(int(settings['Position'][0] * height / 100),
                 int(height * VERTICAL_SAFE_TOP_RATIO))
    adaptive, min_size_px, max_lines, max_width_percent = resolve_fit_settings(settings, height)
    if forced_max_lines is not None:
        max_lines = forced_max_lines
    if forced_size_px is not None:
        base_size = max(1, min(base_size, int(forced_size_px)))
    min_size_px = min(min_size_px, base_size)

    text_space = text_space_available(settings, width, max_width_percent)
    text_flow = settings.get('TextFlow', 'Cut')

    def measure_at_size(size, value):
        return measure(item_font(settings, size), value)

    def measure_at_base(value):
        return measure_at_size(base_size, value)

    if text_flow == 'Wrap':
        if max_lines <= 0:
            text_lines = textfit.wrap_text_lines(measure_at_base, text, text_space)
            size_px = base_size
        elif adaptive:
            fitted = textfit.fit_text(measure_at_size, text, text_space,
                                      base_size, min_size_px, max_lines=max_lines)
            text_lines = fitted['lines']
            size_px = fitted['size']
        else:
            text_lines = textfit.wrap_text_lines(measure_at_base, text, text_space)
            if len(text_lines) > max_lines:
                last_line = ' '.join(line for line in text_lines[max_lines - 1:] if line)
                text_lines = text_lines[:max_lines - 1] + [
                    textfit.ellipsize_line(measure_at_base, last_line, text_space)
                ]
            size_px = base_size
    elif text_flow == 'Scale':
        fitted = textfit.fit_text(measure_at_size, text, int(text_space * 0.95),
                                  base_size, min_size_px, single_line=True)
        text_lines = fitted['lines']
        size_px = fitted['size']
    else:  # Cut
        if adaptive:
            fitted = textfit.fit_text(measure_at_size, text, text_space,
                                      base_size, min_size_px, single_line=True)
            text_lines = fitted['lines']
            size_px = fitted['size']
        else:
            text_lines = [textfit.ellipsize_line(measure_at_base, text, text_space)]
            size_px = base_size

    line_height = measure_at_size(size_px, 'Ag')[1]
    if tight_spacing:
        line_spacing = line_height
    else:
        line_spacing = max(line_height, int(line_height * 1.1))
    extra_height = max(0, (len(text_lines) - 1) * line_spacing)

    return {
        'item': item,
        'settings': settings,
        'text': text,
        'text_lines': text_lines,
        'size_px': size_px,
        'line_spacing': line_spacing,
        'top_px': top_px,
        'total_height': line_height + extra_height,
        'extra_height': extra_height,
    }


def fit_layouts_vertically(measure, layouts, width, height):
    """Shrink the centered text block until it fits the vertical safe area.

    Only center-aligned items with adaptive sizing participate; left/right
    items keep their size (they still benefit because a smaller centered
    block reduces the cumulative offset pushing rows down).
    """
    safe_bottom = int(height * VERTICAL_SAFE_BOTTOM_RATIO)
    if textfit.block_overflow_px(layouts, safe_bottom) <= 0:
        return layouts

    def is_candidate(layout):
        settings = layout['settings']
        return (settings['Alignment'] == 'Center'
                and settings.get('AdaptiveSize', 'yes') == 'yes'
                and any(line.strip() for line in layout['text_lines']))

    candidate_indexes = [i for i, layout in enumerate(layouts) if is_candidate(layout)]
    if not candidate_indexes:
        return layouts

    # Multi-line (title-like) items shrink first, largest font first.
    candidate_indexes.sort(
        key=lambda i: (len(layouts[i]['text_lines']) <= 1, -layouts[i]['size_px'])
    )
    title_index = candidate_indexes[0]

    min_sizes = {}
    for i in candidate_indexes:
        _, min_size_px, _, _ = resolve_fit_settings(layouts[i]['settings'], height)
        min_sizes[i] = min_size_px

    overrides = {i: {} for i in candidate_indexes}

    def relayout(index):
        opts = overrides[index]
        layouts[index] = layout_text_item(
            measure, width, height, layouts[index]['item'],
            forced_size_px=opts.get('forced_size_px'),
            forced_max_lines=opts.get('forced_max_lines'),
            tight_spacing=opts.get('tight_spacing', False),
        )

    for _ in range(BLOCK_FIT_MAX_ITERATIONS):
        if textfit.block_overflow_px(layouts, safe_bottom) <= 0:
            return layouts

        # Stage 1: step the first candidate still above its minimum size.
        target = None
        for i in candidate_indexes:
            if layouts[i]['size_px'] > min_sizes[i]:
                target = i
                break
        if target is not None:
            overrides[target]['forced_size_px'] = textfit.next_size_step(
                layouts[target]['size_px'], min_sizes[target])
            relayout(target)
            continue

        # Stage 2: tighten line spacing on wrapped centered items.
        tightened = False
        for i in candidate_indexes:
            if not overrides[i].get('tight_spacing') and len(layouts[i]['text_lines']) > 1:
                overrides[i]['tight_spacing'] = True
                relayout(i)
                tightened = True
        if tightened:
            continue

        # Stage 3: force non-title candidates to a single ellipsized line.
        forced = False
        for i in candidate_indexes:
            if i == title_index:
                continue
            if len(layouts[i]['text_lines']) > 1 and overrides[i].get('forced_max_lines') != 1:
                overrides[i]['forced_max_lines'] = 1
                relayout(i)
                forced = True
        if forced:
            continue

        # Stage 4: reduce the title's line count one line at a time.
        title_lines = len(layouts[title_index]['text_lines'])
        if title_lines > 1:
            overrides[title_index]['forced_max_lines'] = title_lines - 1
            relayout(title_index)
            continue

        break

    return layouts


def position_text(measure, width, layout, extra_vertical_offset, text_alpha):
    settings = layout['settings']
    font = item_font(settings, layout['size_px'])

    color = parse_font_colour(settings.get('FontColor', ''))
    if text_alpha < 1.0:
        color = (color[0], color[1], color[2], int(round(255 * text_alpha)))

    top = layout['top_px'] + int(extra_vertical_offset)
    lines = []
    for line_index, line in enumerate(layout['text_lines']):
        line_width, _ = measure(font, line)
        x = text_x_position(settings['Alignment'], settings['Position'][1], width, line_width)
        lines.append(TextLine(
            text=line,
            x=int(x),
            y=int(top + (line_index * layout['line_spacing'])),
        ))

    return PositionedText(index=layout['item'].index, font=font, color=color, lines=lines)


def place_cover_art(item, width, height, image_size, text_alpha):
    settings = item.settings
    box_size = max(1, int(settings['Size'] * height / 100))
    y = int(settings['Position'][0] * height / 100)

    img_w, img_h = image_size
    scale = min(float(box_size) / img_w, float(box_size) / img_h)
    new_w, new_h = int(img_w * scale), int(img_h * scale)

    alignment = settings['Alignment']
    if alignment == 'Left':
        x = int(settings['Position'][1] * width / 100)
    elif alignment == 'Right':
        x = int(width - (int(settings['Position'][1] * width / 100) + new_w))
    elif alignment == 'Center':
        x = int((width - new_w) / 2)
    else:
        raise Exception("Unknown alignment" + alignment)

    return CoverArtPlacement(index=item.index, x=x, y=y, width=new_w, height=new_h,
                             box_size=box_size, opacity=text_alpha)


def layout_message(measure, width, height, message_text, blackout):
    # Large readable font, sized relative to the display height.
    font_size = max(12, int(height * 0.08))
    font = FontSpec(face=MESSAGE_FONT_FACE, size_px=font_size, style='Normal', weight='Bold')

    lines = str(message_text).splitlines() or ['']
    line_height = measure(font, 'Ag')[1] or font_size
    line_spacing = max(line_height, int(line_height * 1.15))
    line_widths = [measure(font, line if line else ' ')[0] for line in lines]
    max_line_width = max(line_widths) if line_widths else 0

    total_text_height = line_spacing * len(lines)
    padding = max(20, int(font_size * 0.5))

    panel_width = min(int(width * 0.92), max_line_width + padding * 2)
    panel_height = total_text_height + padding * 2
    panel_x = int((width - panel_width) / 2)
    panel_y = int((height - panel_height) / 2)

    # Semi-transparent rounded panel behind white, centered text. Over a
    # blackout the screen is already black, so the panel is lighter.
    panel_color = (0, 0, 0, 140) if blackout else (0, 0, 0, 180)

    positioned = []
    text_y = panel_y + padding
    for line, line_width in zip(lines, line_widths):
        positioned.append(TextLine(text=line, x=int((width - line_width) / 2), y=int(text_y)))
        text_y += line_spacing

    return MessageOverlay(
        font=font,
        panel=(int(panel_x), int(panel_y), int(panel_width), int(panel_height)),
        panel_color=panel_color,
        corner_radius=max(8, int(padding * 0.6)),
        color=WHITE,
        lines=positioned,
    )


def layout_render_frame(scene, width, height, measure, cover_art_size=None):
    """Lay out a DisplayScene for a width x height output.

    measure(font_spec, text) -> (width, height) in pixels.
    cover_art_size: (width, height) of the decoded cover art, or None when
    there is none (cover-art items are then left out).
    """
    width = int(width)
    height = int(height)
    frame = RenderFrame(width=width, height=height, blackout=scene.blackout)
    if width <= 0 or height <= 0:
        return frame

    # Blackout replaces the normal output with a black screen; the pipeline
    # keeps running underneath, only the rendering is suppressed.
    if not scene.blackout:
        frame.background = list(scene.background_draws)
        frame.fallback_background_path = scene.fallback_background_path
        frame.readability_dim = scene.readability_dim
        frame.fade = scene.fade

        if scene.texts_visible:
            if cover_art_size and cover_art_size[0] > 0 and cover_art_size[1] > 0:
                frame.cover_art = [
                    place_cover_art(item, width, height, cover_art_size, scene.text_alpha)
                    for item in scene.cover_art_items
                ]

            layouts = [layout_text_item(measure, width, height, item) for item in scene.text_items]
            layouts = fit_layouts_vertically(measure, layouts, width, height)
            offsets = textfit.compute_row_offsets(layouts)
            frame.texts = [
                position_text(measure, width, layout, offset, scene.text_alpha)
                for layout, offset in zip(layouts, offsets)
            ]

    # The temporary message renders on top of everything, including blackout.
    if scene.message_text:
        frame.message = layout_message(measure, width, height, scene.message_text, scene.blackout)

    return frame


def build_render_frame(display_data, width, height, measure, cover_art_size=None):
    return layout_render_frame(build_scene(display_data), width, height, measure, cover_art_size)
