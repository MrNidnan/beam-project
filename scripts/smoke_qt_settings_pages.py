#!/usr/bin/env python
#
# Headless checks for the Phase 6 Qt settings pages (docs/QT_MIGRATION_PLAN.md),
# on the offscreen platform with wx blocked:
#
#   core     rules, moods, layout drag geometry, DMX palettes, Now Playing
#            choices, profile snapshots (save / revert / changes dot)
#   Player   Test connection, Now Playing source dropdown, Mixxx default hint
#   Profiles create, rename, switch, save to profile, revert, delete
#   Rules    add, type switch, edit, check box, drag reorder, delete,
#            Try on current song
#   Moods    transition, add/delete/reorder (Default stays first), condition,
#            text items (add, template + Hide when, font default, delete),
#            selecting and dragging a text on the preview, DMX colours
#   Artist   global switches, add/edit/reorder/delete mappings
#   DMX      fixtures, colours, palette table (0-255), device add/edit/delete
#
# Parity is behavioural: every edit is checked against the JSON the wx
# editors write for the same edit. Reloading a page never writes anything.

import json
import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The checks print ✓/✗; a Windows console (cp1252) cannot encode them.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, 'reconfigure'):
        _stream.reconfigure(encoding='utf-8', errors='replace')


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print('ok - ' + message)


def pump(app, ms=50):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_for(app, condition, timeout=10.0):
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        pump(app, 50)
    return condition()


def user_choose(combo, text):
    index = combo.findText(text)
    assert index >= 0, text
    combo.setCurrentIndex(index)
    combo.activated.emit(index)


def user_type(edit, text):
    edit.setText(text)
    edit.textEdited.emit(text)


###############################################################################
# Core (no widgets)
###############################################################################
def check_core_rules():
    from bin.core import rules
    from bin.songclass import SongObject

    check(rules.new_rule() == {'Type': 'Copy', 'Field1': '%Comment', 'Field2': '%Singer', 'Active': 'yes'},
          'a new rule is the wx default')
    cortina = rules.change_type(rules.new_rule(), 'Cortina')
    check(cortina == {'Type': 'Cortina', 'Active': 'yes', 'Field1': '%Comment', 'Field2': 'is', 'Field3': ''},
          'switching type keeps the input tag and fills the type defaults')
    check(rules.describe({'Type': 'Cortina', 'Field1': '%Genre', 'Field2': 'is', 'Field3': 'Cortina'})
          == "It's a Cortina when: %Genre is Cortina", 'rules read as the wx sentences')
    check(rules.describe({'Type': 'Replace', 'Field1': '%Artist', 'Field2': 'Señor', 'Field3': 'Sarli'})
          == 'Replace %Artist containing Sarli with Señor', 'Replace sentence names search, then replacement')
    check(rules.normalized({'Type': 'Cut / Trim', 'Field1': '%Title', 'Field2': '  ', 'Field3': 'x', 'Active': 'no'})
          == {'Type': 'Cut / Trim', 'Field1': '%Title', 'Field2': '(', 'Active': 'no'},
          'normalising drops keys the type does not use; an empty trim symbol is (')
    check(rules.validate({'Type': 'Parse', 'Field1': '%Title', 'Field2': '', 'Field3': '%Artist', 'Field4': '%Title'}),
          'a Parse rule without a separator is reported')

    song = SongObject(p_artist='', p_title='Juan Darienzo - La cumparsita (1951)', p_genre='Tango')
    before, after = rules.try_rules(song, [
        {'Type': 'Parse', 'Field1': '%Title', 'Field2': ' - ', 'Field3': '%Artist', 'Field4': '%Title',
         'Active': 'yes'},
        {'Type': 'Cut / Trim', 'Field1': '%Title', 'Field2': '(', 'Active': 'yes'},
        {'Type': 'Ignore', 'Field1': '%Genre', 'Field2': 'is', 'Field3': 'Tango', 'Active': 'no'},
    ])
    check(before['Title'] == 'Juan Darienzo - La cumparsita (1951)' and after['Artist'] == 'Juan Darienzo'
          and after['Title'] == 'La cumparsita', 'Try on current song runs the real rule code')
    check(after['IgnoreSong'] == 'no' and song.Title.startswith('Juan'),
          'inactive rules are skipped and the song itself is untouched')


