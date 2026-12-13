---
title: Download Beam
---

# Download Beam

## All Releases

- [Browse all GitHub releases](https://github.com/MrNidnan/beam-project/releases)

Each release has a Windows (`beam-win-<version>.exe`) and a Linux
(`beam-lin-<version>`) download. Since v1.0.0 these have Beam's new interface.
For v1.0.0 only, the previous interface is also published as
`beam-wx-win-<version>.exe` and `beam-wx-lin-<version>`. Both use the same
settings and profiles, so you can try one and go back to the other.

Latest release (v{{ site.data.strings.version }}):

| | New interface | Previous interface |
|---|---|---|
| Windows | [beam-win-v{{ site.data.strings.version }}.exe](https://github.com/MrNidnan/beam-project/releases/download/v{{ site.data.strings.version }}/beam-win-v{{ site.data.strings.version }}.exe) | [beam-wx-win-v{{ site.data.strings.version }}.exe](https://github.com/MrNidnan/beam-project/releases/download/v{{ site.data.strings.version }}/beam-wx-win-v{{ site.data.strings.version }}.exe) |
| Linux | [beam-lin-v{{ site.data.strings.version }}](https://github.com/MrNidnan/beam-project/releases/download/v{{ site.data.strings.version }}/beam-lin-v{{ site.data.strings.version }}) | [beam-wx-lin-v{{ site.data.strings.version }}](https://github.com/MrNidnan/beam-project/releases/download/v{{ site.data.strings.version }}/beam-wx-lin-v{{ site.data.strings.version }}) |
| macOS | [run from source](#macos) | [run from source](#macos) |

The previous interface is documented in the
[Beam v0.9 documentation](../v0.9/).

## Run from source (all platforms)

If there is no packaged build for your system, you can run Beam directly with
Python 3 and the dependencies in `requirements.txt`.

Clone or download the repository, open a terminal in the project root, and create
a virtual environment.

### Windows

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python .\beam.py
```

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python beam.py
```

### macOS

Use the same Python steps as Linux. See the collaborator packaging guide in
[BUILD_MACOS.md](../BUILD_MACOS) and the build notes in
[../BUILD.md](https://github.com/MrNidnan/beam-project/blob/master/BUILD.md).

Running from source starts the new interface. To use the previous one (v1.0.0
only), start Beam with `python beam.py --ui=wx`. If the new interface's toolkit
(PySide6) is not installed, Beam starts the previous one automatically.

## Having trouble?

See [Troubleshooting](../troubleshooting), or report an issue:
<https://github.com/MrNidnan/beam-project/issues>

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
