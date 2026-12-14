# Build Beam on macOS

This document explains how to build Beam on a Mac, package the result, and send the finished artifact back.

Release builds for macOS are made by the GitHub Actions `Release` workflow (see [BUILD.md](../BUILD.md)). Follow this guide to build locally, for example to test a branch on a real Mac or to make a `universal2` app, which CI does not make.

The macOS output is a `.app` bundle zipped with `ditto`. Hand back that zip for testing or release review.

## Target

Since v1.0.0 Beam on macOS is the Qt (PySide6) interface only. There is no wx build for macOS.

- Standard target: one app per architecture, the same as the release:
  - `beam-mac-arm64-<tag>.zip`: Apple silicon (M1 and later)
  - `beam-mac-intel-<tag>.zip`: Intel
- Optional target: one `universal2` app for both. CI does not build it, and it only works if every binary wheel in the environment is universal2 (see [Optional: universal2 build](#optional-universal2-build)).

## Build Standard

- Build on macOS, not on Linux or Windows.
- Use Python `3.12`, the version CI and the release workflow use.
- Install `requirements.txt` without `wxPython`, and build with `--exclude-module wx`.
- Build a windowed one-folder `.app` with PyInstaller. Do not use `--onefile`: a one-file executable cannot be double-clicked, and PyInstaller is deprecating one-file `.app` bundles.
- Bundle the MediaRemote adapter (Now Playing), see Step 6.
- Zip the `.app` with `ditto`, so symlinks, permissions and signatures are preserved.
- Name the app and the zip `beam-mac-<arch>-<tag>`, as the release does.

## What You Need

- A Mac running macOS 12 or later. Build each architecture on a Mac of that architecture: Apple silicon for `arm64`, Intel (or Rosetta 2, see below) for `intel`.
- Terminal.
- Xcode Command Line Tools.
- Python `3.12`, from `python.org` or Homebrew.
- Network access to install Python packages from PyPI.
- `cmake` only to update the bundled MediaRemote adapter (Step 6): `brew install cmake`, or the installer from cmake.org. Normal builds do not need it.

## Step 1: Install Xcode Command Line Tools

```bash
xcode-select --install
```

If the tools are already installed, macOS says so.

## Step 2: Install Python 3.12

Install a `3.12.x` macOS installer from python.org (its `universal2` installer serves both architectures), or `brew install python@3.12`.

Verify it:

```bash
python3.12 --version
```

## Step 3: Get The Source Code

```bash
git clone https://github.com/MrNidnan/beam-project.git
cd beam-project
```

Or download the source archive from GitHub, extract it, and `cd` into the extracted folder. Run every later step from the repository root.

## Step 4: Create A Clean Virtual Environment

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
```

## Step 5: Install Build Dependencies

Install everything in `requirements.txt` except `wxPython` (the Qt build does not ship it), then PyInstaller:

```bash
grep -v -i -E '^wxPython' requirements.txt > /tmp/requirements-qt.txt
python -m pip install -r /tmp/requirements-qt.txt
python -m pip install pyinstaller
python -c "import PySide6; print('PySide6', PySide6.__version__)"
```

Then run the Qt smoke tests from source, as CI does:

```bash
python scripts/smoke_qt_shell.py
python scripts/smoke_qt_display.py
python scripts/smoke_qt_mainwindow.py
python scripts/smoke_qt_settings_pages.py
```

## Step 6: The MediaRemote Adapter (Now Playing)

The macOS **Now Playing** player reads the system-wide now-playing session (the
Control Center media widget) through
[mediaremote-adapter](https://github.com/ungive/mediaremote-adapter)
(BSD-3-Clause). Since macOS 15.4 only Apple-signed processes may read that
session, so the adapter is a small framework loaded by the system
`/usr/bin/perl`. Beam bundles it: **end users install nothing** (no Homebrew, no
`media-control`).

The built adapter is committed in `vendor/mediaremote-adapter`, so you build
nothing. Check it from the sources (`"ok": true`, adapter `bundled adapter (...)`):

```bash
python scripts/smoke_mediaremote.py
python beam.py --check-mediaremote
```

To update the adapter only (after bumping `ADAPTER_TAG` and `ADAPTER_COMMIT` in
the script), rebuild it and commit the folder:

```bash
bash scripts/build_mediaremote_adapter.sh
```

The script clones the pinned tag, checks its commit, builds `x86_64` + `arm64`
for macOS 12 and later, re-signs the binaries ad-hoc, and confirms that
`/usr/bin/perl` loads the result. The output ends with:

```text
Architectures in the fat file: .../MediaRemoteAdapter.dylib are: x86_64 arm64
...
Staged mediaremote-adapter v0.9.1 in .../vendor/mediaremote-adapter
```

CI fails if `vendor/mediaremote-adapter/VERSION` does not match the tag and
commit pinned in the script, so commit both together.

The adapter binaries are already universal, so the same folder serves every
architecture. Define the PyInstaller arguments that bundle it once, in the
Terminal session you build from:

```bash
ADAPTER=vendor/mediaremote-adapter
ADAPTER_ARGS=(
  --add-binary "$ADAPTER/MediaRemoteAdapter.dylib:mediaremote-adapter"
  --add-binary "$ADAPTER/MediaRemoteAdapterTestClient:mediaremote-adapter"
  --add-data "$ADAPTER/mediaremote-adapter.pl:mediaremote-adapter"
  --add-data "$ADAPTER/LICENSE:mediaremote-adapter"
  --add-data "$ADAPTER/VERSION:mediaremote-adapter"
)
```

## Step 7: Set The Version And Name

Beam's version is in `resources/json/strings.json` (`"version": "1.0.0"`). The
release tag is `v` plus that version, with an old-style fourth `.0` dropped
(`0.9.4.0` becomes `v0.9.4`).

```bash
VERSION_TAG="$(python - <<'PY'
import json
from pathlib import Path
version = json.loads(Path('resources/json/strings.json').read_text(encoding='utf-8'))['version']
parts = version.split('.')
if len(parts) == 4 and parts[3] == '0':
    parts = parts[:3]
print('v' + '.'.join(parts))
PY
)"

case "$(uname -m)" in
  arm64) ARCH_LABEL=arm64 ;;
  x86_64) ARCH_LABEL=intel ;;