def check_core_moods_and_layout():
    from bin.core import moods
    from bin.core.layout_edit import dragged_position, text_item_at
    from bin.core.render_model import FontSpec, PositionedText, RenderFrame, TextLine

    items = ['Default', 'A', 'B', 'C']
    check(moods.move_mood(items, 3, 0) == 1 and items == ['Default', 'C', 'A', 'B'],
          'moving a mood never moves it above Default')
    check(moods.move_mood(items, 0, 2) == 0 and items[0] == 'Default', 'Default itself cannot move')
    check(moods.describe_condition({'Name': 'Vals', 'Field1': '%Genre', 'Field2': 'is', 'Field3': 'Vals',
                                    'PlayState': 'Playing'}) == 'When Genre is Vals · while playing',
          'the mood condition reads as a sentence')
    check(moods.fixture_colours({'U1DMXcolour': 'Red', 'U1DMXcolours': ['Blue']}, 'U1', 3) == ['Blue', 'Red', 'Red'],
          'fixture colours are padded with the mood colour')
    check(moods.text_item_label({'Field': '%Artist'}) == 'Artist'
          and moods.text_item_label({'Field': 'c. %Year'}) == 'Custom: c. %Year', 'text item labels as in wx')

    measure = lambda font, text: (len(text) * 10, 20)
    frame = RenderFrame(width=400, height=200, blackout=False, texts=[
        PositionedText(index=0, font=FontSpec('', 10), color=(1, 1, 1, 255), lines=[TextLine('Title', 100, 50)]),
        PositionedText(index=2, font=FontSpec('', 10), color=(1, 1, 1, 255), lines=[TextLine('Artist', 10, 150)]),
    ])
    check(text_item_at(frame, measure, 120, 60) == 0 and text_item_at(frame, measure, 20, 160) == 2
          and text_item_at(frame, measure, 390, 5) is None, 'hit-testing finds the text under the pointer')
    check(dragged_position([50, 50], 'Center', 40, 20, 400, 200) == [60, 50],
          'dragging a centred text moves it vertically only')
    check(dragged_position([50, 10], 'Left', 40, 0, 400, 200) == [50, 20]
          and dragged_position([50, 10], 'Right', 40, 0, 400, 200) == [50, 1],
          'left/right aligned texts move horizontally (right measures from the right edge)')
    check(dragged_position([95, 50], 'Center', 0, 500, 400, 200) == [99, 50], 'positions stay within 1-99')


def check_core_dmx_and_player():
    from bin.core import dmx_palettes, player_test

    grid = dmx_palettes.palette_grid({'Palette': {'None': [0, 0, 0], 'Red': ['255', 0, 0]}})
    check(len(grid) == len(dmx_palettes.PALETTE_ROWS) and grid[1] == [255, 0, 0] and grid[2] == [0, 0, 0],
          'palette grid reads ints and strings, missing colours are 0')
    device = dmx_palettes.device_from_grid(grid)
    check(device['Palette']['Red'] == ['255', '0', '0'], 'palettes are written as text, like the wx grid')
    check(dmx_palettes.parse_channel_value('256') is None and dmx_palettes.parse_channel_value(' 7 ') == 7,
          'channel values are 0-255')
    check(dmx_palettes.validate_new_device('Generic: BasicRGB', 3, ['Generic: BasicRGB'])[1]
          == 'Device name already exists.'
          and dmx_palettes.validate_new_device('X', 2, [])[1].startswith('Palette size'),
          'new devices need a unique name and 3-30 channels')

    choices = player_test.smtc_choices('spotify.exe', [{'aumid': 'chrome', 'name': 'Chrome', 'status': 'Playing'}])
    check(choices[0] == ('Active session', '') and ('Chrome (Playing)', 'chrome') in choices
          and choices[-1][1] == 'spotify.exe', 'Now Playing choices keep the configured app')


