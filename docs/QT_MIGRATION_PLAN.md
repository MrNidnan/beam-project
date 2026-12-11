# Qt Migration Plan (wxPython → PySide6)

Status: Phases 1–6 done, Phase 7 Release N done (Qt default in v1.0.0) · Target toolkit: **PySide6 (Qt 6, LGPL)** · Owner: Beam maintainers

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
- **Settings files stay compatible.** `beamconfig.json`, profiles, moods,
  `dmxdevicedefs.json` and background libraries keep their keys and meaning
  in both directions, so users can switch `--ui` freely. Until Phase 8, new
  keys may be added (wx keeps keys it does not know), but none may be
  renamed or removed (see Phase 4.5).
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

### Phase 4.5 — Settings UX spec (small, decides Phases 5–6)

Phases 5–6 rewrite every settings page. This phase settles the target design
first, so that each page is ported straight into it, not ported 1:1 and then
redesigned. The phase produces this section plus a settings schema in core;
it ships no Qt pages.

#### Problems in the current settings UI

1. **Navigation.**
   - There are seven sidebar pages, and Preview is one of them, so the
     preview disappears while you edit.
   - "Layout" holds Moods and Artist Backgrounds.
   - "Tags" is a debug view.
   - "Settings" mixes the player, logging, played history, the network
     display and render tuning.
2. **Player settings.** Every player's group is always visible, each one
   labelled "Used only when X is selected", and each has its own *Run test*
   button.
3. **Five ways for a change to take effect:**
   - most fields apply live;
   - dirty settings are saved automatically;
   - there is also a *Save* button;
   - the network display has its own *Apply* button;
   - the Icecast port says "Restart Beam after changing";
   - and Profiles asks about "unsaved changes".

   The network *Apply* button is there for a reason; see *Listeners keep an
   explicit Apply* below.
4. **Layout items are edited blind.**
   - Position and size are bare numbers.
   - Templates use raw `%Tokens` with no list to pick from.
   - *Hide when* needs the token typed again.
   - An empty *Font* silently means a serif font.
5. **Ordering and conditions.**
   - Moods and rules are ordered with an "order" spin box.
   - The mood match condition (`Type`, `Field1..3`, `PlayState`) is hard to
     read. The rules list already shows rules as sentences, but the editor
     does not.
6. **Three background editors** (mood, default layout, artist background),
   each with its own browse, import and slideshow code.
7. **Internal values are exposed.**
   - Corner radius and feather take the text `'auto'` or a number.
   - Outline alpha is a 0–255 number.
   - The background cache limit is something users should not need to set.
8. **Dead code.** `defaultlayoutpanel.py` (427 lines) is not shown: it is
   commented out in `mainframe.py`.

#### Compatibility limit while both UIs ship

Until Phase 7, the JSON must keep working in wx:

- **Allowed:** any change to how a setting is shown or edited, as long as it
  writes the same JSON.
- **Allowed:** new keys added to the settings file. `BeamSettings.dumpConfig`
  writes the whole loaded dict back, so wx keeps keys it does not know.
- **Not allowed:** renaming or removing keys, or changing their type or
  meaning. That waits for Phase 8.

Every item below fits inside this limit unless it is marked *new key*.

#### Target design

**Main window.**
- A live bar stays visible at all times.
- The preview stays visible next to the editor.
- There are five pages instead of seven.

```
┌───────────────────────────────────────────────────────────────────────┐
│ File  View  Help                                                      │
├───────────────────────────────────────────────────────────────────────┤
│ ● Foobar2000 · Playing · Mood: Vals   [Display ▾] [Blackout] [Message]│  ← live bar
├──────────────┬────────────────────────────────────────────────────────┤
│ ▸ Player     │                          │                             │
│   Moods &    │      page editor         │     live preview            │
│   Layout     │      (form / list)       │     (click to select,       │
│   Rules      │                          │      drag to move)          │
│   Profiles   │                          │                             │
│   DMX        │                          │                             │
├──────────────┴────────────────────────────────────────────────────────┤
│ Profile: Milonga night · saved automatically · Network: 192.168.1.4   │
└───────────────────────────────────────────────────────────────────────┘
```

- *Display ▾* opens or hides the display window. Its menu lists the screens
  and the full-screen option.
