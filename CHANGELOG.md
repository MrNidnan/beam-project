# Changelog

All notable changes in this fork are documented in this file.

## Unreleased

### Added

- Mood stickers: each mood can carry a pool of animated clips (GIF/MP4/MOV/
  M4V/WEBM) drawn on top of its background, so the sticker follows the genre
  (the mood is picked from the song). A mood's sticker pool is edited in the
  mood editor ("Add sticker...", "Remove selected", "No sticker"): clear the
  chosen sticker, pick its corner and size, or place it at an exact X/Y
  position (percent of the projection, clamped to stay inside the frame).
- Sticker pool pick modes: the "Pick:" dropdown chooses how the next sticker
  is taken when the song changes - "Random each song", "In list order"
  (sequential, wrapping), or "Always the first". Stored per mood as
  'StickerPickMode'; older configs keep behaving as random.
- Multi-select in the mood editor's "Add sticker..." dialog: every chosen
  file joins the mood's sticker pool in one pass (re-adding an existing
  sticker is a no-op, never a duplicate entry).
- Manual sticker pool ordering: "Move up" / "Move down" buttons next to the
  pool list swap the highlighted sticker with its neighbour; the selection
  follows the moved item and the buttons enable only where a swap is
  possible. Order matters for the "In list order" pick mode.
- Animated / video backgrounds: a mood background (and an artist background)
  may be a GIF or a video clip. Both the clip and a mood sticker are decoded
  out of process by ffmpeg into raw frames and composited by the same single
  pipeline (one full-size frame per tick, no extra blits for the sticker);
  without ffmpeg static backgrounds keep working as before.
- Duplicate button for moods (Settings > Layout): copies the selected mood
  (background, sticker pool, corner/size, layout, rules values) as a new entry
  right below the original, named '<name> copy' ('X copy' duplicates to
  'X copy 2', never 'X copy copy'). The copy starts INACTIVE so it does not
  compete with the original for matching songs until its box is checked.
- Duplicate button for profiles (Settings > Profiles): creates a copy of any
  selected profile with its full configuration (moods, stickers, backgrounds,
  layout, rules). Duplicating the active profile snapshots the current
  in-memory settings, including unsaved changes; duplicating another profile
  copies its persisted file. The locked Default profile can be duplicated too -
  the copy is always unlocked. The duplicate does not become active; switch to
  it explicitly.

### Fixed

- Manual song skips now always advance the sticker pool: the per-song rotation
  no longer records the song identity while the on-screen mood has no sticker
  pool (Default mood, a genre that matches no mood, or a transient state while
  the player settles after a skip), so the mood that does match the song still
  rotates for it instead of showing a stale sticker.
- Sticker pool edits now reach the display immediately: removing the sticker
  that is currently on screen re-picks right away instead of waiting for the
  next song change. Pausing playback no longer burns a pool pick - resuming
  the same song is not mistaken for a new song.
- File pickers in the mood editor no longer fail with a shell "location is
  not available" error when the remembered start directory is gone (deleted
  external sticker/background). Sticker, background image and slideshow folder
  pickers now fall back to the nearest existing ancestor directory.
- The mood editor's "Remove selected" button now enables as soon as a sticker
  is highlighted in the pool list. The list's selection event was not wired
  up, so the button only refreshed after adding or removing entries.
- Mood stickers (animated GIF/MP4 corner overlays) now also display when the
  mood's background is itself an animated clip (MP4/MOV/WEBM/GIF). Previously
  the sticker was silently skipped on video backgrounds. Both clips are decoded
  and composited by the SAME single ffmpeg pipeline, so the paint path and CPU
  cost are unchanged.

### Changed

- The wx interface stays the default UI in this fork (the sticker and animated
  background features live there); the Qt UI is still available with
  `--ui=qt` when PySide6 is installed.

## v1.0.2 - 2026-12-15

### Fixed

- **Linux: Beam no longer crashes with `Could not initialize GLX`.** On systems
  where OpenGL is not usable from Beam (reported on Xubuntu 26.04), Qt aborted
  Beam right after start. Beam now asks GLX first and, if it offers no usable
  config, paints the display with the software renderer (as with
  `BEAM_QT_RENDERER=widget`) and logs why.