def check_core_profile_snapshots(beamSettings):
    from bin.beamutils import getBeamConfigPath

    beamSettings.createProfile('Snapshot test')
    profile_id = beamSettings.getActiveProfileId()
    snapshot_file = os.path.join(getBeamConfigPath(), 'profiles', 'snapshots', profile_id + '.json')
    check(os.path.isfile(snapshot_file) and not beamSettings.hasChangesSinceProfileSave(),
          'a new profile starts with a saved snapshot')
    original = beamSettings.getMaxTandaLength()
    beamSettings.getConfigData()['MaxTandaLength'] = original + 1
    beamSettings.markDirty()
    check(beamSettings.hasChangesSinceProfileSave(), 'an edit shows as a change since the profile save')
    beamSettings.dumpConfig()
    check(beamSettings.hasChangesSinceProfileSave(), 'autosave keeps the change marked against the snapshot')
    beamSettings.revertToProfile()
    check(beamSettings.getMaxTandaLength() == original and not beamSettings.hasChangesSinceProfileSave()
          and beamSettings.isDirty(), 'Revert to profile restores the snapshot and saves it')
    beamSettings.getConfigData()['MaxTandaLength'] = original + 2
    beamSettings.saveToProfile()
    with open(snapshot_file, encoding='utf-8') as handle:
        stored = json.load(handle)
    check(stored['MaxTandaLength'] == original + 2 and not beamSettings.hasChangesSinceProfileSave()
          and not beamSettings.isDirty(), 'Save to profile writes the snapshot and the profile')
    beamSettings.deleteProfile(profile_id)
    check(not os.path.exists(snapshot_file) and beamSettings.getActiveProfileId() == 'default',
          'deleting a profile deletes its snapshot')


###############################################################################
# Pages
###############################################################################
def check_reload_writes_nothing(app, window, beamSettings):
    beamSettings.dumpConfig()
    before = deepcopy(beamSettings.getConfigData())
    window.reloadPreferencesPanels()
    for row in range(window.pageList.count()):
        window.pageList.setCurrentRow(row)
        pump(app, 20)
    window.pageList.setCurrentRow(0)
    check(not beamSettings.isDirty() and beamSettings.getConfigData() == before,
          'opening and reloading every page writes nothing')


def check_preview_caption(app, window):
    window.onBlackout()
    check('Blackout' in window.previewCaption.text() and window.previewWidget.lastFrame is not None,
          'the preview caption says when the display is blacked out')
    window.onBlackout()
    window.showTempMessage('Last tanda', 30)
    check('Message (30 s)' in window.previewCaption.text(), 'the preview caption counts the message down')
    window.clearTempMessage()
    check('Blackout' not in window.previewCaption.text() and 'Message' not in window.previewCaption.text(),
          'the caption clears with the overrides')


def check_player_page(app, window, beamSettings):
    page = window.playerPage
    check(page.testButton.text() == 'Test connection', 'the Player page has one Test connection button')
    page.runTest()
    check(wait_for(app, lambda: not page._testing, 30), 'Test connection finishes off the UI thread')
    check(page.testResult.text()[:1] in ('✓', '✗') and len(page.testResult.text()) > 2,
          'the result is shown inline: ' + page.testResult.text())

    editor = page.form.editor('smtc.preferred_app')
    editor.setSessions([{'aumid': 'org.mpris.MediaPlayer2.vlc', 'name': 'VLC', 'status': 'Playing'}])
    check(editor.combo.itemText(0) == 'Active session' and editor.combo.findData('org.mpris.MediaPlayer2.vlc') > 0,
          'Detect lists the media sessions')
    user_choose(editor.combo, 'VLC (Playing)')
    check(beamSettings.getSMTCPreferredApp() == 'org.mpris.MediaPlayer2.vlc',
          'choosing a session writes SMTC.PreferredApp')
    user_choose(editor.combo, 'Active session')
    check(beamSettings.getSMTCPreferredApp() == '', 'Active session writes an empty app')

    mixxx = page.form.editor('mixxx.database_path').widget.edit
    check(mixxx.placeholderText() == '' or mixxx.placeholderText().startswith('Default: '),
          'the Mixxx path shows the platform default when empty')


