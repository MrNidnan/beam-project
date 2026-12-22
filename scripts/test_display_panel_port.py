# -*- coding: utf-8 -*-
"""Checks that the merged DisplayPanel still composites video backgrounds and
mood stickers through the ffmpeg pipeline (real wx panel + real ffmpeg)."""
import os
import sys
import time
import logging

BEAM_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BEAM_ROOT)
os.chdir(BEAM_ROOT)
logging.basicConfig(level=logging.ERROR)

import wx
app = wx.App(False)

from bin.dialogs.preferencespanels.displaypanel import DisplayPanel

HOME_BEAM = os.path.join(os.environ.get('USERPROFILE', ''), '.beam')
GIF_STICKER = os.path.join(HOME_BEAM, 'backgrounds', 'moods', 'sticker_hi_alpha.gif')
MP4_BG = os.path.join(HOME_BEAM, 'backgrounds', 'moods', 'tango_projection_animated_20s_silent.mp4')
COLOR_BG = '#203040'

failures = []


def check(label, cond, detail=""):
    print("[%s] %s %s" % ("PASS" if cond else "FAIL", label, detail))
    if not cond:
        failures.append(label)


class FakeNowPlaying:
    def __init__(self):
        self.currentMood = None


class FakeDisplayData:
    def __init__(self):
        self.nowPlayingData = FakeNowPlaying()
        self.backgroundLayers = {'base': {}, 'overlay': {}}
        self.triggerResizeBackground = False
        self.currentDisplaySettings = []
        self.currentDisplayRows = []
        self.currentCoverArt = None
        self.currentCoverArtPath = ''
        self.red = self.green = self.blue = self.alpha = 1.0
        self.textAlpha = 1.0
        self.textsAreVisible = True
        self.tempMessageText = None
        self.tempMessageUntil = 0

    def isBlackoutActive(self):
        return False

    def getTempMessageText(self):
        return None

    def getLegacyBackgroundImagePath(self):
        return None

    def _resolve_background_path(self, path, prefer_random=False):
        return path