esac

NAME="beam-mac-${ARCH_LABEL}-${VERSION_TAG}"
echo "$NAME"
```

The output is, for example, `beam-mac-arm64-v1.0.0`.

## Step 8: Build The App

```bash
python -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --icon "resources/icons/installer_icon/icon_MacOS.icns" \
  --osx-bundle-identifier "com.beamproject.beam" \
  --add-data "resources:resources" \
  --add-data "docs:docs" \
  "${ADAPTER_ARGS[@]}" \
  --exclude-module wx \
  --name "$NAME" \
  beam.py
```

Output:

```text
dist/beam-mac-arm64-v1.0.0.app
```

PyInstaller signs the app ad-hoc. It is not signed with a Developer ID and not
notarized.

## Step 9: Verify The Built App

Smoke-launch the packaged binary offscreen, as CI does:

```bash
APP_BIN="$PWD/dist/$NAME.app/Contents/MacOS/$NAME"
python scripts/smoke_qt_shell.py --binary "$APP_BIN"
```

Check that the app finds its own MediaRemote adapter and that it loads. Run it
from a folder without the sources, so `vendor/` cannot help:

```bash
(cd /tmp && env -u BEAM_MEDIAREMOTE_ADAPTER_DIR "$APP_BIN" --check-mediaremote)
```

Expect `"ok": true`, `"adapter": "bundled adapter (...)"`, and an
`"adapterDir"` inside the `.app`, not in `vendor/`. `"test": "entitled"` means
MediaRemote answers on this Mac.

Check the architecture:

```bash
lipo -archs "$APP_BIN"
```

It must list this Mac's architecture (`arm64` or `x86_64`).

Then open the app:

```bash
open "dist/$NAME.app"
```

Confirm:

- The main window opens without a crash, and every settings page opens.
- **Display** opens the display window.
- With **Now Playing** as the player, play something in Music, Spotify or a
  browser, and press **Test connection**.
- Beam closes normally and writes `beamlog.txt`.

## Step 10: Zip The App

Use `ditto`, not Finder compression and not plain `zip -r`:

```bash
mkdir -p release-artifacts
ditto -c -k --sequesterRsrc --keepParent \
  "dist/$NAME.app" \
  "release-artifacts/$NAME.zip"
