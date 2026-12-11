#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Map the font names stored in beamconfig.json ("Bold", "Italic", "Swiss", ...)
# to wx constants. The settings layer keeps them as plain strings.

import wx

FONT_FAMILIES = {
    "Decorative": wx.FONTFAMILY_DECORATIVE,
    "Default": wx.FONTFAMILY_DEFAULT,
    "Modern": wx.FONTFAMILY_MODERN,
    "Roman": wx.FONTFAMILY_ROMAN,
    "Script": wx.FONTFAMILY_SCRIPT,
    "Swiss": wx.FONTFAMILY_SWISS,
    "Teletype": wx.FONTFAMILY_TELETYPE,
}

FONT_WEIGHTS = {
    "Bold": wx.FONTWEIGHT_BOLD,
    "Light": wx.FONTWEIGHT_LIGHT,
    "Normal": wx.FONTWEIGHT_NORMAL,
}

FONT_STYLES = {
    "Italic": wx.FONTSTYLE_ITALIC,
    "Normal": wx.FONTSTYLE_NORMAL,
    "Slant": wx.FONTSTYLE_SLANT,
}


def font_family(name):
    return FONT_FAMILIES[name]


def font_weight(name):
    return FONT_WEIGHTS[name]


def font_style(name):
    return FONT_STYLES[name]
