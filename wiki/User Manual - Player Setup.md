# User Manual: Player Setup

Beam supports several music players. This page helps you choose the right setup guide.

![Screenshot: Beam settings showing the player selection dropdown](../docs/images/user-manual/beam_1_media_selector.png)

## Foobar2000

Foobar2000 support uses the Beefweb component.

Use this if you want a stable Windows setup and you are comfortable installing one Foobar2000 component.

Beam connects to one Beefweb server URL. If you run a second foobar2000 instance for preview or prelisten, make sure only the main playback instance is exposed through the Beefweb URL Beam uses.

Read: [../docs/FOOBAR_MODULE.md](../docs/FOOBAR_MODULE.md)

## VirtualDJ

VirtualDJ support works in two modes:

- History File
- Network Control

History File is usually the easiest starting point.

Read: [../docs/VIRTUALDJ_MODULE.md](../docs/VIRTUALDJ_MODULE.md)

![Screenshot: VirtualDJ settings in Beam](../docs/images/user-manual/beam_virtualdj.png)

## JRiver

Beam includes JRiver support.

![Screenshot: JRiver selected in Beam settings](../docs/images/user-manual/beam_jriver.png)

On Windows, Beam can talk to JRiver directly and will also use MCWS when it is available.
On macOS, Beam uses JRiver's local MCWS connection.

MCWS is JRiver's built-in web control option. For most users, it is enough to know that turning it on lets Beam read JRiver more reliably.

JRiver also exposes a `Target Zone` setting in Beam.

In JRiver, a zone is one playback destination inside the same JRiver instance. It is not a second copy of JRiver. For example, you might have one zone for your main speakers and another for preview headphones or a second device.

For most users, leave `Target Zone` set to `-1`. That tells Beam to follow JRiver's current or default playback zone automatically.

Beam accepts these `Target Zone` formats:

- `-1`
  Follow JRiver's current or default zone.
- `2`
  Follow the second zone in JRiver's zone list. This is the simplest choice when you know the playback zone order.
- `index:1`
  Follow a specific zero-based zone index. `index:0` is the first zone, `index:1` is the second.
- `name:Main Speakers`
  Follow a zone by its JRiver zone name.
- `id:123456789`
  Follow a zone by its JRiver zone ID.

If JRiver is playing to more than one zone and Beam keeps following the wrong one, set `Target Zone` to the zone you want Beam to track. This is mainly useful when you have a separate preview or prelisten zone and want Beam to ignore it.

If you really do have separate JRiver instances running, Beam does not manage them as separate players. It connects to the JRiver instance exposed through the normal local JRiver interfaces and MCWS.

To review or rename zones in JRiver Media Center, open `Player > Zone > Manage Zones`.

If Target Zone selection does not seem to work, enable MCWS first so Beam can resolve JRiver zones more reliably.

To enable MCWS in JRiver Media Center, open `Tools > Options > Media Network` and enable `Use Media Network to share this library and enable DLNA`.
! MCWS must have reading rights. Should the access be restricted, reading has to be set to "Everyone"

![JRiver MCWS windows settings](../docs/images/user-manual/JRiver_mcws_settings.jpg)

Developer docummentation:
https://wiki.jriver.com/index.php/Web_Service_Interface
Once MWCS is running:
http://localhost:52199/MCWS/v1/doc

## Mixxx

Mixxx support is useful when Mixxx is your main DJ player.

Beam reads Mixxx from the local `mixxxdb.sqlite` database. By default it auto-detects the database path, but you can now override that path in `Preferences -> Basic Settings -> Mixxx` if your Mixxx installation stores it somewhere else.

Beam prefers the normal per-platform Mixxx database path first and then falls back to other common locations used by newer releases:

- Windows: `%LOCALAPPDATA%\Mixxx\mixxxdb.sqlite`
- macOS: `~/Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx/mixxxdb.sqlite`
- Linux: `~/.mixxx/mixxxdb.sqlite`

Beam also checks other common Mixxx locations such as `~/Library/Application Support/Mixxx/mixxxdb.sqlite` on macOS and `~/.local/share/mixxx/mixxxdb.sqlite` on Linux when the default path is not present.

The `Run test` button in the Mixxx settings shows the database path Beam selected, the detected playback status, and the current metadata Beam can read from Mixxx.

Some behavior still depends on how Mixxx history and Auto DJ are configured, because Beam is reading Mixxx's local Auto DJ playlist and history state rather than a live deck-control API.