```

Output:

```text
release-artifacts/beam-mac-arm64-v1.0.0.zip
```

## Step 11: Test The Zip

```bash
rm -rf /tmp/beam-zip-check
mkdir -p /tmp/beam-zip-check
ditto -x -k "release-artifacts/$NAME.zip" /tmp/beam-zip-check
(cd /tmp && "/tmp/beam-zip-check/$NAME.app/Contents/MacOS/$NAME" --check-mediaremote)
open "/tmp/beam-zip-check/$NAME.app"
```

This confirms the archive unpacks to an app that still finds its adapter and
launches.

A zip that you build and open on the same Mac is not quarantined, so it skips
Gatekeeper. To test what users see, download the zip with a browser on another
Mac (or from a GitHub release) and follow
[macOS: app blocked on first launch](troubleshooting.md#macos-app-blocked-on-first-launch).

## Step 12: Send Back These Files

- The zip from `release-artifacts/`
- The commit SHA you built
- Your macOS version
- The architecture (`arm64`, `intel` or `universal2`)

Handoff note template:

```text
Built Beam from commit <sha> on macOS <version> with Python 3.12.x.
Artifact: beam-mac-<arch>-v<version>.zip
Smoke checks: smoke_qt_shell --binary OK, --check-mediaremote ok/entitled, app opened
```

## Intel Build On Apple Silicon

A real Intel Mac is best. On Apple silicon you can build under Rosetta 2 instead:

1. Install Rosetta 2: `softwareupdate --install-rosetta`.
2. Use a Python that has an `x86_64` slice (the python.org `universal2` installer has one).
3. Open an `x86_64` shell: `arch -x86_64 /bin/zsh`.
4. Check that `uname -m` prints `x86_64`.
5. Create a new `.venv` in that shell (do not reuse the `arm64` one), and repeat Steps 4 to 11.

## Optional: universal2 Build

Add `--target-arch universal2` to the Step 8 command, and set `NAME="beam-mac-universal2-${VERSION_TAG}"`.

This needs a `universal2` Python (the python.org installer) and a universal2 or
pure-Python wheel for every dependency. Several dependencies, including `numpy`,
publish only separate `arm64` and `x86_64` wheels, so PyInstaller usually stops
with an error that a file is not universal. When that happens, build one app per
architecture instead. `lipo -archs` on the result must list both `x86_64` and
`arm64`.

## Troubleshooting

### A dependency does not install

- Confirm the virtual environment uses Python `3.12`: `python --version`.
- Upgrade `pip`, `setuptools` and `wheel` first.
- If it still fails, send the pip error log with the build attempt.

### The build succeeds but the app crashes on launch

Run the binary from Terminal to see its output:

```bash
"dist/$NAME.app/Contents/MacOS/$NAME"
```

Include the output and `beamlog.txt` when you report back.

### The app shows a blank or black display

The Qt display paints with OpenGL by default. Try the software renderer:

```bash
BEAM_QT_RENDERER=widget "dist/$NAME.app/Contents/MacOS/$NAME"
```

### `--check-mediaremote` reports `"ok": false`

- `bundled adapter not found`: `ADAPTER_ARGS` (Step 6) was not defined in the
  Terminal session that ran PyInstaller, or `vendor/mediaremote-adapter` is
  missing from the checkout. Rebuild.
- `Failed to load framework`: rerun `scripts/build_mediaremote_adapter.sh` and
  check that its `lipo -info` output lists this Mac's architecture.
- `"ok": true` but `"test"` is not `entitled`: the adapter loads, but this
  macOS release refuses MediaRemote access. Report the macOS version. The
  AppleScript players (Music, Spotify, Swinsian, ...) still work.

### The app is built for the wrong architecture

- `lipo -archs` on the app binary shows what it contains.
- `python -c "import platform; print(platform.machine())"` shows what the
  virtual environment runs as. Recreate `.venv` after you switch Python or
  start a Rosetta shell.

## Notes

- The app is ad-hoc signed and not notarized, so macOS blocks its first launch
  on other Macs after a browser download. Users allow it once in System Settings
  (see [troubleshooting.md](troubleshooting.md#macos-app-blocked-on-first-launch)).
- Developer ID signing and notarization are not set up. They need an Apple
  Developer account.
- Beam reads its settings from `~/.beam/beamconfig.json`, so a local build and
  a release build share settings and profiles.
