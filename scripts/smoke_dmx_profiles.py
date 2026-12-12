#!/usr/bin/env python

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bin import beamsettings, profilesettings


def main():
    with TemporaryDirectory() as config_path, patch.object(
        beamsettings, 'getBeamConfigPath', return_value=config_path
    ), patch.multiple(
        profilesettings, getBeamConfigPath=lambda: config_path, getUserHomePath=lambda: config_path
    ):
        settings = beamsettings.BeamSettings()
        legacy = settings.loadConfigData(settings.getDefaultConfigFilePath())
        legacy['U2_DMXdevice'] = 'Missing legacy fixture'
        settings.dumpConfigData(settings.getBeamConfigFilePath(), legacy)
        settings.loadProfiles()
        assert settings._Universe2.FixtureNames() == ['Missing legacy fixture']
        assert settings._Universe2.FixturePatterns() == []
        library = settings.getDMXdeviceDict()
        builtin = 'Generic: BasicRGB'
        custom = 'Custom: RGB'
        library.addDeviceToLibrary(custom, library.getDMXdeviceDict(builtin))

        profile = settings.createProfile('Custom lights')
        universe1 = settings.getDMXuniverse1()
        universe1.DelFixture(0)
        universe1.AddFixture(custom, library)
        universe1.AddFixture(builtin, library)
        settings.setDMXuniverse1(universe1)
        universe2 = settings.getDMXuniverse2()
        universe2.DelFixture(0)
        universe2.AddFixture(builtin, library)
        settings.setDMXuniverse2(universe2)
        settings.saveActiveProfile()
        assert universe1.FixtureAddresses() == ['1', '4']

        settings.restoreDefaultDMXlibrary()
        assert custom not in settings.getDMXdeviceList()
        assert settings._Universe1.FixturePatterns() == []
        assert settings._Universe2.FixturePatterns() == [0, 0, 0]

        restarted = beamsettings.BeamSettings()
        restarted.loadProfiles()
        restarted.switchProfile('default')
        restarted.switchProfile(profile['Id'])
        assert restarted.getSelectedU1DMXdeviceName() == 'None'
        assert restarted._Universe1.FixtureNames() == [custom, builtin]
        assert restarted._Universe1.FixtureAddresses() == ['?', '?']
        assert restarted._Universe1.FixturePatterns() == []
        assert restarted._Universe2.FixturePatterns() == [0, 0, 0]

        restarted._Universe1.DelFixture(0)
        restarted.setDMXuniverse1(restarted._Universe1)
        assert restarted._Universe1.FixtureAddresses() == ['1']
        assert restarted._Universe1.FixturePatterns() == [0, 0, 0]

    print('DMX profile smoke test passed')


if __name__ == '__main__':
    main()