- *Message* opens the quick-message popover.
- **Help → Troubleshooting** holds Tags (now-playing tags), the Log viewer
  and the Log level.
- **View → Sharing & history** (or a small dialog) holds the played history
  and the network display.
- On a narrow window the preview folds under the editor (a `QSplitter` that
  remembers its sizes).

**Player page.** Only the selected player's panel is shown, in a
`QStackedWidget`. One *Test connection* button reports the detected app,
the play state and the current metadata inline.

```
Media player   [ Foobar2000           ▾]
               ┌ Beefweb URL  [http://localhost:8880/api/        ]
               │ Username     [            ]  Password [        ]
               └ [Test connection]  ✓ Playing — Di Sarli · El amanecer
Refresh        ──●────── 4 s        Max tanda length  ──●── 4 songs
```

**One save behaviour.**
- Ordinary fields apply live and save automatically. The *Save* button goes.
- Invalid input is shown on the field and never stored.
- A profile is an explicit snapshot: *Save to profile* and *Revert to
  profile*. A dot in the status bar shows changes since the last profile
  save, instead of a modal prompt.
- **Exception: settings that open a network socket** keep an explicit
  *Apply*, as described next.

**Listeners keep an explicit Apply** (the network display and Icecast).

Changing a listener live caused real bugs:
- the network display leaked its port, and the port drifted between profiles
  (`23692db`);
- enabling or disabling the network display did not start or stop it
  cleanly (`a1a1f56`);
- the Icecast listener thread had problems of its own (`c78b2df`).

Applying these fields live, even with a debounce, would bring those bugs
back:
- typing `8765` would try to bind ports 8, 87 and 876 on the way;
- changing a spin box from code (a profile switch or a settings reload)
  would fire change events and restart the socket.

The rule for these two groups:

- **Staged fields.** Edits to host, port or enable are held in the form. They
  are not written to settings, and the running listener is not touched,
  until *Apply* is pressed.
  - The group shows "Unapplied changes", with *Apply* and *Revert*.
  - The label "Restart Beam after changing" goes.
- **Apply is one transaction, run in the core and off the UI thread** with
  `run_in_worker`:
  1. validate;
  2. stop the old listener and wait until its socket is closed;
  3. bind the new one;
  4. only then write the settings and mark them dirty.
- **Failure handling.** If binding fails (port in use, bad host), restart the
  previous listener and report the error inline ("Port 8765 is in use"). The
  settings stay unchanged.
- **Status line.** The group always shows the live state, for example
  "Listening on 192.168.1.4:8765 · 2 browsers" or "Stopped", so the user can
  see what is running.
- **Programmatic loads never apply.** A profile switch or a settings reload
  fills the fields under `QSignalBlocker`. That is the Qt form of the wx
  `_suspendFieldEvents` guard from `23692db`. Switching profile then runs
  the same Apply transaction once, with the profile's values; it never fires
  per-field restarts.

**Moods & Layout page.**

```
Moods (drag to reorder)        │ Mood: Vals                                  │
 ☑ Cortina                     │ When  [Genre ▾] [is ▾] [Vals, Vals Criollo] │
 ☑ Vals                        │ Play state [Playing ▾]  Show for [0] s      │
 ☑ Milonga                     │ Background  (shared picker, see below)      │
 ☐ Last tanda                  │ Text items                                  │
 ☑ Default (always last)       │  ☑ %Artist        ☑ %Title    [+ Add]       │
Artist backgrounds  [Enable ☐] │ Lighting  U1 [■] U2 [■]                     │
```

- **Reordering.** Drag and drop changes the list order. Order already comes
  from the list, so the schema does not change.
- **Condition sentence.** The condition editor writes the same `Type`,
  `Field1..3` and `PlayState` values.
- **Text items.**
  - Selecting an item on the list or on the preview opens its editor inline,
    with no modal dialog.
  - Dragging on the preview writes the same `Position` percentages, snapped
    to whole numbers.
  - Hit-testing comes from `RenderFrame.texts`, which already holds every
    laid-out line.
  - Template fields get a token picker with autocomplete. It shows sample
    values from the current song (the data behind the Tags view).
  - *Hide when* defaults to the first token in the template.
  - Font uses a `QFontComboBox` with an explicit *Default (serif)* entry,
    which writes `""`.
