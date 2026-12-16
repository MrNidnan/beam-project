# Troubleshooting

Start with the symptom you see. If you are still stuck, the log file is the best
thing to share when asking for help.

## Where to find and open logs

Beam writes `beamlog.txt` in your user home folder under `.beam`.

You can open it and follow it in real time in the built-in viewer:
**`Help > Troubleshooting > Log viewer…`**. `Help > Troubleshooting > Tags…`
shows every tag Beam reads from the current song, which helps when a text or a
rule does not show what you expect.

![Tags dialog opened from Help > Troubleshooting with tag values for the current song](../images/user-manual/beam_troubleshoot_tags.png)

### Log level

Log verbosity can be changed in `Help > Troubleshooting > Log level` (or in the
Log viewer).

- `Info` — normal day-to-day use
- `Debug` — when troubleshooting or to report a bug.

If something is failing, switch to `Debug`, reproduce the problem once, then check
`beamlog.txt` (or the Log Viewer) again.

## Player not detected / Beam opens but shows no song

Check:

- the correct music player is selected on the **Player** page
- the player is actually running and a song is playing
- **Test connection** on the Player page: it shows what Beam can read (✓ with the
  current song, or ✗ with the reason)
- the player-specific setup is complete (see [Player Support](../player-support))

![Beam open with no active song in the preview](../images/user-manual/beam_empty_preview.png)

## Wrong song, or the display does not update

Check:

- the player-specific setup is complete
- the connection settings are correct
- Beam is using the right integration mode (for example VirtualDJ History vs
  Network Control)
- the player is not paused or stopped

## No track info from certain players

Some sources only expose a few fields. **Now Playing (SMTC / MPRIS)** and
streaming apps often provide only title/artist (sometimes album and cover art) and
no file path. That is expected — see the limitations in
[Player Support](../player-support).

## The display opens on the wrong screen

Use the arrow next to `Display` in the top bar (or right-click the display
window) and pick the right screen, then full screen. You can also move the window
by hand. In the display window, **F11** or a double-click toggles full screen and
**Esc** leaves it.

If the screen of a full-screen display is unplugged, Beam moves the display to the
main screen and brings it back when that screen returns. Windows can still reorder
displays after reconnecting screens, docks, or projectors.

If the display stays black or flickers on a VM or with old graphics drivers,
start Beam with the environment variable `BEAM_QT_RENDERER=widget` to use the
software renderer.

## The text is hard to read

Check font size, font color, background brightness, artist-overlay opacity, and
title wrapping/spacing. For a quick fix on timed moods, raise the **Readability**
slider — see [Moods and Backgrounds](../moods-and-backgrounds).

## Network display not reachable

Check, in order:

- the network display service is enabled (the status bar shows `Network:` with
  an address, not `off`)
- the other device is on the **same** Wi-Fi/network
- you are opening the exact address Beam shows
- a firewall is not blocking Beam (on Linux you may need to open the port)

### Port already in use

If the port is taken by another program, Beam says so next to `Apply` and keeps
the previous setting. Change the **Port** in `View > Sharing & history…` to a free
one, click `Apply`, and reopen the new address. More in
[Network Display](../network-display).

## Foobar2000 (Beefweb) setup issue

Foobar uses the Beefweb component, and Beam connects to one Beefweb URL. Make sure
the component is installed and the URL/credentials on Beam's **Player** page point to your
main playback instance. See [FOOBAR_MODULE.md](../FOOBAR_MODULE).

## Windows iTunes

The Windows iTunes integration was improved for stability and logging. If it
misbehaves, switch the log level to `Debug` (below), reproduce once, and check the
log.

## macOS: app blocked on first launch

The macOS download is a zip: `beam-mac-arm64-<version>.zip` for Apple silicon
(M1 and later) or `beam-mac-intel-<version>.zip` for Intel. Unzip it and move
the app (for example `beam-mac-arm64-v1.0.0.app`) to Applications.

Beam is not notarized by Apple, so the first time you open it macOS shows one of
these messages:

- “beam-mac-arm64-v1.0.0” is damaged and can’t be opened
- Apple could not verify “beam-mac-arm64-v1.0.0” is free of malware

Allow it once in either of these ways. Later launches open normally.

