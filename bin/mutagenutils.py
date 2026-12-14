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
from collections import namedtuple

from bin.songclass import SongObject
from mutagen import File
from mutagen.apev2 import APEv2
from mutagen.flac import FLAC
from mutagen.id3 import ID3
from mutagen.id3 import PictureType
from mutagen.mp4 import MP4
from mutagen.mp4 import MP4Cover


###############################################################
#
# Building from URL with mutagen
#
###############################################################

def readSongObject(filePath):
    logging.debug("readSongObject(" + filePath + ")")
    songObject = SongObject()

    audio = File(filePath, easy=True)
    audioRaw = File(filePath, easy=False)

    if audio == {} or audioRaw == {}:
        songObject.ModuleMessage = "Error reading file", filePath
        raise NameError("Error reading file", filePath)

    # for key in audio:
    #    attr = audio[key][0]
    #    logging.debug(key)
    #    logging.debug(attr)

    if "artist" in audio:
        # MP3/ID3v2, MP4, FLAC
        songObject.Artist = audio["artist"][0]
    else:
        # AIF
        if "TPE1" in audio:
            songObject.Artist = audio["TPE1"][0]
        else: # WMA/ASF
            if "Author" in audio:
                # WMA/ASF
                songObject.Artist = audio["Author"][0].value

    if "album" in audio:
        songObject.Album = audio["album"][0]
    else:
        if "TALB" in audio:
            songObject.Album = audio["TALB"][0]
        else:
            if "WM/AlbumTitle" in audio:
                songObject.Album = audio["WM/AlbumTitle"][0].value

    if "title" in audio:
        songObject.Title = audio["title"][0]
    else:
        if "TIT2" in audio:
            songObject.Title = audio["TIT2"][0]
        else:
            if "Title" in audio:
                songObject.Title = audio["Title"][0].value

    if "genre" in audio:
        songObject.Genre = audio["genre"][0]
    else:
        if "TCON" in audio:
            songObject.Genre = audio["TCON"][0]
        else:
            if "WM/Genre" in audio:
                songObject.Genre = audio["WM/Genre"][0].value

    if "comment" in audio:
        songObject.Comment = audio["comment"][0]
    else:
        if "COMM::eng" in audioRaw:
            songObject.Comment = audioRaw["COMM::eng"][0]
        else:
            if 'Description' in audioRaw:
                songObject.Comment = audioRaw["Description"][0].value

    if "composer" in audio:
        songObject.Composer = audio["composer"][0]
    else:
        if "TCOM" in audio:
            songObject.Composer = audio["TCOM"][0]
        else:
            if "WM/Composer" in audio:
                songObject.Composer = audio["WM/Composer"][0].value

    # ??? year
    if "date" in audio:
        songObject.Year = audio["date"][0]
    else:
        if "TDRC" in audio:
            songObject.Year = audio["TDRC"][0]
        else:
            if "WM/Year" in audio:
                songObject.Year = audio["WM/Year"][0].value

    if "albumartist" in audio:
        songObject.AlbumArtist = audio["albumartist"][0]
    else:
        if "TPE2" in audio:
            songObject.AlbumArtist = audio["TPE2"][0]
        else:
            if "WM/AlbumArtist" in audio:
                songObject.AlbumArtist = audio["WM/AlbumArtist"][0].value

    if "performer" in audio:
        songObject.Performer = audio["performer"][0]

    songObject.FilePath = filePath

    return songObject


########################################################
# DRAW TEXT & CoverArt
########################################################
def getPreferredId3ApicTag(id3Frame):
    apicTags = id3Frame.getall("APIC")
    if not apicTags:
        apicTag = id3Frame.get("APIC:")
        if apicTag:
            return apicTag
        return None

    for apicTag in apicTags:
        if apicTag.type == PictureType.COVER_FRONT and apicTag.data:
            return apicTag

    for apicTag in apicTags:
        if apicTag.data:
            return apicTag

    return None


_DIRECT_IMAGE_MIME = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.bmp': 'image/bmp',
    '.gif': 'image/gif',
}


def readCoverArtData(filePath):
    if not filePath:
        return None, None

    # If FilePath is itself an image file (e.g. an SMTC thumbnail written to a
    # temp .png/.jpg/.bmp), read it directly with the mime its extension implies
    # rather than trying to parse it as an audio container.
    direct_mime = _DIRECT_IMAGE_MIME.get(os.path.splitext(filePath)[1].lower())
    if direct_mime is not None and os.path.isfile(filePath):
        try:
            with open(filePath, 'rb') as handle:
                return handle.read(), direct_mime
        except Exception:
            pass

    try:
        id3Frame = ID3(filePath)
        apicTag = getPreferredId3ApicTag(id3Frame)
        data = apicTag.data if apicTag else None
        if data:
            return data, apicTag.mime
    except Exception:
        pass

    try:
        mp4Frame = MP4(filePath)
        tags = mp4Frame.tags or {}
        covr = tags.get('covr', [None])[0]
        if covr:
            if covr.imageformat == MP4Cover.FORMAT_JPEG:
                return bytes(covr), 'image/jpeg'
            if covr.imageformat == MP4Cover.FORMAT_PNG:
                return bytes(covr), 'image/png'
            logging.warning("Unkown MP4Cover.FORMAT: " + str(covr.imageformat))
            return bytes(covr), 'application/octet-stream'
    except Exception:
        pass

    try:
        flac = FLAC(filePath)
        pict = flac.pictures[0]
        if pict is not None and pict.data:
            return pict.data, pict.mime
    except Exception:
        pass

    try:
        apeFrame = APEv2(filePath)
        logging.debug("APEv2 not implemented yet")
        logging.debug(apeFrame.pprint())
    except Exception:
        pass

    pathFileName, fileExt = os.path.splitext(filePath)
    imagePath = pathFileName + ".jpg"
    if os.path.isfile(imagePath):
        try:
            with open(imagePath, 'rb') as handle:
                return handle.read(), 'image/jpeg'
        except Exception:
            pass

    try:
        fileDir, fileName = os.path.split(filePath)
        for fileName in os.listdir(fileDir):
            if fileName.endswith(".jpg"):
                imagePath = os.path.join(fileDir, fileName)
                if os.path.isfile(imagePath):
                    with open(imagePath, 'rb') as handle:
                        return handle.read(), 'image/jpeg'
    except Exception:
        pass

    return None, None


# Encoded cover-art image as found in the file (or a sibling .jpg). The UI
# decodes it (bin/ui/wx/images.py) so this module stays toolkit-free. A new
# object is created per read, so UIs can cache decoded images by identity.
CoverArt = namedtuple('CoverArt', ['data', 'mime', 'source_path'])


def readCoverArt(filePath):
    logging.debug("readCoverArt(" + str(filePath) + ")")
    try:
        data, mime_type = readCoverArtData(filePath)
    except Exception:
        return None
    if not data:
        return None
    return CoverArt(bytes(data), mime_type or 'image/jpeg', filePath)
