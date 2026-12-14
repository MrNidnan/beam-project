# Listen mode: offline song recognition from the microphone

Status: design / plan. Nothing implemented yet.

## 1. Goal

Add a new player source, **Listen (microphone)**, that identifies the song playing
in the room by listening to it, instead of asking a media player. It works with
any player, any computer, even a DJ on another laptop, and **needs no internet**:
the DJ indexes their own music library once, Beam stores only compact
*signatures* (fingerprints) plus the tags, and matching happens locally.

Non-goals (v1):

- No cloud service, no audio stored, no audio leaves the machine.
- No identification of songs that are not in the user's indexed library.
- No "next tanda" prediction from audio (see §9).

## 2. What "same song" means (important)

There are two very different problems:

| Case | Example | Approach | In scope |
|---|---|---|---|
| Same **recording**, different copy | Di Sarli "Bahía Blanca" (1957): user has the TangoTunes FLAC, DJ plays a Spotify remaster or a YouTube rip; captured by a mic with crowd noise and reverb | Landmark fingerprinting (Shazam-style) | **Yes** |
| Different **recording** of same work | Di Sarli 1941 vs 1954 "Corazón", or Pugliese vs D'Arienzo "La Cumparsita" | Version/cover identification (chroma + alignment) | **No** |

For Beam the second case would be *wrong* anyway: the display shows orchestra,
singer and year, and those differ between recordings. Matching a different
recording of the same tango would show wrong data. So the target is: **same
recording, any transfer/master/encoding, noisy capture**.

Robustness required for the in-scope case:

- Additive noise (talking, shoes, room), reverb, cheap mic, speaker colouration (EQ).
- Lossy re-encoding (MP3/AAC at low bitrate), different masters/noise-reduction.
- **Small speed/pitch differences.** Typical for tango: 78 rpm transfers differ
  by 1–4 % in speed between labels. Classic Shazam hashes break with speed change,
  so this needs explicit handling (§4.4).

## 3. Architecture

```
 Phase 1 (offline, once + incremental)            Phase 3 (live)
 ┌───────────────┐   ┌──────────────┐            ┌─────────────┐
 │ music folders │──▶│ indexer      │            │ microphone  │ sounddevice / PortAudio
 └───────────────┘   │ decode→FP    │            └──────┬──────┘
                     │ tags (mutagen)│                  │ ring buffer (mono 11025 Hz)
                     └──────┬───────┘            ┌──────▼──────┐
                            ▼                    │ fingerprint │ same code as indexer
                  ┌──────────────────┐           └──────┬──────┘
                  │ fingerprint store│◀──lookup──┌──────▼──────┐
                  │ SQLite + index   │           │ matcher     │ vote histogram
                  └──────────────────┘           └──────┬──────┘
                                                 ┌──────▼──────┐
                                                 │ listenmodule│ run() → (playlist, status)
                                                 └──────┬──────┘
                                                        ▼
                                             nowplayingdata.readData()  (existing)
```

New package `bin/fingerprint/` (no UI toolkit imports, so it runs in the core
smoke tests and in a CLI):

- `audio_io.py`: decode any file to mono float32 at 11025 Hz.
- `fingerprint.py`: spectrogram, peak picking, hash generation. Pure numpy.
- `store.py`: SQLite metadata, hash storage, lookup index.
- `indexer.py`: walk folders, incremental indexing, worker pool.
- `matcher.py`: query hashes, then a scored candidate (Phase 2).
- `capture.py`: microphone ring buffer (Phase 3).

New player module `bin/modules/listenmodule.py` with the usual
`run(MaxTandaLength) -> (playlist, status)` plus `run_with_details`, wired into
`nowplayingdata.readData()` for all platforms like `Icecast`.

## 4. Fingerprint algorithm

Based on landmark (constellation) hashing (Wang, 2003), with parameters chosen
for old, narrow-band tango recordings and live capture.

### 4.1 Signal

- Mono, resampled to **11025 Hz**; recordings before 1960 have almost nothing
  useful above ~5 kHz, and the mic adds noise there.
- STFT: window 1024 (≈93 ms), hop 256 (≈23 ms), Hann. Log magnitude.
- Band limit **250 Hz – 4 kHz**: drops room rumble/HVAC and hiss.

### 4.2 Peaks (constellation)

- Local maxima in a time×frequency neighbourhood (e.g. 15 bins × 11 frames),
  above an adaptive threshold (per-band running median + margin), so loud
  passages do not take all the peaks.
- Target density about **10–15 peaks/s**, capped per second so that silence and
  noise floors do not produce peaks.

### 4.3 Hashes

- For each anchor peak, pair it with up to **F = 5** peaks inside a target zone
  (Δt 1–64 frames ≈ 0.02–1.5 s, |Δf| ≤ 64 bins).
