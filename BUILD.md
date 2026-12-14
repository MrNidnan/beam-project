# Build

This document describes how to build Beam release artifacts for Windows and Linux.

For macOS collaborator packaging instructions, see [docs/BUILD_MACOS.md](docs/BUILD_MACOS.md).

Beam is packaged as a single-file executable with PyInstaller. Build on the target OS you want to release for.

## Version

Beam currently reports its version from `resources/json/strings.json`:

```json
"version": "1.0.0"
```

The release workflow turns it into the tag `v1.0.0` (an old-style fourth `.0`, as in `0.9.4.0`, is dropped). Release artifact names below use `v0.7.0` as an example.

## Common Notes

- Run all commands from the repository root.
- Build Windows artifacts on Windows and Linux artifacts on Linux.
- The packaged app still reads user config from:
  - Windows: `%USERPROFILE%\\.beam\\beamconfig.json`
  - Linux: `~/.beam/beamconfig.json`

## CI Policy

- Branch pushes and pull requests run the GitHub Actions validation workflow only.
- The validation workflow checks the Python entrypoint on Windows and Linux. It does not package the wx executables. The only artifacts it uploads are the Qt builds (`build-qt` job), which are not published from there.
- The validation workflow also exposes an optional manual `run_renderer_soak` input on `workflow_dispatch` to run the longer layered-renderer soak check without affecting the default validation path.
- Release artifacts are built only by the GitHub Actions release workflow.
- The Windows release workflow can optionally Authenticode-sign the executable when `WINDOWS_CERTIFICATE_PFX_BASE64` and `WINDOWS_CERTIFICATE_PASSWORD` GitHub Actions secrets are configured.
- The release workflow runs when you push a `v*` tag, or when you start it manually with `workflow_dispatch` and provide a release tag.
- The validation and release workflows both call the same shared GitHub composite action for their platform smoke suites before packaging or publishing, which keeps the smoke coverage aligned across pipelines.
- The release workflow builds the Windows and Linux executables, uploads those workflow artifacts, pauses at the `release-smoke-test` environment gate, and then creates a draft GitHub release.
- Both workflows also build the Qt UI through `.github/actions/build-qt` (validation: `beam-qt-win`, `beam-qt-lin`, `beam-qt-mac-arm64`, `beam-qt-mac-intel`). That job smoke-tests the Qt shell, the main window and the settings pages from source, and the packaged binary offscreen.
- Since v1.0.0 the Qt UI is the default, and the release publishes four executables: the Qt builds as `beam-win-<tag>.exe` and `beam-lin-<tag>` (the Windows one is signed like the wx one), and the wx builds as `beam-wx-win-<tag>.exe` and `beam-wx-lin-<tag>` for one last release. macOS gets one Qt app per architecture, zipped: `beam-mac-arm64-<tag>.zip` (Apple silicon, built on `macos-15`) and `beam-mac-intel-<tag>.zip` (Intel, built on `macos-15-intel`), ad-hoc signed and not notarized. A universal2 build stays manual ([docs/BUILD_MACOS.md](docs/BUILD_MACOS.md)). See [User interfaces](#user-interfaces).

## User interfaces

Beam has moved from wxPython to Qt (PySide6) ([docs/QT_MIGRATION_PLAN.md](docs/QT_MIGRATION_PLAN.md)). Since v1.0.0 Qt is the default. The wx UI is still shipped for one release and is removed after that (Phase 7). Both UIs share the same core and settings files, so you can switch freely:

```bash
python beam.py            # Qt UI (default)
python beam.py --ui=wx    # wx UI; or set BEAM_UI=wx
python beam.py --smoke-test   # start, run the core briefly, exit (CI)
```

If no UI is chosen and the default toolkit is not installed, Beam falls back to the other one, so a wx-only build or a Linux setup with only the distro `wxPython` still starts. In the display window, F11 or a double-click toggles full screen, Esc leaves it, and the right-click menu picks the screen.

The Qt display paints with OpenGL by default. Set `BEAM_QT_RENDERER=widget` to use the software renderer, for example on VMs or broken GPU drivers. Set `BEAM_PAINT_STATS=1` to log paint times.

Each executable ships one toolkit. Build the Qt executables with `--exclude-module wx`, and the wx executables with `--exclude-module PySide6` (the Windows and Linux sections below build the wx ones):

```bash
pyinstaller --noconfirm --clean --onefile \
  --add-data "resources:resources" --add-data "docs:docs" \
  --exclude-module wx --name beam-lin beam.py
python scripts/smoke_qt_shell.py --binary dist/beam-lin
```

On Linux the Qt xcb platform plugin needs `libxcb-cursor0` and the other xcb/xkb libraries listed in `.github/actions/build-qt/action.yml`.

## Windows (wx build)

These steps build the wx executable. For the Qt one (the default UI), install `requirements.txt` without `wxPython` and build with `--exclude-module wx` as in [User interfaces](#user-interfaces).

### Prerequisites

- Windows 10 or newer
- Python 3.12 or 3.13
- PowerShell

`wxPython` is required for Beam and does not currently provide a working Windows wheel for Python 3.14 in this project. If you upgrade to Python 3.14, recreate the virtual environment with Python 3.12 or 3.13 before reinstalling dependencies.

### Build Commands

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
pip install pyinstaller

pyinstaller --noconfirm --noconsole --clean --onefile `
  --add-data "resources;resources" `
  --add-data "docs;docs" `
  --exclude-module PySide6 `
  --name "beam-wx-win-v0.7.0" `
  beam.py
```

### Output

```powershell
.\dist\beam-wx-win-v0.7.0.exe
```

### Smoke Test

```powershell
.\dist\beam-wx-win-v0.7.0.exe
```

### Dev Smoke Scripts

```powershell
.\.venv\Scripts\python.exe .\scripts\smoke_imports.py
.\.venv\Scripts\python.exe .\scripts\smoke_virtualdj.py
.\.venv\Scripts\python.exe .\scripts\smoke_foobar.py
.\.venv\Scripts\python.exe .\scripts\smoke_mixxx.py
.\.venv\Scripts\python.exe .\scripts\smoke_background_pipeline.py
```

Optional long-run renderer soak check:

```powershell
.\.venv\Scripts\python.exe .\scripts\soak_layered_repaints.py
```

Use the soak script when you want to watch layered bitmap cache behavior over repeated repaint-style loads. It is intentionally separate from the default smoke suite because it is slower and aimed at stability observation rather than quick gating.

The runtime background memory and bitmap lifecycle logs in `beamlog.txt` are emitted only when Beam log level is set to `Debug`.

### Code Signing

Unsigned Windows executables will show `Unknown publisher`, and SmartScreen may warn that the app is unrecognized. To improve this:

- Export your code-signing certificate as a `.pfx` file.
- Base64-encode that file and store it as the `WINDOWS_CERTIFICATE_PFX_BASE64` GitHub Actions secret.
- Store the PFX password as the `WINDOWS_CERTIFICATE_PASSWORD` secret.
- The release workflow will sign the executable automatically when both secrets are present.

Example PowerShell command to prepare the Base64 value locally:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\path\to\beam-signing-cert.pfx"))
```

Notes:

- Standard code signing removes the `Unknown publisher` label but does not guarantee SmartScreen will stop warning immediately.
- SmartScreen reputation is built over time, and a newly issued certificate may still trigger warnings.
- An EV code-signing certificate usually establishes SmartScreen reputation faster than a standard OV certificate.

## Linux (wx build)

These commands target Debian or Ubuntu style systems and build the wx executable. For the Qt one (the default UI), see [User interfaces](#user-interfaces); it needs the Qt xcb libraries instead of `python3-wxgtk4.0`.

### System Packages

```bash
sudo apt-get update
sudo apt-get install -y \
  python3 \
  python3-venv \
  python3-pip \
  python3-wxgtk4.0 \
  python3-mutagen \
  python3-numpy \
  python3-dbus
```

### Build Commands

Use `--system-site-packages` so the distro-provided `wxPython` and `dbus-python` packages are available inside the build environment.

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate

python -m pip install --upgrade pip setuptools wheel
python -m pip install pyinstaller

pyinstaller --noconfirm --noconsole --clean --onefile \
  --add-data "resources:resources" \
  --add-data "docs:docs" \
  --exclude-module PySide6 \
  --name "beam-wx-lin-v0.7.0" \
  beam.py
```

### Output

```bash
./dist/beam-wx-lin-v0.7.0
```

### Smoke Test

```bash
chmod u+x ./dist/beam-wx-lin-v0.7.0
./dist/beam-wx-lin-v0.7.0
```

### Dev Smoke Scripts

```bash
python3 scripts/smoke_imports.py
python3 scripts/smoke_mixxx.py
python3 scripts/smoke_background_pipeline.py
```

Optional long-run renderer soak check:

```bash
python3 scripts/soak_layered_repaints.py
```

Use the soak script when you want to watch layered bitmap cache behavior over repeated repaint-style loads. It is intentionally separate from the default smoke suite because it is slower and aimed at stability observation rather than quick gating.

The runtime background memory and bitmap lifecycle logs in `beamlog.txt` are emitted only when Beam log level is set to `Debug`.

### Optional CI Soak Run

The GitHub Actions `Validate` workflow can also run the layered renderer soak script as a manual, non-blocking job.

How to use it:

1. Open the `Validate` workflow in GitHub Actions.
2. Start it with `Run workflow`.
3. Enable the `run_renderer_soak` input.

The soak job runs only for that manual dispatch path and is marked non-blocking so it does not fail the normal validation workflow.

## Release Checklist

1. Update `resources/json/strings.json` if the version changes.
2. Update `CHANGELOG.md`.
3. Build the Windows and Linux artifacts (Qt, and wx while it ships).
4. Smoke test the artifacts. For the Qt builds, also open every settings page and check that a profile edited there still opens in the wx build.
5. Tag the release.

```bash
git tag v0.7.0
git push origin v0.7.0
```

6. Wait for the GitHub Actions `Release` workflow to build:

- `beam-win-v0.7.0.exe`, `beam-lin-v0.7.0` (Qt, the default UI)
- `beam-wx-win-v0.7.0.exe`, `beam-wx-lin-v0.7.0` (wx, for the last time)

7. Approve the `release-smoke-test` environment if your repository requires manual approval.

8. Review the draft GitHub release created by the workflow and publish it.

## Packaging Notes

- Icecast is optional at runtime.
- The optional Icecast backend still depends on `traktor-nowplaying`, which may require either a patched dependency or an older Python version.
- On Linux, distro packages are preferred for `wxPython` and `dbus-python`.