- **Linux: Beam no longer fails silently when system libraries are missing.**
  The Qt build closed without any message when the X11 libraries Qt needs
  (most often `libxcb-cursor0`, missing on fresh Xubuntu installs) were not
  installed. Beam now checks them before starting the interface, shows a
  message with the `apt install` command and logs it to `beamlog.txt`. Running
  from source with wxPython installed, it starts the previous interface
  instead. See `docs/troubleshooting.md` ("Linux: Beam does not start").

## v1.0.1 - 2026-12-15

### Added

- **TangoQ player** (Windows, macOS, Linux). Beam reads the current song and the
  upcoming queue from TangoQ's `tangoq.db`. TangoQ keeps played tracks in its
  queue, so Beam places the playing track from History instead of assuming the
  top of the queue is next. Select **TangoQ** on the Player page; the database
  path is detected automatically and can be overridden. Tracks loaded onto a
  deck by hand are not shown, because TangoQ does not log them to History; see
  `docs/TANGOQ_MODULE.md`.

## v1.0.0 - 2026-12-13

### Beam 1.0: a new interface — feedback wanted

Beam now starts with a new interface, built on Qt instead of wxPython. It uses
the same settings files and profiles, so nothing needs to be migrated, and you
can switch between the new and the previous interface at any time.

- **One window, always live.** A top bar shows the player, play state and mood,
  with `Display`, `Blackout` and `Message` on every page. The live preview sits
  under the page list, with a caption for blackout, messages and a hidden
  display. Five pages: Player, Moods & Layout, Rules, Profiles, and DMX
  (macOS/Linux).
- **No Save button.** Changes apply at once and are saved within a couple of
  seconds; invalid values are marked on the field and never saved. The network
  display keeps an explicit `Apply`, which never leaves the port half-changed:
  if the new port is busy, the old one keeps running and the error is shown.
- **Player page.** Only the selected player's settings are shown, with one
  `Test connection` button. Now Playing gets a source dropdown with `Detect`.
- **Moods & Layout.** Moods, text items and rules reorder by drag and drop.
  Mood conditions read as sentences ("When Genre is Vals · while playing").
  Text items are edited inline with a `%Tag` picker that shows the current
  song's values; click a text on the preview to select it and drag it to move
  it. One background picker for moods and artist backgrounds.
- **Rules.** Inline editor, and _Try on current song_ shows the tags before and
  after your rules.
- **Profiles.** _Save to profile_ and _Revert to profile_; a `●` in the status
  bar shows changes since the last save, instead of a prompt.
- **Display.** GPU-accelerated drawing: fades and cross-fades are smoother and
  use far less CPU (about 4–8× faster per frame in our measurements). Pick the
  screen and full screen from the arrow next to `Display`; the display follows
  screens being unplugged and plugged back. On VMs or old graphics drivers, set
  `BEAM_QT_RENDERER=widget`.
- **Bigger screens and projectors.** The gain grows with the resolution. A fade
  frame at 1080p took 30.5 ms in the previous interface and takes 6.9 ms now;
  at 4K it went from 123 ms (about 8 frames per second, one CPU core fully
  busy) to 14.5 ms. Large TVs, 4K projectors and LED walls now get full,
  smooth fades instead of stuttering, and the laptop stays cooler and quieter
  while projecting. These numbers are from one Apple-silicon Mac with the GPU
  turned off; with the GPU on, the CPU does even less. Between fades the
  display draws nothing.
- Played history and the network display moved to `View > Sharing & history…`;
  cover-art and other display tweaks to `View > Display options…`; Tags, the
  log viewer and the log level to `Help > Troubleshooting`.

**The previous interface is still available in this release only.** Download
the `beam-wx-…` build, or run `python beam.py --ui=wx` from source. It will be
removed in the next release, so please report anything the new interface does
worse: <https://github.com/MrNidnan/beam-project/issues>

Downloads: `beam-win-v1.0.0.exe` and `beam-lin-v1.0.0` are the new interface;
`beam-wx-win-v1.0.0.exe` and `beam-wx-lin-v1.0.0` the previous one.

### Added

