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
import os
import time
from copy import deepcopy

from bin.backgroundassets import (
    BACKGROUND_EXTENSIONS,
    mood_sticker_pool,
    resolve_background_reference,
    rotate_mood_sticker,
)
from bin.beamsettings import beamSettings
from bin.beamutils import formatMemoryUsageMb, getProcessMemoryUsageBytes
from bin.nowplayingdata import NowPlayingData
from random import randint


###################################################################
#                Build main preferences Window                    #
###################################################################

class DisplayData():

    _background_extensions = BACKGROUND_EXTENSIONS

    # Text legibility matters more than a slow cross-fade. The foreground text
    # reaches full opacity once the background fade is this far along, so the
    # text settles well before the slower background does.
    TEXT_FADE_PORTION = 0.75
    # 'Fade text' between songs of the same mood: the old text fades out, then
    # the new text fades in. The background is left alone.
    TEXT_FADE_OUT_MS = 350
    TEXT_FADE_IN_MS = 700

    def _log_background_debug(self, message, *args):
        if logging.getLogger().isEnabledFor(logging.DEBUG):
            logging.debug(message, *args)

    def __init__(self, mainFrame, scheduler):

        # !!! callback to be removed
        self.mainFrame = mainFrame

        # Timers and worker threads come from a toolkit-neutral scheduler
        # (bin/core/scheduler.py) so this module never imports a GUI toolkit.
        self.scheduler = scheduler
        self.transitionTimer = scheduler.create_timer(self.transition)
        self.currentTransition = ''
        # Song-change text fade: the new rows/settings/cover art, held back
        # while the old text fades out (None when no text fade is pending).
        self._textFadeNext = None
        self._textFadePhase = None
        self._textFadeFrom = 1.0
        # True while a settings edit or profile switch is applied: the display
        # updates at once instead of starting a song transition.
        self._applyingSettingsEdit = False
        self.rotateBackgroundTimer = scheduler.create_timer(self.rotateBackground)

        # Data from player
        self.nowPlayingData = NowPlayingData()

        # initially no worker started to get update finished in extract data thread
        self.currentlyUpdating = False
        self._display_time_expiry_refresh_done = False
        self._restart_display_timer_on_next_apply = False

        self.alpha = float(1.0)
        self.red = float(1.0)
        self.blue = float(1.0)
        self.green = float(1.0)

        self.currentDisplayRows = []
        self.currentDisplaySettings = []
        self.currentPlaybackStatus = ""
        self.previousMoodName = ""
        self.currentMoodName = ""

        # Path of the legacy fallback background image (resolved by
        # _load_background). The UI decodes it; None draws a blank background.
        self._legacyBackgroundImagePath = None
        # Legacy compatibility data is exposed through derived accessors only.
        self.backgroundLayers = {
            'base': {},
            'overlay': {},
        }
        self._backgroundLayerState = {
            'base': {},
            'overlay': {},
        }
        # "no", "linear", "random"
        # ??? wird wo gesetzt und gespeichert
        self.RotateBackground = 'no'

        # trigger
        self.triggerResizeBackground = True
        self.textsAreVisible = False
        # 0..1 opacity for the foreground text, ramped during a mood transition so
        # the text fades with the background instead of popping on/off.
        self.textAlpha = float(1.0)
        self.FadeDirection = 'In'
        self.RotateBackgroundTrigger = False
        # Resolved runtime state of a new mood background held back during a
        # fade-to-black so the OLD background can darken to black first; applied
        # at the black point. The network display switches to it immediately
        # (it does not fade) via getNetworkBackgroundLayers.
        self._pendingBackgroundLayerState = None

        # Manual display overrides. Final overlays on top of the normal
        # pipeline; never persisted and always reset to inactive on startup.
        self.blackoutEnabled = False
        self.tempMessageText = None
        self.tempMessageUntil = None

        # Identity of the song that was current when the sticker pool was last
        # rotated, so a new song (not a pause/resume blip) triggers the
        # per-song sticker change.
        self._stickerSongIdentity = None

        ########################## END OF INITIALIZATION #########################

    ########################################################
    # Manual display overrides (blackout + temporary message)
    ########################################################
    def setBlackout(self, enabled):
        self.blackoutEnabled = bool(enabled)

    def toggleBlackout(self):
        self.blackoutEnabled = not bool(getattr(self, 'blackoutEnabled', False))
        return self.blackoutEnabled

    def isBlackoutActive(self):
        return bool(getattr(self, 'blackoutEnabled', False))

    def showTempMessage(self, text, duration_seconds):
        self.tempMessageText = text
        try:
            duration_seconds = float(duration_seconds)
        except (TypeError, ValueError):
            duration_seconds = 0
        self.tempMessageUntil = time.time() + max(0, duration_seconds)

    def clearTempMessage(self):
        self.tempMessageText = None
        self.tempMessageUntil = None

    def isTempMessageActive(self):
        if not self.tempMessageText:
            return False
        if self.tempMessageUntil is None:
            return False
        if time.time() >= self.tempMessageUntil:
            return False
        return True

    def getTempMessageText(self):
        if self.isTempMessageActive():
            return self.tempMessageText
        return None

    def getTempMessageSecondsRemaining(self):
        if not self.isTempMessageActive():
            return 0
        return max(0, self.tempMessageUntil - time.time())

    def getLegacyBackgroundPath(self):
        return DisplayData.getEffectiveTransitionBackgroundPath(self)

    def hasLegacyBackgroundPath(self):
        return bool(self.getLegacyBackgroundPath())

    def getLegacyBackgroundImagePath(self):
        return getattr(self, '_legacyBackgroundImagePath', None)

    def _get_effective_transition_layer_state(self):
        active_layer_name = self._get_active_background_layer_name()
        layer_state = (getattr(self, '_backgroundLayerState', {}) or {}).get(active_layer_name, {})
        if layer_state.get('available'):
            return layer_state

        background_layers = getattr(self, 'backgroundLayers', {}) or {}
        layer_state = background_layers.get(active_layer_name, {})
        if layer_state.get('available'):
            return layer_state

        return {}

    def getEffectiveTransitionBackgroundPath(self):
        layer_state = DisplayData._get_effective_transition_layer_state(self)
        if layer_state.get('kind') == 'color':
            return layer_state.get('canonicalReference') or layer_state.get('reference') or None
        return layer_state.get('currentPath') or layer_state.get('sourcePath') or None

    def hasRenderableLayeredBackground(self):
        for layer_state in (getattr(self, '_backgroundLayerState', {}) or {}).values():
            if layer_state.get('available') and (
                layer_state.get('kind') == 'color'
                or layer_state.get('currentPath')
                or layer_state.get('sourcePath')
            ):
                return True

        for layer_state in (getattr(self, 'backgroundLayers', {}) or {}).values():
            if layer_state.get('available') and (
                layer_state.get('kind') == 'color'
                or layer_state.get('currentPath')
                or layer_state.get('sourcePath')
            ):
                return True

        return False

    def shouldUseLegacyBackgroundFallback(self):
        return not DisplayData.hasRenderableLayeredBackground(self)

    def _get_background_candidates(self, background_path):
        if not background_path:
            return (None, [], None)

        current_file = None
        scan_path = background_path
        if os.path.isfile(background_path):
            scan_path, current_file = os.path.split(background_path)

        if not os.path.isdir(scan_path):
            return (None, [], current_file)

        backgrounds = sorted(
            [
                entry for entry in os.listdir(scan_path)
                if os.path.isfile(os.path.join(scan_path, entry))
                and os.path.splitext(entry)[1].lower() in self._background_extensions
            ]
        )
        return (scan_path, backgrounds, current_file)

    def _resolve_background_path(self, background_path, prefer_random=False):
        if not background_path:
            return None

        resolved_background = resolve_background_reference(background_path)
        resolved_path = resolved_background['absolutePath'] or os.path.normpath(str(background_path))
        if os.path.isfile(resolved_path):
            return resolved_path

        background_dir, backgrounds, _ = self._get_background_candidates(resolved_path)
        if not backgrounds:
            return resolved_path

        if prefer_random and len(backgrounds) > 1:
            position = randint(0, len(backgrounds) - 1)
        else:
            position = 0
        return os.path.join(background_dir, backgrounds[position])

    def _load_background(self, background_path=None):
        background_source = background_path
        if background_source is None:
            background_source = DisplayData.getEffectiveTransitionBackgroundPath(self)

        resolved_path = self._resolve_background_path(
            background_source,
            prefer_random=self.RotateBackground == 'random'
        )
        if resolved_path is None:
            DisplayData._log_background_debug(
                self,
                "DisplayData background load skipped: source=%s memory=%s",
                background_source,
                formatMemoryUsageMb(getProcessMemoryUsageBytes()),
            )
            return

        previous_path = self.modifiedBitmap if isinstance(getattr(self, 'modifiedBitmap', None), str) else DisplayData.getLegacyBackgroundPath(self)

        # Only the path is kept here; the UI decodes the image when it draws it.
        self._legacyBackgroundImagePath = resolved_path
        self.modifiedBitmap = resolved_path
        DisplayData._log_background_debug(
            self,
            "DisplayData background load complete: source=%s current=%s previous=%s memory=%s",
            background_source,
            resolved_path,
            previous_path,
            formatMemoryUsageMb(getProcessMemoryUsageBytes()),
        )

    def _build_layer_runtime_state(self, layer_definition, previous_state=None):
        layer_definition = deepcopy(layer_definition or {})
        previous_state = previous_state or {}

        available = bool(layer_definition.get('available'))
        kind = str(layer_definition.get('kind', '')).lower()
        source_path = layer_definition.get('sourcePath', '')
        rotate_mode = str(layer_definition.get('rotate', 'no')).lower()
        rotate_timer = int(layer_definition.get('rotateTimer', 0) or 0)

        layer_state = deepcopy(layer_definition)
        layer_state['currentPath'] = ''
        layer_state['nextRotationAt'] = None

        if not available:
            return layer_state

        if kind == 'color':
            layer_state['currentPath'] = layer_definition.get('canonicalReference') or layer_definition.get('reference', '')
            return layer_state

        if not source_path:
            return layer_state

        same_source = (
            previous_state.get('sourcePath', '') == source_path
            and str(previous_state.get('rotate', 'no')).lower() == rotate_mode
            and int(previous_state.get('rotateTimer', 0) or 0) == rotate_timer
        )

        if same_source and previous_state.get('currentPath'):
            layer_state['currentPath'] = previous_state.get('currentPath', '')
            layer_state['nextRotationAt'] = previous_state.get('nextRotationAt')
        else:
            layer_state['currentPath'] = self._resolve_background_path(
                source_path,
                prefer_random=rotate_mode == 'random',
            ) or ''
            if rotate_mode in ('linear', 'random') and rotate_timer > 0:
                layer_state['nextRotationAt'] = time.time() + rotate_timer

        if rotate_mode not in ('linear', 'random') or rotate_timer <= 0:
            layer_state['nextRotationAt'] = None

        return layer_state

    def _build_background_layer_state(self, background_layers, previous_states):
        background_layers = background_layers or {}
        previous_states = previous_states or {}
        built_states = {}
        for layer_name in ('base', 'overlay'):
            built_states[layer_name] = self._build_layer_runtime_state(
                background_layers.get(layer_name, {}),
                previous_states.get(layer_name, {}),
            )
        return built_states

    def _refresh_background_layer_state(self):
        refreshed_states = self._build_background_layer_state(
            self.backgroundLayers, self._backgroundLayerState
        )

        self._backgroundLayerState = refreshed_states

        for layer_name, layer_state in refreshed_states.items():
            self.backgroundLayers[layer_name] = deepcopy(layer_state)

        self._sync_active_background_state()

    def getNetworkBackgroundLayers(self):
        # The network display does a direct switch (no fade), so it must always
        # reflect the final mood background, even while the native display is
        # still holding the old background back for a fade-to-black. The pending
        # state is already resolved to concrete paths, so the network and native
        # displays converge on the exact same background (no re-roll/glitch).
        pending_state = getattr(self, '_pendingBackgroundLayerState', None)
        if pending_state is not None:
            return pending_state
        return self.backgroundLayers

    def _apply_pending_background_layers(self):
        # Swap in a mood background that was held back during a fade-to-black so
        # the OLD background could darken to black first (old -> black -> new).
        # The pending state was already resolved when the transition started, so
        # apply it verbatim instead of re-resolving (which could pick a different
        # rotating image than the network display already switched to).
        pending_state = getattr(self, '_pendingBackgroundLayerState', None)
        if pending_state is None:
            return
        self._pendingBackgroundLayerState = None
        self._backgroundLayerState = pending_state
        self.backgroundLayers = {
            layer_name: deepcopy(layer_state)
            for layer_name, layer_state in pending_state.items()
        }
        self._sync_active_background_state()
        self._update_background_rotation_timer()

    def _get_active_background_layer_name(self):
        overlay_state = self._backgroundLayerState.get('overlay', {})
        if overlay_state.get('available') and str(overlay_state.get('mode', '')).lower() == 'replace':
            return 'overlay'
        return 'base'

    def _sync_active_background_state(self):
        active_layer_name = self._get_active_background_layer_name()
        active_layer = self._backgroundLayerState.get(active_layer_name, {})
        self.RotateBackground = str(active_layer.get('rotate', 'no')).lower()
        self.rotatebackgroundseconds = int(active_layer.get('rotateTimer', 0) or 0)

    def _get_next_rotation_delay_ms(self):
        next_rotation_at = None
        now = time.time()
        for layer_state in self._backgroundLayerState.values():
            if not layer_state.get('available'):
                continue
            next_rotation = layer_state.get('nextRotationAt')
            if next_rotation is None:
                continue
            if next_rotation_at is None or next_rotation < next_rotation_at:
                next_rotation_at = next_rotation

        if next_rotation_at is None:
            return None

        return max(1, int(max(0.0, next_rotation_at - now) * 1000))

    def _update_background_rotation_timer(self):
        next_delay_ms = self._get_next_rotation_delay_ms()
        if next_delay_ms is None:
            self.rotateBackgroundTimer.stop()
            return

        self.rotateBackgroundTimer.start(next_delay_ms, one_shot=True)

    def _advance_background_layer(self, layer_name):
        layer_state = self._backgroundLayerState.get(layer_name, {})
        if not layer_state.get('available'):
            return False

        rotate_mode = str(layer_state.get('rotate', 'no')).lower()
        rotate_timer = int(layer_state.get('rotateTimer', 0) or 0)
        if rotate_mode not in ('linear', 'random') or rotate_timer <= 0:
            layer_state['nextRotationAt'] = None
            return False

        scan_path = layer_state.get('currentPath') or layer_state.get('sourcePath', '')
        path, backgrounds, current_file = self._get_background_candidates(scan_path)
        if not backgrounds:
            layer_state['nextRotationAt'] = time.time() + rotate_timer
            return False

        try:
            position = backgrounds.index(current_file)
        except ValueError:
            position = -1

        if rotate_mode == 'linear':
            new_position = (position + 1) % len(backgrounds)
        else:
            if len(backgrounds) == 1:
                new_position = 0
            else:
                new_position = randint(0, len(backgrounds) - 1)
                if new_position == position:
                    new_position = (position + 1) % len(backgrounds)

        layer_state['currentPath'] = os.path.join(path, backgrounds[new_position])
        layer_state['nextRotationAt'] = time.time() + rotate_timer
        self.backgroundLayers[layer_name] = deepcopy(layer_state)
        return True



    ########################################################
    # Update data - Executed from mainFrame to bottom with exception if preferences changed
    ########################################################

    # Copy display data from nowplayingdata
    # gets continously called by a timer in MainFrame.__init__()
    def updateData(self):
        try:
            # copy playing data to current
            # ??? and below again
            # Only copy rows and cover art from nowPlayingData when not in expired state.
            # In expired state, _apply_expired_display_state() owns these fields; copying
            # nowPlayingData here would overwrite them with stale data from the previously
            # active (expired) timed mood.
            # ... nor while a song-change text fade still shows the old text.
            if not self.nowPlayingData.isDisplayTimeExpired() and self._textFadeNext is None:
                self.currentDisplayRows = self.nowPlayingData.DisplayRows
                self.currentCoverArt = self.nowPlayingData.currentCoverArt
            self.currentPlaybackStatus = self.nowPlayingData.StatusMessage
            self.previousPlaybackStatus = self.nowPlayingData.PreviousPlaybackStatus

            if not self.currentlyUpdating:
                self.currentlyUpdating = True
                # asynchronous transmission of data from a worker thread to the main thread
                # calls readDataThread() in separate thread and then getDataFinished()
                self.scheduler.run_in_worker(self.readDataThread, self.getDataFinished)
            # ??? Why resets updateDate it's own timer
            # It will create a new one, indeed
            # self.updateDataTimer()  # Reset the timer
        except Exception as e:
            logging.error(e, exc_info=True)


    #
    # Read song info from the modules
    # in a thread by updateData()
    #
    def readDataThread(self):
        try:
            self.nowPlayingData.readData(beamSettings)
            # sets playlistChanged
        except Exception as e:
            logging.error(e, exc_info=True)

    #
    # Check if the playlist got changed
    # and in case process that
    # in the MainThread
    #
    def getDataFinished(self):
        try:
            self.currentlyUpdating = False
            # playlistChabnged set by NowPlayingData.readData()
            if self.nowPlayingData.playlistChanged:
                self._display_time_expiry_refresh_done = False
                # Only update if playlist has changed
                self.processData()

            if self.nowPlayingData.isDisplayTimeExpired() and not self._display_time_expiry_refresh_done:
                self._apply_expired_display_state()
                # erase
                self.mainFrame.refreshDisplay()
                self._display_time_expiry_refresh_done = True

        except Exception as e:
            logging.error(e, exc_info=True)

    def _apply_keep_existing_background(self, new_background_layers):
        # "Keep existing" mood backgrounds inherit whatever background is already on
        # screen instead of replacing it (e.g. a timed message mood). Only the
        # readability blur/dim settings from the new mood are carried over.
        new_background_layers = new_background_layers or {'base': {}, 'overlay': {}}
        new_base_layer = new_background_layers.get('base') or {}
        if not new_base_layer.get('keepExisting'):
            return new_background_layers

        previous_base_layer = deepcopy((getattr(self, 'backgroundLayers', {}) or {}).get('base') or {})
        if not previous_base_layer.get('available'):
            # Nothing to inherit yet; fall back to the mood's own background.
            return new_background_layers

        previous_base_layer['keepExisting'] = True
        previous_base_layer['improveReadability'] = bool(new_base_layer.get('improveReadability', False))
        previous_base_layer['readability'] = int(new_base_layer.get('readability', 0) or 0)

        merged_background_layers = dict(new_background_layers)
        merged_background_layers['base'] = previous_base_layer
        return merged_background_layers

    def _apply_expired_display_state(self):
        self._cancel_text_fade()
        moods = beamSettings.getMoods()
        if not moods:
            self.currentMoodName = ''
            self.currentDisplaySettings = []
            self.currentDisplayRows = []
            self.backgroundLayers = {
                'base': {},
                'overlay': {},
            }
            self._refresh_background_layer_state()
            return

        expired_display_state = self.nowPlayingData.build_display_state_for_mood(beamSettings, moods[0])
        self.currentMoodName = expired_display_state['currentMoodName']
        self.currentDisplaySettings = expired_display_state['displaySettings']
        self.currentDisplayRows = expired_display_state['displayRows']
        self.currentCoverArt = expired_display_state['coverArt']
        self.backgroundLayers = self._apply_keep_existing_background(expired_display_state['backgroundLayers'])
        self._refresh_background_layer_state()

    def _update_status_text(self):
        update_status_bar = getattr(self.mainFrame, 'updateStatusBar', None)
        if callable(update_status_bar):
            update_status_bar()
            return
        self.mainFrame.SetStatusText(
            beamSettings.getSelectedModuleName() + ": " + self.currentPlaybackStatus + " - Mood: " + self.currentMoodName
        )

    #
    # called in MainTread
    # starts Thread for processDataThread()
    # and then calls __updateMood()
    #
    def processData(self):
        try:
            self.scheduler.run_in_worker(self.processDataThread, self.__updateMood)
        except Exception as e:
            logging.error(e, exc_info=True)
            pass

    # Process data in own thread
    def processDataThread(self):
        try:
            self.nowPlayingData.processData(beamSettings)
        except Exception as e:
            logging.error(e, exc_info=True)
            pass

    def _apply_processed_mood_state(self):
        # What the display shows now (the old text, if a text fade still
        # holds it back), for the song-change text fade.
        previous_text = (self.currentDisplayRows, self.currentDisplaySettings, getattr(self, 'currentCoverArt', None))
        self._textFadeNext = None
        self.currentDisplayRows = self.nowPlayingData.DisplayRows
        self.currentCoverArt = self.nowPlayingData.currentCoverArt
        self.currentPlaybackStatus = self.nowPlayingData.StatusMessage

        self._rotate_sticker_for_song_change()

        self.previousMoodName = deepcopy(self.currentMoodName)
        self.currentMoodName = self.nowPlayingData.CurrentMoodName
        self.currentDisplaySettings = self.nowPlayingData.DisplaySettings

        new_background_layers = self._apply_keep_existing_background(deepcopy(self.nowPlayingData.BackgroundLayers))

        is_mood_change = self.previousMoodName != self.currentMoodName
        song_follows_moods = (not is_mood_change and not self._applyingSettingsEdit
                              and beamSettings.getSongTransition() == beamSettings.SONG_TRANSITION_SAME_AS_MOODS)
        # Fade to black should read brown -> black -> green, darkening the OLD
        # background before revealing the new one. Hold the new background back
        # and swap it in at the black point (_apply_pending_background_layers);
        # otherwise the background pops to the new mood instantly and only then
        # fades out/in.
        defer_background = ((is_mood_change or song_follows_moods)
                            and beamSettings.getMoodTransition() == 'Fade to black')

        if defer_background:
            # Resolve the new background now and stash it. The native display
            # keeps rendering the OLD background (still in self.backgroundLayers)
            # until the fade reaches black, but the network display switches to
            # this resolved state immediately (see getNetworkBackgroundLayers).
            self._pendingBackgroundLayerState = self._build_background_layer_state(
                new_background_layers, self._backgroundLayerState
            )
        else:
            self._pendingBackgroundLayerState = None
            self.backgroundLayers = new_background_layers
            self._refresh_background_layer_state()

        self._update_status_text()

        if is_mood_change:
            self.startTransition('MoodChange')
        elif self._applyingSettingsEdit:
            self._show_settings_edit()
        else:
            self.startTransition('SongChange', previous_text)

    def _rotate_sticker_for_song_change(self):
        """Rotate the active mood's sticker pool on a song change.

        Triggered by every processed playlist refresh; the identity check keeps
        pause/resume and other status-only changes from burning pool picks, so
        the sticker really only changes when a new song starts.
        """
        try:
            playlist = getattr(self.nowPlayingData, 'currentPlaylist', None) or []
            song_identity = None
            if playlist:
                song = playlist[0]
                song_identity = (str(getattr(song, 'Title', '')), str(getattr(song, 'Artist', '')))

            if song_identity is None:
                # Nothing is playing (stopped, or a player that empties the
                # playlist while paused). Forget nothing and burn nothing:
                # resuming the same song must not count as a new song.
                return
            if song_identity == self._stickerSongIdentity:
                return

            mood = getattr(self.nowPlayingData, 'currentMood', None)
            if not isinstance(mood, dict) or not mood_sticker_pool(mood):
                # The on-screen mood carries no sticker pool right now (Default
                # mood, a genre that matches no mood, or a transient state while
                # the player settles after a manual skip). Consume nothing: the
                # identity stays pending, so the mood that does match this song
                # still rotates its pool instead of showing a stale sticker.
                return

            self._stickerSongIdentity = song_identity
            rotate_mood_sticker(mood)
        except Exception:
            logging.error("Sticker pool rotation failed", exc_info=True)

    def _show_settings_edit(self):
        # An edit (or a profile switch) that keeps the mood: show it at once.
        # A running mood fade carries on; a text fade would show stale text.
        self._cancel_text_fade()
        if not self.transitionTimer.is_running():
            self.textsAreVisible = True
            self.mainFrame.refreshDisplay()

    def _apply_current_display_state(self):
        if self._restart_display_timer_on_next_apply:
            self.nowPlayingData.restartDisplayTimer()
            self._restart_display_timer_on_next_apply = False

        self.currentPlaybackStatus = self.nowPlayingData.StatusMessage

        if self.nowPlayingData.isDisplayTimeExpired():
            self._apply_expired_display_state()
            self._display_time_expiry_refresh_done = True
            self._update_status_text()
            self._update_background_rotation_timer()
            return

        self._display_time_expiry_refresh_done = False
        self._apply_processed_mood_state()
        self._update_background_rotation_timer()

    def requestDisplayTimerRestart(self):
        self._restart_display_timer_on_next_apply = True
        self._display_time_expiry_refresh_done = False

    #toggling an unused mood: no timer restart
    #toggling a mood that actually becomes the applied mood: restart only that timed mood
    def refreshProcessedStateImmediately(self):
        self._applyingSettingsEdit = True
        try:
            previous_mood_name = self.nowPlayingData.CurrentMoodName
            self.nowPlayingData.processData(beamSettings)

            next_mood = self.nowPlayingData.currentMood
            try:
                next_display_timer = int(next_mood.get('DisplayTimer', 0)) if next_mood else 0
            except (TypeError, ValueError, AttributeError):
                next_display_timer = 0

            if self.nowPlayingData.CurrentMoodName != previous_mood_name and next_display_timer > 0:
                self.nowPlayingData.restartDisplayTimer()

            self._apply_current_display_state()
        except Exception as e:
            logging.error(e, exc_info=True)
            pass
        finally:
            self._applyingSettingsEdit = False

    # Running in MainThread
    # After processing data
    # update the mood
    # and refresh the display
    def __updateMood(self):
        try:
            self._apply_current_display_state()
            self.mainFrame.refreshDisplay()
        except Exception as e:
            logging.error(e, exc_info=True)
            pass



    ########################################################
    #                                                      #
    #                                                      #
    #                  TRANSITIONS                         #
    #                                                      #
    #                                                      #
    ########################################################
    #
    # TransitionType:
    #    MoodChange -> Change the mood and song (mood transition type)
    #    SongChange -> same mood, new song: per the 'Between songs' setting
    #                  (fade the text only, same as moods, or no transition)
    def startTransition(self, TransitionType, previousText=None):

        if TransitionType == 'MoodChange':
            # LOAD NEW SETTINGS FOR NEW MOOD
            # Stop RotateBackground timer if it is running
            self.rotateBackgroundTimer.stop()
            # Select Mood transition and start changing
            if beamSettings.getMoodTransition() == 'Fade directly':
                self.currentTransition = 'FadeDirect'
                self.initiateTransition()
            elif beamSettings.getMoodTransition() == 'Fade to black':
                # Always begin with the darken (Out) phase. FadeDirection persists
                # across transitions, so without this a first or interrupted
                # fade-to-black can start in 'In' and skip darkening entirely.
                self.FadeDirection = 'Out'
                self.currentTransition = 'FadeToBlack'
                self.initiateTransition()
            else:
                self.currentTransition = ''
                self.initiateTransition()

            self._update_background_rotation_timer()

            return

        if TransitionType == 'SongChange':
            song_transition = beamSettings.getSongTransition()
            if song_transition == beamSettings.SONG_TRANSITION_SAME_AS_MOODS:
                self.startTransition('MoodChange')
                return
            if self.transitionTimer.is_running() and self.currentTransition in ('FadeDirect', 'FadeToBlack'):
                # A mood fade is under way: the new text shows as it ends.
                return
            if song_transition == beamSettings.SONG_TRANSITION_NONE:
                self.currentTransition = ''
                self.initiateTransition()
            else:
                self._start_text_fade(previousText)
            return

    ########################################################
    # INITIATE TRANSITION
    ########################################################
    def initiateTransition(self):

        # Cancel any in-flight fade so two transitions cannot drive the timer
        # at once and leave channel/alpha state half-applied.
        self.transitionTimer.stop()
        self._textFadeNext = None
        self._textFadePhase = None

        # MoodTransitionSpeed is the total fade duration in ms (slider 500..5000).
        # Run the timer at a fixed frame rate and derive the per-frame step from
        # the duration, instead of tying the timer interval to the speed (which
        # made the slow end fire at ~200 Hz and thrash the UI thread).
        # The UI's scheduler sets the frame rate (wx ~30 fps, Qt ~60 fps).
        TRANSITION_FRAME_MS = max(1, int(getattr(self.scheduler, 'animation_frame_ms', 33)))
        duration_ms = max(1, int(beamSettings.getMoodTransitionSpeed()))
        self.transitionSpeed = TRANSITION_FRAME_MS
        self.delta = float(TRANSITION_FRAME_MS) / float(duration_ms)
        # Each phase runs on the clock, not on the number of ticks: a late
        # frame (vsync wait, busy machine) must not stretch the fade. The
        # darken phase of a fade to black takes half the time, as before.
        self._phaseStartMs = self.scheduler.monotonic_ms()
        darken = self.currentTransition == 'FadeToBlack' and self.FadeDirection == 'Out'
        self._phaseDurationMs = duration_ms / 2.0 if darken else float(duration_ms)

        # FADE DIRECTLY
        if self.currentTransition == 'FadeDirect':

            # A fade-to-black that was superseded by a direct fade never reached
            # its black point; apply any held-back background now so it is visible.
            self._apply_pending_background_layers()

            self.alpha = float(0.0)
            # Reset the colour multipliers: a FadeDirect only animates alpha, so
            # any darkening left over from an interrupted FadeToBlack must be
            # cleared or it sticks permanently and the display keeps getting
            # darker with no way to recover.
            self.red = float(1.0)
            self.green = float(1.0)
            self.blue = float(1.0)
            # Load the legacy fallback only when no layered background is available.
            if self.shouldUseLegacyBackgroundFallback() and self.getEffectiveTransitionBackgroundPath() is not None:
                self._load_background()

            # Set triggers
            self.triggerResizeBackground = True
            self.textsAreVisible = True
            # Fade the text in alongside the background.
            self.textAlpha = float(0.0)

            # start the timer for the transition
            self.transitionTimer.start(self.transitionSpeed)
            return

        # FADE TO BLACK
        if self.currentTransition == 'FadeToBlack':
            if self.FadeDirection == 'Out':
                # The new mood/text is already swapped in before the transition
                # starts, so hide the text through the whole darken+black phase
                # and only fade it in during the In phase.
                self.textsAreVisible = True
                self.textAlpha = float(0.0)
                self.red = float(1.0)
                self.green = float(1.0)
                self.blue = float(1.0)
                self.alpha = float(1.0)
                # Fade out
                self.transitionTimer.start(self.transitionSpeed)

            else:
                # We are at full black: reveal the new mood's background that was
                # held back during the darken phase, so the brighten phase fades
                # in the new background instead of the old one.
                self._apply_pending_background_layers()
                # Load the legacy fallback only when no layered background is available.
                if self.shouldUseLegacyBackgroundFallback():
                    self._load_background()
                # Set triggers
                self.triggerResizeBackground = True
                self.textsAreVisible = True
                # Text starts hidden and fades back in with the new background.
                self.textAlpha = float(0.0)

                self.red = float(0.0)
                self.green = float(0.0)
                self.blue = float(0.0)
                self.alpha = float(1.0)

                self.transitionTimer.start(self.transitionSpeed)
                return

        else:
            self.currentTransition = ''
            self.switchBackground()

    ########################################################
    # No transition
    ########################################################
    def switchBackground(self):

        # Apply any background held back by an interrupted fade-to-black.
        self._apply_pending_background_layers()

        # No transition: snap to a fully opaque, un-darkened background so leftover
        # fade state cannot persist.
        self.red = float(1.0)
        self.green = float(1.0)
        self.blue = float(1.0)
        self.alpha = float(1.0)
        self.textAlpha = float(1.0)
        self.triggerResizeBackground = True
        if self.shouldUseLegacyBackgroundFallback():
            self._load_background()
        self.textsAreVisible = True
        self.mainFrame.refreshDisplay()

    def _text_alpha_for_progress(self, progress):
        # Map background fade progress (0..1) to text opacity. Linear alpha
        # tracks perceived brightness poorly and makes text feel slow, so the
        # text both finishes early (TEXT_FADE_PORTION) and uses an ease-out curve
        # to become legible quickly instead of lingering faint.
        progress = max(0.0, min(1.0, float(progress)))
        scaled = progress / self.TEXT_FADE_PORTION if self.TEXT_FADE_PORTION > 0 else 1.0
        scaled = max(0.0, min(1.0, scaled))
        eased = 1.0 - (1.0 - scaled) * (1.0 - scaled)
        return max(0.0, min(1.0, eased))

    def _phase_progress(self):
        """0..1: how far the current fade phase is, by elapsed time."""
        duration = max(1.0, float(getattr(self, '_phaseDurationMs', 1.0)))
        start = getattr(self, '_phaseStartMs', None)
        if start is None:
            return 1.0
        return max(0.0, min(1.0, (self.scheduler.monotonic_ms() - start) / duration))

    ########################################################
    # TIMER - USED for Fade directly and Fade to black
    ########################################################
    def transition(self):
        if self.currentTransition == 'FadeText':
            self.FadeTextStep()
            return
        if self.currentTransition == 'FadeDirect':
            self.FadeImage()
            return
        if self.currentTransition == 'FadeToBlack' and self.FadeDirection == 'Out':
            self.FadeToBlackImage()
            return
        if self.currentTransition == 'FadeToBlack' and self.FadeDirection == 'In':
            self.FadeBackImage()
            return

    ########################################################
    # Fade text (song change, same mood): background untouched
    ########################################################
    def _start_text_fade(self, previousText):
        old_rows, old_settings, old_cover = previousText or ([], [], None)
        new_text = (self.currentDisplayRows, self.currentDisplaySettings, getattr(self, 'currentCoverArt', None))

        self.transitionTimer.stop()
        self._textFadeNext = None
        # The background stays exactly as it is: full opacity, not darkened.
        # (A background held back by an interrupted fade to black shows now.)
        self._apply_pending_background_layers()
        self.red = self.green = self.blue = self.alpha = float(1.0)
        self.textsAreVisible = True

        same_text = (list(old_rows or []) == list(new_text[0] or [])
                     and (old_cover is None) == (new_text[2] is None))
        if same_text:
            self.currentTransition = ''
            self.textAlpha = float(1.0)
            self.mainFrame.refreshDisplay()
            return

        self.currentTransition = 'FadeText'
        has_old_text = self.textAlpha > 0 and any(str(row).strip() for row in (old_rows or []))
        if has_old_text:
            # Show the old text while it fades out; swap at the end of the phase.
            self._textFadeNext = new_text
            self.currentDisplayRows, self.currentDisplaySettings, self.currentCoverArt = old_rows, old_settings, old_cover
            self._begin_text_fade_phase('Out', self.TEXT_FADE_OUT_MS)
        else:
            self.textAlpha = float(0.0)
            self._begin_text_fade_phase('In', self.TEXT_FADE_IN_MS)
        self.transitionTimer.start(max(1, int(getattr(self.scheduler, 'animation_frame_ms', 33))))
        self.mainFrame.refreshDisplay()

    def _begin_text_fade_phase(self, phase, duration_ms):
        self._textFadePhase = phase
        self._textFadeFrom = float(self.textAlpha)
        self._phaseStartMs = self.scheduler.monotonic_ms()
        self._phaseDurationMs = float(duration_ms)

    def FadeTextStep(self):
        progress = self._phase_progress()
        if self._textFadePhase == 'Out':
            self.textAlpha = self._textFadeFrom * (1.0 - progress)
            if progress >= 1:
                if self._textFadeNext is not None:
                    self.currentDisplayRows, self.currentDisplaySettings, self.currentCoverArt = self._textFadeNext
                    self._textFadeNext = None
                self.textAlpha = float(0.0)
                self._begin_text_fade_phase('In', self.TEXT_FADE_IN_MS)
        else:
            self.textAlpha = self._text_alpha_for_progress(progress)
            if progress >= 1:
                self.textAlpha = float(1.0)
                self._textFadePhase = None
                self.currentTransition = ''
                self.transitionTimer.stop()
        self.mainFrame.refreshDisplay()

    def _cancel_text_fade(self):
        """Stop a song-change text fade (its held-back text is dropped: the
        caller sets the current text)."""
        self._textFadeNext = None
        self._textFadePhase = None
        if self.currentTransition == 'FadeText':
            self.transitionTimer.stop()
            self.currentTransition = ''
            self.textAlpha = float(1.0)

    ########################################################
    # Fade directly
    ########################################################
    def FadeImage(self):
        self.alpha = self._phase_progress()
        if self.alpha >= 1:
            self.alpha = 1.0
            self.transitionTimer.stop()
            self.RotateBackgroundTrigger = False
        # Text opacity tracks the background fade-in, but ramps faster so it
        # becomes legible quickly instead of feeling sluggish.
        self.textAlpha = self._text_alpha_for_progress(self.alpha)
        self.mainFrame.refreshDisplay()

    ########################################################
    # Fade To black - 2 functions (IN and OUT)
    ########################################################
    def FadeToBlackImage(self):

        progress = self._phase_progress()
        self.red = self.green = self.blue = 1.0 - progress

        if progress < 1:
            self.triggerResizeBackground = True
            # Keep the new text hidden until the In phase fades it in.
            self.textAlpha = float(0.0)
            self.mainFrame.refreshDisplay()
        else:
            self.red = float(0.0)
            self.green = float(0.0)
            self.blue = float(0.0)
            self.textAlpha = float(0.0)
            self.direction = 'in'  # Change fading direction
            self.transitionTimer.stop()
            self.mainFrame.refreshDisplay()

            self.FadeDirection = 'In'
            self.currentTransition = 'FadeToBlack'
            self.initiateTransition()

    def FadeBackImage(self):
        progress = self._phase_progress()
        self.red = self.green = self.blue = progress

        if progress < 1:
            self.triggerResizeBackground = True
            # Fade the text back in with the brightening background, but ramp it
            # faster so it becomes legible quickly instead of feeling sluggish.
            self.textAlpha = self._text_alpha_for_progress(self.red)
            self.mainFrame.refreshDisplay()
        else:
            self.red = float(1.0)
            self.green = float(1.0)
            self.blue = float(1.0)
            self.textAlpha = float(1.0)
            self.FadeDirection = 'Out'
            self.transitionTimer.stop()
            self.mainFrame.refreshDisplay()

    #
    # Gets triggered by a timer event in MainFrame
    def rotateBackground(self):
        rotated_any_layer = False
        now = time.time()
        for layer_name in ('base', 'overlay'):
            layer_state = self._backgroundLayerState.get(layer_name, {})
            next_rotation_at = layer_state.get('nextRotationAt')
            if next_rotation_at is None or next_rotation_at > now:
                continue
            if self._advance_background_layer(layer_name):
                rotated_any_layer = True

        self._sync_active_background_state()
        self._update_background_rotation_timer()

        if not rotated_any_layer:
            return

        # Start the transition
        if beamSettings.getMoodTransition() == 'No transition':
            self.currentTransition = ''
            self.initiateTransition()
        else:
            self.currentTransition = 'FadeDirect'
            self.initiateTransition()



