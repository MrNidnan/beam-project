# Beam

Beam can show the current tango, cortina, and next tanda information on a second screen, projector, TV, or browser display in a local network!

It is made for milongas and tango events, but it can also be used anywhere you want a clean live display of the music that is currently playing in your player.

![Screenshot: Hero image of Beam in use on a projector or second screen](docs/images/user-manual/beam_0_hero.jpeg)

## What Beam Can Do

- Show artist, orchestra, title, year, and previous song information live
- Use a second screen or projector for the audience display
- Let you customize backgrounds, text layout, and moods
- Support browser and tablet display over the local network
- Work with several popular music players, including Foobar2000, VirtualDJ, JRiver, Mixxx, MediaMonkey, and more
- Use and configure DMX lights (only supported in macOS and Linux)
- Keep history track of what has been displayed, in a log file and if the player allows it creates a playlist file based on sessions history.

## Who Beam Is For

Beam is designed for DJs, teachers, organizers and whoever wants a clear and attractive song display without needing to edit code or deal with complicated technical setup every time.

If you can start your music player and use a settings window, you can use Beam.

## Quick Start

1. Start Beam.
2. On the **Player** page, choose your music player and click **Test connection**.
3. Start playing a track in your player.
4. Check that the live preview (under the page list) shows the song information.
5. Click `Display` in the top bar to open the display window.
6. Use the arrow next to `Display` to put it full screen on your projector, TV,
   or second screen.

Changes apply right away and are saved automatically; there is no Save button.