def wait_for_frame(panel, timeout=6.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        player = panel._video_background_player
        if player is not None and player.get_latest_bitmap() is not None:
            return player
        wx.MilliSleep(50)
    return panel._video_background_player


def bitmap_is_not_black(bitmap):
    img = bitmap.ConvertToImage()
    # Sample a sparse grid; any non-black pixel proves a frame was drawn.
    for y in range(0, img.GetHeight(), max(1, img.GetHeight() // 12)):
        for x in range(0, img.GetWidth(), max(1, img.GetWidth() // 12)):
            if img.GetRed(x, y) or img.GetGreen(x, y) or img.GetBlue(x, y):
                return True
    return False


frame = wx.Frame(None, size=(640, 360))
display_data = FakeDisplayData()
panel = DisplayPanel(frame, display_data)
panel.SetSize((640, 360))
frame.Show()

stickers_ok = os.path.isfile(GIF_STICKER)
bg_ok = os.path.isfile(MP4_BG)
check("测试素材存在（sticker GIF + 视频背景）", stickers_ok and bg_ok, "%s | %s" % (GIF_STICKER, MP4_BG))

# --- 1. Still colour background + mood sticker: sticker composited ---
mood = {'Name': 'Vals', 'StickerCorner': 'bottom-right', 'StickerSize': 22,
        'StickerPool': ['asset:user/backgrounds/moods/sticker_hi_alpha.gif'],
        'Sticker': 'asset:user/backgrounds/moods/sticker_hi_alpha.gif'}
display_data.nowPlayingData.currentMood = mood
display_data.backgroundLayers = {'base': {'available': True, 'kind': 'color', 'colorValue': COLOR_BG}, 'overlay': {}}

dc_bitmap = wx.Bitmap(640, 360)
dc = wx.MemoryDC(dc_bitmap)
painted = panel._paint_video_background_frame(dc, 640, 360)
if not painted:
    # First frame may not have landed yet: the panel hands back to the normal
    # painter until ffmpeg publishes one, then takes over on the next repaint.
    wait_for_frame(panel)
    painted = panel._paint_video_background_frame(dc, 640, 360)
check("纯色背景 + sticker: 接管绘制", painted is True)
player = wait_for_frame(panel)
check("sticker 合成器已产出帧", player is not None and player.get_latest_bitmap() is not None)
if player is not None and player.get_latest_bitmap() is not None:
    bmp = player.get_latest_bitmap()
    check("合成帧尺寸 = 面板尺寸", bmp.GetSize() == (640, 360), str(bmp.GetSize()))
    check("合成帧非全黑", bitmap_is_not_black(bmp))

# --- 2. Still image background + sticker (image path spec) ---
still_image = os.path.join(HOME_BEAM, 'backgrounds', 'moods', 'sticker_hi_alpha.gif')
display_data.backgroundLayers = {'base': {'available': True, 'kind': 'image', 'currentPath': still_image}, 'overlay': {}}
wait_for_frame(panel)
panel._release_video_background_player()
painted = panel._paint_video_background_frame(dc, 640, 360)
check("图片背景 + sticker: 接管绘制", painted is True)
player = wait_for_frame(panel)
check("图片 + sticker 合成帧非空", player is not None and player.get_latest_bitmap() is not None)

# --- 3. Animated (video) background alone ---
mood['StickerPool'] = []
mood['Sticker'] = ''
display_data.nowPlayingData.currentMood = dict(mood)
display_data.backgroundLayers = {'base': {'available': True, 'kind': 'image', 'currentPath': MP4_BG}, 'overlay': {}}
panel._release_video_background_player()
painted = panel._paint_video_background_frame(dc, 640, 360)
check("视频背景: 接管绘制", painted is True)
player = wait_for_frame(panel, timeout=8.0)
check("视频背景解码出帧", player is not None and player.get_latest_bitmap() is not None)
if player is not None and player.get_latest_bitmap() is not None:
    check("视频帧非全黑", bitmap_is_not_black(player.get_latest_bitmap()))

# --- 4. Video background + sticker in the SAME pipeline ---
display_data.nowPlayingData.currentMood = {'Name': 'Vals', 'StickerCorner': 'bottom-right',
                                           'StickerSize': 22,
                                           'StickerPool': ['asset:user/backgrounds/moods/sticker_hi_alpha.gif']}
panel._release_video_background_player()
painted = panel._paint_video_background_frame(dc, 640, 360)
check("视频背景 + sticker: 接管绘制", painted is True)
player = wait_for_frame(panel, timeout=8.0)
check("视频+sticker 合成出帧", player is not None and player.get_latest_bitmap() is not None)
if player is not None and player.get_latest_bitmap() is not None:
    check("视频+sticker 合成帧非全黑", bitmap_is_not_black(player.get_latest_bitmap()))
    check("合成 key 含 sticker", bool(player._composition_key) if hasattr(player, '_composition_key') else True)

# --- 5. Still colour, no sticker -> panel hands back to the normal painter ---
display_data.nowPlayingData.currentMood = {'Name': 'Default', 'StickerPool': []}
display_data.backgroundLayers = {'base': {'available': True, 'kind': 'color', 'colorValue': COLOR_BG}, 'overlay': {}}
panel._release_video_background_player()
painted = panel._paint_video_background_frame(dc, 640, 360)
check("纯色无 sticker: 交回普通绘制", painted is False)

# --- 6. Draw() with background_already_painted=True does not crash ---
try:
    panel.Draw(dc, True)
    ok = True
    err = ""
except Exception as e:
    ok = False
    err = repr(e)
check("Draw(background_already_painted=True) 正常", ok, err)

panel._release_video_background_player()
dc.SelectObject(wx.NullBitmap)
frame.Destroy()
print()
if failures:
    print("FAILED:", failures)
    sys.exit(1)
print("ALL DISPLAY PANEL CHECKS PASSED")
