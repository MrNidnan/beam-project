# -*- coding: utf-8 -*-
"""Vals scenario end-to-end check on the v1.0.2-based core.

Uses a copy of the real portable config (USERPROFILE must point at a home
whose .beam contains the Vals mood) and feeds fake player data through the
real NowPlayingData / DisplayData pipeline.
"""
import os
import sys
import logging

BEAM_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BEAM_ROOT)
os.chdir(BEAM_ROOT)

logging.basicConfig(level=logging.ERROR)

import wx
app = wx.App(False)

from bin.songclass import SongObject
from bin.modules.win import foobar2kmodule
from bin.displaydata import DisplayData
from bin.beamsettings import beamSettings
from bin.backgroundassets import mood_sticker_pool, resolve_mood_sticker
from bin.ui.wx.scheduler import WxScheduler

CURRENT = {"song": None}


def fake_run(max_tanda_length):
    playlist = []
    if CURRENT["song"] is not None:
        s = SongObject()
        s.Title, s.Artist, s.Genre = CURRENT["song"]
        playlist.append(s)
    return playlist, "Playing"


foobar2kmodule.run = fake_run
beamSettings.loadConfig()
# The portable config may have another profile active; this check is written
# against the 'default' profile's Vals/Tango/Milonga/Cortina moods.
if beamSettings.getActiveProfileId() != 'default':
    beamSettings.switchProfile('default')


class FakeMainFrame:
    def __getattr__(self, name):
        return lambda *a, **k: None


dd = DisplayData(FakeMainFrame(), WxScheduler())
npo = dd.nowPlayingData


def get_mood(name):
    for m in beamSettings.getMoods():
        if m.get('Name') == name:
            return m
    return None


def step(title, artist, genre):
    CURRENT["song"] = (title, artist, genre)
    npo.readData(beamSettings)
    dd.processDataThread()
    dd._apply_current_display_state()
    mood_name = npo.CurrentMoodName
    mood = npo.currentMood
    sticker = None
    if isinstance(mood, dict):
        st = resolve_mood_sticker(mood)
        if st and st.get('path'):
            sticker = os.path.basename(st['path'])
    return mood_name, sticker


failures = []


def check(label, cond, detail=""):
    status = "PASS" if cond else "FAIL"
    print("[%s] %s %s" % (status, label, detail))
    if not cond:
        failures.append(label)


vals = get_mood('Vals')
check("Vals mood 存在且激活", vals is not None and vals.get('Active') == 'yes')
pool = mood_sticker_pool(vals) if vals else []
check("Vals sticker 池 = 3 张", len(pool) == 3, str([os.path.basename(p.split('asset:')[1]) for p in pool]))

vals['StickerPickMode'] = 'sequential'
# In-memory only: the shipped config is user data and may have been edited.
vals['Field2'] = 'contains'
vals['DisplayTimer'] = 0
check("Vals DisplayTimer = 0", str(vals.get('DisplayTimer')) == '0')

m, s = step("Vals Song A", "Orquesta X", "Alternative Vals")
check("Alternative Vals -> 命中 Vals mood", m == 'Vals', "mood=%s" % m)
check("Vals 第1张 sticker 解析成功", s is not None, "sticker=%s" % s)

m, s = step("Vals Song B", "Orquesta Y", "Alternative Vals")
check("跳歌后仍是 Vals", m == 'Vals', "mood=%s" % m)
check("sticker 轮换到第2张", s == os.path.basename(pool[1].split('asset:')[1]), "sticker=%s" % s)

m, s = step("cortina", "", "cortina")
check("cortina -> 命中 Cortina mood", m == 'Cortina', "mood=%s" % m)

m, s = step("Vals Song C", "Orquesta Z", "Alternative Vals")
check("回到 Vals", m == 'Vals', "mood=%s" % m)
check("sticker 继续轮换到第3张", s == os.path.basename(pool[2].split('asset:')[1]), "sticker=%s" % s)

m, s = step("Vals Song D", "Orquesta W", " Vals")
check("genre ' Vals'(带空格) -> 命中 Vals", m == 'Vals', "mood=%s" % m)
check("轮换 wrap 回第1张", s == os.path.basename(pool[0].split('asset:')[1]), "sticker=%s" % s)

m, s = step("Vals Song E", "Orquesta V", "Alternative Vals")
check("轮换到第2张", s == os.path.basename(pool[1].split('asset:')[1]), "sticker=%s" % s)

vals['StickerPickMode'] = 'random'
m, s = step("Vals Song F", "Orquesta U", "Alternative Vals")
all_names = [os.path.basename(p.split('asset:')[1]) for p in pool]
check("random 模式取值在池内", s in all_names, "sticker=%s" % s)

m, s = step("Some Song", "Some Artist", "Chacarera")
check("不匹配 genre -> Default", m == 'Default', "mood=%s" % m)

step("Hold", "X", "Alternative Vals")
before = resolve_mood_sticker(get_mood('Vals'))['path']
CURRENT["song"] = None
npo.readData(beamSettings)
dd.processDataThread()
dd._apply_current_display_state()
check("停止播放不崩溃", npo.CurrentMoodName in ('Default',), "mood=%s" % npo.CurrentMoodName)
m, s = step("Hold", "X", "Alternative Vals")
after = resolve_mood_sticker(get_mood('Vals'))['path']
check("恢复同一首歌 sticker 不变", before == after)

print()
if failures:
    print("FAILED:", failures)
    sys.exit(1)
print("ALL VALS SCENARIO CHECKS PASSED")