- **Now Playing on macOS.** The Now Playing player now works on macOS too: it
  follows the app in the Control Center _Now Playing_ widget — Music, Spotify,
  browser tabs, TIDAL, Deezer, IINA, VLC, Swinsian, Vox, Embrace and most
  others — with title, artist, album and cover art. Nothing to install: Beam
  bundles [mediaremote-adapter](https://github.com/ungive/mediaremote-adapter)
  (BSD-3-Clause), which reads the session through the system Perl since
  Apple restricted it in macOS 15.4. **Detect** and **Source app** work as on
  Windows and Linux. `Beam --check-mediaremote` prints a diagnostic report.
- **macOS download.** Releases now include a Beam app for Macs:
  `beam-mac-arm64-<version>.zip` for Apple silicon and
  `beam-mac-intel-<version>.zip` for Intel (not notarized: allow it once in
  System Settings > Privacy & Security).
- Safer text margins and adaptive text fitting: centered text now stays inside a
  safe area (85% of the display width by default) and automatically shrinks
  (down to 75% of the configured size) before wrapping or ellipsizing, so long
  titles remain readable on projector displays. Layout items gain optional
  properties `MaxLines` (Auto/1/2/3), `AdaptiveSize`, `MinSize` and
  `MaxWidthPercent`; the default layout caps the title at 2 lines and metadata
  lines at 1. Block-level vertical fitting keeps the whole centered text group
  (artist / title / year) inside the screen instead of letting a wrapped title
  push lower fields off-screen. Text always keeps a minimum 5% margin at the
  top and bottom of the screen: items positioned above the top margin are
  pushed down to it, and the centered block shrinks until it clears the bottom
  margin. Applies to both the native display and the browser/network display.

### Changed

- Between songs of the same mood (a tanda) only the text fades now: the old
  text fades out and the new one in, in about a second, and the background
  stays as it is. Before, every song change faded the whole display in from
  black. A new **Between songs** setting on the Moods & Layout page offers
  _Fade text_ (default), _Same as moods_ or _No transition_. It is stored as
  the new `SongTransition` key; older files and the previous interface keep
  working.
- Edits in Beam (moods, text items, rules, profiles) now show on the display at
  once instead of restarting a fade each time.
- (Previous interface) Settings > Layout redesign: "Moods" and "Artist Backgrounds" now live in a
  tab pane on the left, and selecting an item opens its editor embedded in the
  right column (the separate edit windows and the Edit buttons are gone).
  Changing the selection, switching tabs or pressing Save saves the open
  editor; Add creates the item immediately and opens it for editing. The mood
  editor scrolls when its content is taller than the window.
- (Previous interface) The layout item editor (Add/Edit layout item) is now a modal dialog: only
  one can be open at a time and it must be saved or cancelled first. This
  prevents two simultaneous layout item editors from corrupting each other's
  edits; the live preview on the display window keeps updating while it is
  open.

### Fixed

- Windows: the full-screen display could get stuck on the cortina or the
  previous song while the preview kept changing, until the display was hidden
  and shown again (seen on Intel graphics with a projector over USB-C). The
  full-screen display now keeps a 1-pixel border, Qt's documented workaround,
  so Windows keeps showing every new frame. macOS and Linux are unchanged.
- Fades now last the time set on the transition slider even when frames
  arrive late (a busy laptop, or a projector with a different refresh rate
  than the laptop screen). They used to advance a fixed step per frame, so
  slow frames could stretch a fade to black to two or three times its length.
  A fade to black still takes half the set time to reach black and the full
  time to come back.
- The Beam icon now shows in the macOS Dock (also when running from source)
  and in Linux taskbars and docks, including GNOME and KDE on Wayland, which
  need a desktop entry: Beam keeps a hidden one in
  `~/.local/share/applications/beam.desktop` (it does not appear in the
  application menu). The display window gets the icon too.
- Layout font colors are now parsed with `ast.literal_eval` instead of
  `eval`, so a malformed or malicious `FontColor` value in a profile JSON can
  no longer execute code; invalid values fall back to white.
- Hard-splitting very long unbreakable words (e.g. long URLs in a title) now
  uses a binary search per line instead of growing the prefix one character at
  a time, on both the native and browser display.
- The browser display's minimum text size floor (10px) no longer overrides
  per-item shrink limits, and text is measured at the exact size that renders;
  both displays now shrink identically.
- Browser/network display no longer shows the "Waiting for Beam" placeholder
  when an active layout renders no text (e.g. a cortina at the end of the
  playlist with no next tanda); it now shows just the background, matching the
  native display. The placeholder only appears when no layout is configured.
- Edit Mood dialog: the "On-screen Text Layout" list now grows with its rows
  (up to a cap) when layout items are added, instead of keeping its initial
  height and forcing a scrollbar; the dialog re-fits and stays within the
  visible screen area.
- Add/Edit layout item dialog no longer opens partially off-screen (hiding the
  Save button) when the parent window sits near the screen edge; it is clamped
  to the visible display area.
- Left/Right-aligned layout items now compute their available text width
  correctly; long corner text (previous song, next tanda, clock) shrinks and
  truncates instead of running off the edge of the screen.
- Linux: the artist background editor scrolls instead of squeezing its content, so the
  background picker is no longer cut off.

## v0.9.5 - 2026-12-11

### Added

- DMX device management: add, edit and save custom DMX fixtures with their colour palette
  from `Settings > DMX` (Linux and macOS). Custom fixtures are stored in `~/.beam/dmxdevicedefs.json`.

### Fixed

- DMX profiles no longer reset after a settings restore; a universe whose fixture is missing
  from the library is paused (address shown as `?`) instead of breaking the configuration.
- Settings dialogs resize correctly.
- Linux: Artist background dialog now sizes to its content, so the background picker is no longer cut off.
- Linux: Edit DMX device dialog opens large enough to show the full palette grid without scrollbars.
- Linux release executable now bundles `aiohttp` (plus `dbus-next` and `traktor_nowplaying`), so the network display works in the packaged build.

## v0.9.4 - 2026-06-22

### Added

- Played History (DJ Session History): automatically save the songs played during a
  session. New `Settings > Played History`
  A Beam run produces one file set named by session start time. TXT and CSV files also record non-track
  events (player changed, playback paused/stopped/resumed, display opened,
  blackout on/off, quick messages). M3U8 is best-effort and only includes tracks with a
  real local file path, sources without paths (Now Playing / SMTC / MPRIS,
  Spotify, streaming) are skipped in the playlist but still logged to TXT/CSV.

### Fixed

- Settings reload properly and port leak on network display.

## v0.9.3.1 - 2026-06-04

### Fixed

- Modd transitions made smooth, text and backgrounds fade in together like a good couple should dance.

## v0.9.3.0 - 2026-06-03

### Added

- New player: Now Playing (SMTC / MPRIS)
  An OS-level, app-agnostic "Now Playing" reader — no per-app integration, offline.
  Windows reads the SMTC session (the volume/media flyout); Linux reads MPRIS over
  D-Bus. One **Now Playing** module backed by a platform facade
  (`bin/modules/nowplayingsource.py`) that picks `smtcmodule` on Windows and
  `mprismodule` on Linux. The Linux backend prefers `dbus-next` and falls back to
  `dbus-python` (already a Linux dependency), so it works without the new package.
  Preferences offer a **Source app** picker (Detect / Active session) and a test
  button; album art is read when the app provides it (genre when present).

- Live display controls: Blackout and temporary Message
  Two manual overrides next to the Display button:
  - **Show Message** opens a dialog
    to display a centered message (5–60s, default 15s) on display; it auto-clears on expiry, and the button toggles to **Clear Message** to remove it early.
  - **Blackout** turns the output fully black and the button toggles to **Resume**; a temporary message still renders on top of the blackout. These overrides are not persisted and reset to inactive on startup; moods, rules, player state and background rotation keep running underneath.
    The status bar now reports state as
    `Player: ... | Mood: ... | Display: ON/OFF/BLACKOUT | [Message: Ns |] Network: ON/OFF`.

- Cut / Trim rule applies to any field
  The "Trim () in Title" rule is now "Cut / Trim" and works on any input tag, not
  just the title. The start symbol field ("Start from"), can be a single character or more.

- Blurr dimm existing background on timed moods
  Example:
  Steps:
  1. Add the default mood slider presentation images with no text
  2. Add a mood with the text you want with a duration for X seconds
  3. select background "Keep existing" and a readability to blurr the background

  Mood backgrounds now have a "Readability" control. The mood editor's Background
  options are "Keep existing", "Image" and "Color". "Keep existing" leaves the
  background that is already on screen unchanged — useful for timed message moods
  (e.g. LAST TANDA) that should overlay text without swapping the background. When
  selected, a single "Readability" slider (0–100) applies a combined blur + dark
  overlay to that background so on-screen text is easier to read (0 = no change,
  100 = strong blur and darkening). "Image" and "Color" continue to use the mood's
  own background as before. Works on both the native (wx) and network/browser
  displays. Old mood configurations continue to load unchanged.

### Changed

- Reworked the mood editor Background section for clarity. The background type is now
  chosen from a single **Background type** dropdown — **Keep existing**, **Color**,
  **Single image**, or **Image slideshow** — and only the controls for the selected
  type are shown, keeping the dialog compact. The rotation interval / random-order
  options now live inside **Image slideshow** instead of a separate "Background
  Rotation" group. Existing moods load into the matching type automatically (single
  image, rotating folder, color, or keep-existing).
