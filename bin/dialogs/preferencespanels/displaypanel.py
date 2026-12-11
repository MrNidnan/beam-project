#!/usr/bin/env python
# -*- coding: utf-8 -*-
#    Copyright (C) 2014 Mikael Holber http://http://www.beam-project.com
#
#    This program is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 2 of the License, or
#    (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with this program; if not, write to the Free Software
#    Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#    or download it from http://www.gnu.org/licenses/gpl.txt
#
#
#    Revision History:
#
#    XX/XX/2014 Version 1.0
#       - Initial release
#
# This Python file uses the following encoding: utf-8
import logging
from collections import OrderedDict

import wx
import wx.html

from bin.beamsettings import beamSettings
from bin.beamutils import formatMemoryUsageMb, getProcessMemoryUsageBytes
from bin.core.render_model import FALLBACK_FONT_FACE, build_render_frame, readability_to_blur_dim
from bin.mutagenutils import readCoverArt
from bin.ui.wx.fonts import font_style, font_weight
from bin.ui.wx.images import cover_art_to_image, load_bitmap_cached


#
# Panel that gets displayt as preview in mainFrame
# and to disply on beamer in displayFrame.
# It draws a bin.core.render_model.RenderFrame and makes no layout decisions.
#
class DisplayPanel(wx.Panel):

    _background_bitmap_cache_limit = 8
    _cover_art_corner_radius = 'auto'
    _cover_art_feather_amount = 'auto'
    _cover_art_outline_enabled = True
    _cover_art_outline_alpha = 56
    _cover_art_outline_width = 1

    def _log_background_debug(self, message, *args):
        if logging.getLogger().isEnabledFor(logging.DEBUG):
            logging.debug(message, *args)

    # Called by beam.py
    def __init__(self, parentFrame, displayData):

        # wx.Panel.__init__(self, parentFrame, -1, size=(100, 100), style = wx.BORDER_RAISED)
        wx.Panel.__init__(self, parent=parentFrame)

        # !!! Display to be moved to a panel

        ###################
        # CLASS VARIABLES #
        ###################
        # self.BeamSettings = BeamSettings
        # Do not use parent for threading
        self.displayData = displayData
        self.nowPlayingData = displayData.nowPlayingData

        self.SetDoubleBuffered(True)

        # Layout comes from bin.core.render_model; this panel only draws the
        # RenderFrame it returns and caches the toolkit objects it needs.
        self._refresh_display_tweaks()
        self._background_bitmap_cache = OrderedDict()
        self._cover_art_bitmap_cache = OrderedDict()
        self._font_cache = {}
        self.SetBackgroundColour(wx.BLACK)
        self.Bind(wx.EVT_SIZE, self.OnSize)
        self.Bind(wx.EVT_PAINT, self.OnPaint)
        self.Bind(wx.EVT_ERASE_BACKGROUND, self.OnEraseBackground)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.OnDestroy)

        ########################## END FRAME INITIALIZATION #########################