When Beam can read Mixxx playlist data it reports that playback is inferred from sqlite. If Beam can open the database but cannot find enough current rows to prove what Mixxx is doing right now, Beam reports `Unknown` instead of pretending it can distinguish paused from stopped.

One limitation of the Mixxx sqlite approach is that `Next Tanda` can be inaccurate. Beam may combine the latest already-played history row with the current Auto DJ queue, so the boundary between the current tanda and the next one is not always reliable.

If you reuse the same cortina, lower **Preferences -> Library -> Session History -> Track duplicate distance** in Mixxx below the length of your shortest tanda (for example `2`). With the default of 6, Mixxx does not log a cortina that repeats within 6 tracks, so Beam keeps showing the previous song while the cortina plays.

Beam tolerates older Mixxx database schemas that omit optional fields such as comment, composer, or album artist. In that case Beam still loads the track and queue information but leaves the missing fields blank.

For the full Mixxx integration details and troubleshooting notes, see [docs/MIXXX_MODULE.md](../docs/MIXXX_MODULE.md).

## TangoQ

TangoQ is a Mixxx fork for tango DJs. Select **TangoQ** as the player, not Mixxx: TangoQ keeps its own database (`tangoq.db`) in its own settings folder, and its queue keeps played tracks.

Beam auto-detects the database:

- Windows: `%LOCALAPPDATA%\TangoQ\tangoq.db`
- macOS: `~/Library/Containers/io.github.seemantadutta.tangoq/Data/Library/Application Support/TangoQ/tangoq.db`
- Linux: `~/.tangoq/tangoq.db`

Beam shows the newest track in TangoQ's History as the current song, and the queue entries after it as the next songs. Use **Test connection** on the Player page to check the database path, the current song and the next song.

Limitation: in tango mode TangoQ logs to History only the tracks it starts itself. A track loaded onto a deck by hand is not logged, so Beam keeps showing the last track TangoQ started.

For the full TangoQ integration details and limitations, see [docs/TANGOQ_MODULE.md](../docs/TANGOQ_MODULE.md).

## MediaMonkey

Beam also supports MediaMonkey.

Do not use a portable installation if you want the normal MediaMonkey integration.

## Now Playing (SMTC / MPRIS)

Use **Now Playing** when you just want Beam to follow whatever your computer is
already playing, without setting up a specific player. It reads the operating
system's own media session, so it works with almost any app and needs no
account, internet, or API key.

- **Windows** reads the SMTC session — the same track info Windows shows in the
  volume / media flyout.
- **Linux** reads the MPRIS session over D-Bus.

### Supported apps

Anything that publishes an OS media session works. Commonly:

- **Desktop apps:** Spotify, Apple Music (Windows), Amazon Music, YouTube Music
  desktop, TIDAL, Deezer, and (Linux) VLC, mpv, Rhythmbox, Clementine,
  Strawberry, Audacious, Elisa, Lollypop.
- **Browsers:** Chrome, Edge and Firefox while a tab is playing media (YouTube,
  web Spotify, SoundCloud, etc).

If an app does not show up, it may not publish a media session, or playback may
need to be running in the foreground tab/window.

### Choosing the source app

- **Source app** lets you follow one specific app, or leave it on **Active
  session** to follow whatever the system currently reports as playing.
- **Detect** asks the OS which apps are publishing a session _right now_ and
  fills the **Source app** dropdown with them (each shown with its status, e.g.
  `Playing` / `Paused`). The app must be open and have started playback to
  appear. Pick one to follow only that app; the dropdown briefly glows green
  when Detect finds sessions. A previously chosen app stays selectable even when
  it is not currently publishing, so your setting is not lost.
- **Run test** shows the resolved app, playback status, and the current track.

![Now Playing](../docs/images/user-manual/beam_now_playing.png)

### Limitations

The OS media session only exposes a few fields, so Beam can read:

- **Title** and **Artist** (almost always present),
- **Album** (often present),
- **Genre** (the field exists but most apps leave it empty),
- **Cover art** (when the app provides it — Spotify, YouTube Music and browsers
  usually do).

Other tags Beam can use with file-based players — comment, composer, year,
album artist — are generally **not** available from a media session and will be
blank. If you need those, use a player-specific integration instead.

## Which One Should You Choose?

Choose the player you already use live.

The easiest setup is usually the one that needs the fewest extra tools and changes to your current DJ workflow.

## More Advanced Display Options

If you want to customize what Beam shows on screen, see [Display Tags.md](Display%20Tags.md).

If you want Beam to also control DMX lighting with mood-based color changes, see [DMX (lighting control support).md](DMX%20%28lighting%20control%20support%29.md).
