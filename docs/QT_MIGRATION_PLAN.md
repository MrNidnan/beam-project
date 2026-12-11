# Qt Migration Plan (wxPython → PySide6)

Status: proposal · Target toolkit: **PySide6 (Qt 6, LGPL)** · Owner: Beam maintainers

This plan moves Beam's desktop UI from wxPython to Qt in phases that each
ship on their own. Phases 0–2 are refactors that land in the existing wx app
and make it better even if the migration later stops. Qt code only appears
from Phase 3, behind a launch flag, until it reaches parity.

---

## 1. Why, and what must be true before starting

Expected gains:

- **Display rendering**: GPU-accelerated drawing (`QOpenGLWidget` / `QPainter`
  on an OpenGL surface), opacity applied at draw time
  (`QPainter.setOpacity`) instead of per-frame `wx.Image.AdjustChannels` +
  `wx.Bitmap` rebuilds, and `QPropertyAnimation` for fades/cross-fades.
- **Consistent layout**: Qt draws its own widgets, so dialogs lay out the same
  on Linux/GTK, Windows and macOS (removes the class of bugs fixed in v0.9.5:
  artist background editor cut off, DMX grid scrollbars, GTK negative-size
  assertions).
- **High-DPI / multi-monitor** handling, one stylesheet (QSS) for theming,
  model/view lists and tables for moods, rules and DMX palettes.

Costs to accept up front:

- Most of the UI is rewritten: ~8,100 lines across 22 wx UI files (inventory
  in section 7).
- Larger executables and slower one-file startup.
- New packaging surface: Qt platform plugins (xcb/wayland on Linux, cocoa on
  macOS) must be bundled by PyInstaller.

### Go / no-go gate (Phase 0)

Do not start Phase 3 until Phase 0 shows at least one of:

1. Fades/transitions on the native display miss frames at 1080p or 4K on a
   low-end Linux or Windows laptop, **or**
2. Linux layout bugs keep recurring after v0.9.5.

If neither holds, stop after Phase 2 and keep wx (Phases 1–2 still pay off).

---

## 2. Guiding rules

- **One toolkit per process.** wx and Qt each own the main event loop; they
  are never mixed in one process. During the migration `beam.py --ui=wx|qt`
  picks one; both share the same core.
- **Core never imports a toolkit.** Everything outside `bin/ui/` (settings,
  display data, players, network, DMX, history) must import neither `wx` nor
  `PySide6`. A smoke test enforces it.
- **Settings files are untouched.** `beamconfig.json`, profiles, moods,
  `dmxdevicedefs.json` and background libraries stay byte-compatible in both
  directions so users can switch `--ui` freely.
- **Parity before default.** The Qt UI becomes the default only after the
  parity checklist (section 6) passes on all three platforms.
- **Every phase merges to `development` and is releasable.**

---

## 3. Target architecture

```
beam.py ──► bin/app.py (toolkit-neutral bootstrap: settings, core, network)
              │
              ├── bin/core/            no toolkit imports
              │     scheduler.py       Scheduler protocol: call_later, repeat, call_on_ui_thread
              │     render_model.py    RenderFrame: background layers, text items, cover art, opacity
              │     images.py          image decode/scale helpers (bytes in, bytes/arrays out)
              │     displaydata.py     (moved) state + transitions, driven by Scheduler
              │     ...                nowplayingdata, songclass, textfit, playedhistory, network, DMX
              │
              └── bin/ui/
                    wx/                current UI, adapted to Scheduler + RenderFrame
                    qt/                new UI
                      app.py           QApplication, QtScheduler (QTimer), qasync if needed
                      display/         DisplayWidget (QOpenGLWidget), fullscreen window
                      mainwindow.py
                      settings/        settings pages and editors
```

The key seam is **`RenderFrame`**: a plain data description of what the
display shows at one moment (background layers with opacity/blend, positioned
and already-fitted text items, cover art rect, blackout/message overlay).
`bin/network/schema.py` already builds a similar snapshot for the browser
display; `RenderFrame` generalises it so the wx renderer, the Qt renderer and
the network display all draw from the same model.

---

## 4. Phases

### Phase 0 — Baseline and decision (small)

- Add frame-time instrumentation to the wx paint handler in
  `bin/dialogs/preferencespanels/displaypanel.py` (time per `OnPaint`,
  dropped frames during a transition), behind a debug setting.
