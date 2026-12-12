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
# An Mpris2 angepasst von Dominik und Peter Wenger 27.11.18

import logging

# this will only get called by Linux modules
# and dbus is only be available on Linux. dbus-python is optional: without it
# importing still works (bin/nowplayingdata.py loads every Linux player module
# at startup) and each call raises, which the player modules already treat as
# "PlayerNotRunning". MPRIS (bin/modules/lin/mprismodule.py) uses dbus-next.
try:
    import dbus
except ImportError:
    dbus = None


def _require_dbus():
    if dbus is None:
        raise RuntimeError('dbus-python is not installed')


def getDbusSession(serviceStr, objectStr, ownerStr = None):
    _require_dbus()
    sessBus = dbus.SessionBus()
    if ownerStr:
        sessBus.name_has_owner(ownerStr)
    dbusSess = sessBus.get_object(serviceStr, objectStr)
    # player = bus.get_object('org.mpris.MediaPlayer2.clementine', '/org/mpris/MediaPlayer2')

    return dbusSess


def getDbusPlayerValue(dbusSess, propertyStr, interfaceStr='org.freedesktop.DBus.Properties'):
    objectStr = 'org.mpris.MediaPlayer2.Player'
    dbusPropVal = dbusSess.Get(objectStr, propertyStr, dbus_interface=interfaceStr)
    # StatusString = player.Get('org.mpris.MediaPlayer2.Player', 'PlaybackStatus', dbus_interface='org.freedesktop.DBus.Properties')
    return dbusPropVal


def getDbusInterface(dbusObj, interfaceStr):
    _require_dbus()
    dbusInterface = dbus.Interface(dbusObj, interfaceStr)
    return dbusInterface


def getDbusSessionStatus(serviceStr):
    try:
        dbusSess = getDbusSession(serviceStr, "/org/mpris/MediaPlayer2")
        playbackStatus = getDbusPlayerValue(dbusSess, 'PlaybackStatus')
    except Exception as e:
        logging.debug(e)
        dbusSess = None
        playbackStatus = 'PlayerNotRunning'

    return dbusSess, playbackStatus