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

import wx
import logging
import wx.grid as gridlib

#
# Mood layout edit window
#

class EditDMXdeviceDialog(wx.Dialog):
    def __init__(self, dmxcontrolsPanel, RowSelected, DevName, PaletteSize, mode, beamSettings):
        super().__init__(dmxcontrolsPanel, title=mode,
                         style=wx.DEFAULT_DIALOG_STYLE | wx.STAY_ON_TOP | wx.RESIZE_BORDER)
        self.beamSettings = beamSettings

        # DMXdevicePanel
        self.dmxcontrolsPanel = dmxcontrolsPanel

        self.invalidCells = set()
        self.RowSelected = RowSelected
        self.mode = mode
        self.DevName = DevName
        self.PaletteSize = PaletteSize
        self.EditDMXdevice = {}
        # self.DMXdictionary = beamSettings.getDMXdeviceDict()

        # Define choices
        self.paletteRowLabels = ["None","Red","Green","Blue","White","Amber","Purple","Daylight",
                                  "Black","Sound1","Sound2","Auto0","Auto1","Auto2","Strobe"]
        self.paletteMaxChannels = int(self.PaletteSize)

        #
        # # Create a new default setting

        # Get item
        # self.EditDevice = deepcopy(beamSettings.getMoods()[0])
        self.EditDMXdevice["Name"] = self.DevName
        self.EditDMXdevice["PaletteSize"] = self.PaletteSize

        self.vbox = wx.BoxSizer(wx.VERTICAL)
        self.hbox = wx.BoxSizer(wx.HORIZONTAL)
        font = wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)

        # Save/Cancel-buttons
        self.OkButton = wx.Button(self, label="Save")
        self.button_cancel = wx.Button(self, id=wx.ID_CANCEL)
        self.OkButton.Bind(wx.EVT_BUTTON, self.OnOk)
        self.button_cancel.Bind(wx.EVT_BUTTON, self.onCancel)
        self.hbox.Add(self.OkButton, flag=wx.LEFT | wx.BOTTOM | wx.TOP , border=10)
        self.hbox.Add(self.button_cancel, flag=wx.LEFT | wx.BOTTOM | wx.TOP | wx.RIGHT, border=10)

        # Description Settings
        PropertiesText = wx.StaticText(self, -1, "Properties")
        PropertiesText.SetFont(font)
        self.vbox.Add(PropertiesText, flag=wx.LEFT | wx.TOP | wx.BOTTOM, border=10)

        # Add settings

        DeviceNameLabel = wx.StaticText(self, label="Name")
        self.DeviceNameField = wx.TextCtrl(self, value=self.EditDMXdevice['Name'], size=(200, -1))
        self.vbox.Add(DeviceNameLabel, flag=wx.ALL | wx.EXPAND, border=10 )
        self.vbox.Add(self.DeviceNameField, flag=wx.ALL | wx.EXPAND, border=10)

        PaletteGridLabel = wx.StaticText(self, label="Palette")
        self.vbox.Add(PaletteGridLabel, flag=wx.ALL | wx.EXPAND, border=10 )

        self.paletteGrid = self.CreatePaletteGrid()
        self.vbox.Add(self.paletteGrid, 1, flag=wx.EXPAND | wx.ALL, border=10)
        self.vbox.Add(self.hbox, flag=wx.ALIGN_RIGHT)

        self.SetSizer(self.vbox)
        self.Fit()
        # Never open larger than the screen; the grid scrolls only if it must.
        displayIndex = wx.Display.GetFromWindow(dmxcontrolsPanel)
        if displayIndex != wx.NOT_FOUND:
            area = wx.Display(displayIndex).GetClientArea()
            size = self.GetSize()
            if size.width > area.width or size.height > area.height:
                self.paletteGrid.SetMinSize((-1, -1))
                self.SetSize((min(size.width, area.width), min(size.height, area.height)))
        self.CentreOnParent()

    # Crates fields and sets values
    #
    def CreatePaletteGrid(self):

        # Create the fields

        #elf.DeviceNameField = wx.TextCtrl(self.panel, value=self.EditDevice['Name'], size=(120, -1))
        #paletteGrid = wx.FlexGridSizer(15, 3, 5, 5)
        paletteGrid = gridlib.Grid(self)
        paletteGrid.CreateGrid(len(self.paletteRowLabels), self.paletteMaxChannels,1)
        paletteGrid.SetDefaultCellAlignment(wx.ALIGN_RIGHT, wx.ALIGN_CENTRE)

        for x in self.paletteRowLabels:
            paletteGrid.SetRowLabelValue(self.paletteRowLabels.index(x),x)
        for i in range(self.paletteMaxChannels):
            paletteGrid.SetColLabelValue(i,str(i+1))

        #  fill the values
        if self.mode == "Add":
            for x in self.paletteRowLabels:
                for i in range(self.paletteMaxChannels):
                    paletteGrid.SetCellValue(self.paletteRowLabels.index(x), i, "0")
        else:
            palette = self.beamSettings.getDMXdeviceDict().getDMXdeviceDict(self.DevName)["Palette"]
            for row, name in enumerate(self.paletteRowLabels):
                for col in range(self.paletteMaxChannels):
                    paletteGrid.SetCellValue(row, col, str(palette[name][col]))

        #paletteGrid.SetCellValue(0, 0, str(self.mode))
        paletteGrid.Bind(gridlib.EVT_GRID_CELL_CHANGED, self.OnCellChange)
        paletteGrid.AutoSizeColumns()
        channelWidth = paletteGrid.GetTextExtent("255").width + paletteGrid.FromDIP(12)
        for col in range(self.paletteMaxChannels):
            paletteGrid.SetColSize(col, max(channelWidth, paletteGrid.GetColSize(col)))
        paletteGrid.AutoSizeRows()
        # wx.grid's best size is unreliable on GTK (it ignores label sizes and
        # theme padding), so the dialog was fitted smaller than the grid and
        # scrollbars appeared. Size the grid to its full content explicitly.
        slack = paletteGrid.FromDIP(4) + wx.SystemSettings.GetMetric(wx.SYS_VSCROLL_X, paletteGrid)
        gridWidth = paletteGrid.GetRowLabelSize() + sum(
            paletteGrid.GetColSize(col) for col in range(paletteGrid.GetNumberCols()))
        gridHeight = paletteGrid.GetColLabelSize() + sum(
            paletteGrid.GetRowSize(row) for row in range(paletteGrid.GetNumberRows()))
        paletteGrid.SetMinSize((gridWidth + slack, gridHeight + slack))
        paletteGrid.InvalidateBestSize()
        return paletteGrid

    def OnCellChange(self, evt):
        cell = (evt.GetRow(), evt.GetCol())
        try:
            valid = 0 <= int(self.paletteGrid.GetCellValue(*cell)) <= 255
        except ValueError:
            valid = False

        if valid:
            self.invalidCells.discard(cell)
            colour = self.paletteGrid.GetDefaultCellTextColour()
        else:
            self.invalidCells.add(cell)
            colour = wx.RED
        self.paletteGrid.SetCellTextColour(*cell, colour)
        self.OkButton.Enable(not self.invalidCells)
    #
    # Save device
    #
    def OnOk(self, evt):
        self.paletteGrid.DisableCellEditControl()
        if self.invalidCells:
            return

        # get settings
        newname = self.DeviceNameField.GetValue()
        # check if it won't overwrite existing device definitions
        logging.debug("... Saving Device: " + str(newname))
        palette = {"Palette":{}}
        for x in self.paletteRowLabels:
            colour = []
            for i in range(self.paletteMaxChannels):
                numval = self.paletteGrid.GetCellValue(self.paletteRowLabels.index(x),i)
                # logging.debug("... numval: " + str(numval))
                colour.append(numval)

            logging.debug("... colour: " + x + " = " + str(colour))
            palette["Palette"][x] = colour

        logging.debug("... palette: " + x + " = " + str(palette))
        logging.debug("... current dictionary: " + str(self.beamSettings.getDMXdeviceDict().getDictionary()))
        self.beamSettings.getDMXdeviceDict().addDeviceToLibrary(newname, palette)
        # logging.debug("... modified dictionary: " + str(beamSettings.getDMXdeviceDict().getDictionary()))
        # logging.debug("... modified dictionary: " + str(beamSettings.getDMXdeviceList()))
        self.EndModal(wx.ID_OK)

        #self.Destroy()

    def onCancel(self, event):
        self.EndModal(wx.ID_CANCEL)

