# Live Display Controls

The buttons in the top bar of the main window (`Display`, `Blackout`, `Message`)
give you instant, manual control of the projected display during an event. They
are there on every page.

These controls are **temporary overrides**. They do **not** change your moods,
rules, player state, or background rotation — those keep running underneath.
Nothing here is saved: everything resets to inactive the next time Beam starts.

## Message / Clear message

Opens a small dialog where you type a message and pick how long it stays on screen
(**5–60 seconds**, default 15). The message appears centered, in large white text,
on the preview, the projector, and the browser display. It disappears
automatically when the time runs out.

While a message is showing, the button becomes **Clear message (N s)**, counting
down, so you can remove it early.

A message still appears **on top of a blackout**, so you can black out the screen
and then show only a short message.

### Example messages

- `ÚLTIMA TANDA` (last tanda)
- `PERFORMANCE IN 5 MINUTES`
- `BREAK - BACK IN 10 MINUTES`
- `PLEASE CLEAR THE FLOOR`

## Display

Shows or hides the projector window. While it is shown the button reads
**Hide display**. The arrow next to it opens a menu to pick the screen and switch
to full screen. In the display window itself, `F11` or a double-click toggles full
screen, `Esc` leaves it, and right-click opens the same menu.

## Blackout / Resume

**Blackout** instantly turns the projected display fully black. Your moods, rules,
and background rotation keep running in the background — only the output is hidden.
While blackout is active the button becomes **Resume**; press it to return to the
live display.

## Where to see the current state

- **Top bar** — `● Foobar2000 · Playing · Mood: Tango`: your music player, its
  playback status and the mood currently shown. The dot is green while playing.
  The buttons show the overrides: `Hide display` while the display is open,
  `Resume` during a blackout, `Clear message (12 s)` while a message is shown.
- **Caption under the live preview** — `Live preview · Blackout · Message (12 s)`,
  in red while an override is active, plus `display hidden` when the projector
  window is closed. The preview itself shows exactly what the audience sees,
  blackout and messages included.
- **Status bar** — the active profile and save state on the left, and
  `Network: 192.168.1.4:8765` (or `Network: off`) for the browser/tablet display
  on the right.

## Good to know

These controls are about the **output only**. They do not stop the music, pause
the player, end a mood timer, or stop background rotation. When a message expires
or you press Resume, the normal live display returns exactly as it was.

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