- Extend `scripts/soak_layered_repaints.py` to record paint time per frame.
- Measure on: low-end Linux laptop (X11 and Wayland), Windows laptop, macOS;
  1080p and 4K; mood change with background cross-fade, slideshow rotation,
  artist overlay blend.
- Record results in this document and apply the go/no-go gate.

**Exit:** numbers recorded, decision made.

### Phase 1 — Remove wx from the core (medium, ships in wx)

Current wx usage outside the UI:

| File | wx usage | Replace with |
| --- | --- | --- |
| `bin/beamsettings.py` | `wx.FONTFAMILY_*`, `wx.FONTWEIGHT_*`, `wx.FONTSTYLE_*` dictionaries | Store font family/weight/style as strings (already the JSON format); map to toolkit constants inside each UI |
| `bin/displaydata.py` | `wx.Bitmap` legacy background, `wx.LogNull`, `wx.lib.delayedresult` workers, `wx.EVT_TIMER` defaults | `concurrent.futures.ThreadPoolExecutor` + `Scheduler.call_on_ui_thread` for results; background kept as path/bytes, decoded by the UI |
| `bin/mutagenutils.py` | `wx.Image` from cover-art bytes, `wx.Log` toggling | Return raw bytes + MIME type; the UI decodes |
| `bin/beamutils.py` | `wx.Display` window clamping | Move the function into `bin/ui/wx/` |
| `bin/mainframe.py` | `wx.Timer` for update, transition, rotate, message, status | Calls into `Scheduler` |

Steps:

1. Add `bin/core/scheduler.py` (protocol) and `bin/ui/wx/scheduler.py`
   (`wx.Timer` / `wx.CallAfter` implementation).
2. Convert `displaydata.py` and the timers in `mainframe.py` to the scheduler.
3. Strip wx from `beamsettings.py`, `mutagenutils.py` and `beamutils.py` as
   in the table above.
4. Add `scripts/smoke_core_no_toolkit.py`: import every module outside
   `bin/ui/` and `bin/dialogs/` with `wx` and `PySide6` blocked in
   `sys.modules`. Add it to `scripts/run_smoke_tests.py`.

**Exit:** wx app behaves exactly as before; the no-toolkit smoke test passes;
the DMX, background-pipeline and network smoke tests can run without wx
installed.

**Status: done.** Notes on what landed:

- `bin/core/scheduler.py`: `Scheduler` (`create_timer`, `call_later`,
  `repeat`, `call_on_ui_thread`, `run_in_worker`) and `ManualScheduler` for
  headless tests. `run_in_worker` uses a daemon thread per call, like
  `wx.lib.delayedresult` did, rather than a `ThreadPoolExecutor`: pool
  workers are joined at exit, so a hung player read would block closing Beam.
- `bin/ui/wx/`: `scheduler.py` (`WxScheduler`), `fonts.py` (font name →
  wx constant), `images.py` (cover-art/background decoding),
  `windowutils.py` (`keepWindowOnScreen`, `normalizeMacControlHeight`).
- `DisplayData(mainFrame, scheduler)` owns the transition and
  background-rotation timers; it keeps only the path of the legacy fallback
  background, and the panel decodes it.
- Cover art: `mutagenutils.readCoverArt()` returns `CoverArt(data, mime,
  source_path)`; `currentCoverArtImage` is now `currentCoverArt`.
- `bin/mainframe.py` is still the wx main window and is excluded from the
  no-toolkit test until it moves under `bin/ui/wx/` in Phase 5.
- New smoke tests: `smoke_core_no_toolkit.py`, `smoke_display_transitions.py`
  (transitions and the player-read worker run headless via `ManualScheduler`).

### Phase 2 — Toolkit-neutral render model (medium, ships in wx)

1. Define `RenderFrame` in `bin/core/render_model.py`.
2. Move layout decisions out of `displaypanel.py` into a pure builder:
   item positions, safe margins, `textfit.py` fitting (it already takes
   measurement callbacks, so the UI passes its font metrics in), background
   layer opacity/blend, cover-art placement.
3. The wx `DisplayPanel` draws a `RenderFrame` and makes no layout decisions.
4. Rebase `bin/network/schema.py` on the same builder so browser and native
   output cannot drift.
5. Add a golden test: fixed song + mood + profile → serialised `RenderFrame`
   JSON compared with a checked-in fixture.

**Exit:** visual output unchanged (manual side-by-side screenshots on the
three platforms); golden tests pass headless.