def check_profiles_page(app, window, beamSettings):
    page = window.profilesPage
    window.pageList.setCurrentRow(window.pages.index(page))
    page.createProfile('Milonga night')
    check(beamSettings.getActiveProfileName() == 'Milonga night' and 'Milonga night' in
          page.profileList.currentItem().text(), 'New… creates and activates a profile')
    profile_id = beamSettings.getActiveProfileId()

    beamSettings.getConfigData()['MaxTandaLength'] = 7
    beamSettings.markDirty()
    window.updateStatusBar()
    check('●' in window.profileLabel.text() and page.revertButton.isEnabled(),
          'the status bar shows a dot for changes since the profile save')
    page.revertToProfile()
    check(beamSettings.getMaxTandaLength() != 7 and '●' not in window.profileLabel.text(),
          'Revert to profile goes back to the saved profile')
    beamSettings.getConfigData()['MaxTandaLength'] = 6
    beamSettings.markDirty()
    page.onSaveToProfile()
    check(not beamSettings.hasChangesSinceProfileSave() and not page.saveButton.isEnabled(),
          'Save to profile clears the dot')

    page.renameProfile(profile_id, 'Milonga Friday')
    check(beamSettings.getActiveProfileName() == 'Milonga Friday', 'Rename… renames the profile')
    page.switchTo('default')
    check(beamSettings.getActiveProfileId() == 'default', 'Switch to activates another profile')
    page.deleteProfile(profile_id)
    check(profile_id not in [p['Id'] for p in beamSettings.getProfiles()], 'Delete removes the profile')


def check_rules_page(app, window, beamSettings):
    from bin.core import rules as core_rules
    from bin.songclass import SongObject

    page = window.rulesPage
    window.pageList.setCurrentRow(window.pages.index(page))
    rules = beamSettings.getRules()
    count = len(rules)
    beamSettings.clearDirty()
    page.addRule()
    check(len(rules) == count + 1 and rules[-1] == core_rules.new_rule() and beamSettings.isDirty(),
          'Add appends the wx default rule')
    row = len(rules) - 1
    check(page.editor.rule() is rules[row], 'the new rule opens in the inline editor')
    row_height = page.table.verticalHeader().defaultSectionSize()
    check(page.table.height() >= row_height * (len(rules) + 1) and page.table.verticalScrollBar().maximum() == 0,
          'the rule list grows with its rules and keeps one empty row (no scrolling to see a new rule)')

    user_choose(page.editor.typeCombo, 'Cortina')
    user_choose(page.editor.tagCombo, '%Genre')
    user_choose(page.editor.operatorCombo, 'contains')
    user_type(page.editor.valuesEdit, 'cortina, Cortina')
    check(rules[row] == {'Type': 'Cortina', 'Active': 'yes', 'Field1': '%Genre', 'Field2': 'contains',
                         'Field3': 'cortina, Cortina'}, 'a Cortina rule writes the wx keys')
    check(page.model.data(page.model.index(row, 0)) == "It's a Cortina when: %Genre contains cortina, Cortina",
          'the list shows the rule as a sentence')
    check(page.editor.separatorEdit.isHidden() and not page.editor.valuesEdit.isHidden(),
          'the editor shows only the fields of the rule type')

    user_choose(page.editor.typeCombo, 'Parse')
    user_choose(page.editor.tagCombo, '%Title')
    user_type(page.editor.separatorEdit, ' - ')
    check(rules[row] == {'Type': 'Parse', 'Active': 'yes', 'Field1': '%Title', 'Field2': ' - ',
                         'Field3': '%Artist', 'Field4': '%Title'}, 'a Parse rule writes the wx keys')

    window.displayData.nowPlayingData.rawPlaylist = [SongObject(p_title='Pugliese - Recuerdo')]
    before, after = page.refreshTry()
    check(before['Title'] == 'Pugliese - Recuerdo' and after['Artist'] == 'Pugliese' and after['Title'] == 'Recuerdo',
          'Try on current song shows the tags before and after the rules')

    from PySide6.QtCore import Qt
    page.model.setData(page.model.index(row, 0), Qt.Unchecked, Qt.CheckStateRole)
    check(rules[row]['Active'] == 'no', 'unchecking a rule writes Active = no')
    edited_rule = rules[row]
    moved = page.model.move_row(row, 0)
    check(moved == 0 and rules[0] is edited_rule, 'dragging a rule moves it in the list')
    page.deleteRule(0)
    check(len(rules) == count and all(r is not edited_rule for r in rules), 'Delete removes the rule')
    window.displayData.nowPlayingData.rawPlaylist = []


