#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Paint a bin.core.render_model.RenderFrame with QPainter.
#
# Used by the display widgets (OpenGL and raster) and by benchmarks, which
# paint into a QImage. All layout comes from the RenderFrame; this class only
# turns it into pixels and caches the Qt objects that are expensive to make:
#   - background images decoded once, scaled once per output size
#   - transition opacity applied at draw time (QPainter.setOpacity), never by
#     rebuilding images per frame
#   - fonts, font metrics, text measurements and QStaticText per text run
#   - cover art masked (rounded, feathered corners) once per song and size

import logging
import time
from collections import OrderedDict

import numpy as np

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPixmap, QStaticText, QTransform

from bin.beamsettings import beamSettings
from bin.core.images import cover_art_corner_radius, cover_art_feather_amount, rounded_corner_alpha
from bin.core.render_model import FALLBACK_FONT_FACE, build_render_frame, readability_to_blur_dim
from bin.mutagenutils import readCoverArt
from bin.ui.qt.images import alpha8_image, cover_art_to_image, load_image

# Fonts with an empty face: wx draws these with the "roman" (serif) family.
SERIF_FALLBACK_FAMILIES = ['Times New Roman', 'Times', 'Liberation Serif', 'DejaVu Serif', 'serif']

_STYLES = {
    'Italic': QFont.StyleItalic,
    'Slant': QFont.StyleOblique,
    'Normal': QFont.StyleNormal,
}
_WEIGHTS = {
    'Bold': QFont.Bold,
    'Light': QFont.Light,
    'Normal': QFont.Normal,
}


class _LruCache(OrderedDict):

    def __init__(self, limit):
        super().__init__()
        self.limit = max(1, int(limit))

    def get_item(self, key):
        value = self.get(key)
        if value is not None:
            self.move_to_end(key)
        return value

    def put(self, key, value):
        self[key] = value
        self.move_to_end(key)
        while len(self) > self.limit:
            self.popitem(last=False)
        return value