########################################################
# Events
########################################################

    def OnSize(self, size):
        # self.SetSize(self.GetParent().GetCientSize() );
        if self._background_bitmap_cache:
            self._log_background_debug(
                "DisplayPanel background cache cleared on resize: entries=%d memory=%s",
                len(self._background_bitmap_cache),
                formatMemoryUsageMb(getProcessMemoryUsageBytes()),
            )
        self._background_bitmap_cache.clear()
        self._cover_art_bitmap_cache.clear()
        self.displayData.triggerResizeBackground = True
        self.Refresh()

    def OnEraseBackground(self, evt):
        pass

    def OnDestroy(self, event):
        if getattr(event, 'GetWindow', None) is not None and event.GetWindow() is not self:
            event.Skip()
            return

        if self._background_bitmap_cache:
            self._log_background_debug(
                "DisplayPanel background cache cleared on destroy: entries=%d memory=%s",
                len(self._background_bitmap_cache),
                formatMemoryUsageMb(getProcessMemoryUsageBytes()),
            )
        self._background_bitmap_cache.clear()
        self._cover_art_bitmap_cache.clear()
        event.Skip()

    def OnPaint(self, event):
        pdc = wx.BufferedPaintDC(self)
        try:
            dc = wx.GCDC(pdc)
        except:
            dc = pdc
        self.Draw(dc)

    def reloadFromSettings(self):
        self._refresh_display_tweaks()
        if self._background_bitmap_cache:
            self._log_background_debug(
                "DisplayPanel background cache cleared on settings reload: entries=%d memory=%s",
                len(self._background_bitmap_cache),
                formatMemoryUsageMb(getProcessMemoryUsageBytes()),
            )
        self._background_bitmap_cache.clear()
        self._cover_art_bitmap_cache.clear()
        self.displayData.triggerResizeBackground = True
        self.Refresh()
        self.Update()

    def _refresh_display_tweaks(self):
        self._background_bitmap_cache_limit = beamSettings.getBackgroundBitmapCacheLimit()
        self._cover_art_corner_radius = beamSettings.getCoverArtCornerRadius()
        self._cover_art_feather_amount = beamSettings.getCoverArtFeatherAmount()
        self._cover_art_outline_enabled = beamSettings.getCoverArtOutlineEnabled()
        self._cover_art_outline_alpha = beamSettings.getCoverArtOutlineAlpha()
        self._cover_art_outline_width = beamSettings.getCoverArtOutlineWidth()