- **Shared background picker** (`bin/ui/qt/widgets/backgroundpicker.py`):
  keep existing / colour / image / slideshow (folder, interval, random) /
  cover art, plus readability. The mood editor and the artist-background
  editor both use it.

**Rules page.**
- Drag to reorder.
- The editor switches its fields by rule type, with the condition written as
  a sentence.
- A *Try on current song* panel shows the tags before and after the rule.
  Rules are pure core code, so this is a direct call.

**Advanced display options** (moved under View → Display options).
- Corner radius and feather are sliders with an *Auto* checkbox. They still
  write `'auto'` or an int.
- Outline opacity is shown in %, but still stored as 0–255.
- The background cache limit is sized automatically and hidden. The key is
  still written, for wx.

**Display screen** (*new key*). `DisplayWindow.Screen` holds the screen name
the display last went full screen on. The window reopens there; if that
screen is missing, it uses the primary screen.

#### Settings schema in core (`bin/core/settings_schema.py`)

A declarative list of field descriptors. Each descriptor has:
- a key path, type, range or choices, and default;
- the label, help text and unit;
- a visibility condition (for example `Module == 'Foobar2000'`);
- an `apply` mode:
  - `live` (the default) writes the value at once;
  - `staged` belongs to a group with an *Apply* transaction, such as the
    network display or the Icecast listener.

Programmatic updates to a form never emit edits; this is enforced in the
form helper, not left to each page.

The Qt helpers in `bin/ui/qt/widgets/` (Phase 5) build forms from it.
Validation lives there too, so wx, Qt and later the web UI all use the same
rules. This replaces most of `basicsettingspanel.py`'s 1362 lines. Lists
(moods, rules, DMX palettes) keep their own model classes; the schema covers
their detail forms.

#### Deliverables

- [ ] This section reviewed and agreed (the page layout and the save
      behaviour are the decisions that matter).
- [x] `bin/core/settings_schema.py` covers the Player, Sharing & history and
      Advanced pages, with a round-trip test: load, edit, dump, and the
      unchanged keys stay byte-identical.
- [x] Core: one listener-apply transaction (stop, wait for the socket to
      close, bind, roll back on failure), used by the network service and
      the Icecast module. Smoke test: apply the same port repeatedly, switch
      ports back and forth, apply a port that is in use. No leaked sockets,
      the previous listener survives a failure, and the settings are
      unchanged after a failure.
- [ ] Wireframes above updated if review changes them; screenshots of the
      real pages replace them during Phase 6.

**Exit:** design agreed; the schema and its round-trip test merged; Phases
5–6 below reference this section.

**Status (code deliverables implemented; design review pending):**

- `bin/core/settings_schema.py` describes 33 fields across four pages:
  Player, Sharing & history, Display options and Troubleshooting.
  - Each field has its JSON path, stored encoding, range or choices,
    label, help, unit, visibility rule and apply mode (`live` or `staged`).
  - `read`/`validate`/`write` convert between the values a form shows and
    the stored values. Booleans stay `'True'`/`'False'`; corner radius and
    feather stay `'auto'` or an int.
  - `SettingsAccess` writes live fields and marks the settings dirty only
    when a value really changes.
  - `StagedGroup` holds the edits for the network display or the Icecast
    listener until Apply, with `has_changes`, `revert` and `commit`. Staged
    fields cannot be written live.
- `scripts/smoke_settings_schema.py`:
  - every field addresses a key in the default config;
  - reading and writing back every field keeps the file byte-identical;
  - for every field, a schema write produces exactly the JSON of the
    `BeamSettings` setter the wx UI calls, and touches only that key (a
    deliberately broken field fails it);
  - it also checks visibility, validation messages, dirty tracking and
    staged groups.
