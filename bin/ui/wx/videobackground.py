#!/usr/bin/env python
# -*- coding: utf-8 -*-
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
"""Animated (MP4/MOV/WEBM/GIF) backgrounds for the Beam display canvas.

wx cannot composite frames from a native video widget into the panel that Beam
paints its song text onto, so the clip is decoded out of process by ffmpeg into
raw RGB frames and drawn like any other background bitmap.

Five measured properties keep this fast enough for a fullscreen projection:

1. ffmpeg paces itself with ``-re`` and loops with ``-stream_loop -1``, so the
   decoder never runs ahead of the clip's own frame rate.
2. Frames are read on a worker thread and only the newest one is published. The
   paint loop therefore never waits for the decoder, and a slow paint drops
   frames instead of building a backlog. Reading synchronously inside the paint
   loop would serialise decode and paint and cost roughly 7 fps.
3. Frames are decoded at the exact size the panel wants them, so the paint side
   is a 1:1 ``DrawBitmap`` (about 1.9 ms for 1920x1080) with no scaling.
4. The frame must be drawn on the raw paint DC, never through the ``wx.GCDC``
   wrapper the panel uses for antialiased text. A fullscreen bitmap through
   GCDC costs about 76 ms per frame against 2 ms on a raw DC, which alone would
   cap the animation near 13 fps.
5. The clip is composited over opaque black in the filter graph, never converted
   straight to rgb24. A transparent GIF carries its palette colour in the RGB
   channels while alpha is 0, so discarding alpha paints transparent areas
   WHITE - measured on a real file, and unusable behind light text on a dark
   theme. See ``_build_filter_graph``.

A second mode composes a *sticker*: the decoded clip is scaled down and overlaid
into one corner of the mood's background instead of filling the frame. The
background itself can be a still image, a solid colour, or ANOTHER animated clip
(video background + sticker in one pipeline): ffmpeg decodes both inputs and the
result is still one full-size rgb24 frame per tick, so the paint side is
unchanged and the sticker costs no extra blits; only the filter graph differs.
"""

import logging
import os
import shutil
import subprocess
import threading

import wx

from bin.backgroundassets import (
    DEFAULT_STICKER_CORNER,
    DEFAULT_STICKER_SIZE,
    STICKER_MARGIN_PERCENT,
    is_animated_background_file,
    normalize_sticker_corner,
    normalize_sticker_percent,
    normalize_sticker_size,
)
from bin.beamutils import getBeamHomePath

# Clip rate is capped by the source; 25 fps matches what a fullscreen 1080p
# window can sustain on a mid-range desktop CPU.
DEFAULT_FRAME_RATE = 25

# If ffmpeg dies mid-clip (corrupt file, codec not built in) restart a few times
# before giving up, so a broken clip cannot spin a decode process forever.
RESTART_DELAY_SECONDS = 2.0
MAX_RESTART_ATTEMPTS = 3

# Sticker colour-key probe. A sticker that already carries transparency blends
# onto any background as-is; one with a flat background colour (the usual
# gray/white box around clip-art GIFs) gets that colour removed live by a
# colorkey filter, so the same file sits seamlessly on every mood background.
# The probe decodes ONE frame shrunk to this size: small enough to read in one
# pass, big enough to hold a flat background colour.
STICKER_KEY_PROBE_SIZE = (64, 36)
STICKER_KEY_SIMILARITY = 0.25
STICKER_KEY_BLEND = 0.12
# Any alpha below this anywhere in the probe frame means "already transparent".
STICKER_KEY_ALPHA_THRESHOLD = 250

# (normcase path, mtime, size) -> probe result. Probing runs one ffmpeg process
# (~100 ms), so it must never happen per paint or per decoder restart.
_STICKER_KEY_CACHE = {}

__all__ = ['VideoBackgroundPlayer', 'find_ffmpeg_executable', 'is_animated_background_file']


def probe_sticker_key_colour(ffmpeg_executable, sticker_path):
    """Does this sticker need colour-keying, and if so, against which colour?

    Returns ('alpha', '') when the clip already has transparency, ('key',
    'RRGGBB') when it is opaque with a flat border colour worth keying out, and
    (None, '') when the probe failed (then the sticker is drawn unkeyed, which
    is the pre-keying behaviour). Cached per file, so it runs once per file.
    """
    try:
        stat = os.stat(sticker_path)
        cache_key = (os.path.normcase(os.path.abspath(sticker_path)),
                     stat.st_mtime, stat.st_size)
    except OSError:
        return (None, '')

    cached = _STICKER_KEY_CACHE.get(cache_key)
    if cached is not None:
        return cached

    result = _probe_sticker_key_uncached(ffmpeg_executable, sticker_path)
    _STICKER_KEY_CACHE[cache_key] = result
    return result