**Option 1: System Settings** (Apple’s guide:
[Open a Mac app from an unknown developer](https://support.apple.com/en-gb/guide/mac-help/mh40616/mac))

1. Open the app, and close the message with **Done** (or **OK**).
2. Choose Apple menu > **System Settings**, then click **Privacy & Security** in
   the sidebar.
3. Scroll down to **Security**. Next to the message that Beam was blocked, click
   **Open Anyway**. The button is there for about an hour after you try to open
   the app.
4. Enter your login password, then click **OK**, and **Open Anyway** again.

**Option 2: Terminal.** Remove the download quarantine from the app, then open
it again:

```bash
xattr -dr com.apple.quarantine /Applications/beam-mac-*.app
```

Use the folder you moved the app to if it is not Applications.

### macOS asks to control other apps

AppleScript players (Music, Spotify, Swinsian, ...) need Beam to control them.
When macOS asks, click **OK**. If you clicked **Don’t Allow**, open **System
Settings** > **Privacy & Security** > **Automation**, find Beam, and turn on
each player.

If you are building Beam on macOS, see [BUILD_MACOS.md](../BUILD_MACOS).

## Linux: Beam does not start

If `beam-lin-…` closes right away without a message (while the `beam-wx-lin-…`
build works), start it from a terminal to see why:

```bash
chmod +x beam-lin-v1.0.0
./beam-lin-v1.0.0
```

### `Could not initialize GLX`

If the output ends with `qt.glx: qglx_findConfig: Failed to finding matching
FBConfig …` and `Could not initialize GLX`, Beam cannot use OpenGL on this
system. Start Beam with the software renderer:

```bash
BEAM_QT_RENDERER=widget ./beam-lin-v1.0.0
```

Newer versions detect this and use the software renderer by themselves (the
log then says `OpenGL unavailable …, using the raster renderer`).

To help fix the cause, run `LIBGL_DEBUG=verbose ./beam-lin-v1.0.0` and attach
the output to a bug report.

### `libxcb-cursor0 is needed`

If the output says `xcb-cursor0 or libxcb-cursor0 is needed to load the Qt xcb
platform plugin`, or `Could not load the Qt platform plugin "xcb"`, the system
is missing libraries that Beam's interface (Qt) needs. Install them (Ubuntu,
Debian, Mint and similar):

```bash
sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-image0 \
  libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xkb1 \
  libegl1 libgl1 libfontconfig1
```

Newer versions check these libraries at startup and show a message naming the
missing ones (with `zenity`, `kdialog` or `xmessage`, when one is installed); the
same message is in `beamlog.txt`. Running from source with wxPython installed,
Beam starts the previous interface instead. If the check is wrong for your
system, set `BEAM_SKIP_QT_CHECK=1` to skip it.

### Other causes

- the file is not executable: run `chmod +x` on it (browsers drop that flag when
  downloading)
- `/tmp` is mounted `noexec`: start Beam with `TMPDIR=~/.cache ./beam-lin-…`
- for more detail, run `QT_DEBUG_PLUGINS=1 ./beam-lin-…` and include the output
  in your bug report

## Linux — player not visible in Now Playing (MPRIS)

The app must be open and actually playing to publish an MPRIS session. Some apps
do not publish one at all. Use **Detect** in the Now Playing settings to see what
the system currently reports.

## macOS — Now Playing shows nothing

Now Playing on macOS follows the app shown in the Control Center _Now Playing_
widget. If that widget is empty, Beam has nothing to read: start playback first.

- Press **Test connection** on the Player page. `PlayerNotRunning` with no error
  means nothing is playing; an error names the problem.
- From Terminal,
  `/Applications/beam-mac-arm64-v1.0.0.app/Contents/MacOS/beam-mac-arm64-v1.0.0 --check-mediaremote`
  (use your app's name) prints a report. `"ok": false` means the build is missing its MediaRemote helper:
  download Beam again. `"test"` other than `entitled` means this macOS release
  blocks MediaRemote access; use a dedicated player module (Music/iTunes,
  Spotify, Swinsian...) and report your macOS version.
- Running from source: the helper is in `vendor/mediaremote-adapter`; if it is
  missing, check out the repository again (or rebuild it with
  `bash scripts/build_mediaremote_adapter.sh`).

## Going back to the previous interface

Beam 1.0 has a new interface. If something does not work for you, you can use
the previous one for this release, with the same settings and profiles (you can
switch back and forth):

- download the `beam-wx-…` build of the release instead of `beam-…`, or
- when running from source, start Beam with `python beam.py --ui=wx`.

Please also report what did not work, so it can be fixed before the previous
interface is removed in the next release.

## How to report bugs

Open an issue with a short description and, whenever possible, your `beamlog.txt` output:

<https://github.com/MrNidnan/beam-project/issues>

---

[Home](../) ·
[Download](../download) ·
[Getting Started](../getting-started) ·
[Features](../features) ·
[Player Support](../player-support) ·
[Network Display](../network-display) ·
[Live Display Controls](../live-display-controls) ·
[Moods & Backgrounds](../moods-and-backgrounds) ·
[Troubleshooting](../troubleshooting) ·
[Changelog](../changelog)