- Hash = `f_anchor (9 bit) | Δf (7 bit) | Δt (6 bit)` packed into a 32-bit int,
  plus the anchor's time offset (frame index).
- Store `(hash, track_id, t_anchor)`.

### 4.4 Speed/pitch tolerance

A speed change of s % scales both frequency and Δt, so exact hashes miss.
Two levels:

1. **v1 (cheap):** coarse frequency quantization (merge 2 bins) and, at query
   time, also fingerprint the query resampled at **±1, ±2, ±3 %** (7 variants).
   Same database, 7× query cost. Query cost is tiny (≈ a few ms per variant), so
   this is affordable.
2. **v2 (if v1 is not enough in evaluation):** speed-invariant hashes, either
   triplets with ratio features (Panako, Six & Leman 2014) or quads (Sonnleitner &
   Widmer 2016). This replaces `fingerprint.py` behind the same interface and
   bumps `fp_version` (forces reindex).

### 4.5 Matching (Phase 2)

- Query = last **6–10 s** of captured audio, giving ~500–1500 hashes.
- Look up each hash; for each hit compute `δ = t_db − t_query`; vote in a
  histogram per `(track_id, δ)` (δ binned ±1 frame).
- Score = highest aligned vote count. Accept if
  `score ≥ min_votes` (≈ 15–20) **and** `score ≥ ratio × second_best` (≈ 2.5).
- δ also gives the **playback position** inside the track (useful for elapsed
  time and to detect "same song still playing").
- Live stability: report a new song only after **2 consecutive agreeing
  matches**, keep the current song while the matches are inconclusive, and
  switch to `Paused` after N seconds of silence (RMS gate).

## 5. How much of each song to index (first 30 seconds?)

Short answer: **the first 30 s would be enough in the normal milonga case, but
not on its own**. Recommended: a dense head and a sparse body.

When the first 30 s is enough:

- In a milonga, tracks are almost always played from the start, and the matcher
  needs only ~5–10 s of clean audio. With a 30 s head there is room for retries
  while people are talking over the intro.
- Storage drops about 6× (30 s vs ~3 min per tango).

When it fails:

- **Beam starts, or the mic is plugged in, in the middle of a song**: no match
  until the next track. That leaves the display wrong or empty for up to 3 minutes.
- **Mic drops out or a loud room masks the first 30 s**: no second chance on
  that track.
- **DJ starts a track late** (skips a long silent/noisy lead-in, or a cortina
  edit) or uses cue points.
- The **position estimate** is lost after 30 s, so "is the same song still
  playing?" relies only on silence detection, which is weaker in a noisy room.

Plan: make it a setting `index_profile`:

| Profile | What is indexed | Size per 3-min track* | 10k tracks* |
|---|---|---|---|
| `head` | first 30 s, full density | ~4 KB | ~40 MB |
| **`head+sparse` (default)** | first 60 s full density + rest at ¼ density | ~10 KB | ~100 MB |
| `full` | whole track, full density | ~22 KB | ~220 MB |

\*Estimates at ~15 hashes/s × 8 bytes; confirm in Phase 2 measurements.

With `head+sparse`, a mid-song start is still recognised; it only needs to
listen longer (≈15–20 s instead of 5–10 s). Phase 2's evaluation decides the
final default.

Cortinas are usually their own edited files, so their "head" is the clip itself.
They work in every profile.

## 6. Storage

Location: Beam's user settings folder, `fingerprints/library.sqlite` (+ index files).

```sql
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
-- fp_version, sample_rate, params JSON, index_profile, created_at

CREATE TABLE tracks (
  id            INTEGER PRIMARY KEY,
  path          TEXT UNIQUE NOT NULL,
  size          INTEGER, mtime REAL,          -- change detection
  audio_md5     TEXT,                          -- md5 of decoded first 30 s, for duplicates
  duration      REAL,
  -- tags, same field names as SongObject
  artist TEXT, album TEXT, title TEXT, genre TEXT, comment TEXT,
  composer TEXT, year TEXT, singer TEXT, album_artist TEXT, performer TEXT,
  fp_version    INTEGER NOT NULL,
  n_hashes      INTEGER,
  status        TEXT NOT NULL,                 -- ok | error | skipped
  error         TEXT,
  indexed_at    REAL
);

CREATE TABLE track_hashes (                    -- source of truth, per track
  track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
  hashes   BLOB NOT NULL                       -- zlib(np.uint32 hash[], np.uint16 t[])
);
```

Lookup index (derived, rebuildable from `track_hashes`):