def check_moods_page(app, window, beamSettings):
    from bin.core import moods as core_moods
    from bin.core.tags import first_token

    page = window.moodsPage
    window.pageList.setCurrentRow(window.pages.index(page))
    page.tabs.setCurrentIndex(0)
    moods = beamSettings.getMoods()

    user_choose(page.transitionCombo, 'Fade to black')
    page.transitionSlider.setValue(2500)
    check(beamSettings.getMoodTransition() == 'Fade to black' and beamSettings.getMoodTransitionSpeed() == 2500,
          'the mood transition writes MoodTransition and MoodTransitionSpeed')
    check(page.songTransitionCombo.currentText() == 'Fade text' == beamSettings.getSongTransition(),
          'Between songs defaults to Fade text')
    before = deepcopy(beamSettings.getConfigData())
    user_choose(page.songTransitionCombo, 'Same as moods')
    after = beamSettings.getConfigData()
    changed = sorted(key for key in set(before) | set(after) if before.get(key) != after.get(key))
    check(changed == ['SongTransition'] and after['SongTransition'] == 'Same as moods',
          'Between songs writes only SongTransition')
    user_choose(page.songTransitionCombo, 'Fade text')

    expected = deepcopy(moods[0])
    expected['Name'] = 'New Mood'
    expected['Type'] = 'Mood'
    page.addMood()
    row = len(moods) - 1
    check(moods[row] == expected, 'Add copies the Default mood as wx does')
    editor = page.moodEditor
    check(editor.mood() is moods[row] and page.editorStack.currentIndex() == 1, 'the new mood opens inline')

    user_type(editor.nameEdit, 'Vals')
    user_choose(editor.fieldCombo, '%Genre')
    user_choose(editor.operatorCombo, 'is')
    user_type(editor.valuesEdit, 'Vals, Vals Criollo')
    user_choose(editor.stateCombo, 'Not Playing')
    editor.timerSpin.setValue(30)
    mood = moods[row]
    check((mood['Name'], mood['Type'], mood['Field1'], mood['Field2'], mood['Field3'], mood['PlayState'],
           mood['DisplayTimer']) == ('Vals', 'Mood', '%Genre', 'is', 'Vals, Vals Criollo', 'Not Playing', 30),
          'the condition sentence writes Name, Field1-3, PlayState and DisplayTimer')
    check(page.moodModel.data(page.moodModel.index(row, 1)) == 'When Genre is Vals, Vals Criollo · when not playing',
          'the mood list shows the condition as a sentence')

    # Text items.
    count = len(mood['Display'])
    editor.addTextItem()
    item = mood['Display'][-1]
    reference = core_moods.new_text_item()
    reference['HideControl'] = '%Artist'
    check(item == reference, 'a new text item is the wx default, hidden when its first token is empty')
    text = editor.textEditor
    user_type(text.templateEdit, '%Title (%Year)')
    text.templateEdit.templateEdited.emit('%Title (%Year)')
    check(item['Field'] == '%Title (%Year)' and item['HideControl'] == first_token('%Title'),
          'Hide when follows the first token of the template')
    text.fontPicker.setCurrentIndex(0)
    text.fontPicker.activated.emit(0)
    check(item['Font'] == '', 'the Default font entry writes an empty Font')
    user_choose(text.alignCombo, 'Left')
    text.horizontalSpin.setValue(10)
    text.verticalSpin.setValue(70)
    text.colourButton.setRgbaText('(10, 20, 30, 128)')
    text.colourButton.colourEdited.emit(text.colourButton.colour())
    user_choose(text.maxLinesCombo, '2')
    check((item['Alignment'], item['Position'], item['FontColor'], item['MaxLines'])
          == ('Left', [70, 10], '(10, 20, 30, 128)', 2), 'the inline editor writes the wx text item keys')
    editor.deleteTextItem(len(mood['Display']) - 1)
    check(len(mood['Display']) == count, 'Delete removes the text item')

    # Reorder: Default stays first.
    page.moodModel.move_row(row, 0)
    check(moods[0]['Name'] == 'Default' and moods[1] is mood, 'moods reorder by drag, below Default')
    from PySide6.QtCore import Qt
    check(not (page.moodModel.flags(page.moodModel.index(0, 0)) & Qt.ItemIsUserCheckable)
          and not (page.moodModel.flags(page.moodModel.index(0, 0)) & Qt.ItemIsDragEnabled),
          'Default cannot be unchecked or dragged')

    # Drag a text on the preview (the preview shows the Default mood).
    page.moodTable.selectRow(0)
    page._open_mood(0)
    default = moods[0]
    preview = window.previewWidget
    window.displayData._apply_expired_display_state()
    preview.repaint()
    pump(app, 50)
    frame = preview.lastFrame
    shown = [t for t in (frame.texts if frame else []) if any(line.text for line in t.lines)]
    if window.displayData.currentDisplaySettings is default['Display'] and shown:
        target = shown[0]
        line = next(line for line in target.lines if line.text)
        width, height = preview.renderer.measure(target.font, line.text)
        x, y = line.x + width / 2.0, line.y + height / 2.0
        start = list(default['Display'][target.index]['Position'])
        dragger = window.previewDragger
        check(dragger.press(x, y) and editor.currentTextRow() == target.index,
              'clicking a text on the preview selects it in the editor')
        dragger.move(x, y + preview.height() * 0.10)
        dragger.release()
        moved_to = default['Display'][target.index]['Position']
        check(moved_to[0] == min(99, start[0] + 10), 'dragging it writes the new Position ({0} -> {1})'.format(
            start, moved_to))
        default['Display'][target.index]['Position'] = start
    else:
        print('skip - preview drag (no text shown for the Default mood here)')

    page.moodTable.selectRow(1)
    page._open_mood(1)
    page.deleteMood(1)
    check(all(m is not mood for m in moods), 'Delete removes the mood')


