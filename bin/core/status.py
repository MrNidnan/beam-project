#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Status-bar text shared by every UI.

import math


def format_status_text(display_data, display_shown, network_enabled):
    """Player: ... | Mood: ... | Display: ON/OFF/BLACKOUT | [Message: Ns | ] Network: ON/OFF"""
    playback = display_data.currentPlaybackStatus or "-"
    mood = display_data.currentMoodName or "-"

    if display_data.isBlackoutActive():
        display_state = "BLACKOUT"
    elif display_shown:
        display_state = "ON"
    else:
        display_state = "OFF"

    segments = [
        "Player: " + playback,
        "Mood: " + mood,
        "Display: " + display_state,
    ]
    if display_data.isTempMessageActive():
        remaining = int(math.ceil(display_data.getTempMessageSecondsRemaining()))
        segments.append("Message: " + str(max(0, remaining)) + "s")
    segments.append("Network: " + ("ON" if network_enabled else "OFF"))

    return " | ".join(segments)
