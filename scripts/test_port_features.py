# -*- coding: utf-8 -*-
"""Checks the ported editor features on the v1.0.2-based wx UI (in memory).

Run with USERPROFILE pointing at a copy of the portable profile.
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

from bin.beamsettings import beamSettings
from bin.backgroundassets import mood_sticker_pool
from bin.dialogs.preferencespanels.moodspanel import MoodsPanel

beamSettings.loadConfig()
if beamSettings.getActiveProfileId() != 'default':
    beamSettings.switchProfile('default')

failures = []


def check(label, cond, detail=""):
    print("[%s] %s %s" % ("PASS" if cond else "FAIL", label, detail))
    if not cond:
        failures.append(label)


class FakeMainFrame:
    def __getattr__(self, name):
        return lambda *a, **k: None


frame = wx.Frame(None, title="test", size=(900, 700))
main_panel = MoodsPanel(frame, FakeMainFrame(), beamSettings)

moods = beamSettings.getMoods()
vals_row = next(i for i, m in enumerate(moods) if m.get('Name') == 'Vals')
moods[vals_row]['StickerPickMode'] = 'random'

# Open the Vals editor via the real panel path.
main_panel._open_mood_editor(vals_row)
panel = main_panel._currentEditor
check("Vals 编辑器打开", panel is not None and panel.RowSelected == vals_row)
check("池列表显示 3 张", panel.StickerPoolList.GetCount() == 3, str([panel.StickerPoolList.GetString(i) for i in range(panel.StickerPoolList.GetCount())]))
check("名称标签含 3 stickers / random", "3 stickers" in panel.StickerNameLabel.GetLabel() and "random" in panel.StickerNameLabel.GetLabel(), panel.StickerNameLabel.GetLabel())
check("无选中时 Remove 禁用", not panel.RemoveStickerButton.IsEnabled())
check("无选中时 Move 禁用", not panel.StickerUpButton.IsEnabled() and not panel.StickerDownButton.IsEnabled())

# Selecting an entry enables Remove + direction-aware move buttons.
panel.StickerPoolList.SetSelection(0)
panel.OnPoolSelectionChanged(None)
check("选中后 Remove 启用", panel.RemoveStickerButton.IsEnabled())
check("选中第1项: Move up 禁用 / Move down 启用", (not panel.StickerUpButton.IsEnabled()) and panel.StickerDownButton.IsEnabled())

before_pool = mood_sticker_pool(panel.EditMood)
panel.OnMovePoolStickerDown(None)
after_pool = mood_sticker_pool(panel.EditMood)
check("Move down 交换相邻项", after_pool[0] == before_pool[1] and after_pool[1] == before_pool[0], str(after_pool))
check("Move down 后选择跟随到第2项", panel.StickerPoolList.GetSelection() == 1)
panel.StickerPoolList.SetSelection(0)
panel.OnPoolSelectionChanged(None)
panel.OnMovePoolStickerUp(None)  # top row cannot move up: no-op
check("顶行再上移是 no-op", mood_sticker_pool(panel.EditMood) == after_pool)

# Pick mode dropdown.
panel.StickerPickChoice.SetSelection(1)  # In list order
panel.OnStickerPickChanged(None)
check("Pick 改为 sequential", panel.EditMood.get('StickerPickMode') == 'sequential', str(panel.EditMood.get('StickerPickMode')))
check("标签联动 in list order", "in list order" in panel.StickerNameLabel.GetLabel(), panel.StickerNameLabel.GetLabel())

# Exact position toggle.
panel.StickerXSpin.SetValue(0)
panel.StickerYSpin.SetValue(0)
panel.StickerExactCheck.SetValue(True)
panel.OnStickerExactToggled(None)
panel.StickerXSpin.SetValue(15)
panel.StickerYSpin.SetValue(25)
panel.OnStickerPlacementChanged(None)
check("Exact position 写入 X/Y", panel.EditMood.get('StickerX') == 15 and panel.EditMood.get('StickerY') == 25)
check("Exact 开启: Corner 禁用 / X/Y 启用", (not panel.StickerCornerChoice.IsEnabled()) and panel.StickerXSpin.IsEnabled() and panel.StickerYSpin.IsEnabled())
panel.StickerExactCheck.SetValue(False)
panel.OnStickerExactToggled(None)
check("关闭 Exact 清空 X/Y", panel.EditMood.get('StickerX') == '' and panel.EditMood.get('StickerY') == '')
check("关闭 Exact: Corner 启用", panel.StickerCornerChoice.IsEnabled())

# Remove selected / clear.
panel.StickerPoolList.SetSelection(0)
panel.OnPoolSelectionChanged(None)
panel.OnRemovePoolSticker(None)
check("Remove selected 移除 1 张", panel.StickerPoolList.GetCount() == 2 and len(mood_sticker_pool(panel.EditMood)) == 2)
panel.OnClearSticker(None)
check("No sticker 清空池", len(mood_sticker_pool(panel.EditMood)) == 0 and panel.StickerNameLabel.GetLabel() == "No sticker for this mood")
check("空池: 放置控件禁用 / Pick 禁用", (not panel.StickerExactCheck.IsEnabled()) and (not panel.StickerPickChoice.IsEnabled()) and (not panel.RemoveStickerButton.IsEnabled()))

# ---- Mood duplicate (real MoodsPanel handler) ----
main_panel.MoodList.SetSelection(vals_row)
count_before = len(beamSettings.getMoods())
main_panel.OnDuplicateMood(None)
moods_now = beamSettings.getMoods()
check("Duplicate 新增一条", len(moods_now) == count_before + 1)
copy = moods_now[vals_row + 1]
check("副本命名 'Vals copy'", copy.get('Name') == 'Vals copy', str(copy.get('Name')))
check("副本默认不激活", copy.get('Active') == 'no')
check("副本保留原规则", (copy.get('Field1'), copy.get('Field2'), copy.get('Field3')) == (moods_now[vals_row].get('Field1'), moods_now[vals_row].get('Field2'), moods_now[vals_row].get('Field3')))
main_panel.MoodList.SetSelection(vals_row + 1)
main_panel.OnDuplicateMood(None)
check("再复制命名 'Vals copy 2'", beamSettings.getMoods()[vals_row + 2].get('Name') == 'Vals copy 2', str(beamSettings.getMoods()[vals_row + 2].get('Name')))

# ---- Profile duplicate ----
before_profiles = [p.get('Id') for p in beamSettings.getProfileList()] if hasattr(beamSettings, 'getProfileList') else []
active_id = beamSettings.getActiveProfileId()
dup = beamSettings.duplicateProfile(active_id, 'Copy Test')
check("Profile 副本创建", dup.get('Id') == 'copy-test' and dup.get('Name') == 'Copy Test', str(dup))
check("Profile 副本不激活", beamSettings.getActiveProfileId() == active_id)
profiles_manifest = beamSettings._profileSettings.getProfiles() if hasattr(beamSettings._profileSettings, 'getProfiles') else []
check("Profile 副本进入 manifest", any(p.get('Id') == 'copy-test' for p in profiles_manifest))

frame.Destroy()
print()
if failures:
    print("FAILED:", failures)
    sys.exit(1)
print("ALL PORT FEATURE CHECKS PASSED")
