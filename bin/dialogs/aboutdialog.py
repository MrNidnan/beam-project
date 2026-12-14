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
#    along with Beam; if not, write to the Free Software Foundation,
#    Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#    or download it from http://www.gnu.org/licenses/gpl.txt
#
# This Python file uses the following encoding: utf-8

import webbrowser
import wx
import wx.html

from bin.beamsettings import beamSettings
from bin.core.about import build_about_html

##################################################
# About DIALOG
##################################################


class _HtmlWindow(wx.html.HtmlWindow):
    def OnLinkClicked(self, link):
        webbrowser.open(link.GetHref())


def ShowAboutDialog(parent):
    dlg = wx.Dialog(parent, title="About Beam", size=(520, 480),
                    style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)

    html = _HtmlWindow(dlg)
    html.SetPage(build_about_html(beamSettings.getString))

    btn = wx.Button(dlg, wx.ID_OK, "Close")
    btn.SetDefault()

    sizer = wx.BoxSizer(wx.VERTICAL)
    sizer.Add(html, 1, wx.EXPAND | wx.ALL, 8)
    sizer.Add(btn, 0, wx.ALIGN_CENTER | wx.BOTTOM, 10)
    dlg.SetSizer(sizer)
    dlg.Layout()

    dlg.ShowModal()
    dlg.Destroy()