########################################################
# Draw background
########################################################
    # Blank stand-in drawn when no legacy background image is loaded, as the
    # core used to hold a wx.Bitmap(800, 600) for this.
    _empty_legacy_background_bitmap = None

    def _get_legacy_background_bitmap(self, image_path):
        # The core keeps only the path of the legacy fallback background; decode
        # it here (shared cache, so preview and display decode it once).
        bitmap = load_bitmap_cached(image_path) if image_path else None
        if bitmap is not None:
            return bitmap
        if DisplayPanel._empty_legacy_background_bitmap is None:
            DisplayPanel._empty_legacy_background_bitmap = wx.Bitmap(800, 600)
        return DisplayPanel._empty_legacy_background_bitmap

    def _get_cover_art_image(self):
        # The core holds encoded cover-art bytes; decode once per song (cached).
        return cover_art_to_image(getattr(self.displayData, 'currentCoverArt', None))

    def _fill_background_colour(self, dc, colour, cliWidth, cliHeight):
        if colour is None:
            return False

        dc.SetPen(wx.TRANSPARENT_PEN)
        dc.SetBrush(wx.Brush(colour))
        dc.DrawRectangle(0, 0, int(cliWidth), int(cliHeight))
        return True

    def _clear_to_black(self, dc):
        dc.SetBackground(wx.Brush(wx.BLACK))
        dc.Clear()

    def _get_scaled_background_bitmap(self, source_path, cliWidth, cliHeight, opacity=1.0, source_image=None, cache_source_key=None, readability=0, fade=(1.0, 1.0, 1.0, 1.0)):
        # fade: (red, green, blue, alpha) transition multipliers from the RenderFrame.
        fade_red, fade_green, fade_blue, fade_alpha = (float(channel) for channel in fade)
        if not source_path and source_image is None:
            return None

        readability = max(0, min(100, int(readability or 0)))
        cache_key = (
            cache_source_key or source_path,
            int(cliWidth),
            int(cliHeight),
            round(fade_red, 4),
            round(fade_green, 4),
            round(fade_blue, 4),
            round(fade_alpha, 4),
            round(float(opacity), 4),
            readability,
        )
        cached_bitmap = self._background_bitmap_cache.get(cache_key)
        if cached_bitmap is not None:
            self._background_bitmap_cache.move_to_end(cache_key)
            DisplayPanel._log_background_debug(
                self,
                "DisplayPanel background cache hit: path=%s size=%sx%s opacity=%.2f entries=%d memory=%s",
                source_path,
                cliWidth,
                cliHeight,
                float(opacity),
                len(self._background_bitmap_cache),
                formatMemoryUsageMb(getProcessMemoryUsageBytes()),
            )
            return cached_bitmap

        DisplayPanel._log_background_debug(
            self,
            "DisplayPanel background cache miss: path=%s size=%sx%s opacity=%.2f entries=%d memory=%s",
            source_path,
            cliWidth,
            cliHeight,
            float(opacity),
            len(self._background_bitmap_cache),
            formatMemoryUsageMb(getProcessMemoryUsageBytes()),
        )

        if source_image is not None:
            image = source_image.Copy()
        else:
            log_silencer = wx.LogNull()
            try:
                image = wx.Image(source_path)
            finally:
                del log_silencer
        if not image.IsOk():
            DisplayPanel._log_background_debug(
                self,
                "DisplayPanel background image load failed: path=%s memory=%s",
                source_path,
                formatMemoryUsageMb(getProcessMemoryUsageBytes()),
            )
            return None

        image_width = image.GetWidth()
        image_height = image.GetHeight()
        if image_width <= 0 or image_height <= 0:
            DisplayPanel._log_background_debug(
                self,
                "DisplayPanel background image has invalid size: path=%s width=%s height=%s memory=%s",
                source_path,
                image_width,
                image_height,
                formatMemoryUsageMb(getProcessMemoryUsageBytes()),
            )
            return None

        aspect_ratio_window = float(cliHeight) / float(cliWidth)
        aspect_ratio_background = float(image_height) / float(image_width)
        if aspect_ratio_window >= aspect_ratio_background:
            scaled_width = int(cliHeight * image_width / image_height)
            scaled_height = cliHeight
        else:
            scaled_width = cliWidth
            scaled_height = int(cliWidth * image_height / image_width)

        image = image.Scale(scaled_width, scaled_height, wx.IMAGE_QUALITY_HIGH)

        blur_radius, _ = readability_to_blur_dim(readability)
        if blur_radius > 0:
            try:
                image = image.Blur(blur_radius)
            except Exception:
                pass

        red = fade_red
        green = fade_green
        blue = fade_blue
        alpha = fade_alpha * float(opacity)
        if red < 1 or green < 1 or blue < 1 or alpha < 1:
            image = image.AdjustChannels(red, green, blue, alpha)

        bitmap = wx.Bitmap(image)
        self._background_bitmap_cache[cache_key] = bitmap
        self._background_bitmap_cache.move_to_end(cache_key)
        DisplayPanel._log_background_debug(
            self,
            "DisplayPanel background bitmap created: path=%s scaled=%sx%s opacity=%.2f entries=%d memory=%s",
            source_path,
            scaled_width,
            scaled_height,
            float(opacity),
            len(self._background_bitmap_cache),
            formatMemoryUsageMb(getProcessMemoryUsageBytes()),
        )
        del image
        while len(self._background_bitmap_cache) > self._background_bitmap_cache_limit:
            evicted_key, evicted_bitmap = self._background_bitmap_cache.popitem(last=False)
            DisplayPanel._log_background_debug(
                self,
                "DisplayPanel background bitmap evicted: path=%s size=%sx%s opacity=%.2f entries=%d memory=%s",
                evicted_key[0],
                evicted_key[1],
                evicted_key[2],
                float(evicted_key[7]),
                len(self._background_bitmap_cache),
                formatMemoryUsageMb(getProcessMemoryUsageBytes()),
            )
            del evicted_bitmap
        return bitmap

    def _draw_bitmap_centered(self, dc, bitmap, cliWidth, cliHeight):
        if bitmap is None:
            return

        resized_width, resized_height = bitmap.GetSize()
        x_position = int((cliWidth - resized_width) / 2)
        y_position = int((cliHeight - resized_height) / 2)
        dc.DrawBitmap(bitmap, x_position, y_position, True)

    def _draw_background(self, dc, frame):
        cliWidth, cliHeight = frame.width, frame.height
        drawn = False
        for layer in frame.background:
            if layer.kind == 'color':
                if layer.clear_first:
                    self._clear_to_black(dc)
                self._fill_background_colour(dc, wx.Colour(*layer.color), cliWidth, cliHeight)
                drawn = True
                continue

            source_image = None
            cache_source_key = None
            if layer.kind == 'coverart':
                source_image = self._get_cover_art_image()
                cache_source_key = layer.cache_key
                if source_image is None and layer.path:
                    source_image = cover_art_to_image(readCoverArt(layer.path))
            bitmap = self._get_scaled_background_bitmap(
                layer.path,
                cliWidth,
                cliHeight,
                layer.opacity,
                source_image=source_image,
                cache_source_key=cache_source_key,
                readability=layer.readability,
                fade=frame.fade,
            )
            if bitmap is not None:
                if layer.clear_first:
                    self._clear_to_black(dc)
                self._draw_bitmap_centered(dc, bitmap, cliWidth, cliHeight)
                drawn = True

        if not drawn:
            try:
                bitmap = self._get_legacy_background_bitmap(frame.fallback_background_path)
                self._draw_bitmap_centered(dc, bitmap, cliWidth, cliHeight)
            except Exception as e:
                logging.info(e, exc_info=True)

        # "Improve readability": darken the resolved background before drawing text.
        if frame.readability_dim > 0:
            dim_alpha = max(0, min(255, int(round(frame.readability_dim * 255))))
            self._fill_background_colour(dc, wx.Colour(0, 0, 0, dim_alpha), cliWidth, cliHeight)

        self.displayData.triggerResizeBackground = False

