# Features

A practical tour of what Beam can do. Everything here is in the current Beam.

## Player integrations

Beam reads the current song from your music player. It works with several popular
players plus a system-wide **Now Playing** source that follows almost any app.
See the full list and setup notes in [Player Support](../player-support).

## Moods

Moods let Beam switch the display style automatically based on the current song or
playback state. Each mood can have its own matching rule, layout, background, and
DMX color, plus an optional timer.

**Timed moods** keep a special layout on screen for a set number of seconds after
a track change, then fall back to your default mood. Great for short cues like
`LAST TANDA`. See [Moods and Backgrounds](../moods-and-backgrounds).

## Profiles

Keep separate, named setups for different venues, DJs, projectors, or event
styles — for example one profile for a formal milonga and one for practica nights.
Create, switch, rename, and delete profiles on the **Profiles** page.

Your changes are saved automatically as you work. **Save to profile** also keeps
that state as the profile's saved version, and **Revert to profile** goes back to
it. While you have changes since the last save to profile, the status bar shows a
`●` after the profile name.

![Profiles screen](../images/user-manual/beam_profiles.png)

## Layout customization

Decide where each piece of song information appears and how it looks: the text
shown, font size and position, fonts and colors, and alignment. Layout positions
use percentages, so they scale to any screen. Long titles wrap instead of being
cut off.

Edit the texts of a mood on the **Moods & Layout** page: pick a text in the list
(or click it on the live preview) and change it in the editor below. Drag a text
on the preview to move it. In the text box, type `%` to pick a tag (for example
`%Artist`); each tag shows its value for the current song.

![Edit layout item](../images/user-manual/beam_edit_layout_item.png)

## Backgrounds

Each mood can use one of four background types:

- **Keep existing** — leave whatever is already on screen (with an optional
  readability blur/dim)
- **Color** — a solid color
- **Single image** — one picture
- **Image slideshow** — rotate through a folder of images

There is also a **Readability** slider for the "Keep existing" mode that blurs and
dims the current background so text stays legible. See
[Moods and Backgrounds](../moods-and-backgrounds).

## Artist / orchestra backgrounds

Beam can show an extra background layer based on the current artist or orchestra,
blended over (or replacing) the mood background. Useful for a per-orchestra look.

![Artist backgrounds tab with matching fields, blend settings, and saved mappings](../images/user-manual/beam_artist_backgrounds.png)

## Cover art

Beam can show album cover art, and it preserves the real aspect ratio instead of
forcing a square. Optional outline, rounded corners, feathering, and opacity are
available in `View > Display options…`. Cover art can also be used as the
artist background.

## Browser / network display

Publish the same live display to phones, tablets, side monitors, or any browser on
your local network — with low latency and multiple devices at once. See
[Network Display](../network-display).

![Beam browser display on a tablet](../images/user-manual/beam_3_web.png)

## Live display controls

Quick buttons in the top bar of the main window, on every page, for instant,
manual control of the projected screen:

- **Message / Clear message** — a centered temporary message (5–60 seconds)
- **Display** — show or hide the projector window (the arrow next to it picks the
  screen and full screen)
- **Blackout / Resume** — black out the output instantly

These are temporary overrides; they do not change your moods, rules, player state,
or background rotation. See [Live Display Controls](../live-display-controls).

## Status bar

The top bar shows what Beam is reading: the player, its play state and the
current mood (`● Foobar2000 · Playing · Mood: Tango`). The caption under the live
preview says when the display is blacked out, showing a message, or hidden.

The bottom status bar shows the active profile and whether your changes are saved,
and the network display address:

```
Profile: Milonga night · saved automatically                Network: 192.168.1.4:8765
```

## Auto-save

There is no Save button. Changes apply immediately on the display and are saved
automatically within a couple of seconds. Invalid values (for example a port out of
range) are marked on the field and never saved.

The only exception is the network display: its host, port and on/off switch take
effect when you click `Apply`, so Beam never restarts the listener while you are
typing.

## Rules and hide conditions

Rules clean up or reinterpret song metadata before it is shown — detect cortinas,
split combined artist/title text, ignore unwanted tracks, replace values, or trim
trailing text from titles with the **Cut / Trim** rule.

Layout items can be hidden with flexible tag / operator / value conditions,
including comma-separated lists. Example:

```
%PreviousGenre is Milonga, Tango, Vals
```

Beam reads that as: previous genre is Milonga **or** Tango **or** Vals.

![Rules panel](../images/user-manual/beam_rules.png)

## Played history (session history)

Beam can auto-save the songs you played during a session so you have a setlist
afterwards. Turn it on in `View > Sharing & history…`. One Beam run produces one
set of files named by the session start time, in any combination of **Text log**,
**CSV**, and **M3U8 playlist**.

The text and CSV logs also record events like player changes, pause/stop/resume,
display opened, and blackout/messages — so the log reads like a timeline of the
night. The M3U8 playlist is best-effort: it only includes tracks for which your
player exposes a real local file path.

## Log viewer

Watch Beam's log live, which helps when troubleshooting. Open it from
`Help > Troubleshooting > Log viewer…`. The same menu has `Tags…`, which shows
every tag Beam reads from the current song, and the log level.

## DMX lighting (macOS and Linux)

Beam can drive DMX lights with mood-based color changes. This is supported on
macOS and Linux only. Set up the lights and the device library on the **DMX**
page, and choose each mood's colours under **Lighting (DMX)** in the mood editor.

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
[Changelog](../changelog) ·
[v0.9 docs](../v0.9/)