class QtFrameRenderer:

    MEASURE_CACHE_LIMIT = 8192
    STATIC_TEXT_CACHE_LIMIT = 512

    def __init__(self, display_data):
        self.displayData = display_data
        self._fonts = {}
        self._metrics = {}
        self._measurements = _LruCache(self.MEASURE_CACHE_LIMIT)
        self._static_texts = _LruCache(self.STATIC_TEXT_CACHE_LIMIT)
        self._source_images = _LruCache(8)
        self._scaled_backgrounds = _LruCache(8)
        self._cover_art_pixmaps = _LruCache(8)
        self.device_pixel_ratio = 1.0
        self.reload_settings()

    def reload_settings(self):
        # Cheap: the core asks for a reload on every refresh, including each
        # animation frame. Cached images stay valid (their keys hold the path,
        # output size and style values), so they are not dropped here.
        cache_limit = max(1, int(beamSettings.getBackgroundBitmapCacheLimit()))
        for cache in (self._scaled_backgrounds, self._cover_art_pixmaps):
            cache.limit = cache_limit
            while len(cache) > cache_limit:
                cache.popitem(last=False)
        self._cover_art_corner_radius = beamSettings.getCoverArtCornerRadius()
        self._cover_art_feather_amount = beamSettings.getCoverArtFeatherAmount()
        self._cover_art_outline_enabled = bool(beamSettings.getCoverArtOutlineEnabled())
        self._cover_art_outline_alpha = int(beamSettings.getCoverArtOutlineAlpha())
        self._cover_art_outline_width = int(beamSettings.getCoverArtOutlineWidth())

    ###########################################################################
    # Fonts and measurement (the core's measure callback)
    ###########################################################################
    def font(self, spec):
        font = self._fonts.get(spec)
        if font is not None:
            return font
        font = QFont()
        if spec.face:
            font.setFamilies([spec.face, FALLBACK_FONT_FACE])
        else:
            font.setFamilies(SERIF_FALLBACK_FAMILIES)
            font.setStyleHint(QFont.Serif)
        # Point size, like wx.Font: both toolkits scale points by the screen's
        # logical DPI, so text is the same size in either UI.
        font.setPointSizeF(max(1.0, float(spec.size_px)))
        font.setStyle(_STYLES.get(spec.style, QFont.StyleNormal))
        font.setWeight(_WEIGHTS.get(spec.weight, QFont.Normal))
        if len(self._fonts) > 512:
            self._fonts.clear()
            self._metrics.clear()
        self._fonts[spec] = font
        return font

    def metrics(self, spec):
        metrics = self._metrics.get(spec)
        if metrics is None:
            metrics = QFontMetricsF(self.font(spec))
            self._metrics[spec] = metrics
        return metrics

    def measure(self, spec, text):
        key = (spec, text)
        cached = self._measurements.get_item(key)
        if cached is not None:
            return cached
        metrics = self.metrics(spec)
        size = (metrics.horizontalAdvance(text), metrics.height())
        return self._measurements.put(key, size)

    ###########################################################################
    # Frame
    ###########################################################################
    def cover_art_image(self):
        return cover_art_to_image(getattr(self.displayData, 'currentCoverArt', None))

    def build_frame(self, width, height):
        cover_image = self.cover_art_image()
        cover_size = (cover_image.width(), cover_image.height()) if cover_image is not None else None
        return build_render_frame(self.displayData, width, height, self.measure, cover_size), cover_image

    def paint(self, painter, width, height, device_pixel_ratio=1.0):
        """Build the current frame for width x height (logical px) and paint it.
        Images are scaled to device pixels, so they stay sharp on high-DPI screens."""
        self.device_pixel_ratio = max(1.0, float(device_pixel_ratio))
        frame, cover_image = self.build_frame(width, height)
        self.paint_frame(painter, frame, cover_image)
        return frame

    def paint_frame(self, painter, frame, cover_image=None):
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.fillRect(0, 0, frame.width, frame.height, Qt.black)

        if not frame.blackout:
            self._paint_background(painter, frame)
            for placement in frame.cover_art:
                self._paint_cover_art(painter, placement, cover_image)
            for positioned_text in frame.texts:
                self._paint_text(painter, positioned_text)

        if frame.message is not None:
            self._paint_message(painter, frame.message)

    ###########################################################################
    # Background
    ###########################################################################
    def _source_image(self, path):
        image = self._source_images.get_item(path)
        if image is None:
            image = load_image(path)
            if image is None:
                return None
            self._source_images.put(path, image)
        return image

    def _scaled_background(self, cache_key, source_image, width, height, readability):
        dpr = self.device_pixel_ratio
        key = (cache_key, width, height, readability, dpr)
        cached = self._scaled_backgrounds.get_item(key)
        if cached is not None:
            return cached[0]
        if source_image is None or source_image.isNull():
            return None
        width, height = max(1, int(round(width * dpr))), max(1, int(round(height * dpr)))

        image_width, image_height = source_image.width(), source_image.height()
        if image_width <= 0 or image_height <= 0:
            return None
        # Cover the output, keeping the aspect ratio (same arithmetic as wx).
        if float(height) / float(width) >= float(image_height) / float(image_width):
            scaled_width, scaled_height = int(height * image_width / image_height), height
        else:
            scaled_width, scaled_height = width, int(width * image_height / image_width)
        image = source_image.scaled(scaled_width, scaled_height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

        blur_radius, _ = readability_to_blur_dim(readability)
        if blur_radius > 0:
            image = _blur(image, blur_radius * dpr)

        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(dpr)
        # The source is kept with the pixmap: cover-art keys use its id().
        return self._scaled_backgrounds.put(key, (pixmap, source_image))[0]

    def _paint_centered(self, painter, pixmap, width, height):
        size = pixmap.deviceIndependentSize()
        painter.drawPixmap(QPointF((width - size.width()) / 2.0, (height - size.height()) / 2.0), pixmap)

    def _paint_background(self, painter, frame):
        width, height = frame.width, frame.height
        _red, _green, _blue, fade_alpha = frame.fade
        drawn = False

        for layer in frame.background:
            if layer.kind == 'color':
                if layer.clear_first:
                    painter.fillRect(0, 0, width, height, Qt.black)
                painter.fillRect(0, 0, width, height, QColor(*layer.color))
                drawn = True
                continue

            if layer.kind == 'coverart':
                source_image = self.cover_art_image()
                if source_image is None and layer.path:
                    source_image = cover_art_to_image(readCoverArt(layer.path))
                cache_key = ('coverart', layer.cache_key, id(source_image))
            else:
                source_image = self._source_image(layer.path) if layer.path else None
                cache_key = ('image', layer.path)

            pixmap = self._scaled_background(cache_key, source_image, width, height, layer.readability)
            if pixmap is None:
                continue
            if layer.clear_first:
                painter.fillRect(0, 0, width, height, Qt.black)
            painter.save()
            painter.setOpacity(max(0.0, min(1.0, fade_alpha * layer.opacity)))
            self._paint_centered(painter, pixmap, width, height)
            painter.restore()
            drawn = True

        if not drawn and frame.fallback_background_path:
            # Legacy fallback: drawn unscaled and centered, as in wx.
            image = self._source_image(frame.fallback_background_path)
            if image is not None:
                key = ('legacy', frame.fallback_background_path)
                cached = self._scaled_backgrounds.get_item(key)
                if cached is None:
                    cached = self._scaled_backgrounds.put(key, (QPixmap.fromImage(image), image))
                self._paint_centered(painter, cached[0], width, height)

        # "Improve readability": darken the background before the text.
        if frame.readability_dim > 0:
            painter.fillRect(0, 0, width, height, QColor(0, 0, 0, int(round(frame.readability_dim * 255))))

        # Fade to black: the core sets red = green = blue, so darkening is a
        # black wash over the finished background instead of per-image work.
        darken = 1.0 - max(0.0, min(1.0, min(_red, _green, _blue)))
        if darken > 0:
            painter.fillRect(0, 0, width, height, QColor(0, 0, 0, int(round(darken * 255))))

    ###########################################################################
    # Cover art
    ###########################################################################
    def _cover_art_pixmap(self, source_image, placement):
        dpr = self.device_pixel_ratio
        key = (id(source_image), placement.width, placement.height, dpr,
               str(self._cover_art_corner_radius), str(self._cover_art_feather_amount))
        cached = self._cover_art_pixmaps.get_item(key)
        if cached is not None:
            return cached[0]

        device_width = max(1, int(round(placement.width * dpr)))
        device_height = max(1, int(round(placement.height * dpr)))
        image = source_image.scaled(device_width, device_height, Qt.IgnoreAspectRatio,
                                    Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32_Premultiplied)
        # Radius and feather are configured in logical pixels.
        radius = cover_art_corner_radius(self._cover_art_corner_radius, min(placement.width, placement.height))
        feather = cover_art_feather_amount(self._cover_art_feather_amount, radius)
        if radius > 0:
            # Multiply the image by the rounded, feathered mask (DestinationIn
            # keeps premultiplied colour consistent with the new alpha).
            opaque = np.full((device_height, device_width), 255, dtype=np.uint8)
            mask = alpha8_image(rounded_corner_alpha(opaque, int(round(radius * dpr)), int(round(feather * dpr))))
            painter = QPainter(image)
            painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            painter.drawImage(0, 0, mask)
            painter.end()
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(dpr)
        # The source is kept with the pixmap so the id() in the key stays valid.
        return self._cover_art_pixmaps.put(key, (pixmap, source_image))[0]

    def _paint_cover_art(self, painter, placement, source_image):
        if source_image is None or placement.width <= 0 or placement.height <= 0:
            return
        opacity = max(0.0, min(1.0, float(placement.opacity)))
        if opacity <= 0.0:
            return

        painter.save()
        painter.setOpacity(opacity)
        painter.drawPixmap(QPointF(placement.x, placement.y), self._cover_art_pixmap(source_image, placement))

        if (self._cover_art_outline_enabled and self._cover_art_outline_alpha > 0
                and self._cover_art_outline_width > 0 and placement.width > 2 and placement.height > 2):
            radius = max(2, cover_art_corner_radius(self._cover_art_corner_radius,
                                                    min(placement.width, placement.height)) - 1)
            painter.setPen(QPen(QColor(255, 255, 255, self._cover_art_outline_alpha), self._cover_art_outline_width))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(placement.x, placement.y, placement.width, placement.height), radius, radius)
        painter.restore()

    ###########################################################################
    # Text
    ###########################################################################
    def _static_text(self, spec, text):
        key = (spec, text)
        static_text = self._static_texts.get_item(key)
        if static_text is None:
            static_text = QStaticText(text)
            static_text.setTextFormat(Qt.PlainText)
            static_text.setPerformanceHint(QStaticText.AggressiveCaching)
            static_text.prepare(QTransform(), self.font(spec))
            self._static_texts.put(key, static_text)
        return static_text

    def _paint_text(self, painter, positioned_text):
        painter.setFont(self.font(positioned_text.font))
        painter.setPen(QColor(*positioned_text.color))
        for line in positioned_text.lines:
            if line.text:
                # QStaticText draws from the top-left corner, like wx DrawText.
                painter.drawStaticText(QPointF(line.x, line.y), self._static_text(positioned_text.font, line.text))

    def _paint_message(self, painter, message):
        panel_x, panel_y, panel_width, panel_height = message.panel
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(*message.panel_color))
        painter.drawRoundedRect(QRectF(panel_x, panel_y, panel_width, panel_height),
                                message.corner_radius, message.corner_radius)
        painter.restore()

        painter.setFont(self.font(message.font))
        painter.setPen(QColor(*message.color))
        for line in message.lines:
            if line.text:
                painter.drawStaticText(QPointF(line.x, line.y), self._static_text(message.font, line.text))


def _blur(image, radius):
    # Readability blur: a smooth down/up-scale, cheap and close to the
    # Gaussian blur wx applies. Runs once per (image, size, readability).
    factor = max(2.0, radius / 2.0)
    small = image.scaled(max(1, int(image.width() / factor)), max(1, int(image.height() / factor)),
                         Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return small.scaled(image.width(), image.height(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


class PaintStats:
    """Optional paint-time log (BEAM_PAINT_STATS=1), for the Phase 0/4 numbers."""

    def __init__(self, label, every=120):
        self.label = label
        self.every = every
        self.samples = []

    def record(self, seconds):
        self.samples.append(seconds * 1000.0)
        if len(self.samples) >= self.every:
            samples = sorted(self.samples)
            logging.info(
                "Paint stats %s: frames=%d avg=%.2fms p95=%.2fms max=%.2fms over16.7ms=%d",
                self.label, len(samples), sum(samples) / len(samples),
                samples[int(len(samples) * 0.95) - 1], samples[-1],
                sum(1 for sample in samples if sample > 16.7),
            )
            self.samples = []

    @staticmethod
    def now():
        return time.perf_counter()