**Status: done (macOS verified; Linux/Windows screenshots pending).** Notes:

- `bin/core/render_model.py` has two stages:
  - `build_scene(display_data, for_network=False)` covers everything that
    doesn't depend on output size: which background layers to draw (resolved
    path, colour, opacity, replace/clear, readability blur and dim), fade
    multipliers, text and cover-art items in reflow order, blackout and the
    message.
  - `layout_render_frame(scene, w, h, measure, cover_art_size)` returns a
    `RenderFrame` with fitted, positioned text lines, the cover-art rectangle
    and the message panel geometry. The UI passes text measurement in as
    `measure(FontSpec, text) -> (w, h)`.
- The text-fitting and vertical safe-area code moved out of the wx panel
  unchanged. `DisplayPanel.Draw` now builds a frame and calls `drawFrame`. The
  panel still owns toolkit work only: decoding and scaling bitmaps, applying
  fade channels, cover-art masks, and caching `wx.Font` objects.
- `bin/network/schema.py` gets background, blackout and message from
  `build_scene(..., for_network=True)`. The snapshot JSON is unchanged, so
  `app.js` is untouched. The browser still lays out its own text from
  `displayItems`, because it has no access to the native font metrics.
- `scripts/smoke_render_frame.py` is the golden test, with the fixture in
  `scripts/fixtures/render_frames.json`. To regenerate the fixture after an
  intended layout change, run it with `--update`.
- Parity check: the old and new wx panels rendered five scenes at two sizes
  each to bitmaps on macOS, and the output was pixel-identical. Network
  snapshots from the old and new schema code were also identical.

### Phase 3 — Qt shell and packaging (small–medium)

1. Add `PySide6` to `requirements.txt` (pin a minor version, e.g. `6.8.*`).
   Keep `wxPython` until Phase 7.
2. `beam.py --ui=qt` (also `BEAM_UI=qt`) starts `bin/ui/qt/app.py`:
   `QApplication`, `QtScheduler` (`QTimer`, `QMetaObject.invokeMethod` /
   signals for cross-thread calls), tray-less main window with menu bar and
   status bar, starts the shared core and network service.
3. Network service: keep its own asyncio thread (current design). Use
   `qasync` only if a single loop becomes necessary.
4. Packaging: add a Qt build matrix entry to `.github/workflows/build.yml`
   and `release.yml` (PyInstaller collects PySide6 plugins; check `xcb` and
   `wayland` platform plugins and `libxcb-cursor0` on Ubuntu 22.04). Build Qt
   artifacts as `beam-qt-*` alongside the wx ones; do not publish them yet.
5. Add a smoke test that starts the Qt app with `QT_QPA_PLATFORM=offscreen`,
   loads settings, and exits cleanly.

**Exit:** Qt artifacts build in CI on Windows, Linux and macOS and open an
empty main window; offscreen smoke test passes.

**Status: implemented. The CI run on all three OSes has not happened yet; it
needs a push.** Notes:

- `bin/app.py` is the toolkit-neutral bootstrap. It handles the command line
  (`--ui`, `BEAM_UI`, `--smoke-test`), logging, settings and DMX
  start/stop. `BeamSession` holds the core that both UIs use: display data,
  network service, and the player-update timer. `beam.py` is now just the
  entry point. When the UI isn't chosen explicitly and its toolkit is
  missing, Beam falls back to the other UI, so a Qt-only build starts Qt.
- The wx `MainFrame` runs on `BeamSession`. Both UIs build the status-bar
  text with `bin/core/status.py`.
- `bin/ui/qt/`:
  - `app.py`: `QApplication`
  - `scheduler.py`: `QtScheduler`, using `QTimer` plus a queued signal for
    calls back to the UI thread
  - `mainwindow.py`: menu bar, status bar and placeholder central widget;
    `closeEvent` saves settings and stops the network service
- Dependency: `PySide6-Essentials==6.8.*`. It includes QtCore, QtGui,
  QtWidgets and QtOpenGL(Widgets), which Phase 4 needs.
- CI: `.github/actions/build-qt` is used by `build.yml` (job `build-qt`:
  Windows, Ubuntu 22.04, macOS 14) and `release.yml`. It installs the xcb
  and wayland runtime libraries and checks that `libqxcb.so` resolves. It
  then runs `scripts/smoke_qt_shell.py` from source and against the
  PyInstaller one-file binary (`--exclude-module wx`), and uploads
  `beam-qt-*`. The wx builds now pass `--exclude-module PySide6`.