def _probe_sticker_key_uncached(ffmpeg_executable, sticker_path):
    probe_width, probe_height = STICKER_KEY_PROBE_SIZE
    command = [
        str(ffmpeg_executable),
        '-hide_banner', '-loglevel', 'error', '-nostdin',
        '-i', str(sticker_path),
        '-frames:v', '1',
        '-vf', 'scale=%d:%d:flags=area' % (probe_width, probe_height),
        '-f', 'rawvideo', '-pix_fmt', 'rgba', '-',
    ]
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=20,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except (OSError, subprocess.SubprocessError):
        return (None, '')

    data = completed.stdout
    expected_bytes = probe_width * probe_height * 4
    if completed.returncode != 0 or len(data) < expected_bytes:
        return (None, '')

    # Real transparency wins: leave the clip alone.
    if min(data[3::4]) < STICKER_KEY_ALPHA_THRESHOLD:
        return ('alpha', '')

    # Opaque clip: the flat box colour is whatever dominates the border of the
    # probe frame. The frame is squashed (no aspect preservation) on purpose, so
    # the border really is the sticker's own border.
    border_counts = {}
    for y in range(probe_height):
        for x in range(probe_width):
            if x in (0, probe_width - 1) or y in (0, probe_height - 1):
                offset = (y * probe_width + x) * 4
                colour = bytes(data[offset:offset + 3])
                border_counts[colour] = border_counts.get(colour, 0) + 1
    if not border_counts:
        return (None, '')

    dominant_colour = max(border_counts.items(), key=lambda item: item[1])[0]
    return ('key', '%02X%02X%02X' % (dominant_colour[0], dominant_colour[1], dominant_colour[2]))


def find_ffmpeg_executable():
    """Return a usable ffmpeg path, or an empty string when none is found.

    Order: the BEAM_FFMPEG override, then a copy shipped under the Beam home
    directory, then whatever is on PATH.
    """
    candidates = []
    override = str(os.environ.get('BEAM_FFMPEG', '') or '').strip()
    if override:
        candidates.append(override)

    executable_names = ('ffmpeg.exe', 'ffmpeg') if os.name == 'nt' else ('ffmpeg',)
    try:
        beam_home = getBeamHomePath()
    except Exception:
        beam_home = ''
    if beam_home:
        for executable_name in executable_names:
            candidates.append(os.path.join(beam_home, 'ffmpeg', executable_name))

    on_path = shutil.which('ffmpeg')
    if on_path:
        candidates.append(on_path)

    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return ''