def check_artist_backgrounds(app, window, beamSettings):
    from bin.core import moods as core_moods

    page = window.moodsPage
    page.tabs.setCurrentIndex(1)
    page.artistEnable.setChecked(True)
    user_choose(page.artistDefaultMode, 'replace')
    page.artistOpacity.setValue(60)
    artist = beamSettings.getArtistBackgrounds()
    check((artist['Enabled'], artist['DefaultMode'], artist['DefaultOpacity']) == ('True', 'replace', 60),
          'the artist background switches write Enabled, DefaultMode and DefaultOpacity')

    mappings = beamSettings.getArtistBackgroundMappings()
    page.addArtistBackground()
    mapping = mappings[-1]
    check(mapping == core_moods.new_artist_background() and page.editorStack.currentIndex() == 2,
          'Add creates the wx default mapping and opens it')
    editor = page.artistEditor
    user_type(editor.nameEdit, 'Di Sarli ')
    user_choose(editor.fieldCombo, '%Artist')
    user_type(editor.valueEdit, ' Carlos Di Sarli ')
    editor.opacitySlider.setValue(70)
    check((mapping['Name'], mapping['Field'], mapping['Value'], mapping['Opacity'])
          == ('Di Sarli', '%Artist', 'Carlos Di Sarli', 70), 'the mapping editor writes the wx keys')
    check('BackgroundMode' not in mapping, 'artist backgrounds never get a BackgroundMode')
    user_choose(editor.modeCombo, 'off')
    check(mapping['Mode'] == 'off' and not editor.opacitySlider.isEnabled(), 'opacity applies to blend only')
    page.deleteArtistBackground(len(mappings) - 1)
    check(all(m is not mapping for m in mappings), 'Delete removes the mapping')
    page.tabs.setCurrentIndex(0)


