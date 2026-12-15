# Player Support

Beam reads the current song from your music player. "Supported" means Beam has a
module for that player — it does not mean every version has been heavily tested.
If you hit a problem, please report it:
<https://github.com/MrNidnan/beam-project/issues>

![Player page showing Foobar2000 settings and a successful connection test](../images/user-manual/beam_1_media_selector.png)

Choose your player on the **Player** page, in **Media player**. Only that
player's settings are shown under it, and they apply right away. **Test
connection** checks the selected player and shows the result next to the button:
`✓` with the play state and current song, or `✗` with the reason (for example
`PlayerNotRunning`). `Details` shows more, such as the Mixxx database path.

## Which one should I choose?

Choose the player you already use live. The easiest setup is usually the one that
needs the fewest extra tools and changes to your current workflow. If you just want
Beam to follow whatever is playing, try **Now Playing**.

## Quick matrix

| Player / source | Windows | macOS | Linux | Notes |
|---|---|---|---|---|
| Foobar2000 | ✅ | — | — | Uses the Beefweb component |
| VirtualDJ | ✅ | ✅ | — | History file or network control |
| JRiver | ✅ | ✅ | — | Direct + MCWS; zone support |
| Mixxx | ✅ | ✅ | ✅ | Reads the local `mixxxdb.sqlite` |
| TangoQ | ✅ | ✅ | ✅ | Mixxx fork for tango; reads the local `tangoq.db` |
| MediaMonkey | ✅ | — | — | Not for portable installs |
| AIMP / Winamp | ✅ | — | — | AIMP added for Windows |
| iTunes | ✅ | ✅ | — | |
| Spotify | ✅ | ✅ | ✅ | |
| Icecast | ✅ | ✅ | ✅ | Stream source |
| Now Playing (SMTC / MediaRemote / MPRIS) | ✅ | ✅ | ✅ | System-wide; follows almost any app |
| Cog / Decibel / Swinsian / Vox / Embrace | — | ✅ | — | macOS native players |
| Audacious / Banshee / Clementine / Rhythmbox / Strawberry | — | — | ✅ | Linux native players |

A blank cell means there is no dedicated module for that platform.

## Foobar2000 (Windows)

Foobar2000 support uses the **Beefweb** component. Use this for a stable Windows
setup if you are comfortable installing one Foobar2000 component.

- Beam connects to one Beefweb server URL.
- If you run a second foobar2000 instance for prelisten, make sure only the main
  playback instance is exposed through the Beefweb URL Beam uses.
- Enter the Beefweb URL, username, and password on Beam's **Player** page.

Full details: [FOOBAR_MODULE.md](../FOOBAR_MODULE)

## VirtualDJ (Windows, macOS)

VirtualDJ works in two modes:

- **History File** — usually the easiest starting point.
- **Network Control**

Beam also offers a deck selector and cover art from history parsing.

Full details: [VIRTUALDJ_MODULE.md](../VIRTUALDJ_MODULE)

![VirtualDJ settings in Beam](../images/user-manual/beam_virtualdj.png)

## JRiver (Windows, macOS)

On Windows, Beam talks to JRiver directly and also uses **MCWS** when available.
On macOS, Beam uses JRiver's local MCWS connection. MCWS is JRiver's built-in web
control option; turning it on lets Beam read JRiver more reliably.

- Leave **Target Zone** at `-1` to follow JRiver's current/default zone.
- You can also target a zone by index (`index:1`), name (`name:Main Speakers`),
  or id (`id:123456789`). Useful when you have a separate prelisten zone.
- Enable MCWS in `Tools > Options > Media Network` and make sure reading access is
  set to "Everyone".

![JRiver selected in Beam settings](../images/user-manual/beam_jriver.png)

## Mixxx (Windows, macOS, Linux)

Beam reads Mixxx from its local `mixxxdb.sqlite` database. It auto-detects the
path (shown greyed out in the empty **Database path** field), and you can
override it on the **Player** page with Mixxx selected.

- Use **Test connection** to see the database path, playback status, and current
  metadata.
- Behavior depends on how Mixxx history and Auto DJ are configured.
- **Limitation:** `Next Tanda` can be inaccurate because Beam reads history + the
  Auto DJ queue rather than a live deck API.
- **Limitation:** a cortina repeated within 6 tracks is not logged to Mixxx
  History, so Beam keeps showing the previous song while it plays. Lower
  **Preferences -> Library -> Session History -> Track duplicate distance**
  below your shortest tanda (for example `2`).

Full details: [MIXXX_MODULE.md](../MIXXX_MODULE)

## TangoQ (Windows, macOS, Linux)

