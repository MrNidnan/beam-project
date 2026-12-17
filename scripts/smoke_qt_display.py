#!/usr/bin/env python
#
# Headless checks for the Qt display renderer (bin/ui/qt/display).
#
# Paints the golden-test scenes (scripts/smoke_render_frame.py) with
# QtFrameRenderer into QImages on the offscreen platform and checks the
# pixels, the caches (decode once, scale once per size, no per-frame image
# work during a fade) and the display window's full-screen/hide behaviour.
# Prints paint times at 1080p and 4K for comparison with the wx numbers.

import os
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / 'scripts'):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

ICON_PATH = ROOT / 'resources' / 'icons' / 'icon_square' / 'icon_square_256px.png'


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print('ok - ' + message)


def brightness(image, x, y):
    colour = image.pixelColor(int(x), int(y))
    return (colour.red() + colour.green() + colour.blue()) / 3.0


def mean_brightness(image, step=16):
    total = 0.0
    count = 0
    for y in range(0, image.height(), step):
        for x in range(0, image.width(), step):
            total += brightness(image, x, y)
            count += 1
    return total / max(1, count)


def render(renderer, width, height):
    from PySide6.QtGui import QImage, QPainter

    image = QImage(width, height, QImage.Format_RGB32)
    painter = QPainter(image)
    try:
        frame = renderer.paint(painter, width, height)
    finally:
        painter.end()
    return image, frame


def test_default_scene():
    import smoke_render_frame as golden
    from bin.ui.qt.display.renderer import QtFrameRenderer

    display_data = golden.make_display_data()
    renderer = QtFrameRenderer(display_data)
    image, frame = render(renderer, 960, 540)

    check(frame.background and frame.background[0].kind == 'image', 'default mood draws its background image')
    check(mean_brightness(image) > 5, 'background image is painted')
    check(len(frame.texts) == 7, 'all seven text rows are laid out with Qt font metrics')
    for text in frame.texts:
        for line in text.lines:
            width = renderer.measure(text.font, line.text)[0]
            assert line.x >= -1 and line.x + width <= 960 + 1, (line.text, line.x, width)
    check(True, 'every text line fits horizontally')

    title = next(text for text in frame.texts if text.index == 3)
    line = title.lines[0]
    line_width, line_height = renderer.measure(title.font, line.text)
    region_max = max(
        brightness(image, line.x + dx, line.y + dy)
        for dx in range(0, int(line_width), 2) for dy in range(0, int(line_height), 2)
    )
    check(region_max > 200, 'title text is painted in white')


def test_caches_and_fade():
    import smoke_render_frame as golden
    from bin.ui.qt.display.renderer import QtFrameRenderer

    display_data = golden.make_display_data()
    renderer = QtFrameRenderer(display_data)
    full, _ = render(renderer, 960, 540)

    # 60 frames of a fade: opacity changes, the images must not be rebuilt.
    for step in range(60):
        display_data.alpha = step / 59.0
        display_data.textAlpha = step / 59.0
        render(renderer, 960, 540)
    check(len(renderer._source_images) == 1, 'background decoded once')
    check(len(renderer._scaled_backgrounds) == 1, 'background scaled once for the output size')

    display_data.alpha = 0.5
    half, _ = render(renderer, 960, 540)
    check(mean_brightness(half) < mean_brightness(full) * 0.75, 'fade-in opacity darkens the background')

    display_data.alpha = 1.0
    display_data.red = display_data.green = display_data.blue = 0.0
    display_data.textAlpha = 0.0
    black, _ = render(renderer, 960, 540)
    check(mean_brightness(black) < 1.0, 'fade to black reaches black')

    render(renderer, 1280, 720)
    check(len(renderer._scaled_backgrounds) == 2, 'a new output size adds one scaled copy')


def test_cover_art_blackout_and_message():
    import smoke_render_frame as golden
    from bin.mutagenutils import CoverArt
    from bin.ui.qt.display.renderer import QtFrameRenderer

    display_data = golden.make_display_data()
    settings = list(display_data.currentDisplaySettings) + [{
        'Field': '%CoverArt', 'Size': 40, 'Position': [10, 5], 'Alignment': 'Left',
        'Active': 'yes', 'Font': '', 'Style': 'Normal', 'Weight': 'Normal',
        'FontColor': '(255, 255, 255, 255)', 'HideControl': '',
    }]
    display_data.currentDisplaySettings = settings
    display_data.currentDisplayRows = list(display_data.currentDisplayRows) + ['cover']
    display_data.currentCoverArt = CoverArt(ICON_PATH.read_bytes(), 'image/png', str(ICON_PATH))
    display_data.backgroundLayers = {
        'base': {'available': True, 'kind': 'color', 'colorValue': '#204080'},
        'overlay': {},
    }

    renderer = QtFrameRenderer(display_data)
    image, frame = render(renderer, 1000, 500)
    check(len(frame.cover_art) == 1, 'cover art is placed')
    placement = frame.cover_art[0]
    # Bottom-right corner pixel (the top rows overlap the "previous song" text).
    corner = image.pixelColor(placement.x + placement.width - 1, placement.y + placement.height - 1)
    check((corner.red(), corner.green(), corner.blue()) == (0x20, 0x40, 0x80),
          'cover-art corner is masked (background shows through)')
    check(len(renderer._cover_art_pixmaps) == 1, 'cover art masked once')
    render(renderer, 1000, 500)
    check(len(renderer._cover_art_pixmaps) == 1, 'masked cover art reused on the next frame')

    display_data.setBlackout(True)
    display_data.showTempMessage('Break', 60)
    image, frame = render(renderer, 1000, 500)
    check(brightness(image, 5, 5) == 0, 'blackout paints black')
    check(frame.message is not None, 'quick message is shown during blackout')
    panel_x, panel_y, panel_width, panel_height = frame.message.panel
    check(panel_width > 0 and panel_height > 0, 'message panel is laid out over the blackout')
    lit = max(brightness(image, x, y)
              for x in range(panel_x, panel_x + panel_width, 2)
              for y in range(panel_y, panel_y + panel_height, 2))
    check(lit > 200, 'message text is painted over the blackout')