def check_dmx_page(app, window, beamSettings):
    from bin.ui.qt.pages.dmx import PaletteModel
    from bin.core import dmx_palettes

    page = window.dmxPage
    if page is None:
        print('skip - DMX page (not available on this OS)')
        return
    window.pageList.setCurrentRow(window.pages.index(page))
    fixtures_before = list(beamSettings.getConfigData()['DMXuniverse1'])
    page.addFixture('U1', 'Generic: BasicRGB')
    check(beamSettings.getConfigData()['DMXuniverse1'][-1] == 'Generic: BasicRGB'
          and page._universes['U1']['fixtures'].count() == beamSettings._Universe1.FixtureCount(),
          'adding a fixture writes DMXuniverse1')
    page.setColour('U1', 'Red', rows=[beamSettings._Universe1.FixtureCount() - 1])
    check(beamSettings._Universe1.FixtureColours()[-1] == 'Red', 'a colour can be set per fixture')

    # Mood DMX colours.
    moods_page = window.moodsPage
    moods_page.moodTable.selectRow(0)
    moods_page._open_mood(0)
    lighting = moods_page.moodEditor.lightingEditor
    if lighting is not None:
        lighting.setMood(beamSettings.getMoods()[0])
        _, fixtures, palette = lighting._universes[0]
        user_choose(palette, 'Blue')
        mood = beamSettings.getMoods()[0]
        check(mood['U1DMXcolour'] == 'Blue' and mood['U1DMXcolours'][-1] == 'Blue',
              'a mood writes U1DMXcolour and U1DMXcolours')

    page.removeFixture('U1', rows=[beamSettings._Universe1.FixtureCount() - 1])
    check(beamSettings.getConfigData()['DMXuniverse1'] == fixtures_before, 'removing a fixture writes DMXuniverse1')

    model = PaletteModel(dmx_palettes.palette_grid(beamSettings.getDMXdeviceDict().getDMXdeviceDict(
        'Generic: BasicRGB')), page)
    check(not model.setData(model.index(1, 0), 300) and model.setData(model.index(1, 0), 200)
          and model.grid()[1][0] == 200, 'the palette table only takes 0-255')
    page.saveDevice('Test: Fixture', dmx_palettes.device_from_grid(model.grid()))
    library = beamSettings.getDMXdeviceDict()
    check(library.getDMXdeviceDict('Test: Fixture')['Palette']['Red'][0] == '200' and library.libraryIsModified()
          and page.restoreButton.isEnabled(), 'saving a device writes the custom library')
    page.deleteDevice('Test: Fixture')
    check('Test: Fixture' not in beamSettings.getDMXdeviceList(), 'Delete removes a device')
    beamSettings.restoreDefaultDMXlibrary()
    page.reloadFromSettings()
    check(not page.restoreButton.isEnabled(), 'Restore defaults removes the custom library')


###############################################################################
def child():
    sys.modules['wx'] = None

    from PySide6.QtWidgets import QApplication, QMessageBox

    from bin.app import setup_preliminary_logging
    from bin.beamsettings import beamSettings

    setup_preliminary_logging()
    beamSettings.loadConfig()
    app = QApplication.instance() or QApplication(['beam-smoke'])
    # Confirmations are answered "yes" (none should appear in these checks).
    QMessageBox.question = staticmethod(lambda *args, **kwargs: QMessageBox.Yes)

    check_core_rules()
    check_core_moods_and_layout()
    check_core_dmx_and_player()
    check_core_profile_snapshots(beamSettings)

    from bin.ui.qt.mainwindow import MainWindow
    window = MainWindow()
    window.resize(1200, 760)
    window.show()
    pump(app, 100)

    try:
        titles = [page.title for page in window.pages]
        check(not any(type(page).__name__ == 'PlaceholderPage' for page in window.pages),
              'every settings page is available in Qt: ' + ', '.join(titles))
        check_reload_writes_nothing(app, window, beamSettings)
        check_preview_caption(app, window)
        check_player_page(app, window, beamSettings)
        check_profiles_page(app, window, beamSettings)
        check_rules_page(app, window, beamSettings)
        check_moods_page(app, window, beamSettings)
        check_artist_backgrounds(app, window, beamSettings)
        check_dmx_page(app, window, beamSettings)
        window.autosave()
        check(not beamSettings.isDirty(), 'edits are saved automatically')
    finally:
        window.close()
    check(window._closed, 'the main window closes cleanly')
    print('Qt settings pages smoke test passed')
    return 0


def main():
    if '--child' in sys.argv:
        return child()

    import importlib.util
    if importlib.util.find_spec('PySide6') is None:
        print('PySide6 not installed: Qt settings pages smoke test skipped')
        return 0

    import subprocess
    temp_home = tempfile.mkdtemp(prefix='beam-qt-pages-')
    env = dict(os.environ)
    for variable in ('HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA'):
        env[variable] = temp_home
    env['QT_QPA_PLATFORM'] = 'offscreen'
    completed = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--child'], cwd=str(ROOT), env=env,
                               timeout=240)
    return completed.returncode


if __name__ == '__main__':
    sys.exit(main())