- Alignment change with artists background and rotating images

### Fixed

- Rotating backgrounds refresh work like a charm now.
- Alignment with backgrounds, cover art images and opacity settings between web display and normal display
- Cover art Advanced display options (corner radius, outline enable/alpha/width) now
  apply to the network/browser display and update live, matching the native display.
  The browser cover art also preserves aspect ratio (letterbox) like the native render
  instead of cropping to a square. (Feather is approximated by corner rounding in the browser.)
- Spotify integration
- Icecast integration
- Some other comestic issues in Windows / Linux

## v0.9.2.1 - 2026-05-31

### Fixed

- iTunes windows 11 module improved stablity and logging

## v0.9.2.0 - 2026-05-15

### Added

- Removed main Save button and switch the UI to a fully auto-save model. Any change in the ui should be relfected inmediately in the display

### Changed

- doc: update, Temporary Messages on Display Tags.md

### Fixed

- Network consitency on displaying background and typographies
- Check on/off custom and timed moods. Mood duration will reset and enable the timer again once select

## v0.9.1.2 - 2026-05-10

### Added

- The “Trim () in Title” rule is now configurable by start symbol.
  - symbol ( trims Song "Title (Live)" to Song "Title"
  - symbol - trims Song "Title - Live" to Song "Title"

## v0.9.1.1 - 2026-05-08

### Added

- The layout-item hide condition now supports tag / operator / value instead of only “tag is empty”.
  • is and is not accept comma-separated values in the layout hide condition.

  Example:
  %PreviousGenre is Milonga, Tango, Vals

  This is evaluated as: genre is milonga or tango or vals

### Changed

- Windows JRiver module now respects max_tanda_length in both paths and avoids repeated target-zone resolution work

## v0.9.1.0 - 2026-05-08

### Added

- Add a feature that allows using Cover Art/ Album Art as the Artist background
  - coverArt background take the default mode for "blend/replace" and the default opacity for displaying.
  - if specific background artist is defined, will overrule coverArt brackground
    ![cover_art_as_background](docs/images/user-manual/beam_artist_background.png)
- **JRiver**: reads singer custom tag from jriver module, reads composer
- Add an option to define a uniform color for the background instead of a picture.

### Fixed

- Preserve the ratio of CoverArt, don't make them all square
- Fix coverArt rounding displaying
- Avoid UI flicker when updating display visualization while changing settings

## v0.9.0.1 - 2026-05-05

### Fixed

- macOs failed on start

## v0.9.0.0 - 2026-05-04

### Added

- **Custom backgrounds per album artist / artist**, including reworked background settings.
  - Supports layered rendering with mood backgrounds and artist-specific overlays.
  - Artist backgrounds can blend with mood backgrounds using configurable opacity/blend mode, or replace them entirely.
- Browser and tablet projection support for layered backgrounds.
- Imported mood and orchestra backgrounds are stored under `~/.beam/backgrounds/...` and referenced as `asset:user/...`.
- **JRiver** support updated for macOS and Windows, with Zone support for preview listening without beaming.
- **CoverArt** settings for optional outline, border radius, and feathering.
- **VirtualDJ** deck selector and CoverArt support for history parsing.
- **AIMP** windows support

### Changed

- Modernized **Mixxx** integration.
- Reworked settings UI:
  - Basic settings layout.
  - Layout configuration screen.
  - Edit Mood dialog.
  - Edit Layout Item dialog.
- Edit Layout Item changes are now shown automatically and immediately in the display.
- Long titles now wrap instead of being truncated.

### Fixed

- Resolved overlapping issues caused by wrapped titles in desktop layouts.
- Fixed `%CoverArt` rendering by using integer image scaling sizes for cross-platform compatibility.
- Improved Foobar2000 startup reliability and diagnostics on Windows.
- Fixed compatibility with older background configurations and rotating backgrounds.
- Fixed Mood "Display Timer" behavior. (also renamed to Mood Timing)

## v0.8.0.0 - 2026-05-01

### Added

- **Support for VirtualDJ integration**, including history parsing and network control functionality.
- **Profiles settings configutarion** configuration can be organized in named profiles instead of a single setup.
- Added profile management in Preferences so you can create, save, switch, rename, and delete named Beam setups.
- Added clearer feedback for the active profile, including an unsaved-changes indicator.
- Updated the Preferences window with a dedicated Profiles page.
- Older Beam configurations and existing users should be able to move to profiles without losing their current setup and transparently

### Fixed

- Fixed several startup and refresh issues around settings and the new profile workflow.

## v0.7.1.2 - 2026-04-30

### Fixed

- Fixed Windows executable startup failures on non-UTF-8 system locales by loading bundled JSON resources and config files with explicit UTF-8 encoding.

## v0.7.1.1 - 2026-04-24

### Added

- Added saved Foobar2000 Beefweb settings in Beam Preferences for URL, username, and password.
- Added a default disabled rule named `Trim () in the Title` to remove trailing parenthetical suffixes from song titles when enabled.
- Added a local network address hint in Network Display settings so users can see the reachable browser URL without using external OS commands.

### Changed

- Updated the Foobar2000 integration to read saved Beefweb settings from Beam configuration before falling back to environment variables.
- Updated the Rules UI to expose the new optional title-trimming rule.
- Updated the Network Display settings UI to show a detected local IP address while preserving wildcard bind behavior for `0.0.0.0`.
- Updated the README, Foobar2000 documentation, and user wiki to reflect the saved Foobar settings and the new default rule.

### Fixed

- Improved Foobar2000 Beefweb error logging to include the failing request URL and response body when available.
- Avoided invalid Beefweb playlist slice requests when foobar2000 does not report a valid active playlist reference.

## v0.7.1 - 2026-04-24

### Added

- Add http display service and a browser projection view

## v0.7.0 - 2026-04-23

### Breaking Changes

- Replaced the legacy foobar2000 integration path with the Beefweb HTTP API integration.
- Dropped compatibility with the older deprecated foobar2000 plugin path used by previous Beam setups.

### Migration

- Install and enable the Beefweb foobar2000 component.
- Configure Beam to reach Beefweb through `BEAM_BEEFWEB_URL` and optional authentication environment variables.
- Review [docs/FOOBAR_MODULE.md](docs/FOOBAR_MODULE.md) before upgrading an existing foobar2000 setup.

### Added

- Added updated foobar2000 support and repository documentation for the foobar module.
- Added project-level dependency tracking via `requirements.txt`.
- Added a local wiki snapshot covering user guidance, developer notes, releases, FAQ, known bugs, display tags, DMX notes, contact information, and project background.
- Added `.gitignore` for local development artifacts.

### Changed

- Updated the Windows foobar2000 integration to improve current track extraction and compatibility handling.
- Updated `README.md` to document local setup and optional Icecast support.
- Updated string resources and now-playing handling to align with the foobar2000 changes.

### Fixed

- Mediamonkey plugin to use latest version 2024
- If Genre tag was null or empty, song was not computed as cortina if the rule was set to "cortina when %genre is not Tango, milonga, vals"
- Foobar2000 and other ID3-based files now accept front-cover APIC frames with non-empty descriptions for `%CoverArt`, instead of only the legacy `APIC:` key.
- Preserved the last song and active mood while playback is paused, and switched back to the default or not-playing mood when playback is stopped.
- Fixed Windows startup behavior so the optional Icecast backend is lazy-loaded instead of being required just to launch the application.