def test_display_window():
    import smoke_render_frame as golden
    from PySide6.QtWidgets import QApplication
    from bin.ui.qt.display.widget import RasterDisplayWidget
    from bin.ui.qt.display.window import DisplayWindow

    from bin.ui.qt.display import winfullscreen

    display_data = golden.make_display_data()
    window = DisplayWindow(display_data)
    check(isinstance(window.display, RasterDisplayWidget), 'offscreen platform uses the raster renderer')
    check(not winfullscreen.applies() and not winfullscreen.request_border_in_full_screen(window),
          'the Windows full-screen border is only requested on a real Windows display')

    visibility = []
    window.visibilityChanged.connect(visibility.append)
    window.show()
    QApplication.processEvents()
    window.setFullScreen(True)
    QApplication.processEvents()
    check(window.isFullScreen(), 'F11 path enters full screen')
    check(window._preferred_screen_name == window.screen().name(), 'full screen remembers its screen')
    window.toggleFullScreen()
    QApplication.processEvents()
    check(not window.isFullScreen(), 'toggle leaves full screen')

    window.close()
    QApplication.processEvents()
    check(not window.isVisible() and visibility[-1] is False, 'closing the display only hides it')
    window.closeForExit()


def benchmark():
    import smoke_render_frame as golden
    from bin.ui.qt.display.renderer import QtFrameRenderer

    display_data = golden.make_display_data()
    renderer = QtFrameRenderer(display_data)
    for width, height in ((1920, 1080), (3840, 2160)):
        render(renderer, width, height)  # warm the caches
        frames = 30
        start = time.perf_counter()
        for step in range(frames):
            display_data.alpha = step / float(frames - 1)
            display_data.textAlpha = display_data.alpha
            render(renderer, width, height)
        per_frame = (time.perf_counter() - start) * 1000.0 / frames
        print('paint {0}x{1}: {2:.1f} ms/frame (software raster, fade)'.format(width, height, per_frame))


def test_renderer_choice():
    # The GLX probe (Linux X11 only) must never run, or change the renderer,
    # on Windows, macOS or Wayland; on X11 a failed probe means raster.
    from bin import qtplatformcheck
    from bin.ui.qt.display import widget

    original_gui = widget.QGuiApplication
    original_probe = qtplatformcheck.xcb_opengl_usable
    original_env = os.environ.pop(widget.RENDERER_ENV, None)
    probed = []

    def fake_platform(name):
        class FakeGui:
            @staticmethod
            def platformName():
                return name
        widget.QGuiApplication = FakeGui
        widget._opengl_probe_result = None

    def failing_probe():
        probed.append(True)
        return False, 'test'

    try:
        qtplatformcheck.xcb_opengl_usable = failing_probe
        for name in ('windows', 'cocoa', 'wayland', 'eglfs'):
            fake_platform(name)
            check(widget.use_opengl(), 'OpenGL stays the default on %s' % name)
        check(not probed, 'GLX probe never runs off X11')

        fake_platform('xcb')
        check(not widget.use_opengl(), 'X11 without usable GLX uses the raster renderer')
        check(len(probed) == 1, 'GLX probe runs on X11')
        widget.use_opengl()
        check(len(probed) == 1, 'GLX probe runs once')

        qtplatformcheck.xcb_opengl_usable = lambda: (True, '')
        fake_platform('xcb')
        check(widget.use_opengl(), 'X11 with usable GLX keeps OpenGL')

        os.environ[widget.RENDERER_ENV] = 'opengl'
        qtplatformcheck.xcb_opengl_usable = failing_probe
        fake_platform('xcb')
        check(widget.use_opengl(), 'BEAM_QT_RENDERER=opengl overrides the probe')
        os.environ[widget.RENDERER_ENV] = 'widget'
        fake_platform('windows')
        check(not widget.use_opengl(), 'BEAM_QT_RENDERER=widget still works everywhere')
    finally:
        widget.QGuiApplication = original_gui
        widget._opengl_probe_result = None
        qtplatformcheck.xcb_opengl_usable = original_probe
        if original_env is None:
            os.environ.pop(widget.RENDERER_ENV, None)
        else:
            os.environ[widget.RENDERER_ENV] = original_env


def main():
    try:
        import PySide6  # noqa: F401
    except ImportError:
        print('PySide6 not installed: Qt display smoke test skipped')
        return 0

    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.chdir(ROOT)
    temp_home = tempfile.mkdtemp(prefix='beam-qt-display-')
    os.environ['HOME'] = temp_home
    os.environ['USERPROFILE'] = temp_home
    os.environ['LOCALAPPDATA'] = temp_home
    sys.modules['wx'] = None  # one toolkit per process

    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])  # noqa: F841

    test_default_scene()
    test_caches_and_fade()
    test_cover_art_blackout_and_message()
    test_display_window()
    test_renderer_choice()
    benchmark()
    print('Qt display smoke test passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
