# TangoQ Module

[TangoQ](https://github.com/seemantadutta/tangoq) is a fork of Mixxx for
Argentine tango DJs. Beam reads it from its local `tangoq.db` database.

TangoQ support comes with **Beam v1.0.1**.

Select **TangoQ** as the player, not **Mixxx**. TangoQ keeps its own settings
folder and database, and its queue keeps the tracks it has played, which the
Mixxx player would report as upcoming.

## Database Path

Beam looks for `tangoq.db` in the TangoQ settings folder:

- Windows: `%LOCALAPPDATA%\TangoQ\tangoq.db`
- macOS: `~/Library/Containers/io.github.seemantadutta.tangoq/Data/Library/Application Support/TangoQ/tangoq.db`
- Linux: `~/.tangoq/tangoq.db`

You can override the path on the **Player** page with TangoQ selected. The
default path is shown greyed out while the field is empty. Development builds
of TangoQ (`TangoQ Dev`, `~/.tangoq-dev/` on Linux) are not detected
automatically: set the path by hand.

## How Beam Reads TangoQ

TangoQ does not store which queue entry is playing: its queue cursor lives only
in memory. Beam works it out from what TangoQ does store:

- **Current song:** the newest entry in TangoQ's History, in the session with
  the latest play. TangoQ adds each track to History when it starts it.
- **Upcoming songs:** the queue entries after the playing one. Beam finds the
  playing entry by matching the recent History against the queue, so a cortina
  that is reused later in the queue is still placed correctly.
- **Status:**
  - `Playing`: TangoQ started a track in the last hour.
  - `Unknown`: no track yet in this session, or no track started for an hour.
    TangoQ itself starts a new History session after an hour without plays.
  - `No database`: Beam could not find or open `tangoq.db`.
  - `PlayerNotRunning`: Windows only, when `tangoq.exe` is not running.

The **Test connection** button on the **Player** page shows the database path,
where it came from, the current song and the next song in the queue.

## Limitations

- **Tracks loaded by hand are not seen.** In tango mode TangoQ logs to History
  only the tracks it starts itself from the queue. A track loaded onto a deck
  by hand is not logged, so Beam keeps showing the last track TangoQ started,
  and `Next Tanda` follows the queue from there.
- **Tracks missing from History.** If TangoQ leaves a track out of History,
  Beam does not see it either and keeps showing the previous track. TangoQ
  [#89](https://github.com/seemantadutta/tangoq/issues/89) was one such case
  (a queue edit in the gap between two tracks).
- **Pause and stop.** Beam cannot tell a paused or stopped TangoQ from a
  playing one, because only track starts are written to the database. After an
  hour without a new track Beam reports `Unknown`, which also blanks the song
  during a long break.
- **Running state.** On macOS and Linux Beam does not check whether TangoQ is
  running, so it can show the last song for up to an hour after TangoQ closes.
- **Queue edits.** Beam reads the queue as TangoQ last saved it. If the playing
  entry was removed from the queue, Beam continues after the last entry played
  that is still there, or shows the current song only.

These limits come from reading the database rather than a live connection to
TangoQ. They would go away if TangoQ saved the playing queue entry, or offered
its now-playing state to other programs.

Mixxx has a different gap: it logs tracks loaded by hand but can leave out a
reused cortina. See [Repeated Cortinas](../MIXXX_MODULE#repeated-cortinas).

## Diagnostics And Testing

Beam includes a smoke test for TangoQ in `scripts/smoke_tangoq.py`. It covers:

- the playing entry with a cortina reused later in the queue
- the max tanda length limit
- a History session continued after a restart
- a playing entry no longer in the queue
- a new session, an hour without plays, and a first install
- a missing database and `PlayerNotRunning`
- the default database paths on Windows, macOS and Linux
- the Player page dispatch and **Test connection**
