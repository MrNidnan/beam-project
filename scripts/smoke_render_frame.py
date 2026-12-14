#!/usr/bin/env python
#
# Golden test for the toolkit-neutral render model (bin/core/render_model.py).
#
# Fixed song + mood + profile -> RenderFrame, serialised to JSON and compared
# with scripts/fixtures/render_frames.json. Text is measured with a fixed fake
# font metric, so the result is identical on every machine and needs no GUI.
#
# After an intended layout change, regenerate the fixture and review the diff:
#   python scripts/smoke_render_frame.py --update

import json
import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / 'scripts'):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

FIXTURE_PATH = ROOT / 'scripts' / 'fixtures' / 'render_frames.json'

DEFAULT_ROWS = [
    '♪ Previous song: Poema',
    'Carlos Di Sarli',
    'c. Roberto Rufino',
    'Bahía Blanca',
    'Tango 1957',
    'Next Tanda (+3): Vals  - Francisco Canaro ♪',
    '21:30',
]


def fake_measure(font, text):
    # Fixed metrics: bold glyphs are a little wider. Integers, like toolkits.
    factor = 0.6 if font.weight == 'Bold' else 0.55
    return (int(len(text) * font.size_px * factor), int(font.size_px * 1.2))


def normalise(value):
    if isinstance(value, dict):
        return {key: normalise(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalise(item) for item in value]
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, str):
        root = str(ROOT)
        if value.startswith(root):
            value = '<root>' + value[len(root):]
        return value.replace('\\', '/')
    return value


def make_display_data(mood_index=0):
    from bin.core.scheduler import ManualScheduler
    from bin.displaydata import DisplayData
    from bin.songclass import SongObject
    from smoke_background_pipeline import FakeSettings, load_default_config

    config_data = load_default_config()
    config_data['ArtistBackgrounds'] = {'Enabled': 'False', 'Mappings': []}
    settings = FakeSettings(config_data)
    mood = deepcopy(config_data['Moods'][mood_index])

    class FakeMainFrame:
        def refreshDisplay(self, reload_panels=True):
            pass

        def updateStatusBar(self):
            pass

    display_data = DisplayData(FakeMainFrame(), ManualScheduler())
    song = SongObject(p_artist='Roberto Rufino', p_album='Instrumental', p_title='Bahía Blanca',
                      p_genre='Tango', p_albumArtist='Carlos Di Sarli')
    state = display_data.nowPlayingData.build_display_state_for_mood(settings, mood, song)
    display_data.currentMoodName = state['currentMoodName']
    display_data.currentDisplaySettings = deepcopy(state['displaySettings'])
    display_data.currentDisplayRows = list(DEFAULT_ROWS)
    display_data.backgroundLayers = deepcopy(state['backgroundLayers'])
    display_data._refresh_background_layer_state()
    display_data.textsAreVisible = True
    return display_data


def scenario_default_mood():
    from bin.core.render_model import build_render_frame

    display_data = make_display_data()
    return build_render_frame(display_data, 1920, 1080, fake_measure)


def scenario_long_title_cover_art_blend_fade():
    from bin.core.render_model import build_render_frame

    display_data = make_display_data()
    rows = list(DEFAULT_ROWS)
    rows[3] = ('Una cancion con un titulo extraordinariamente largo que no cabe en '
               'dos lineas y obliga a reducir el bloque central')
    rows[1] = 'Orquesta Tipica Carlos Di Sarli con un nombre muy largo tambien'
    settings = deepcopy(display_data.currentDisplaySettings)
    settings.append({
        'Field': '%CoverArt', 'Size': 30, 'Position': [10, 5], 'Alignment': 'Right',
        'Active': 'yes', 'Font': '', 'Style': 'Normal', 'Weight': 'Normal',
        'FontColor': '(255, 255, 255, 255)', 'HideControl': '',
    })
    rows.append('cover')
    display_data.currentDisplaySettings = settings
    display_data.currentDisplayRows = rows
    display_data.backgroundLayers['overlay'] = {
        'available': True, 'kind': 'color', 'colorValue': '#336699',
        'mode': 'blend', 'opacity': 40,
    }
    display_data.backgroundLayers['base']['improveReadability'] = True
    display_data.backgroundLayers['base']['readability'] = 50
    # Mid fade-in.
    display_data.alpha = 0.5
    display_data.textAlpha = 0.6
    return build_render_frame(display_data, 1280, 720, fake_measure, cover_art_size=(600, 400))


def scenario_blackout_with_message():
    from bin.core.render_model import build_render_frame

    display_data = make_display_data()
    display_data.setBlackout(True)
    display_data.showTempMessage('Break: 10 minutes\nThank you!', 600)
    return build_render_frame(display_data, 1920, 1080, fake_measure)


SCENARIOS = {
    'default_mood_1080p': scenario_default_mood,
    'long_title_cover_art_blend_fade_720p': scenario_long_title_cover_art_blend_fade,
    'blackout_with_message_1080p': scenario_blackout_with_message,
}


def render_all():
    return {name: normalise(build().to_dict()) for name, build in SCENARIOS.items()}


def check_invariants(frames):
    default = frames['default_mood_1080p']
    assert default['background'][0]['kind'] == 'image'
    assert default['background'][0]['path'].endswith('bg1920x1080px.jpg')
    assert len(default['texts']) == 7
    for text in default['texts']:
        for line in text['lines']:
            assert 0 <= line['y'] < 1080 * 0.95, line

    faded = frames['long_title_cover_art_blend_fade_720p']
    assert faded['fade'][3] == 0.5
    assert faded['background'][1] == {
        'name': 'overlay', 'kind': 'color', 'color': [51, 102, 153, 102], 'path': '',
        'cache_key': '', 'opacity': 1.0, 'clear_first': False, 'readability': 0,
    }
    assert faded['readability_dim'] == 0.25
    assert faded['cover_art'][0]['width'] == 216 and faded['cover_art'][0]['height'] == 144
    assert all(text['color'][3] == 153 for text in faded['texts'])
    # The long block was shrunk to stay inside the bottom safe margin.
    bottom = max(line['y'] for text in faded['texts'] for line in text['lines']
                 if text['index'] not in (5, 6))
    assert bottom < 720 * 0.95

    blackout = frames['blackout_with_message_1080p']
    assert blackout['blackout'] is True
    assert blackout['background'] == [] and blackout['texts'] == []
    assert [line['text'] for line in blackout['message']['lines']] == ['Break: 10 minutes', 'Thank you!']
    assert blackout['message']['panel_color'] == [0, 0, 0, 140]
    print('ok - render frame invariants')


def main():
    os.chdir(ROOT)
    temp_home = tempfile.mkdtemp(prefix='beam-render-frame-')
    os.environ['HOME'] = temp_home
    os.environ['USERPROFILE'] = temp_home
    os.environ['LOCALAPPDATA'] = temp_home

    frames = render_all()
    check_invariants(frames)

    rendered = json.dumps(frames, indent=2, sort_keys=True, ensure_ascii=False) + '\n'
    if '--update' in sys.argv:
        FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(FIXTURE_PATH, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(rendered)
        print('Updated ' + str(FIXTURE_PATH.relative_to(ROOT)))
        return 0

    expected = json.loads(FIXTURE_PATH.read_text(encoding='utf-8'))
    if expected != json.loads(rendered):
        for name in SCENARIOS:
            if expected.get(name) != frames.get(name):
                print('Render frame mismatch: ' + name)
        print('Run `python scripts/smoke_render_frame.py --update` after an intended layout change.')
        return 1

    print('Render frame golden test passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
