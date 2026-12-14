# Moods and Backgrounds

Moods and backgrounds are how you make Beam fit the style of your event. Any change
you make is shown on the display right away.

![Customized Beam display with background and readable text](../images/user-manual/beam_5_preview.png)

## What moods are

A mood is a complete look for the display. Beam can switch moods automatically
based on the current song or playback state. Each mood can define:

- its own matching rule
- its own layout
- its own background
- its own DMX color settings (macOS/Linux)
- an optional timer (**Show for**)

### Editing moods

Open the **Moods & Layout** page. The **Moods** tab lists your moods with their
condition written as a sentence, for example `When Genre is Vals · while
playing`:

- tick a mood to turn it on, untick it to turn it off;
- drag a mood to change the order. When several moods match a song, the
  **lowest** one in the list wins. **Default (fallback)** is always first and is
  used when no other mood matches;
- `Add` creates a mood (a copy of the default look), `Delete` removes the
  selected one.

Select a mood to edit it below the list: its name, **When** (tag · condition ·
values), **Play state**, **Show for**, background, text items and, on macOS/Linux,
**Lighting (DMX)**. Everything applies right away and is saved automatically; you
can switch moods or pages at any time without losing an edit.

**Text items** are the texts of the mood. Select one in the list, or click it on
the live preview, and change it in the editor under the list: the text (type `%`
to pick a tag such as `%Title`), when to hide it, font, size, style, colour,
alignment, position and line limits. Drag a text on the preview to move it.

![Mood editor](../images/user-manual/beam_mood_editor.png)

### Play state: pause and stop

**Play state** is either *Playing* or *Not Playing*. Pause and Stop in your
player are not the same thing for Beam:

- **Pause** keeps the current song and its mood on the display. A paused song
  still counts as *Playing*, so a short pause in the middle of a tanda does not
  blank the screen. The display changes again when the player resumes or moves
  to another song.
- **Stop** clears the song. Beam then uses the *Not Playing* moods, such as the
  **Paused** mood (Play state *Not Playing*, `Artist is` empty), or the default
  mood when none of them matches.

To show your *Not Playing* mood between sets, press **Stop** in the player,
not Pause.

### Transitions

Above the mood list:

- **Transition** is used when the mood changes, for example from a tanda to the
  cortina: *Fade to black*, *Fade directly* or *No transition*, with its
  duration. A fade to black takes half the duration to reach black and the full
  duration to come back.
- **Between songs** is used when the song changes but the mood stays, as
  between the songs of a tanda:
  - *Fade text* (default): the old text fades out and the new one fades in, in
    about a second. The background stays as it is.
  - *Same as moods*: use the mood transition for every song.
  - *No transition*: the text changes at once.

Edits made in Beam show on the display at once, without a transition.

![Moods & Layout page showing the Between songs control set to Fade text](../images/user-manual/beam_moods_between_songs.png)

## Timed moods (Show for)

**Show for** is measured in seconds:

- `0` (shown as **Until the song changes**) — the mood stays active until the next
  normal song or playback change.
- Greater than `0` — Beam keeps that mood's layout on screen for that many seconds
  after a track change, then falls back to your default mood layout and background.
  The current song info keeps showing, just with the default styling.

This is great for a short cue on a new song, intro, or event moment that then
returns to your normal display automatically.

### Example: a temporary "LAST TANDA" message

1. Create a dedicated mood for the message.
2. Put the message text directly in one or more layout items.
3. Set its background to **Keep existing** and raise **Readability** so the text
   is clearly legible over the current background.
4. Set **Show for** to, say, 20 seconds.
5. Enable it when you want the message; it clears itself when the timer ends.

![Last tanda message mood](../images/user-manual/beam_mood_last_tanda_mood.jpg)

> For quick, unplanned messages you can also use the **Message** button — see
> [Live Display Controls](../live-display-controls).

## Background modes

In the mood editor, the **Background** dropdown picks one of four types, and only
the controls for that type are shown:

- **Keep existing** — does **not** change the background. The mood leaves whatever
  is already on screen in place. Ideal for timed message moods that overlay text
  without swapping the background. Shows the **Readability** slider.
- **Color** — a solid color. Shows a color swatch button that opens the picker.
- **Single image** — one image file (no rotation). Shows a `Choose image…`
  button and a preview of the image.
- **Image slideshow** — rotate through all images in a folder. Shows
  `Choose folder…`, a `Change image` interval, and a `Random order` checkbox.

You can use bundled Beam backgrounds, your own imported images, or a rotating
folder. When you choose a file outside Beam's background library, Beam asks
whether to import a copy into the library or use the file where it is.

## Readability slider

When the background type is **Keep existing**, a single **Readability** slider
(`0`–`100`) blurs and dims the current background so on-screen text stays legible —
without replacing the background:

- `0` — no change at all.
- Higher values increase blur and darkening together.
- `100` — strong blur and strong darkening.

This works the same on the projector (native) display and on the browser/tablet
display.

## Artist / album-artist backgrounds

Beam can show an extra background layer based on the current artist or orchestra,
on top of (or replacing) the mood background. Matching prefers the album artist
first, then falls back to the artist. Useful for a per-orchestra look over a venue
slideshow.

Set them up in the **Artist backgrounds** tab of the **Moods & Layout** page:
turn on **Enable artist backgrounds**, then `Add` a mapping per orchestra: a name,
**When** (for example `%AlbumArtist contains di sarli`), the mode (**blend** over
the mood background with an opacity, **replace** it, or **off**), and the image or
slideshow folder.

![Artist background mapping](../images/user-manual/beam_background_orchestra.png)

## Cover art as background

On the **Artist backgrounds** tab, enable **Use cover art when no mapping
matches** to use album art as a fallback. It uses the default blend or replace
mode and opacity.

![Artist backgrounds tab with the cover art fallback enabled](../images/user-manual/beam_artist_backgrounds.png)

![Cover art as background](../images/user-manual/beam_artist_background.png)

## Practical examples for milongas

- **Keep a venue slideshow most of the night, show song info only sometimes:**
  use a default slideshow mood with no text, and a separate timed mood with the
  song layout and **Keep existing** + readability for when you want to reveal the
  track.
- **Per-orchestra atmosphere:** map artist backgrounds for your most-played
  orchestras and blend them over the mood background.
- **Different style per genre:** use mood matching rules so tango, vals, and
  milonga each get their own look.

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
