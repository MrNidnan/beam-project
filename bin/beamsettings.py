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
#    Version 1.0
#       - Initial release
#
# This Python file uses the following encoding: utf-8

import json
import platform
import logging
import os
from bin.beamutils import complementDict, getBeamConfigPath, getBeamResourcesPath
from bin.backgroundassets import normalize_background_reference
from bin.beamstrings import BeamStrings
from bin.profilesettings import ProfileSettingsStore
from bin.DMX.dmxmodule import DMXlibrary, Universe
from copy import deepcopy

#
# On start created as global object beamsettings.beamSettings
# stringResources[] must be initialized before
#
class BeamSettings:
    # Font family/weight/style are stored as names ("Bold", "Italic", ...) in
    # beamconfig.json; each UI maps them to toolkit constants (bin/ui/wx/fonts.py).

    def __init__(self):
        # load strings from strings.json
        stringsfilename = os.path.join(getBeamResourcesPath(), 'json', 'strings.json')
        self._beamStrings = BeamStrings(stringsfilename)

        # load dmx device definitions from dmxdevicedefs.json
        dmxdevdefsfilename = os.path.join(getBeamResourcesPath(), 'json', 'dmxdevicedefs.json')
        dmxdevcustfilename = os.path.join(getBeamConfigPath(), 'dmxdevicedefs.json')
        self._dmxDefinitions = DMXlibrary(dmxdevdefsfilename,dmxdevcustfilename)
        self._profileSettings = ProfileSettingsStore(
            self.getString("configfilename"),
            self.getDefaultConfigFilePath,
            self.getBeamConfigFilePath,
            self.loadConfigData,
            self.dumpConfigData,
        )
        self._isDirty = False
        self._suspendDirtyTracking = False
        self._oladIsRunning = 0
        # Settings at the last explicit "Save to profile" (see profilesettings.py).
        self._profileSnapshot = None

    def _markDirty(self):
        if not self._suspendDirtyTracking:
            self._isDirty = True

    def markDirty(self):
        self._markDirty()

    def clearDirty(self):
        self._isDirty = False

    def isDirty(self):
        return self._isDirty

    def getString(self, key):
        return self._beamStrings.getString(key)
    def getDMXdeviceDict(self):
        return self._dmxDefinitions
    def getDMXdeviceList(self):
        return self._dmxDefinitions.getDeviceList()

    def getConfigData(self):
        """The live settings dict (used by bin/core/settings_schema.py)."""
        return self._beamConfigData

    def getModuleNames(self):
        """Media player modules available on this OS."""
        return list(getattr(self, '_moduleNames', []))

    def getSelectedModuleName(self):
        return self._beamConfigData['Module']

    def setSelectedModuleName(self, moduleName):
        self._beamConfigData['Module'] = moduleName
        self._markDirty()

    def getMoods(self):
        return self._beamConfigData['Moods']

    def getArtistBackgrounds(self):
        return self._beamConfigData['ArtistBackgrounds']

    def getArtistBackgroundMappings(self):
        return self.getArtistBackgrounds().get('Mappings', [])

    def getArtistBackgroundsEnabled(self):
        return str(self.getArtistBackgrounds().get('Enabled', 'False')).lower() == 'true'

    def getArtistBackgroundsUseCoverArt(self):
        return str(self.getArtistBackgrounds().get('UseCoverArt', 'False')).lower() == 'true'

    def getDisplayTweaks(self):
        return getattr(self, '_beamConfigData', {}).get('DisplayTweaks', {})

    def _get_display_tweaks_mutable(self):
        if not hasattr(self, '_beamConfigData') or not isinstance(self._beamConfigData, dict):
            self._beamConfigData = {}

        display_tweaks = self._beamConfigData.get('DisplayTweaks')
        if not isinstance(display_tweaks, dict):
            display_tweaks = {}
            self._beamConfigData['DisplayTweaks'] = display_tweaks

        return display_tweaks

    def _normalize_auto_or_int(self, value, minimum=0):
        normalized_value = str(value).strip()
        if normalized_value == '' or normalized_value.lower() == 'auto':
            return 'auto'

        try:
            return max(minimum, int(normalized_value))
        except (TypeError, ValueError):
            return None

    def getBackgroundBitmapCacheLimit(self):
        try:
            return max(1, int(self.getDisplayTweaks().get('BackgroundBitmapCacheLimit', 8)))
        except (TypeError, ValueError):
            return 8

    def setBackgroundBitmapCacheLimit(self, value):
        try:
            normalized_value = max(1, int(value))
        except (TypeError, ValueError):
            return False

        self._get_display_tweaks_mutable()['BackgroundBitmapCacheLimit'] = normalized_value
        self._markDirty()
        return True

    def getCoverArtCornerRadius(self):
        value = self.getDisplayTweaks().get('CoverArtCornerRadius', 'auto')
        if str(value).strip().lower() == 'auto':
            return 'auto'
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return 'auto'

    def setCoverArtCornerRadius(self, value):
        normalized_value = self._normalize_auto_or_int(value, 0)
        if normalized_value is None:
            return False

        self._get_display_tweaks_mutable()['CoverArtCornerRadius'] = normalized_value
        self._markDirty()
        return True

    def getCoverArtFeatherAmount(self):
        value = self.getDisplayTweaks().get('CoverArtFeatherAmount', 'auto')
        if str(value).strip().lower() == 'auto':
            return 'auto'
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return 'auto'

    def setCoverArtFeatherAmount(self, value):
        normalized_value = self._normalize_auto_or_int(value, 0)
        if normalized_value is None:
            return False

        self._get_display_tweaks_mutable()['CoverArtFeatherAmount'] = normalized_value
        self._markDirty()
        return True

    def getCoverArtOutlineEnabled(self):
        return str(self.getDisplayTweaks().get('CoverArtOutlineEnabled', 'True')).lower() == 'true'

    def setCoverArtOutlineEnabled(self, enabled):
        self._get_display_tweaks_mutable()['CoverArtOutlineEnabled'] = 'True' if enabled else 'False'
        self._markDirty()

    def getCoverArtOutlineAlpha(self):
        try:
            alpha = int(self.getDisplayTweaks().get('CoverArtOutlineAlpha', 56))
        except (TypeError, ValueError):
            alpha = 56
        return max(0, min(255, alpha))

    def setCoverArtOutlineAlpha(self, value):
        try:
            normalized_value = max(0, min(255, int(value)))
        except (TypeError, ValueError):
            return False

        self._get_display_tweaks_mutable()['CoverArtOutlineAlpha'] = normalized_value
        self._markDirty()
        return True

    def getCoverArtOutlineWidth(self):
        try:
            return max(1, int(self.getDisplayTweaks().get('CoverArtOutlineWidth', 1)))
        except (TypeError, ValueError):
            return 1

    def setCoverArtOutlineWidth(self, value):
        try:
            normalized_value = max(1, int(value))
        except (TypeError, ValueError):
            return False

        self._get_display_tweaks_mutable()['CoverArtOutlineWidth'] = normalized_value
        self._markDirty()
        return True

    def getPlayedHistory(self):
        played_history = getattr(self, '_beamConfigData', {}).get('PlayedHistory')
        if not isinstance(played_history, dict):
            played_history = {}
            self._beamConfigData['PlayedHistory'] = played_history
        return played_history

    def getPlayedHistoryEnabled(self):
        return str(self.getPlayedHistory().get('Enabled', 'False')).lower() == 'true'

    def setPlayedHistoryEnabled(self, enabled):
        self.getPlayedHistory()['Enabled'] = 'True' if enabled else 'False'
        self._markDirty()

    #
    # Empty folder falls back to the Beam user data folder / history.
    #
    def getPlayedHistoryFolder(self):
        folder = str(self.getPlayedHistory().get('Folder', '')).strip()
        if folder == '':
            folder = os.path.join(getBeamConfigPath(), 'history')
        return folder

    def setPlayedHistoryFolder(self, folder):
        self.getPlayedHistory()['Folder'] = str(folder).strip()
        self._markDirty()

    def getPlayedHistoryTxtEnabled(self):
        return str(self.getPlayedHistory().get('FormatTxt', 'True')).lower() == 'true'

    def setPlayedHistoryTxtEnabled(self, enabled):
        self.getPlayedHistory()['FormatTxt'] = 'True' if enabled else 'False'
        self._markDirty()

    def getPlayedHistoryCsvEnabled(self):
        return str(self.getPlayedHistory().get('FormatCsv', 'True')).lower() == 'true'

    def setPlayedHistoryCsvEnabled(self, enabled):
        self.getPlayedHistory()['FormatCsv'] = 'True' if enabled else 'False'
        self._markDirty()

    def getPlayedHistoryM3u8Enabled(self):
        return str(self.getPlayedHistory().get('FormatM3u8', 'True')).lower() == 'true'

    def setPlayedHistoryM3u8Enabled(self, enabled):
        self.getPlayedHistory()['FormatM3u8'] = 'True' if enabled else 'False'
        self._markDirty()

    def getRules(self):
        return self._beamConfigData['Rules']

    def getMaxTandaLength(self):
        return self._beamConfigData['MaxTandaLength']
    def setMaxTandaLength(self, maxtandalength):
        self._beamConfigData['MaxTandaLength'] = maxtandalength
        self._markDirty()

    def getUpdtime(self):
        return self._beamConfigData['Updtime']
    def setUpdtime(self, updtime):
        self._beamConfigData['Updtime'] = updtime
        self._markDirty()

    def getMoodTransition(self):
        return self._beamConfigData['MoodTransition']
    def setMoodTransition(self, moodTransition):
        self._beamConfigData['MoodTransition'] = moodTransition
        self._markDirty()

    # Transition between two songs that keep the same mood (new key in v1.0.0;
    # missing in older files, which means the default).
    SONG_TRANSITION_FADE_TEXT = 'Fade text'
    SONG_TRANSITION_SAME_AS_MOODS = 'Same as moods'
    SONG_TRANSITION_NONE = 'No transition'
    SONG_TRANSITIONS = (SONG_TRANSITION_FADE_TEXT, SONG_TRANSITION_SAME_AS_MOODS, SONG_TRANSITION_NONE)

    def getSongTransition(self):
        value = self._beamConfigData.get('SongTransition', self.SONG_TRANSITION_FADE_TEXT)
        return value if value in self.SONG_TRANSITIONS else self.SONG_TRANSITION_FADE_TEXT
    def setSongTransition(self, songTransition):
        self._beamConfigData['SongTransition'] = songTransition
        self._markDirty()

    def getMoodTransitionSpeed(self):
        return self._beamConfigData['MoodTransitionSpeed']
    def setMoodTransitionSpeed(self, moodTransition):
        self._beamConfigData['MoodTransitionSpeed'] = moodTransition
        self._markDirty()

    def getLogging(self):
        return self._beamConfigData['Logging']
    def setLogging(self, logging):
        self._beamConfigData['Logging'] = logging
        self._markDirty()

    def getLogPath(self):
        return self._beamConfigData['LogPath']

    def getLogFilePath(self):
        # Single source of truth for the active log file location, shared by the
        # file logging setup (beam.py) and the in-app log viewer so they never
        # drift apart.
        return os.path.join(self.getLogPath(), self.getString("logfilename"))
    def setLogPath(self, logPath):
        self._beamConfigData['LogPath'] = logPath
        self._markDirty()

    def getLogLevel(self):
        return self._beamConfigData['LogLevel']
    def setLogLevel(self, loglevel):
        self._beamConfigData['LogLevel'] = loglevel
        self._markDirty()

    def getShowStatusbar(self):
        return self._beamConfigData['ShowStatusbar']

    def getNetworkService(self):
        return self._beamConfigData['NetworkService']

    def getNetworkServiceEnabled(self):
        return str(self.getNetworkService().get('Enabled', 'False')).lower() == 'true'

    def setNetworkServiceEnabled(self, enabled):
        self.getNetworkService()['Enabled'] = 'True' if enabled else 'False'
        self._markDirty()

    def getNetworkServiceHost(self):
        return str(self.getNetworkService().get('Host', '0.0.0.0'))

    def setNetworkServiceHost(self, host):
        normalized_host = str(host).strip()
        if normalized_host == '':
            normalized_host = '0.0.0.0'
        self.getNetworkService()['Host'] = normalized_host
        self._markDirty()

    def getNetworkServicePort(self):
        return int(self.getNetworkService().get('Port', 8765))

    def setNetworkServicePort(self, port):
        self.getNetworkService()['Port'] = int(port)
        self._markDirty()

    def getNetworkServiceWebRoot(self):
        return self.getNetworkService().get('WebRoot', os.path.join('resources', 'web', 'tablet'))

    def getFoobar2000(self):
        return self._beamConfigData['Foobar2000']

    def getMixxx(self):
        return self._beamConfigData['Mixxx']

    def getTangoQ(self):
        return self._beamConfigData['TangoQ']

    def getVirtualDJ(self):
        return self._beamConfigData['VirtualDJ']

    def getJRiver(self):
        return self._beamConfigData['JRiver']

    def getJRiverTargetZone(self):
        target_zone = str(self.getJRiver().get('TargetZone', '-1')).strip()
        if target_zone == '':
            target_zone = '-1'
        return target_zone

    def getIcecast(self):
        return self._beamConfigData['Icecast']

    def getIcecastPort(self):
        try:
            return max(1, min(65535, int(self.getIcecast().get('Port', 8000))))
        except (TypeError, ValueError):
            return 8000

    def setIcecastPort(self, port):
        try:
            normalized_port = max(1, min(65535, int(port)))
        except (TypeError, ValueError):
            return False

        self.getIcecast()['Port'] = normalized_port
        self._markDirty()
        return True

    def getSMTC(self):
        return self._beamConfigData['SMTC']

    def getSMTCPreferredApp(self):
        return str(self.getSMTC().get('PreferredApp', '')).strip()

    def setSMTCPreferredApp(self, aumid):
        self.getSMTC()['PreferredApp'] = str(aumid).strip()
        self._markDirty()

    def getMixxxDatabasePath(self):
        return str(self.getMixxx().get('DatabasePath', '')).strip()

    def setMixxxDatabasePath(self, database_path):
        self.getMixxx()['DatabasePath'] = str(database_path).strip()
        self._markDirty()

    def getTangoQDatabasePath(self):
        return str(self.getTangoQ().get('DatabasePath', '')).strip()

    def setTangoQDatabasePath(self, database_path):
        self.getTangoQ()['DatabasePath'] = str(database_path).strip()
        self._markDirty()

    def setJRiverTargetZone(self, target_zone):
        normalized_target_zone = str(target_zone).strip()
        if normalized_target_zone == '':
            normalized_target_zone = '-1'
        self.getJRiver()['TargetZone'] = normalized_target_zone
        self._markDirty()

    def getVirtualDJIntegrationMode(self):
        integration_mode = str(self.getVirtualDJ().get('IntegrationMode', 'History File')).strip()
        if integration_mode == '':
            integration_mode = 'History File'
        return integration_mode

    def setVirtualDJIntegrationMode(self, integration_mode):
        normalized_integration_mode = str(integration_mode).strip()
        if normalized_integration_mode == '':
            normalized_integration_mode = 'History File'
        self.getVirtualDJ()['IntegrationMode'] = normalized_integration_mode
        self._markDirty()

    def getVirtualDJHistoryPath(self):
        return str(self.getVirtualDJ().get('HistoryPath', '')).strip()

    def setVirtualDJHistoryPath(self, history_path):
        self.getVirtualDJ()['HistoryPath'] = str(history_path).strip()
        self._markDirty()

    def getVirtualDJRecentTrackWindowSec(self):
        return int(self.getVirtualDJ().get('RecentTrackWindowSec', 300))

    def setVirtualDJRecentTrackWindowSec(self, seconds):
        self.getVirtualDJ()['RecentTrackWindowSec'] = int(seconds)
        self._markDirty()

    def getVirtualDJHistoryDeck(self):
        history_deck = str(self.getVirtualDJ().get('HistoryDeck', 'Deck 1')).strip()
        if history_deck == '':
            history_deck = 'Deck 1'
        return history_deck

    def setVirtualDJHistoryDeck(self, history_deck):
        normalized_history_deck = str(history_deck).strip()
        if normalized_history_deck == '':
            normalized_history_deck = 'Deck 1'
        self.getVirtualDJ()['HistoryDeck'] = normalized_history_deck
        self._markDirty()

    def getVirtualDJHost(self):
        return str(self.getVirtualDJ().get('Host', '127.0.0.1')).strip()

    def setVirtualDJHost(self, host):
        normalized_host = str(host).strip()
        if normalized_host == '':
            normalized_host = '127.0.0.1'
        self.getVirtualDJ()['Host'] = normalized_host
        self._markDirty()

    def getVirtualDJPort(self):
        return int(self.getVirtualDJ().get('Port', 80))

    def setVirtualDJPort(self, port):
        self.getVirtualDJ()['Port'] = int(port)
        self._markDirty()

    def getVirtualDJBearerToken(self):
        return str(self.getVirtualDJ().get('BearerToken', ''))

    def setVirtualDJBearerToken(self, token):
        self.getVirtualDJ()['BearerToken'] = str(token)
        self._markDirty()

    def getVirtualDJQueryMode(self):
        query_mode = str(self.getVirtualDJ().get('QueryMode', 'Master')).strip()
        if query_mode == '':
            query_mode = 'Master'
        return query_mode

    def setVirtualDJQueryMode(self, query_mode):
        normalized_query_mode = str(query_mode).strip()
        if normalized_query_mode == '':
            normalized_query_mode = 'Master'
        self.getVirtualDJ()['QueryMode'] = normalized_query_mode
        self._markDirty()

    def getFoobarBeefwebUrl(self):
        return str(self.getFoobar2000().get('BeefwebUrl', 'http://localhost:8880/api/')).strip()

    def setFoobarBeefwebUrl(self, url):
        normalized_url = str(url).strip()
        if normalized_url == '':
            normalized_url = 'http://localhost:8880/api/'
        self.getFoobar2000()['BeefwebUrl'] = normalized_url
        self._markDirty()

    def getFoobarBeefwebUser(self):
        return str(self.getFoobar2000().get('BeefwebUser', ''))

    def setFoobarBeefwebUser(self, user):
        self.getFoobar2000()['BeefwebUser'] = str(user)
        self._markDirty()

    def getFoobarBeefwebPassword(self):
        return str(self.getFoobar2000().get('BeefwebPassword', ''))

    def setFoobarBeefwebPassword(self, password):
        self.getFoobar2000()['BeefwebPassword'] = str(password)
        self._markDirty()

    def getSelectedU1DMXdeviceName(self):
        return self._getAvailableDMXdeviceName('U1_DMXdevice')

    def setSelectedU1DMXdeviceName(self, deviceName):
        self._beamConfigData['U1_DMXdevice'] = deviceName
        self._markDirty()

    def getSelectedU2DMXdeviceName(self):
        return self._getAvailableDMXdeviceName('U2_DMXdevice')

    def setSelectedU2DMXdeviceName(self, deviceName):
        self._beamConfigData['U2_DMXdevice'] = deviceName
        self._markDirty()

    def _getAvailableDMXdeviceName(self, key):
        name = self._beamConfigData.get(key, 'None')
        return name if name in self._dmxDefinitions.getDictionary() else 'None'

    def _loadDMXuniverse(self, universeKey, legacyDeviceKey):
        fixtureNames = self._beamConfigData.get(universeKey)
        if not isinstance(fixtureNames, list):
            fixtureNames = [self._beamConfigData.get(legacyDeviceKey, 'None')]
            self._beamConfigData[universeKey] = fixtureNames
            self._markDirty()

        universe = Universe()
        for fixtureName in fixtureNames:
            universe.AddFixture(fixtureName, self._dmxDefinitions, allow_missing=True)
        return universe

    def getDMXuniverse1(self):
        return self._loadDMXuniverse('DMXuniverse1', 'U1_DMXdevice')

    def setDMXuniverse1(self, u1):
        self._beamConfigData['DMXuniverse1'] = u1.FixtureNames()
        if len(u1.FixtureNames()) == 0 :
            self.setSelectedU1DMXdeviceName('None')
        else:
            self.setSelectedU1DMXdeviceName(u1.FixtureNames()[0])
        self._markDirty()
    def getDMXuniverse2(self):
        return self._loadDMXuniverse('DMXuniverse2', 'U2_DMXdevice')

    def setDMXuniverse2(self, u2):
        self._beamConfigData['DMXuniverse2'] = u2.FixtureNames()
        if len(u2.FixtureNames()) == 0:
            self.setSelectedU2DMXdeviceName('None')
        else:
            self.setSelectedU2DMXdeviceName(u2.FixtureNames()[0])
        self._markDirty()

    def restoreDefaultDMXlibrary(self):
        self._dmxDefinitions.restoreDefaultLibrary()
        self._Universe1 = self.getDMXuniverse1()
        self._Universe2 = self.getDMXuniverse2()

    def getBeamConfigFilePath(self):
        configfilepath = os.path.join(getBeamConfigPath(), self.getString("configfilename"))

        return configfilepath

    def getProfiles(self):
        return self._profileSettings.getProfiles()

    def getActiveProfileId(self):
        return self._profileSettings.getActiveProfileId()

    def getActiveProfileName(self):
        return self._profileSettings.getActiveProfileName()

    def hasActiveProfileBeenPersisted(self):
        return self._profileSettings.hasActiveProfileBeenPersisted()

    def getDefaultConfigFilePath(self):
        defaultfilepath = os.path.join(getBeamResourcesPath(), 'json', self.getString("configfilename"))

        return defaultfilepath


    def loadConfigData(self, configFileName):
        with open(configFileName, 'r', encoding='utf-8') as configFile:
            return json.load(configFile)


    def dumpConfigData(self, configFileName, configData):

        beamconfigpath = getBeamConfigPath()
        if not os.path.isdir(beamconfigpath):
            logging.warning("BeamSettings.dumpConfigData(): '" + beamconfigpath + "' does not exist, creating it.")
            os.mkdir(beamconfigpath)

        if not os.path.isfile(configFileName):
            # if the file does not exist use default from beam home
            logging.info("BeamSettings.dumpConfigData(): configfile does not exist '" + configFileName + "'")

        with open(configFileName, 'w', encoding='utf-8') as configFile:
            json.dump(configData, configFile, indent=2, ensure_ascii=False)

        return

    def dumpConfig(self):
        self.saveActiveProfile()
        logging.info("BeamSettings.dumpConfig(): saved active profile '%s'", self.getActiveProfileId())

        return

    def loadProfiles(self):
        beamConfigData, defaultConfigData = self._profileSettings.loadProfiles()
        self.__setConfigData(beamConfigData, defaultConfigData)
        self._loadProfileSnapshot()

        return

    def saveProfiles(self):
        self._profileSettings.saveProfiles()

    def saveActiveProfile(self):
        self._profileSettings.saveActiveProfile(self._beamConfigData)
        self.clearDirty()

    def saveActiveProfileAs(self, profileId):
        self._profileSettings.saveActiveProfileAs(profileId, self._beamConfigData)
        self.clearDirty()

    def switchProfile(self, profileId):
        if self.isDirty():
            self.saveActiveProfile()

        beamConfigData, defaultConfigData = self._profileSettings.switchProfile(profileId)
        if beamConfigData is None:
            return
        self.__setConfigData(beamConfigData, defaultConfigData)
        self._loadProfileSnapshot()

    def createProfile(self, name, source='current'):
        profile, configData, defaultConfigData = self._profileSettings.createProfile(name, self._beamConfigData, source)
        self.__setConfigData(configData, defaultConfigData)
        # A new profile starts saved: its snapshot is what it was created from.
        self._profileSnapshot = deepcopy(self._beamConfigData)
        self._profileSettings.saveProfileSnapshot(profile['Id'], self._profileSnapshot)
        return deepcopy(profile)

    def duplicateProfile(self, profileId, newName):
        # Duplicating the active profile snapshots the current in-memory
        # settings (including unsaved changes); any other profile is copied
        # from its persisted file. The duplicate never becomes active.
        configData = self._beamConfigData if profileId == self.getActiveProfileId() else None
        return self._profileSettings.duplicateProfile(profileId, newName, configData)

    def renameProfile(self, profileId, newName):
        self._profileSettings.renameProfile(profileId, newName)

    def deleteProfile(self, profileId):
        beamConfigData, defaultConfigData = self._profileSettings.deleteProfile(profileId)
        if beamConfigData is not None:
            self.__setConfigData(beamConfigData, defaultConfigData)
            self._loadProfileSnapshot()

    ###########################################################
    # Profile snapshots: "Save to profile" / "Revert to profile"
    ###########################################################
    def _loadProfileSnapshot(self):
        # Without a saved snapshot the profile as loaded is the baseline.
        snapshot = self._profileSettings.loadProfileSnapshot(self.getActiveProfileId())
        self._profileSnapshot = snapshot if snapshot is not None else deepcopy(self._beamConfigData)

    def hasChangesSinceProfileSave(self):
        if self._profileSnapshot is None:
            return False
        return self._profileSnapshot != self._beamConfigData

    def saveToProfile(self):
        """Save the current settings as the active profile's snapshot."""
        self.saveActiveProfile()
        self._profileSnapshot = deepcopy(self._beamConfigData)
        self._profileSettings.saveProfileSnapshot(self.getActiveProfileId(), self._profileSnapshot)

    def revertToProfile(self):
        """Go back to the last saved snapshot. Returns False if there is none."""
        if self._profileSnapshot is None:
            return False
        defaultConfigData = self.loadConfigData(self.getDefaultConfigFilePath())
        self.__setConfigData(deepcopy(self._profileSnapshot), defaultConfigData)
        # Loading normalises the data; compare against what is loaded now.
        self._profileSnapshot = deepcopy(self._beamConfigData)
        self.markDirty()
        return True

    def _migrate_background_reference_value(self, background_value, context):
        normalized_value = '' if background_value is None else str(background_value).strip()
        if normalized_value == '':
            return normalized_value

        try:
            migrated_value = normalize_background_reference(normalized_value)
        except ValueError:
            logging.warning(
                "BeamSettings: could not normalize %s background reference '%s'",
                context,
                background_value,
            )
            return background_value

        if migrated_value != background_value:
            logging.info(
                "BeamSettings: normalized %s background reference '%s' -> '%s'",
                context,
                background_value,
                migrated_value,
            )
            return migrated_value

        if (
            not normalized_value.startswith('asset:')
            and not normalized_value.lower().startswith('resources/')
            and not os.path.isabs(normalized_value)
        ):
            logging.warning(
                "BeamSettings: keeping legacy relative %s background reference '%s' unchanged",
                context,
                background_value,
            )

        return background_value

    def _ensure_artist_background_defaults(self, defaultConfigData):
        default_artist_backgrounds = defaultConfigData.get('ArtistBackgrounds')
        if default_artist_backgrounds is None:
            return

        artist_backgrounds = self._beamConfigData.get('ArtistBackgrounds')
        if artist_backgrounds is None:
            self._beamConfigData['ArtistBackgrounds'] = deepcopy(default_artist_backgrounds)
            return

        complementDict(default_artist_backgrounds, artist_backgrounds)

    def _migrate_title_text_flow_in_memory(self):
        for mood_index, mood in enumerate(self._beamConfigData.get('Moods', [])):
            for display_index, display_item in enumerate(mood.get('Display', [])):
                field_name = str(display_item.get('Field', '')).strip()
                text_flow = str(display_item.get('TextFlow', 'Cut')).strip()
                if field_name != '%Title' or text_flow != 'Cut':
                    continue

                display_item['TextFlow'] = 'Wrap'
                logging.info(
                    "BeamSettings: migrated mood[%s] display[%s] title TextFlow from Cut to Wrap",
                    mood_index,
                    display_index,
                )

    def _migrate_display_item_fitting_defaults_in_memory(self):
        for mood_index, mood in enumerate(self._beamConfigData.get('Moods', [])):
            for display_index, display_item in enumerate(mood.get('Display', [])):
                field_name = str(display_item.get('Field', '')).strip()
                alignment = str(display_item.get('Alignment', '')).strip()
                text_flow = str(display_item.get('TextFlow', 'Cut')).strip()
                if (field_name != '%Title' or alignment != 'Center'
                        or text_flow != 'Wrap' or 'MaxLines' in display_item):
                    continue

                display_item['MaxLines'] = 2
                logging.info(
                    "BeamSettings: migrated mood[%s] display[%s] title MaxLines to 2",
                    mood_index,
                    display_index,
                )

    def _migrate_background_config_in_memory(self, defaultConfigData):
        for mood_index, mood in enumerate(self._beamConfigData.get('Moods', [])):
            mood['Background'] = self._migrate_background_reference_value(
                mood.get('Background', ''),
                'mood[%s]' % mood_index,
            )

        self._ensure_artist_background_defaults(defaultConfigData)

        for mapping_index, mapping in enumerate(self.getArtistBackgroundMappings()):
            mapping['Background'] = self._migrate_background_reference_value(
                mapping.get('Background', ''),
                'artist mapping[%s]' % mapping_index,
            )

        self._migrate_title_text_flow_in_memory()
        self._migrate_display_item_fitting_defaults_in_memory()


    #
    # Initializes protected variables by copying from ConfigData or DefaultConfigData
    #
    def __setConfigData(self, beamConfigData, defaultConfigData):
        self._suspendDirtyTracking = True
        try:
            self._beamConfigData = deepcopy(beamConfigData)
            # Copy new properties and dicts from defaults without overwriting user lists.
            complementDict(defaultConfigData, self._beamConfigData)

            # take module names always from default config
            self._beamConfigData['AllModules'] = deepcopy(defaultConfigData['AllModules'])
            self._beamConfigData['DMX'] = deepcopy(defaultConfigData['DMX'])

            # add new properties from default mood to all moods
            defMood = defaultConfigData['Moods'][0]
            for idx in range(0, len(beamConfigData['Moods'])):
                idxMood = self._beamConfigData['Moods'][idx]
                complementDict(defMood, idxMood)

            self._migrate_background_config_in_memory(defaultConfigData)

            has_trim_title_rule = False
            for rule in self._beamConfigData['Rules']:
                if rule.get('Type') == 'Trim () in Title':
                    rule['Type'] = 'Cut / Trim'
                if rule.get('Type') == 'Cut / Trim':
                    has_trim_title_rule = True
                    if 'Field1' not in rule:
                        rule['Field1'] = '%Title'
                    if 'Field2' not in rule or str(rule.get('Field2', '')).strip() == '':
                        rule['Field2'] = '('

            if not has_trim_title_rule:
                self._beamConfigData['Rules'].append({
                    'Active': 'no',
                    'Field1': '%Title',
                    'Field2': '(',
                    'Type': 'Cut / Trim',
                })

            # Set OS-specific variables
            if platform.system() == 'Linux' or platform.system() == 'Darwin' :
                osIdx = 2
                if platform.system() == 'Linux': osIdx = 0
                osModuleNames = self._beamConfigData['AllModules'][osIdx]['Modules']
                osU1DMXdeviceName = self.getDMXdeviceList()
                osU2DMXdeviceName = self.getDMXdeviceList()
                self._preferencesSize = (500, 500)
                self._moodSize = (480,800)
            if platform.system() == 'Windows':
                osModuleNames = self._beamConfigData['AllModules'][1]['Modules']
                osU1DMXdeviceName = self._beamConfigData['DMX'][1]['U1_Device']
                osU2DMXdeviceName = self._beamConfigData['DMX'][1]['U2_Device']
                self._preferencesSize = (500, 500)
                self._moodSize = (420,800)

            self._moduleNames = osModuleNames
            self._U1DMXdeviceName = osU1DMXdeviceName
            self._U2DMXdeviceName = osU2DMXdeviceName
            self._Universe1 = self.getDMXuniverse1()
            self._Universe2 = self.getDMXuniverse2()

            selected_module_name = self.getSelectedModuleName()
            if selected_module_name not in self._moduleNames:
                if str(selected_module_name).strip() != '':
                    logging.warning("BeamSettings.__setConfigData(): selected module '" + selected_module_name + "' does not exist")
                self.setSelectedModuleName(self._moduleNames[0])

            if self.getSelectedU1DMXdeviceName() not in self._U1DMXdeviceName:
                logging.warning(
                    "BeamSettings.__setConfigData(): selected DMX device '" + self.getSelectedU1DMXdeviceName() + "' does not exist")
                self.setSelectedU1DMXdeviceName(self._U1DMXdeviceName[0])

            if self.getSelectedU2DMXdeviceName() not in self._U2DMXdeviceName:
                logging.warning(
                    "BeamSettings.__setConfigData(): selected DMX device '" + self.getSelectedU2DMXdeviceName() + "' does not exist")
                self.setSelectedU2DMXdeviceName(self._U2DMXdeviceName[0])

            logPath = self.getLogPath()
            if logPath == '':
                self.setLogPath(getBeamConfigPath())
            elif not os.path.isdir(logPath) and not os.path.isdir(os.path.dirname(os.path.normpath(logPath))):
                # A config copied from another machine or user account can carry
                # an absolute LogPath (e.g. C:\Users\<other>\.beam) that cannot be
                # created here; fall back to the default instead of stdout-only.
                logging.warning("BeamSettings.__setConfigData(): log path '" + logPath
                                + "' is unusable on this machine, using '" + getBeamConfigPath() + "'")
                self.setLogPath(getBeamConfigPath())
            self._oladIsRunning = 0
        finally:
            self._suspendDirtyTracking = False

        self.clearDirty()
        return


    def loadConfig(self):
        self.loadProfiles()

        return


#
# On start created as global object
# initialized on first import in beam.py
# and __init__  initializes protected stringResource variables
beamSettings = BeamSettings()