- `scripts/smoke_qt_shell.py` blocks wx in the child process, so it fails if
  `--ui=qt` imports wx. It also checks that `QtScheduler` timers fire and
  that worker results come back on the UI thread.
- Verified locally on macOS: offscreen smoke test from source; a PyInstaller
  build of 40 MB with no wx modules and the cocoa/offscreen plugins bundled,
  whose packaged binary passes the smoke test; the network display serving
  under Qt; the wx UI and fallback paths.

### Phase 4 — Qt display renderer (large, the main payoff)

1. `DisplayWidget(QOpenGLWidget)` that paints a `RenderFrame` with `QPainter`.
   - Backgrounds: decode once into `QImage`/`QPixmap`, scale once per output
     size, cache keyed by (path, size); opacity via `setOpacity`, blend via
     `setCompositionMode`.
   - Text: `QFont`/`QFontMetricsF` passed to `textfit.py` as the measure
     callbacks; draw with `drawText` / `QStaticText` caching.
   - Cover art with outline, blackout, quick-message overlay.
2. Transitions: `QVariantAnimation` drives frame opacity; repaint only during
   animations (no constant timer when idle).
3. Display window: frameless fullscreen on a chosen screen (`QScreen`),
   double-click/keyboard toggle as in `displayframe.py`, follows screen
   hot-plug.
4. Compare with Phase 0 numbers on the same machines.

**Exit:** display parity items in section 6 pass; transitions meet the frame
budget (16.7 ms at 60 Hz) on the Phase 0 low-end machine at 1080p.

**Status (implemented):**