> **New in v1.0.0:** Beam has a new interface (Qt). The previous one is still
> available for this release: download the `beam-wx-…` build, or run
> `python beam.py --ui=wx`. Both use the same settings and profiles. Please
> [report](https://github.com/MrNidnan/beam-project/issues) anything the new one
> does worse.

![Beam Player page on Windows with Foobar2000 selected and a live preview](docs/images/user-manual/beam_1_media_selector.png)

If Beam shows the current song in the preview, you are ready to use it live.

## Setup And Configuration

Choose the shortest path that matches what you need:

- First event setup: see [wiki/Quick Start Guide.md](wiki/Quick%20Start%20Guide.md)
- Full user manual: see [wiki/User Manual - Start Here.md](wiki/User%20Manual%20-%20Start%20Here.md)
- Player setup overview: see [wiki/User Manual - Player Setup.md](wiki/User%20Manual%20-%20Player%20Setup.md)
- Display customization: see [wiki/User Manual - Customize the Display.md](wiki/User%20Manual%20-%20Customize%20the%20Display.md)

## Supported Players

Supported does not mean they have been intensive tested. If you find any issue, you can report it in:

https://github.com/MrNidnan/beam-project/issues

### Windows

- Foobar2000
- VirtualDJ
- JRiver
- MediaMonkey
- Mixxx
- Spotify
- Winamp / AIMP
- Icecast
- Now Playing (SMTC) — (reads the OS media session of almost any app/browser, that's Spotify Desktop, Youtube Music, Amazon Music, Apple Music, Tidal, Deezer ...)

### macOS

- iTunes
- Decibel
- Swinsian
- Vox
- VirtualDJ
- Spotify
- Embrace
- Mixxx
- Icecast
- JRiver
- Now Playing (MediaRemote) — reads the macOS now-playing session of almost any app/browser (Music, Spotify, Safari/Chrome tabs, TIDAL, Deezer ...); bundled, nothing to install

![Beam Player page on macOS with Now Playing following Music, and Test connection showing the current song](docs/images/user-manual/beam_now_playing.png)

Now Playing only gets what the system media session reports: title, artist and usually album. Genre, year and the other tags used by moods and rules are often empty. For those, use a dedicated player module. See [docs/player-support.md](docs/player-support.md).

### Linux

- Audacious
- Banshee
- Clementine
- Rhythmbox
- Spotify
- Mixxx
- Icecast
- Strawberry
- Now Playing (MPRIS) — reads the OS media session of almost any app/browser

## Customizing the Display

Beam lets you change:

- the text shown on screen
- the font size and position
  - Layout positions use percentages
- the mood or style of the display
- background images
- artist or orchestra overlays
- profiles for different events or venues

![Beam Moods & Layout page with the default mood selected and a live preview](docs/images/user-manual/beam_2_moods_and_layout.png)

## Live Display Controls

The buttons in the top bar of the main window give you instant, manual control of
the projected display, on every page. These controls are temporary overrides: they do not change
your moods, rules, player state, or background rotation, which keep running
underneath. Nothing here is saved — everything resets to inactive when Beam starts.

- **Message** — opens a small dialog to type a message and pick how long it
  stays on screen (5–60 seconds, default 15). The message appears centered, in
  large white text, on the preview, the projector, and the browser display. It
  disappears automatically when the time runs out. While a message is showing,
  the button becomes **Clear message (N s)** so you can remove it early.
- **Display** — shows or hides the projector window. The arrow next to it picks
  the screen and full screen.
- **Blackout** — instantly turns the projected display fully black. Your moods,
  rules, and rotation keep running in the background; only the output is hidden.
  While active the button becomes **Resume**; press it to return to the live
  display. A temporary message still appears on top of a blackout.

### Where to see the current state

- **Top bar** — `● Foobar2000 · Playing · Mood: Tango`: the player, its playback
  status and the current mood.
- **Live preview caption** — `Live preview · Blackout · Message (12 s)` while an
  override is active, and `display hidden` when the projector window is closed.
- **Status bar** — the active profile (with a `●` when it has changes since the
  last *Save to profile*), the save state, and `Network: <address>` or
  `Network: off` for the browser/tablet display.

## Played History (Session History)

Beam can automatically keep a record of the songs you played during a session, so
you have a setlist after each event. Turn it on in `View > Sharing & history…`.

![Sharing & history dialog showing played history formats and network display settings](docs/images/user-manual/beam_network_settings.png)

- **Auto-save played songs** — off by default. When on, Beam appends an entry
  whenever the current track changes. The same track is not logged twice in a row
  (a duplicate guard ignores polling repeats and quick re-reads within ~30s).
- **Save folder** — where history files are written. Defaults to the Beam user
  data folder (`~/.beam/history`). Use **Browse** to change it, or **Open history
  folder** to reveal it in your file manager.
- **Formats** — choose any combination of **Text log**, **CSV**, and **M3U8
  playlist** (all on by default).

One Beam run produces one set of history files, named by the session start time:

```
Beam History 2025-08-31 12-38.txt
Beam History 2025-08-31 12-38.csv
Beam History 2025-08-31 12-38.m3u8
```

Changing the player, pausing/stopping, blackout/resume, or showing a message does
**not** start a new file — a single run stays in one coherent set. A new set is
only created the next time you launch Beam.

The text and CSV logs also record important non-track events (session start,
player changed, playback paused/stopped/resumed, display opened, blackout on/off,
and messages shown/cleared/expired), so the log reads as a timeline of the night.

- **Text log** is human-readable, e.g. `[Tango] Tipica Victor - Pato 1926`, with
  events as comment lines like `# 12:58:30 Blackout ON`.
- **CSV** opens in any spreadsheet (UTF-8); a `row_type` column marks each row as
  `track` or `event`.

### M3U8 playlist limitation

The `.m3u8` playlist is **best-effort**. It only contains tracks for which your
player exposes a real local file path. Many sources — notably **Now Playing
(SMTC / MPRIS)**, Spotify, and other streaming/network sources — do not report a
file path, so those tracks are **skipped in the `.m3u8`** (they are still written
to the text log and CSV). If your player does not export file paths, the playlist
may be empty or partial; this is expected, not a bug. The text log and CSV always
contain the full history.

## Browser and Tablet Display

Beam can also publish the current display over your local network, so a phone, tablet, or another browser can show the same information.
On Linux, make sure the firewall allows the display port (8765 by default).

This is useful for:

- a tablet at the DJ table
- a small side display in the venue
- checking the output from another device

![Screenshot: Phone or tablet showing the Beam browser display](docs/images/user-manual/beam_3_web.png)

## Need Help?

If something does not work, start here:

- [wiki/User Manual - Troubleshooting.md](wiki/User%20Manual%20-%20Troubleshooting.md)
- [wiki/FAQ.md](wiki/FAQ.md)

## If Packaging Does Not Work, Run Beam locally from source

For Windows and Linux the commands are basically the same.
The current fork is meant to be run from the repository root with Python 3 and the dependencies listed in `requirements.txt`.

Clone or download the repository, then open a terminal in the project root and create a virtual environment.

#### Windows

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python .\beam.py
```

#### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python beam.py
```

#### MacOS

- macOS packaging guide for collaborators: [docs/BUILD_MACOS.md](docs/BUILD_MACOS.md)

More details in:

- Build and release notes: [BUILD.md](BUILD.md)

This is the recommended fallback for developers and for users on platforms where packaging is incomplete.

## Advanced Configuration

If you want rendering controls or technical details:

Beam also includes a `DisplayTweaks` section for rendering controls, edited in `View > Display options…` (cover art corner radius, edge softening and outline; the background cache is sized automatically).

These values are saved in the active profile JSON under `DisplayTweaks` and currently include:

- `BackgroundBitmapCacheLimit`
- `CoverArtCornerRadius`
- `CoverArtFeatherAmount`
- `CoverArtOutlineEnabled`
- `CoverArtOutlineAlpha`
- `CoverArtOutlineWidth`

Played History is stored in the active profile JSON under `PlayedHistory`:

- `Enabled` (`"True"`/`"False"`) — auto-save on/off
- `Folder` — save folder; empty means `~/.beam/history`
- `FormatTxt`, `FormatCsv`, `FormatM3u8` (`"True"`/`"False"`) — which files to write

`CoverArtCornerRadius` and `CoverArtFeatherAmount` accept either `auto` or a numeric pixel value.

## License

This fork is licensed under the GNU General Public License, version 2 or later.

See `LICENSE.md` for details.

## Changelog

- Change history: [CHANGELOG.md](CHANGELOG.md)