class VideoBackgroundPlayer(object):
    """Decode one video file, forever, at one fixed frame size.

    The player is intentionally dumb about where the frames end up: it just
    publishes the newest decoded frame as a wx.Bitmap. One instance serves one
    display size; a resize replaces the instance rather than rescaling frames in
    Python.
    """

    def __init__(self, video_path, frame_size, frame_rate=DEFAULT_FRAME_RATE,
                 sticker=None, background=None):
        self.video_path = os.path.abspath(str(video_path))
        self.frame_size = (max(2, int(frame_size[0])), max(2, int(frame_size[1])))
        self.frame_rate = max(1, int(frame_rate))
        self.error = ''

        # Sticker mode. ``video_path`` is then the sticker clip, and
        # ``background`` says what it is drawn onto. With no sticker the player
        # behaves exactly as before and the clip fills the frame.
        self.sticker = self._normalize_sticker(sticker)
        self.background = self._normalize_background(background)
        self.composition_key = self.build_composition_key(sticker, background)
        # Filled in by _start_ffmpeg (decode thread) from the one-frame probe:
        # '' = draw unkeyed (already transparent, or probe failed), else the
        # flat border colour to key out, as 'RRGGBB'.
        self._sticker_key_colour = ''

        self._lock = threading.Lock()
        self._latest_bitmap = None
        self._frame_counter = 0
        self._stop_event = threading.Event()
        self._process = None
        self._thread = None

        self._ffmpeg_executable = ''
        if not is_animated_background_file(self.video_path):
            self.error = 'Not a supported video file: %s' % os.path.basename(self.video_path)
            return

        self._ffmpeg_executable = find_ffmpeg_executable()
        if not self._ffmpeg_executable:
            self.error = ('ffmpeg was not found. Set BEAM_FFMPEG or put ffmpeg on '
                          'PATH to enable video backgrounds.')
            return

        self._thread = threading.Thread(
            target=self._decode_forever, name='beam-video-background', daemon=True)
        self._thread.start()

    def is_usable(self):
        return not self.error and self._thread is not None

    def matches(self, video_path, frame_size, composition_key=()):
        return (
            self.video_path == os.path.abspath(str(video_path))
            and self.frame_size == (int(frame_size[0]), int(frame_size[1]))
            and tuple(self.composition_key) == tuple(composition_key or ())
        )

    def get_latest_bitmap(self):
        with self._lock:
            return self._latest_bitmap

    def get_frame_counter(self):
        # Monotonic count of published frames. The paint loop repaints only when
        # this changes, so a slow clip costs no more repaints than it has frames.
        with self._lock:
            return self._frame_counter

    def stop(self):
        self._stop_event.set()
        self._kill_ffmpeg()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    ########################################################
    # Decode worker
    ########################################################
    def _decode_forever(self):
        width, height = self.frame_size
        frame_bytes = width * height * 3
        restart_attempts = 0

        while not self._stop_event.is_set():
            process = self._start_ffmpeg()
            if process is None:
                return

            self._process = process
            frames_read = 0
            try:
                buffer = bytearray(frame_bytes)
                view = memoryview(buffer)
                while not self._stop_event.is_set():
                    if not self._read_exactly(process.stdout, view):
                        break
                    frames_read += 1
                    # Hand wx its own immutable copy: the read buffer is reused
                    # for the next frame, and wx may keep a reference to the data
                    # it was given.
                    frame = bytes(buffer)
                    bitmap = wx.Bitmap.FromBuffer(width, height, frame)
                    bitmap._beam_frame_buffer = frame
                    with self._lock:
                        self._latest_bitmap = bitmap
                        self._frame_counter += 1
            except Exception as exc:
                self.error = str(exc)
                logging.warning("Video background decode failed for %s: %s",
                                self.video_path, exc)
            finally:
                self._kill_ffmpeg()

            if self._stop_event.is_set():
                return

            if frames_read == 0:
                restart_attempts += 1
                if restart_attempts >= MAX_RESTART_ATTEMPTS:
                    self.error = ('ffmpeg could not decode %s'
                                  % os.path.basename(self.video_path))
                    logging.warning("Video background disabled: %s", self.error)
                    return
            else:
                restart_attempts = 0
            self._stop_event.wait(RESTART_DELAY_SECONDS)

    @staticmethod
    def _normalize_sticker(sticker):
        if not sticker:
            return None
        sticker_path = str(sticker.get('path', '') or '').strip()
        if not sticker_path:
            return None
        # Accepts both the resolved form ('corner'/'size'/'x'/'y', what
        # backgroundassets.resolve_mood_sticker returns) and raw mood keys, so
        # callers cannot silently fall back to the defaults by passing the
        # wrong shape. 'x'/'y' are the sticker's top-left corner as a percent
        # of the frame; None on an axis keeps the corner behaviour there.
        corner_value = sticker.get('corner', sticker.get('StickerCorner', DEFAULT_STICKER_CORNER))
        size_value = sticker.get('size', sticker.get('StickerSize', DEFAULT_STICKER_SIZE))
        return {
            'path': os.path.abspath(sticker_path),
            'corner': normalize_sticker_corner(corner_value),
            'size': normalize_sticker_size(size_value),
            'x': normalize_sticker_percent(sticker.get('x', sticker.get('StickerX', ''))),
            'y': normalize_sticker_percent(sticker.get('y', sticker.get('StickerY', ''))),
        }

    @staticmethod
    def _normalize_background(background):
        # Anything that is not a readable image collapses to a solid canvas, so
        # the filter graph never has to special-case a broken mood.
        if not background:
            return {'kind': 'color', 'path': '', 'colour': ''}

        kind = str(background.get('kind', '') or '').strip().lower()
        path_value = str(background.get('path', '') or '').strip()
        colour_value = str(background.get('colour', '') or '').strip()
        if kind == 'image' and path_value and os.path.isfile(path_value):
            return {'kind': 'image', 'path': os.path.abspath(path_value), 'colour': ''}
        return {'kind': 'color', 'path': '', 'colour': colour_value}

    @staticmethod
    def build_composition_key(sticker, background):
        # Everything that changes the decoded pixels must take part in the
        # "is this player still the right one" check, or switching moods to a
        # different sticker would silently keep the old decoder running. Static
        # so callers can compare keys WITHOUT constructing a player, which would
        # start an ffmpeg process as a side effect.
        normalized_sticker = VideoBackgroundPlayer._normalize_sticker(sticker)
        if normalized_sticker is None:
            return ()
        normalized_background = VideoBackgroundPlayer._normalize_background(background)
        return (
            normalized_sticker['path'],
            normalized_sticker['corner'],
            normalized_sticker['size'],
            normalized_sticker['x'],
            normalized_sticker['y'],
            str(normalized_background.get('kind', 'none')),
            str(normalized_background.get('path', '') or ''),
            str(normalized_background.get('colour', '') or ''),
        )

    @staticmethod
    def _sticker_offsets(margin):
        return {
            'bottom-right': ('W-w-%d' % margin, 'H-h-%d' % margin),
            'bottom-left': ('%d' % margin, 'H-h-%d' % margin),
            'top-right': ('W-w-%d' % margin, '%d' % margin),
            'top-left': ('%d' % margin, '%d' % margin),
        }

    def _build_filter_graph(self):
        width, height = self.frame_size
        fps = self.frame_rate

        if self.sticker is None:
            # Order matters for cost: fps first (cheapest place to drop frames),
            # then cover-crop so a clip whose aspect ratio differs from the
            # screen is cropped instead of squashed.
            #
            # The overlay onto opaque black is not cosmetic. A transparent GIF
            # keeps its palette colour in the RGB channels while alpha is 0, so
            # converting it straight to rgb24 paints transparent areas white.
            # Compositing first turns them black, and was verified
            # pixel-identical on an opaque clip.
            return (
                '[0:v]fps=%(fps)d,'
                'scale=%(width)d:%(height)d:force_original_aspect_ratio=increase:flags=bilinear,'
                'crop=%(width)d:%(height)d,format=rgba[clip];'
                'color=c=black:s=%(width)dx%(height)d:r=%(fps)d[canvas];'
                '[canvas][clip]overlay=0:0:format=rgb[out]'
                % {'fps': fps, 'width': width, 'height': height}
            )

        # Sticker mode. The sticker is sized from the frame WIDTH with a "-2"
        # height, so a non-square sticker keeps its aspect ratio instead of
        # being squashed into the corner. The corner offsets use ffmpeg's own
        # w/h (the overlay's size), which avoids measuring the sticker here.
        # A transparent sticker keeps its alpha because both sides are rgba at
        # the point of the overlay; the final format=rgb composites it onto the
        # mood background rather than onto black.
        sticker_width = max(2, int(round(width * self.sticker['size'] / 100.0)))
        margin = max(0, int(round(width * STICKER_MARGIN_PERCENT / 100.0)))
        offsets = self._sticker_offsets(margin)
        x_expression, y_expression = offsets.get(self.sticker['corner'], offsets['bottom-right'])

        # An exact position replaces the corner offset on that axis. The
        # percent is the sticker's TOP-LEFT corner; the min/max clamps it so
        # the clip can never slide partially out of the frame (100% would
        # otherwise push it fully off-screen). The single quotes protect the
        # min/max commas from the ffmpeg filtergraph parser.
        if self.sticker['x'] is not None:
            x_expression = "'min(max(0,W*%d/100),W-w)'" % self.sticker['x']
        if self.sticker['y'] is not None:
            y_expression = "'min(max(0,H*%d/100),H-h)'" % self.sticker['y']

        background = self.background or {}
        if background.get('kind') == 'image':
            # An animated background clip is capped at the pipeline's frame rate,
            # so the overlay input never outruns the sticker clip that paces the
            # graph. A still image produces one repeated frame and ignores fps.
            background_fps = ('fps=%d,' % fps) if is_animated_background_file(background.get('path', '')) else ''
            background_graph = (
                '[1:v]%(background_fps)s'
                'scale=%(width)d:%(height)d:force_original_aspect_ratio=increase:flags=bilinear,'
                'crop=%(width)d:%(height)d,format=rgba[bg];'
                % {'background_fps': background_fps, 'width': width, 'height': height}
            )
        else:
            background_graph = (
                'color=c=%(colour)s:s=%(width)dx%(height)d:r=%(fps)d,format=rgba[bg];'
                % {'colour': background.get('colour', '') or 'black',
                   'width': width, 'height': height, 'fps': fps}
            )

        # colorkey removes a flat sticker background live, so a clip-art GIF
        # with a gray box blends onto ANY mood background. The blend term keeps
        # the character's anti-aliased edges soft instead of leaving a halo.
        key_colour = self._sticker_key_colour
        if key_colour:
            sticker_chain = (
                '[0:v]fps=%(fps)d,scale=%(sticker_width)d:-2:flags=lanczos,'
                'colorkey=0x%(key)s:%(similarity)s:%(blend)f,format=rgba[sticker];'
                % {'fps': fps, 'sticker_width': sticker_width, 'key': key_colour,
                   'similarity': STICKER_KEY_SIMILARITY, 'blend': STICKER_KEY_BLEND}
            )
        else:
            sticker_chain = (
                '[0:v]fps=%(fps)d,scale=%(sticker_width)d:-2:flags=lanczos,format=rgba[sticker];'
                % {'fps': fps, 'sticker_width': sticker_width}
            )

        return (
            '%(sticker_chain)s'
            '%(background_graph)s'
            '[bg][sticker]overlay=%(x)s:%(y)s:format=rgb[out]'
            % {
                'sticker_chain': sticker_chain,
                'background_graph': background_graph,
                'x': x_expression,
                'y': y_expression,
            }
        )

    def _start_ffmpeg(self):
        width, height = self.frame_size
        command = [
            self._ffmpeg_executable,
            '-hide_banner', '-loglevel', 'error', '-nostdin',
            # -re and -stream_loop belong to the first input: that is the clip
            # whose own frame rate paces the whole pipeline. The background, when
            # the sticker mode composites one, is a second input looped forever
            # so the overlay never runs out of either side: a still image is
            # repeated with -loop 1, an animated clip is paced with -re and
            # -stream_loop just like the first input.
            '-re', '-stream_loop', '-1',
            '-i', self.video_path,
        ]

        background = self.background or {}
        if self.sticker is not None and background.get('kind') == 'image':
            if is_animated_background_file(background['path']):
                command += ['-re', '-stream_loop', '-1', '-i', background['path']]
            else:
                command += ['-loop', '1', '-i', background['path']]

        # Probe the sticker once (cached per file) so an opaque clip-art GIF
        # gets its flat background colour keyed out. Runs here on the decode
        # thread, never on the paint thread.
        if self.sticker is not None:
            key_state, key_colour = probe_sticker_key_colour(self._ffmpeg_executable, self.video_path)
            self._sticker_key_colour = key_colour if key_state == 'key' else ''

        command += [
            '-an', '-sn',
            '-filter_complex', self._build_filter_graph(),
            '-map', '[out]',
            '-f', 'rawvideo', '-pix_fmt', 'rgb24',
            '-',
        ]
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                # Discarding stderr keeps a corrupt clip from filling the pipe
                # buffer and deadlocking both processes.
                stderr=subprocess.DEVNULL,
                bufsize=width * height * 3,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except OSError as exc:
            self.error = 'Could not start ffmpeg: %s' % exc
            logging.warning("Video background disabled: %s", self.error)
            return None

        if self.sticker is None:
            logging.info("Video background started: source=%s size=%dx%d fps=%d",
                         self.video_path, width, height, self.frame_rate)
        else:
            if self.sticker['x'] is not None or self.sticker['y'] is not None:
                position = 'x=%s%% y=%s%%' % (
                    self.sticker['x'] if self.sticker['x'] is not None else 'corner',
                    self.sticker['y'] if self.sticker['y'] is not None else 'corner',
                )
            else:
                position = 'corner'
            logging.info(
                "Sticker overlay started: sticker=%s size=%d%% position=%s (corner=%s) background=%s size=%dx%d fps=%d keying=%s",
                self.video_path, self.sticker['size'], position, self.sticker['corner'],
                background.get('path') or background.get('colour') or 'black',
                width, height, self.frame_rate,
                ('0x' + self._sticker_key_colour) if self._sticker_key_colour else 'none (alpha or probe failed)')
        return process

    @staticmethod
    def _read_exactly(stream, view):
        filled = 0
        total = len(view)
        while filled < total:
            chunk = stream.readinto(view[filled:])
            if not chunk:
                return False
            filled += chunk
        return True

    def _kill_ffmpeg(self):
        process = self._process
        if process is None:
            return
        self._process = None
        try:
            if process.poll() is None:
                process.kill()
        except Exception:
            pass
        try:
            process.wait(timeout=2.0)
        except Exception:
            pass
        for stream in (process.stdout, process.stderr):
            try:
                if stream is not None:
                    stream.close()
            except Exception:
                pass