- `bin/core/listeners.py` holds `apply_listener`, the transaction:
  1. validate;
  2. if the requested listener is already running, do nothing;
  3. stop, then wait until the port is released;
  4. bind the new listener;
  5. if the bind fails, restart the previous listener and return the error;
  6. commit the settings only after a successful bind.

  It also has `describe_bind_error` ("Port 8765 is in use by another
  program.") and a port probe that uses `SO_EXCLUSIVEADDRUSE` on Windows.
- `BeamNetworkService`:
  - `start_and_wait` binds synchronously and reports the error;
  - `stop()` returns whether the port was released;
  - new `active_listener()`, `configured_listener()`, `client_count()` and
    `apply_config(config, commit)`;
  - a failed bind logs one line, not a traceback.
- `icecastmodule`:
  - a lock shared by `run()` (the read thread) and `apply_port(port,
    commit)`;
  - while the listener runs, Apply moves it or rolls it back; while it is
    idle, the port is only checked and saved;
  - fixed a race: `run()` could hold a port it read before the commit and
    rebind the old port (a test fails if this fix is removed).
- **wx now uses the transaction.**
  - The Apply button (and the enable toggle) in `applyNetworkServiceState`
    call it.
  - On failure the previous listener keeps running, the settings and the
    panel are reset to it, and a message box explains why.
  - A failure during a profile switch is only logged. The settings are not
    rewritten, so one profile's port never leaks into another.
  - The Icecast help text no longer says "Restart Beam" (the listener
    already rebinds within one refresh).
- `scripts/smoke_listener_apply.py`, run on the real listeners:
  - same port re-applied 5×, forced re-apply 3×, ports switched back and
    forth 8× (network display) and 6× (Icecast);
  - no file descriptors leaked;
  - a busy port and an invalid host each fail with a message, keep the old
    listener serving and leave the settings untouched;
  - disabling releases the port.

  Both new tests are in `run_smoke_tests.py` for Linux and Windows.
- Known: `smoke_network_display_port.py` is flaky on macOS because its probe
  binds without `SO_REUSEADDR` and hits TIME_WAIT. It fails on HEAD as well,
  which is why it skips macOS.

### Phase 5 — Main window and small dialogs (medium)

Port in this order (smallest first, to settle patterns and the shared widget
helpers): `messagedialog`, `closedialog`, `helpdialog`, `aboutdialog`,
`logviewerdialog`, `timercombobox`, then `mainframe`. Build `mainframe` in
the Phase 4.5 layout:
- the live bar;
- five pages in a `QListWidget` + `QStackedWidget`;
- the preview in a `QSplitter`;
- the Help → Troubleshooting and View menus;
- the status bar showing the profile and the save state.

Create `bin/ui/qt/widgets/` for shared pieces:
- schema-driven form rows (Phase 4.5 settings schema);
- a colour picker button and a font picker (`QFontComboBox` + *Default*);
- a file/folder picker with an elided path label;
- an image-preview label;
- the shared background picker;
- a `%Token` line edit with autocomplete.

**Exit:** Qt app can be used for a full session with the default settings
(start, choose player, open display, blackout, message, close).

**Status (implemented, offscreen-tested on macOS; not yet tried on real
Windows/Linux desktops):**

- `bin/ui/qt/mainwindow.py` uses the Phase 4.5 layout:
  - **Live bar** (`livebar.py`): a state dot and "player · play state · mood",
    then *Display ▾* (click to show or hide; the menu has full screen and the
    list of screens), *Blackout*/*Resume*, and *Message*. While a message is
    shown, the button reads "Clear message (N s)".
  - **Pages:** Player, Moods & Layout, Rules, Profiles, and DMX on
    Linux/macOS only, as in wx. The pages are a `QListWidget` +
    `QStackedWidget`. (Moods & Layout, Rules, Profiles and DMX were
    placeholders until Phase 6.)
  - **Preview:** in a `QSplitter`, kept at 16:9. Below 900 px of width it
    moves under the page. Splitter sizes and the window geometry are saved
    in `~/.beam/qt-ui.ini`, which holds only window state. The settings files
    are not touched.
  - **Menus:** View → *Display options…* and *Sharing & history…* (the
    schema forms) and display show/hide/full screen (F11). Help → *Beam
    help*, *Troubleshooting* (*Tags…*, *Log viewer…*, *Log level*) and
    *About*.
  - **Status bar:** "Profile: X · saved automatically / saving…" (a "●" after the name since Phase 6.2) and
    the network display address. Dirty settings are written every 2 s
    (`autosave`), so there is no *Save* button. Saving still means "save the
    active profile", as in wx. The snapshot/revert profile model came in
    Phase 6.2.
  - **Quit:** asks for confirmation only while the display is shown (the old
    `closedialog`/`onClose` behaviour).
- Dialogs, in `bin/ui/qt/dialogs/`:
  - `messagedialog.py`: *Show* stays disabled for an empty message.
  - `htmldialogs.py`: About and Help in a `QTextBrowser`; links open in the
    system browser.
  - `logviewer.py`: tails the log through the new `bin/core/logtail.py`, and
    also offers the log level.
  - `tagsview.py`: the Tags view; it refreshes every 2 s while open.
- Shared widgets, in `bin/ui/qt/widgets/`:
  - `forms.py`: `SchemaForm` builds sections and rows from the settings
    schema.
    - Editors by field kind: check box, spin box, slider (with unit and
      scale), percent, *Auto* + slider, line edit, path, choice.
    - Live fields are written on a valid edit. Invalid input is shown under
      the field and never stored.
    - `reload()` never writes, because editors only report user input and
      programmatic updates run with signals blocked.
    - Staged groups get "Unapplied changes", *Apply*, *Revert*, an inline
      result and a live status line. Apply runs the core transaction on a
      worker and writes the settings only on success.
  - `pickers.py`: `ElidedLabel`, `PathPicker` (editable or label + *Browse*),
    `ColourButton` (round-trips the `FontColor` "(r, g, b, a)" text),
    `FontPicker` (*Default (serif)* writes `""`; a font that is not installed
    is kept) and `ImagePreviewLabel`.
  - `timercombobox.py`: the slideshow interval chooser.
  - `tokenedit.py`: `TokenLineEdit`, which completes `%Tokens` and shows each
    token's value for the current song.
  - `backgroundpicker.py`: the shared background picker. Moods get keep
    (with readability), colour, image and slideshow; artist backgrounds get
    image and slideshow. It writes the same keys as the wx editors, and an
    artist background never gets a `BackgroundMode`. Choosing a file outside
    the library asks whether to import it or keep the external path.
    "Cover art" is not a stored background mode, so the picker does not offer
    it; the cover-art fallback stays an artist-background setting.
- Ahead of Phase 6.1: the Player page, *Sharing & history* and *Display
  options* are already built from the schema. The Player page shows only the
  selected player's fields, and the network display and the Icecast port use
  the staged Apply/Revert. Still to do in 6.1: *Test connection*, the SMTC
  source dropdown, and the Mixxx default-path hint.
- New toolkit-neutral core modules, which the wx UI may adopt:
  - `bin/core/tags.py`: the token list, values, and `first_token` for the
    *Hide when* default;
  - `bin/core/about.py`: the About HTML, now used by the wx About dialog too;
  - `bin/core/logtail.py`: the log tail reader;
  - `bin/core/colors.py`: the `FontColor` text format;
  - `bin/core/background_options.py`: background modes, intervals and the
    keys each mode writes.
- `scripts/smoke_qt_mainwindow.py` runs offscreen with wx blocked. It is in
  `run_smoke_tests.py` and the `build-qt` CI action. It checks:
  - the layout and menus, and the narrow fold;
  - a full session: choose a player, display, blackout, message, autosave and
    close;
  - that reload never writes;
  - invalid input;
  - the slider, percent and *Auto* encodings;
  - network Apply: success, a busy port (the old listener and the settings
    survive, and the error is shown inline), Revert and disable;
  - every dialog and widget listed above.

### Phase 6 — Settings pages and editors (large)

Port each page straight into its Phase 4.5 design. Each item is one PR. Its
parity check is behavioural: the same edits in wx and Qt produce the same
JSON. Screenshots are not expected to match.

1. `basicsettingspanel`. It splits into the Player page, *Sharing & history*
   and *Display options*, all built from the settings schema. The *Save* button
   is removed. The network display and the Icecast port keep a staged
   *Apply*/*Revert* backed by the core transaction, which replaces the
   Icecast "restart Beam" note.
2. `profilespanel` (snapshot plus *Revert to profile*). `tagspreviewpanel`
   moves to Help → Troubleshooting.
3. `rulespanel` + `editruledialog`: rules as a `QAbstractTableModel` and a
   `QTableView`, with drag reordering, an inline editor and *Try on current
   song*.
4. `moodspanel` + `editmooddialog` (`MoodEditorPanel`) + `editlayoutitemdialog`:
   - drag reordering and the condition sentence;
   - inline text-item editor and token picker;
   - selecting and dragging text items on the preview (one follow-up PR).
   Keep the current save-on-switch rules.
5. `editartistbackgrounddialog` (`ArtistBackgroundEditorPanel`), on the
   shared background picker.
6. `dmxcontrolspanel`, `adddmxdevicedialog`, `editdmxdevicedialog`: the palette
   as a model and a `QTableView` with a 0–255 `QStyledItemDelegate`.

`defaultlayoutpanel` is not ported. It is unused (commented out in
`mainframe.py`) and is deleted with the wx code in Phase 7.

**Exit:** every settings page available in Qt; editing in Qt and reopening in
wx (and back) loses nothing.

**Status (implemented, offscreen-tested on macOS; not yet tried on real
Windows/Linux desktops or round-tripped by hand through wx):**

- All pages are real; `pages/placeholder.py` is gone. Each page sits in a
  scroll area, so pages never widen the window past the narrow fold.
- **Layout change from Phase 5:** the preview moved under the page list (a
  320 px sidebar, preview at 16:9), so the page gets the whole right side.
  Under the preview, a caption reads "Live preview · Blackout · Message
  (N s) · display hidden". Below 900 px the sidebar goes above the page,
  with the list and the preview side by side. The splitter state is saved
  under new `sidebar/…` keys in `qt-ui.ini`.
- Lists and tables (rules, moods, text items, artist backgrounds, profiles,
  DMX fixtures, *Try on current song*) are as tall as their rows plus one
  empty row (`widgets/listmodels.fit_to_rows`). The page scrolls instead of
  the list, and a new row shows without scrolling. Pages are one column, with
  no inner splitters.
- **Edits apply live.** Pages edit the settings dicts in place, call
  `markDirty()` and `MainWindow.applySettingsEdit()`: the preview repaints
  at once, and the song is reprocessed (rules, mood choice) 150 ms after the
  last edit. Autosave writes them, as in Phase 5. This replaces wx's
  save-on-switch and *Save*/*Cancel*: nothing is lost on switching moods,
  text items or pages, and reloading a page never writes.
- **6.1 Player page leftovers** (`pages/settingsforms.py`):
  - *Test connection* runs `bin/core/player_test.py` on a worker thread and
    shows "✓/✗ summary" inline, with details on demand. It covers Mixxx,
    Now Playing, Foobar2000, VirtualDJ, Icecast (the live listener or a port
    probe), and a fresh `readData` for the others. It never raises.
  - The Now Playing source is a dropdown: *Active session*, the detected
    sessions (*Detect* runs on a worker), and the configured app even when
    it is not running. It writes `SMTC.PreferredApp` (empty for *Active
    session*).
  - The Mixxx database path shows the platform default as its placeholder.
  - `SchemaForm` takes `editors={key: factory}` for custom field editors and
    exposes `sectionBoxes`.
- **6.2 Profiles page** (`pages/profiles.py`):
  - The profile file is still written by autosave (wx keeps working). The
    snapshot is a new file, `profiles/snapshots/<id>.json`, written only by
    *Save to profile* and on create. It is deleted with the profile. With no
    snapshot file (profiles made in wx), the baseline is the profile as
    loaded.
  - `beamSettings.hasChangesSinceProfileSave()`, `saveToProfile()` and
    `revertToProfile()`. The status bar shows "Profile: X ●" while there are
    changes since the save; there is no modal prompt.
  - Switch, New, Rename and Delete. After a change of profile,
    `MainWindow.onProfileChanged()` reprocesses, reloads every page and
    applies the profile's network display once on a worker thread. A failure
    is logged; the settings are not rewritten.
- **6.3 Rules page** (`pages/rules.py`, `bin/core/rules.py`):
  - `widgets/listmodels.py`: `RecordListModel` (an Active check column, rows
    that cannot move, drag reordering) and `ReorderTableView`.
  - The list shows the wx sentences. The inline editor shows only the fields
    of the rule type. Switching type keeps the input tag and fills the type's
    defaults, like the wx dialog.
  - *Try on current song*: the first raw (pre-rule) song, through the real
    `applySongRules`, shown as Tag / Before / After with changes marked.
- **6.4 Moods & Layout page** (`pages/moods.py`, `bin/core/moods.py`):
  - Default is always row 0, labelled "Default (fallback)". It cannot be
    unchecked or dragged, and nothing can move above it.
  - The condition sentence: *When* tag · operator · values, play state, and
    the display timer. The background uses the shared picker.
  - Text items: a list plus an inline editor with the token picker. *Hide
    when* follows the template's first token while it still matched the old
    one. The *Default* font writes `Font: ''`. Colour includes alpha.
  - **Preview editing** (`display/preview_edit.py`, `bin/core/layout_edit.py`):
    while the page edits the mood the preview shows, clicking a text selects
    it and dragging it writes `Position`. Vertical always moves; horizontal
    moves only for Left/Right alignment (Right is measured from the right
    edge).
  - Mood DMX colours per fixture (`U1DMXcolour`/`U1DMXcolours`, U2 too).
- **6.5 Artist backgrounds** are a tab of the same page: the global
  switches, then mappings (Active, *When* field · operator · value, mode,
  opacity, image or folder on the shared picker). They never get a
  `BackgroundMode` key, as in wx.
- **6.6 DMX page** (`pages/dmx.py`, `bin/core/dmx_palettes.py`):
  - Device library: *Edit…*, *New…*, *Delete* and *Restore defaults*
    (enabled only once the library is changed).
  - Per universe: add, remove, colour and run pattern. The universes are
    side by side when there is room.
  - The palette dialog is a `QTableView` with a 0–255 spin-box delegate.
    Values are written as strings, like the wx grid.
- `scripts/smoke_qt_settings_pages.py` runs offscreen with wx blocked. It is
  in `run_smoke_tests.py` and the `build-qt` CI action. It checks every
  edit above against the JSON wx writes, including the core helpers,
  profile snapshots, preview drag, and that reloading never writes.
- **Still open:** a manual round trip (edit in Qt, open in wx, and back) on
  each OS, and real-desktop checks of drag and drop and of the preview drag.

### Phase 7 — Cutover and wx removal

1. Release N: Qt is the default; `--ui=wx` still available; both artifacts
   published; release notes ask for feedback.
2. Release N+1: if there are no blocking Qt issues, delete `bin/dialogs/`,
   `bin/ui/wx/`, the `wxPython` dependency and the wx CI jobs; update
   `BUILD.md`, `docs/BUILD_MACOS.md`, `DEVELOPER.md` and the wiki screenshots.
   Update the user manual (`docs/*.md`, `docs/images/user-manual/`) for the
   new page layout as part of Release N, not N+1.

**Status: Release N implemented (v1.0.0, not yet tagged). Release N+1 (wx
removal) deliberately not started:** it is gated on feedback from Release N
and on the parity checklist (section 6), whose manual items (other OSes,
multi-monitor, the wx ↔ Qt round trip by hand) are still open.

- **Default UI.** `bin/app.py`: `DEFAULT_UI = 'qt'`. `--ui=wx` / `BEAM_UI=wx`
  still start wx. When the UI is not chosen and PySide6 is missing (the wx
  builds, or a Linux setup with only the distro `wxPython`), Beam falls back
  to wx, as before. `scripts/smoke_qt_shell.py` pins this: default `qt`,
  env/flag override, fallback only when not explicit. The packaged Qt binary
  is now smoke-launched without `--ui`, so it proves the default.
- **Artifacts.** The release publishes four executables:
  - Qt, the new default: `beam-win-<tag>.exe` (signed, like the wx one) and
    `beam-lin-<tag>`. These take the old names, so existing download links
    get the new UI;
  - wx, one last time: `beam-wx-win-<tag>.exe` and `beam-wx-lin-<tag>`.
  - `beam-mac-<tag>` (Qt) is built and smoke-tested but not published; macOS
    packaging stays manual (`docs/BUILD_MACOS.md`), as for wx.
  - `.github/actions/build-qt` has an `upload` input so the release job can
    sign the Windows binary before uploading it. The release body explains
    the two interfaces and asks for feedback; the manual smoke-test gate now
    lists the Qt builds and a Qt → wx round-trip check.
- **Release notes.** `CHANGELOG.md` v1.0.0 opens with "Beam 1.0: a new interface —
  feedback wanted": what changed, where things moved, how to go back, and
  that wx goes in the next release. `docs/changelog.md` has a highlight.
- **User manual.** `getting-started`, `features`, `live-display-controls`,
  `moods-and-backgrounds`, `network-display`, `player-support`,
  `troubleshooting` (new "Going back to the previous interface"), `download`,
  the module docs (Foobar, Mixxx, VirtualDJ, network display), `README.md`,
  `BUILD.md` and the in-app `docs/Help.html` describe the Qt UI.
- **Screenshots.** 15 images in `docs/images/user-manual/` were replaced with
  Qt ones, from `scripts/capture_manual_screenshots.py`. It runs the real UI
  on macOS with a throwaway HOME and a sample tanda; images are scaled to
  1280 px wide. Still wx, because they need Windows/Linux:
  `beam_now_playing.png`. Photos and browser shots are unchanged.
- **macOS look.** The native macOS style centred forms and kept fields at
  their size hint (truncated combo boxes and spin boxes). `bin/ui/qt/style.py`
  (`BeamStyle`, a `QProxyStyle`) gives every platform left-aligned forms whose
  fields grow. The Moods & Layout tabs (`CompactTabs`) are only as tall as the
  current tab.
- **Release N+1 checklist** (when feedback allows): delete `bin/dialogs/`,
  `bin/ui/wx/`, `bin/mainframe.py`, `defaultlayoutpanel.py`, the wx jobs and
  `beam-wx-*` artifacts, `wxPython` from `requirements.txt` and the apt
  installs, the `--ui=wx` fallback in `bin/app.py`, and the wx notes in
  `BUILD.md`, the troubleshooting page, the download page and Help.

### Phase 8 — Settings schema clean-up (after wx is removed)

Once only Qt writes the settings, fix the file format behind a one-time,
versioned migration (with a backup of the old file):

- `'True'`/`'False'` and `'yes'`/`'no'` strings become booleans; `'auto'` or a
  number becomes `null` or an int.
- The mood condition keys `Type`/`Field1..3` become named fields, for example
  `{"match": {"field": "%Genre", "op": "is", "values": [...]}}`.
- `MoodTransitionSpeed` becomes an int.
- Keys that no code reads are dropped. At the time of writing these are
  `DMXdevice`, `Configname`, `Comment` and `Author`; check again before
  removing them.
- Add `"SchemaVersion"` so later migrations are explicit.

Profiles go through the same migration. Remove `--ui=wx` support for old
files only after this ships.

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
- [ ] Settings round-trip between `--ui=wx` and `--ui=qt` (same edits produce the same JSON; unknown keys survive wx)
- [ ] High-DPI (150 %, 200 %) and mixed-DPI monitors
- [ ] Linux X11 and Wayland, Windows 10/11, macOS (Apple Silicon + Intel)
- [ ] Packaged one-file builds start in an acceptable time on all three OSes

Usability (Phase 4.5 design)

- [ ] Preview and live bar visible on every page; display/blackout/message reachable in one click
- [ ] No Save button; ordinary changes apply live and survive a restart; invalid input never stored
- [ ] Network display and Icecast: changes are held until *Apply*; Apply works without restarting Beam; a failed Apply keeps the old listener and settings; no port leak after repeated Apply or profile switches
- [ ] Moods, rules and text items reorder by drag; text items move by dragging on the preview
- [ ] Only the selected player's settings are shown; one *Test connection*
- [ ] Display reopens full screen on the last-used screen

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
| `defaultlayoutpanel.py` | 427 | not ported (unused; deleted in 7) |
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
| Scope creep (redesign during port) | The redesign is fixed up front in Phase 4.5 and limited to that spec. Larger pieces (drag on the preview, token picker) are separate follow-up PRs after their page's basic port. File-format changes wait for Phase 8 |
| Users relearn a new layout | Qt preview release first; updated manual and screenshots ship with the Qt default (Phase 7, Release N) |