########################################################
# DRAW TEXT & CoverArt
########################################################
    def _get_cover_art_corner_radius(self, size):
        try:
            configured_radius = int(self._cover_art_corner_radius)
        except (TypeError, ValueError):
            configured_radius = max(4, int(round(size * 0.08)))
        return min(max(0, configured_radius), max(0, size // 2))

    def _get_cover_art_feather_amount(self, radius):
        try:
            configured_feather = int(self._cover_art_feather_amount)
        except (TypeError, ValueError):
            configured_feather = max(1, int(round(radius * 0.35)))
        return min(max(0, configured_feather), max(0, radius))

    def _supports_cover_art_outline(self, dc):
        if not self._cover_art_outline_enabled:
            return False

        if self._cover_art_outline_alpha <= 0 or self._cover_art_outline_width <= 0:
            return False

        if not hasattr(dc, 'DrawRoundedRectangle'):
            return False

        gcdc_type = getattr(wx, 'GCDC', None)
        if gcdc_type is None:
            return False

        return isinstance(dc, gcdc_type)

    def _get_cover_art_bitmap(self, size):
        source_image = self._get_cover_art_image()
        if not source_image:
            return None

        # Calculate aspect-ratio-preserving dimensions
        img_w, img_h = source_image.GetWidth(), source_image.GetHeight()
        if img_w <= 0 or img_h <= 0:
            return None
        scale = min(float(size) / img_w, float(size) / img_h)
        new_w, new_h = int(img_w * scale), int(img_h * scale)

        cache_key = (getattr(self.nowPlayingData, 'currentCoverArtPath', '') or '', int(new_w), int(new_h))
        cached_bitmap = self._cover_art_bitmap_cache.get(cache_key)
        if cached_bitmap is not None:
            self._cover_art_bitmap_cache.move_to_end(cache_key)
            return cached_bitmap

        image = source_image.Scale(new_w, new_h, wx.IMAGE_QUALITY_HIGH)
        # Use the smaller of width/height for radius calculation
        min_dim = min(new_w, new_h)
        radius = self._get_cover_art_corner_radius(min_dim)
        feather = self._get_cover_art_feather_amount(radius)

        # DEV NOTE / PERF: the rounded-corner + feather mask below is a pure-Python
        # per-pixel double loop (O(new_w * new_h)). On a ~500x500 cover that is
        # ~250k iterations with a SetAlpha() call per edge pixel, run on the UI
        # thread. The result is memoized in self._cover_art_bitmap_cache, so it
        # only fires on a cache miss (new cover art or a new render size), but
        # each miss can briefly stall the UI - most visible under software
        # rendering (e.g. WSLg/llvmpipe, no GPU accel).
        #   - This loop is gated by `radius > 0`, NOT by feather. Setting corner
        #     radius to 0 skips it entirely (fast path); feather 0 does NOT skip
        #     it (f is clamped to >=1 below) and only narrows the edge falloff.
        #   - Auto radius = ~8% of size, always > 0, so "auto" never takes the
        #     fast path.
        #   - Future optimization: vectorize the mask with numpy (build the
        #     signed-distance field and alpha channel array-wise) for ~100-1000x
        #     speedup and no per-song stall.
        if radius > 0:
            if not image.HasAlpha():
                image.InitAlpha()

            r = max(0, min(int(radius), new_w // 2, new_h // 2))
            f = max(1, int(feather))

            half_w = new_w / 2.0
            half_h = new_h / 2.0

            for y in range(new_h):
                py = (y + 0.5) - half_h

                for x in range(new_w):
                    px = (x + 0.5) - half_w

                    # Signed distance to rounded rectangle
                    qx = abs(px) - (half_w - r)
                    qy = abs(py) - (half_h - r)

                    ox = max(qx, 0.0)
                    oy = max(qy, 0.0)

                    outside_dist = (ox * ox + oy * oy) ** 0.5
                    inside_dist = min(max(qx, qy), 0.0)

                    dist = outside_dist + inside_dist - r

                    # dist <= 0 means inside rounded rectangle
                    if dist <= -f:
                        continue

                    if dist >= 0:
                        image.SetAlpha(x, y, 0)
                    else:
                        a = int(255 * (-dist / f))
                        image.SetAlpha(x, y, max(0, min(255, a)))

        bitmap = wx.Bitmap(image)
        self._cover_art_bitmap_cache[cache_key] = bitmap
        while len(self._cover_art_bitmap_cache) > self._background_bitmap_cache_limit:
            self._cover_art_bitmap_cache.popitem(last=False)
        return bitmap

    def _draw_cover_art_outline(self, dc, horizontal_position, vertical_position, width, height):
        if width <= 2 or height <= 2 or not self._supports_cover_art_outline(dc):
            return

        try:
            radius = max(2, self._get_cover_art_corner_radius(min(width, height)) - 1)
            dc.SetPen(wx.Pen(wx.Colour(255, 255, 255, self._cover_art_outline_alpha), self._cover_art_outline_width))
            dc.SetBrush(wx.TRANSPARENT_BRUSH)
            dc.DrawRoundedRectangle(int(horizontal_position), int(vertical_position), int(width), int(height), int(radius))
        except Exception:
            pass

    def _draw_cover_art(self, dc, placement, source_image):
        if source_image is None:
            return
        # Cover art fades with the text during a transition: hidden while the
        # screen darkens and ramped back in alongside the text. Apply the
        # opacity through the GCDC graphics context, since DrawBitmap has no
        # global-alpha arg.
        cover_alpha = max(0.0, min(1.0, float(placement.opacity)))
        if cover_alpha <= 0.0:
            return

        graphics_context = None
        if cover_alpha < 1.0 and isinstance(dc, wx.GCDC):
            try:
                graphics_context = dc.GetGraphicsContext()
                graphics_context.BeginLayer(cover_alpha)
            except Exception:
                graphics_context = None

        try:
            bitmap = self._get_cover_art_bitmap(placement.box_size)
            if bitmap is None:
                return
            dc.DrawBitmap(bitmap, placement.x, placement.y, True)
            self._draw_cover_art_outline(dc, placement.x, placement.y, placement.width, placement.height)
        except Exception:
            try:
                fallback_image = source_image.Scale(placement.width, placement.height, wx.IMAGE_QUALITY_HIGH)
                dc.DrawBitmap(wx.Bitmap(fallback_image), placement.x, placement.y, True)
            except Exception:
                pass
        finally:
            if graphics_context is not None:
                try:
                    graphics_context.EndLayer()
                except Exception:
                    pass


########################################################
# Text
########################################################
    _FONT_CACHE_LIMIT = 256

    def _wx_font(self, font_spec):
        font = self._font_cache.get(font_spec)
        if font is not None:
            return font
        style = font_style(font_spec.style)
        weight = font_weight(font_spec.weight)
        try:
            font = wx.Font(font_spec.size_px, wx.ROMAN, style, weight, False, font_spec.face)
        except Exception:
            font = wx.Font(font_spec.size_px, wx.ROMAN, style, weight, False, FALLBACK_FONT_FACE)
        if len(self._font_cache) >= self._FONT_CACHE_LIMIT:
            self._font_cache.clear()
        self._font_cache[font_spec] = font
        return font

    def _make_measure(self, dc):
        # Font metrics for the core layout: measure(font_spec, text) -> (w, h).
        def measure(font_spec, text):
            dc.SetFont(self._wx_font(font_spec))
            return dc.GetTextExtent(text)
        return measure

    def _draw_text(self, dc, positioned_text):
        dc.SetFont(self._wx_font(positioned_text.font))
        # Alpha text needs a GCDC; a plain DC ignores the alpha channel.
        dc.SetTextForeground(wx.Colour(*positioned_text.color))
        for line in positioned_text.lines:
            dc.DrawText(line.text, line.x, line.y)


########################################################
# DRAW
########################################################
    def Draw(self, dc):
        cliWidth, cliHeight = self.GetClientSize()
        if not cliWidth or not cliHeight:
            return
        # GCDC.Clear() defaults to a white brush; force black so partially
        # transparent fades (Fade directly) reveal black, not white.
        self._clear_to_black(dc)

        cover_image = self._get_cover_art_image()
        cover_art_size = (cover_image.GetWidth(), cover_image.GetHeight()) if cover_image else None
        frame = build_render_frame(self.displayData, cliWidth, cliHeight,
                                   self._make_measure(dc), cover_art_size)
        self.drawFrame(dc, frame, cover_image)

    def drawFrame(self, dc, frame, cover_image=None):
        # Draws a RenderFrame; all layout decisions were made by the core.
        if frame.blackout:
            self._draw_black_screen(dc, frame.width, frame.height)
        else:
            self._draw_background(dc, frame)
            for placement in frame.cover_art:
                self._draw_cover_art(dc, placement, cover_image)
            for positioned_text in frame.texts:
                self._draw_text(dc, positioned_text)

        if frame.message is not None:
            self._draw_message(dc, frame.message)

    def _draw_black_screen(self, dc, cliWidth, cliHeight):
        self._clear_to_black(dc)
        dc.SetPen(wx.TRANSPARENT_PEN)
        dc.SetBrush(wx.Brush(wx.BLACK))
        dc.DrawRectangle(0, 0, int(cliWidth), int(cliHeight))

    def _draw_message(self, dc, message):
        try:
            dc.SetPen(wx.TRANSPARENT_PEN)
            dc.SetBrush(wx.Brush(wx.Colour(*message.panel_color)))
            panel_x, panel_y, panel_width, panel_height = message.panel
            dc.DrawRoundedRectangle(panel_x, panel_y, panel_width, panel_height, message.corner_radius)
        except Exception:
            pass

        dc.SetFont(self._wx_font(message.font))
        dc.SetTextForeground(wx.Colour(*message.color))
        for line in message.lines:
            dc.DrawText(line.text, line.x, line.y)