- Two numpy arrays saved as `.npy` and opened with `mmap_mode='r'`:
  `keys: uint32` (sorted hashes) and `vals: uint32` = `track_id << 15 | t_anchor`
  (17 bits ≈ 131k tracks, 15 bits ≈ 12.5 min at 23 ms hop; longer tracks are
  indexed up to that limit).
- Lookup = `np.searchsorted` on `keys`. Memory-mapped, so startup is instant
  and RAM use stays small.
- Incremental updates write a small extra segment; `compact` merges segments
  when there are more than 4. The matcher queries all segments.
- Deleted/changed tracks: their ids go into a tombstone set that the matcher
  filters until the next compaction.

Why not only SQLite rows per hash: ~2–3× larger with the index and slower bulk
lookups. SQLite stays the source of truth for metadata and per-track blobs.

Tags are copied at index time, so the display works even if the files are not
on this machine (e.g. a DJ laptop indexes; a display laptop listens). The DB
file is portable; paths are informational only.

## 7. Phase 1: library indexing (signatures + metadata)

Deliverable: a CLI and library that builds/updates the store. No UI or mic yet.

### 7.1 Dependencies

- `numpy` (already used).
- `mutagen` (already used): tags through existing
  `bin/mutagenutils.readSongObject()`.
- **Decoding:** `PyAV` (`av`): prebuilt wheels for Win/mac/Linux with bundled
  FFmpeg. It decodes mp3/flac/m4a/aac/alac/ogg/opus/wav/aiff and resamples to
  11025 mono in one step (`av.AudioResampler`). Fallback: `soundfile` for
  wav/flac/aiff if `av` is missing. Adds ~30–60 MB to builds; to be measured
  in PyInstaller.
- No scipy: peak picking with `numpy.lib.stride_tricks.sliding_window_view` +
  max.

### 7.2 Tasks

1. `bin/fingerprint/params.py`: frozen dataclass of all parameters + `FP_VERSION`.
   Any change to it bumps the version.
2. `audio_io.decode_mono(path, sr=11025, max_seconds=None) -> np.float32[]`.
   Streams frames, stops early for the `head` profile. Normalises peak level.
   Raises `DecodeError` with a short reason.
3. `fingerprint.compute(samples, params, profile) -> (hashes uint32[], times uint16[])`.
   Deterministic, pure function, same code path used later by the live matcher.
4. `store.py`:
   - `open_store(path)`: creates schema, checks `fp_version`/params; a mismatch
     marks every track as stale.
   - `upsert_track(meta, hashes)`, `mark_error`, `delete_missing(roots)`.
   - `build_index()` / `append_segment()` / `compact()`.
   - WAL mode, one writer (main process), commit every 50 tracks so an
     interrupt keeps progress.
5. `indexer.py`:
   - Walk roots, filter by extension, skip hidden/`._*` files.
   - Change detection by `(path, size, mtime)`; unchanged + same `fp_version`
     are skipped, so a re-run takes seconds.
   - `ProcessPoolExecutor(max_workers=cpu_count-1)`: workers decode +
     fingerprint + read tags and return plain arrays/dicts; the main process
     writes.
   - Progress callback `(done, total, current_path, errors)` for CLI now and UI later.
   - Cancel flag (checked between files).
   - Prune: tracks whose path disappeared under an indexed root are deleted
     (only when the root itself is reachable, so a missing USB disk does not wipe the DB).
   - Duplicate report: identical `audio_md5`, or (after Phase 2) self-match
     score above threshold, are grouped as `duplicates` in the summary. The same
     recording twice in the library would otherwise make the "second best" ratio
     fail.
6. CLI: `python beam.py --fingerprint index <folder>... [--profile head+sparse] [--db PATH] [--workers N]`
   plus `--fingerprint stats`, `--fingerprint prune`, `--fingerprint rebuild-index`.
   Also runnable as `python -m bin.fingerprint ...` for development.
   Output: counts (new / updated / unchanged / errors / duplicates), DB size,
   time, a list of failures.
7. Settings (in `settings_schema.py`, section `Listen`):
   `ListenLibraryRoots: list[str]`, `ListenIndexProfile`, `ListenDbPath`
   (default under the settings folder).
8. Tests / smoke:
   - `scripts/smoke_fingerprint_index.py`: generate 3 synthetic tracks (tones +
     noise bursts + chirps) into a temp dir, index, assert row counts, change one
     file and re-run (only that one is reindexed), delete one and prune.
   - Determinism: same file gives identical hashes across runs/processes.
   - Add to `scripts/run_smoke_tests.py` and the CI core suite (no audio
     device needed).

### 7.3 Expected numbers (to verify)

- Throughput: decode + FP ≈ 0.2–0.8 s per track per core. 10k tracks on 8
  cores ≈ 5–15 min. Re-runs ≈ seconds.