[TangoQ](https://github.com/seemantadutta/tangoq) is a Mixxx fork for tango DJs.
Select **TangoQ** (not Mixxx) as the player: TangoQ keeps its own settings
folder and database, and its queue keeps played tracks, which the Mixxx player
would report as upcoming.

Beam reads `tangoq.db` from the TangoQ settings folder:

- Windows: `%LOCALAPPDATA%\TangoQ\tangoq.db`
- macOS: `~/Library/Containers/io.github.seemantadutta.tangoq/Data/Library/Application Support/TangoQ/tangoq.db`
- Linux: `~/.tangoq/tangoq.db`

You can override the path on the **Player** page with TangoQ selected.

- The current song is the newest entry in TangoQ's History for this session.
- The upcoming songs are the queue entries after it. Beam finds the playing
  entry by matching the recent History against the queue, so a cortina that is
  reused later in the queue is still placed correctly.
- TangoQ logs to History only the tracks it starts itself. A track loaded to a
  deck by hand is not logged, so Beam keeps showing the last track TangoQ
  started.
- When TangoQ has started no track for an hour, Beam reports `Unknown` instead
  of showing a song from an earlier night.
- Before the first track of a session plays, Beam reports `Unknown`.
- On Windows Beam reports `PlayerNotRunning` when `tangoq.exe` is not running.
- **Limitation:** tracks loaded onto a deck by hand are not shown, because
  TangoQ does not log them to History in tango mode.

Full details: [TANGOQ_MODULE.md](../TANGOQ_MODULE)

## MediaMonkey (Windows)

Supported. Do **not** use a portable installation if you want the normal
MediaMonkey integration.

## iTunes, Spotify, AIMP, Icecast and native players

- **iTunes** — Windows and macOS.
- **Spotify** — supported; also readable through Now Playing.
- **AIMP / Winamp** — Windows.
- **Icecast** — stream source on all platforms.
- **macOS native:** Cog, Decibel, Swinsian, Vox, Embrace (any other macOS player: try Now Playing).
- **Linux native:** Audacious, Banshee, Clementine, Rhythmbox, Strawberry.

## Now Playing (SMTC / MediaRemote / MPRIS)

Use **Now Playing** when you just want Beam to follow whatever your computer is
already playing, without setting up a specific player. It reads the operating
system's own media session — no account, internet, or API key.

- **Windows** reads the **SMTC** session (the same info in the volume/media flyout).
- **macOS** reads the **MediaRemote** session (the same info in the Control
  Center *Now Playing* widget). Nothing to install: Beam includes the small
  helper it needs ([mediaremote-adapter](https://github.com/ungive/mediaremote-adapter)).
- **Linux** reads the **MPRIS** session over D-Bus.

### What works

Almost any app that publishes an OS media session: Spotify, Apple Music (Windows),
Amazon Music, YouTube Music desktop, TIDAL, Deezer, and (on Linux) VLC, mpv,
Rhythmbox, Clementine, Strawberry, Audacious, and more. Browsers (Chrome, Edge,
Firefox) also work while a tab is playing media. On macOS this includes Music,
Spotify, Safari/Chrome/Firefox tabs, TIDAL, Deezer, IINA, VLC and the native
players (Swinsian, Vox, Embrace...).

Use **Detect** to list apps publishing a session right now, pick a **Source app**,
or leave it on **Active session** to follow whatever is playing. **Test
connection** shows the resolved app, status, and current track.

On **macOS** the system has a single now-playing app, so **Detect** lists the
app that is playing now. Choosing it as **Source app** keeps Beam on that app
even when another app takes over the Control Center widget (for example a video
in a browser).

![Now Playing on macOS: Test connection shows the app (Music) and the current song](../images/user-manual/beam_now_playing.png)

### Limitations

The OS media session only exposes a few fields, so Beam can usually read **title**,
**artist**, often **album**, sometimes **cover art**, and rarely **genre**. Other
tags that file-based players provide — comment, composer, year, album artist — are
generally **not** available and will be blank.

> **macOS:** Apple restricted MediaRemote access in macOS 15.4. Beam goes
> through the system Perl, which macOS still allows; a future macOS update could
> close that route. If Now Playing stops working after an update, use a
> dedicated player module (Music/iTunes, Spotify, Swinsian...) and report it.

> **Streaming services:** TIDAL, Qobuz, YouTube Music, Spotify and similar are not
> directly integrated as dedicated players. They **may work through Now Playing**
> if the app or browser exposes OS media metadata. Now Playing does not provide
> file paths, custom tags, or next-track data, so features that need those
> (for example the M3U8 setlist or `Next Tanda`) will be limited.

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