- `bin/ui/qt/display/renderer.py` — `QtFrameRenderer` paints a
  `RenderFrame` with `QPainter`. It measures text with `QFontMetricsF` (the
  core's `measure` callback) and caches fonts, measurements and
  `QStaticText`. Background images are decoded once and scaled once per
  output size and device pixel ratio. Transition opacity is applied at draw
  time with `setOpacity`; fade-to-black is one black wash over the finished
  background. Cover art is masked once per song and size.
- `bin/ui/qt/display/widget.py` — `OpenGLDisplayWidget` (`QOpenGLWidget`,
  vsync) by default and `RasterDisplayWidget` (`QWidget`) as the fallback.
  Both share the same paint code. `BEAM_QT_RENDERER=opengl|widget` forces
  one; the offscreen/minimal platforms use the raster widget.
  `BEAM_PAINT_STATS=1` logs paint times (avg/p95/max/frames over 16.7 ms).
- `bin/ui/qt/display/window.py` — `DisplayWindow`, the counterpart of
  `displayframe.py`:
  - F11 or double-click toggles full screen; Esc leaves it.
  - The right-click menu offers full screen, "Show on screen" and hide.
  - Closing the window only hides it.
  - Hot-plug: if its screen disappears, the window moves to the primary
    screen and stays full screen. It returns when that screen comes back.
  - The chosen screen is kept for the session only. It is not stored in
    the settings, because the settings files must stay byte-compatible with
    the wx UI.
- `bin/ui/qt/mainwindow.py` — the display preview, plus Display and
  Blackout buttons (they log to Played History as in wx). `refreshDisplay`
  repaints both widgets, and the status bar shows the real display state.
- **Deviation: no `QVariantAnimation`.** The fade state machine stays in
  `DisplayData` (shared with wx and with the network snapshot). Instead,
  `Scheduler.animation_frame_ms` sets its frame interval: 33 ms in wx, and
  16 ms with a precise timer in `QtScheduler`. Timers run only during a
  transition, and an idle display does not repaint (measured: 0 paints in
  1.5 s idle, about 60 paints per second during a fade).
- `bin/core/images.py` holds the rounded-corner mask, vectorised with numpy
  and identical to the old per-pixel loop for every pixel. The wx renderer
  uses it too, which removes the per-song UI stall.
- Behaviour fix: in Qt, fade-to-black also darkens colour layers and the
  legacy background. wx only darkened image layers.
- `scripts/smoke_qt_display.py` (run in CI, offscreen) checks:
  - pixels, text fitting, cover-art masking, blackout and the message;
  - that a 60-frame fade decodes and scales nothing;
  - the display window's full-screen and hide behaviour;
  - it also prints paint times.

**Comparison.** Phase 0 was skipped, so there are no baseline numbers from
the low-end machines yet. The numbers below are from one Apple-silicon Mac,
for the default mood during a fade, painting into an image (wx: `wx.GCDC`;
Qt: software raster, no GPU):

| Output | wx | Qt |
|---|---|---|
| 1920×1080 | 30.5 ms/frame | 6.9 ms/frame |
| 3840×2160 | 123 ms/frame | 14.5 ms/frame |

Screenshots of the same scenes on Cocoa match wx: same layout, the same
line breaks and ellipsis points, and the same font sizes (point semantics
match on each platform). They differ only on antialiased text edges: about
3% of pixels, mean channel difference under 7. The offscreen platform uses
96 DPI, so text there renders 4/3 larger than on macOS.

Still open:
- the frame budget on a low-end/Linux machine;
- parity checks on real multi-monitor hardware: full screen on a chosen
  monitor, hot-plug, Wayland;
- the OpenGL widget on Windows and Linux drivers. CI only exercises the
  raster path.

### Phase 5 — Main window and small dialogs (medium)

Port in this order (smallest first, to settle patterns and the shared widget
helpers): `messagedialog`, `closedialog`, `helpdialog`, `aboutdialog`,
`logviewerdialog`, `timercombobox`, then `mainframe` (menu, status bar,
Settings list-book → `QListWidget` + `QStackedWidget`, display preview).

Create `bin/ui/qt/widgets/` for shared pieces: labelled form rows, colour
picker button, font picker, file/folder picker with elided path label,
image-preview label.

**Exit:** Qt app can be used for a full session with the default settings
(start, choose player, open display, blackout, message, close).

### Phase 6 — Settings pages and editors (large)

Port in this order; each item is one PR with its own parity check:

1. `basicsettingspanel` (largest form; settles the form helpers)
2. `profilespanel`, `tagspreviewpanel`
3. `rulespanel` + `editruledialog` — rules as `QAbstractTableModel` + `QTableView`
4. `moodspanel` + `editmooddialog` (`MoodEditorPanel`) + `editlayoutitemdialog`
   — keep the current embedded-editor design and its save-on-switch rules
5. `editartistbackgrounddialog` (`ArtistBackgroundEditorPanel`)
6. `defaultlayoutpanel`
7. `dmxcontrolspanel`, `adddmxdevicedialog`, `editdmxdevicedialog` — palette as
   a model + `QTableView` with a 0–255 `QStyledItemDelegate`

**Exit:** every settings page available in Qt; editing in Qt and reopening in
wx (and back) loses nothing.

### Phase 7 — Cutover and wx removal

1. Release N: Qt is the default; `--ui=wx` still available; both artifacts
   published; release notes ask for feedback.
2. Release N+1: if there are no blocking Qt issues, delete `bin/dialogs/`,
   `bin/ui/wx/`, the `wxPython` dependency and the wx CI jobs; update
   `BUILD.md`, `docs/BUILD_MACOS.md`, `DEVELOPER.md` and the wiki screenshots.

---

## 5. Widget mapping cheat sheet

| wx | Qt |
| --- | --- |
| `wx.Frame` / `wx.Dialog` | `QMainWindow` / `QDialog` |
| `wx.Panel` + `wx.BoxSizer` / `FlexGridSizer` | `QWidget` + `QVBoxLayout` / `QHBoxLayout` / `QFormLayout` / `QGridLayout` |
| `wx.ScrolledWindow` | `QScrollArea` |
| `wx.Listbook` | `QListWidget` + `QStackedWidget` |
| `wx.ListCtrl` (report) | `QTableView` + `QAbstractTableModel` |
| `wx.grid.Grid` | `QTableView` + model + delegate |
| `wx.ComboBox(CB_READONLY)` | `QComboBox` |
| `wx.SpinCtrl` / `wx.Slider` | `QSpinBox` / `QSlider` |
| `wx.StaticText(ST_ELLIPSIZE_MIDDLE)` | `QLabel` + `QFontMetrics.elidedText` |
| `wx.FileDialog` / `wx.DirDialog` | `QFileDialog.getOpenFileName` / `getExistingDirectory` |
| `wx.MessageDialog` | `QMessageBox` |
| `wx.Timer` / `wx.CallAfter` | `QTimer` / queued signal or `QMetaObject.invokeMethod` |
| `wx.lib.delayedresult` | `concurrent.futures` + signal back to UI thread |
| `wx.BufferedPaintDC` drawing | `QPainter` in `paintEvent` (`QOpenGLWidget` for the display) |
| `wx.Image.AdjustChannels` (alpha) | `QPainter.setOpacity` |
| `wx.Display` | `QScreen` / `QGuiApplication.screens()` |

---

## 6. Parity checklist (gate for Phase 7)

Display

- [ ] All moods render identically to wx (side-by-side screenshots, default + 2 user profiles)
- [ ] Background types: keep existing, colour, single image, slideshow (linear/random, all intervals)
- [ ] Artist background mappings: blend (opacity), replace, off; cover-art fallback
- [ ] Mood transitions and background cross-fades; no flicker
- [ ] Text: safe margins, adaptive size, `MaxLines`, long unbreakable words, left/right corner items
- [ ] Cover art with outline
- [ ] Blackout, quick message with expiry, status ticks
- [ ] Fullscreen on chosen monitor; monitor hot-plug; double-click toggle
- [ ] Browser display output unchanged (shares `RenderFrame`)

App

- [ ] Every player module on each OS (MPRIS, SMTC, foobar, Mixxx, VirtualDJ, Icecast, …)
- [ ] Network display start/stop/port change from settings
- [ ] DMX output (Linux/macOS), device add/edit/delete
- [ ] Played History files written
- [ ] Settings round-trip between `--ui=wx` and `--ui=qt`
- [ ] High-DPI (150 %, 200 %) and mixed-DPI monitors
- [ ] Linux X11 and Wayland, Windows 10/11, macOS (Apple Silicon + Intel)
- [ ] Packaged one-file builds start in an acceptable time on all three OSes

---

## 7. Inventory (lines, at time of writing)

Toolkit-coupled core (Phase 1): `beamsettings.py` 881 · `displaydata.py` 1010 ·
`mutagenutils.py` 357 · `beamutils.py` 274 · `beam.py` 137

UI to port (Phases 4–6):

| File | Lines | Phase |
| --- | --- | --- |
| `preferencespanels/displaypanel.py` | 1044 | 4 |
| `dialogs/displayframe.py` | 164 | 4 |
| `mainframe.py` | 571 | 5 |
| `messagedialog`, `closedialog`, `helpdialog`, `aboutdialog`, `logviewerdialog`, `timercombobox` | 621 | 5 |
| `preferencespanels/basicsettingspanel.py` | 1361 | 6 |
| `profilespanel.py`, `tagspreviewpanel.py` | 364 | 6 |
| `rulespanel.py`, `editruledialog.py` | 551 | 6 |
| `moodspanel.py`, `editmooddialog.py`, `editlayoutitemdialog.py` | 1818 | 6 |
| `editartistbackgrounddialog.py` | 398 | 6 |
| `defaultlayoutpanel.py` | 427 | 6 |
| `dmxcontrolspanel.py`, `adddmxdevicedialog.py`, `editdmxdevicedialog.py` | 773 | 6 |

Unaffected: player modules (`bin/modules/**`), `nowplayingdata.py`,
`songclass.py`, `textfit.py`, `playedhistory.py`, `profilesettings.py`,
`backgroundassets.py`, `bin/network/**` (except the Phase 2 schema rebase),
`bin/DMX/**`, `resources/web/tablet`.

---

## 8. Risks

| Risk | Mitigation |
| --- | --- |
| Visual drift between renderers | `RenderFrame` golden tests (Phase 2) + screenshot comparison in parity checklist |
| PyInstaller misses Qt plugins / Linux libs | Phase 3 builds artifacts early; smoke-launch the packaged binary in CI with `QT_QPA_PLATFORM=offscreen` |
| OpenGL unavailable (VMs, old drivers) | Fallback to plain `QWidget` + `QPainter` renderer, selectable in settings |
| Wayland window placement (fullscreen on a given screen) | Use `QWindow.setScreen` + `showFullScreen`; test on GNOME and KDE |
| Cross-thread UI calls from player/network threads | All core → UI calls go through `Scheduler.call_on_ui_thread`; lint for direct widget access from threads |
| Long-lived branch rot | Phases 0–2 merge to `development` immediately; Qt code lives in `bin/ui/qt/` behind `--ui=qt`, also merged continuously |
| Scope creep (redesign during port) | Port first at parity; UX redesigns are separate issues after Phase 7 |