- Size: see §5 table.

### 7.4 Done when

- A real library (≥ 5k tracks) indexes without crashing; errors are listed, not fatal.
- Re-run with no changes finishes in < 30 s.
- Ctrl-C mid-run, re-run, and indexing continues where it stopped.
- `stats` shows track count, hash count, DB size, profile, `fp_version`.

## 8. Later phases

### Phase 2: matcher + offline evaluation (decides the parameters)

- `matcher.py` (§4.5) + `--fingerprint query <audiofile> [--start S --len L]`.
- `scripts/eval_fingerprint.py`: sample N=500 indexed tracks and cut 8 s
  excerpts at random offsets (and at 0–30 s). Degrade them with: white/babble
  noise at SNR 15/5/0/−5 dB, room impulse response reverb, MP3 64 kbps,
  band-pass 300–3400 Hz, speed ±1/2/3 %. Report top-1 accuracy, false positive
  rate on non-library audio, median time-to-match.
- **Real recordings:** record 20–30 min with the actual mic at a practica.
  This is the real acceptance test.
- Tune density, F, thresholds and `index_profile` default. Decide whether §4.4 v2
  is needed.
- Targets: ≥ 95 % top-1 at 5 dB SNR with 10 s; < 1 % false positives; query
  < 50 ms for 10k tracks.

### Phase 3: live capture + Listen module

- `capture.py`: `sounddevice.InputStream` (PortAudio wheels on Win/mac; Linux
  needs `libportaudio2`), mono, 11025 Hz (or native rate + resample), 20 s
  ring buffer, background thread.
- Matcher worker runs every ~2 s on the last 8 s; results go through the
  stability logic (§4.5).
- `bin/modules/listenmodule.py`: `run()` returns the last stable song as
  `SongObject` (tags from DB, `FilePath` from DB if the file exists, for covers)
  and a status: `Playing` (matched), `Ambiguous` (audio present, no match yet),
  `Paused` (silence), `PlayerNotRunning` (no device/permission).
  `run_with_details` adds device, score, δ position, top candidates, for
  `Test connection`.
- Wire into `nowplayingdata.readData()` (all platforms) and
  `core/player_test.py`.
- Optional input: **system loopback** instead of mic when Beam runs on the DJ
  machine (WASAPI loopback on Windows, BlackHole on macOS, PulseAudio monitor
  on Linux). This gives a clean signal and should be 100 % reliable.

### Phase 4: UI (Qt Player page)

- Module `Listen (microphone)`: input device dropdown, level meter, live match
  confidence, "Library: 8,214 tracks, indexed 2 days ago".
- Library section: folders list, profile, `Index now` / `Cancel` with progress
  (indexer in a `QThread`/process), errors list, duplicates list.
- Test connection: listens 10 s and shows the top 3 candidates with scores.

### Phase 5: packaging + docs

- macOS: `NSMicrophoneUsageDescription` in the app's Info.plist (PyInstaller
  `info_plist`), plus the `com.apple.security.device.audio-input` entitlement if
  signed with hardened runtime. Windows: microphone privacy setting hint in the error.
- Add `av`, `sounddevice` to `requirements.txt` and to the PyInstaller hidden
  imports; measure the size increase.
- Wiki page "Listen mode", DEVELOPER.md section, CHANGELOG.

## 9. Limitations and risks

- **No "next tanda" / "next song":** a mic only hears the present. Previous
  songs come from match history. Tanda-level displays that need the upcoming
  track will show nothing in Listen mode. A possible extension is a "playlist
  hint": if the DJ's exported playlist (m3u) is loaded, the next entry after the
  match can be shown.
- **Different recordings are not matched** (by design, §2). If the DJ plays a
  recording the user does not own, nothing is shown (`Ambiguous`), not a wrong song.
- **Same recording on several releases** in the library: shows whichever copy
  wins. Duplicates report lets the user clean tags; matcher tie-break prefers the
  copy with more complete tags.
- **Loud rooms:** mic placement matters (near a speaker, away from the floor).
  Loopback input avoids this when possible.
- **Latency:** ~5–10 s after a song starts (plus stability check). Acceptable
  for a display; the existing fade transitions hide it.
- **Large dependency** (`av`): only needed for indexing. If size matters, the
  indexer could ship as a separate CLI/build and the app only needs numpy +
  sounddevice to match.

## 10. References

- A. Wang, "An Industrial-Strength Audio Search Algorithm", ISMIR 2003.
- J. Six, M. Leman, "Panako: a scalable acoustic fingerprinting system handling
  time-scale and pitch modification", ISMIR 2014.
- R. Sonnleitner, G. Widmer, "Robust quad-based audio fingerprinting", IEEE/ACM
  TASLP 2016.
