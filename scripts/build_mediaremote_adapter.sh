#!/usr/bin/env bash
# Build mediaremote-adapter (https://github.com/ungive/mediaremote-adapter,
# BSD-3-Clause) and stage it for bundling with Beam on macOS.
#
# The macOS "Now Playing" source (bin/modules/mac/mediaremotemodule.py) runs
# the adapter's Perl script with the system /usr/bin/perl, which loads the
# adapter's framework to read the MediaRemote now-playing session. PyInstaller
# ships the staged folder as `mediaremote-adapter/`, so users install nothing.
#
# Output (default vendor/mediaremote-adapter, committed so nobody else needs
# cmake: rerun this only to update the adapter, then commit the folder):
#   MediaRemoteAdapter.dylib       framework binary (x86_64 + arm64), flat file
#   MediaRemoteAdapterTestClient   helper for the adapter's `test` command
#   mediaremote-adapter.pl         entry script (LF line endings)
#   LICENSE                        BSD-3-Clause notice (shipped with the app)
#   VERSION                        tag and commit that were built
#
# The framework binary is shipped as a flat .dylib: PyInstaller treats
# *.framework paths specially and the bundle's symlinks do not survive every
# packaging step. The module recreates FOO.framework/FOO at runtime.
#
# Usage: scripts/build_mediaremote_adapter.sh [OUTPUT_DIR]
# Needs: macOS, Xcode Command Line Tools, cmake, git.

set -euo pipefail

# Pinned release. Bump both together; the commit guards against a moved tag.
ADAPTER_TAG="${MEDIAREMOTE_ADAPTER_TAG:-v0.9.1}"
ADAPTER_COMMIT="${MEDIAREMOTE_ADAPTER_COMMIT:-ca788dc4375c50433e64c7891a8002eda2018a3d}"
ADAPTER_REPO="https://github.com/ungive/mediaremote-adapter.git"
# Oldest macOS the adapter is built for (the SDK default would be the build
# machine's version, which older Macs could not load).
DEPLOYMENT_TARGET="${MEDIAREMOTE_ADAPTER_DEPLOYMENT_TARGET:-12.0}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/vendor/mediaremote-adapter}"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "build_mediaremote_adapter.sh: macOS only" >&2
  exit 1
fi
command -v cmake >/dev/null || { echo "cmake not found (brew install cmake)" >&2; exit 1; }

WORK="$(mktemp -d -t beam-mediaremote)"
trap 'rm -rf "$WORK"' EXIT

echo "Fetching mediaremote-adapter $ADAPTER_TAG"
git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$ADAPTER_TAG" "$ADAPTER_REPO" "$WORK/src"
actual_commit="$(git -C "$WORK/src" rev-parse HEAD)"
if [ "$actual_commit" != "$ADAPTER_COMMIT" ]; then
  echo "mediaremote-adapter $ADAPTER_TAG is $actual_commit, expected $ADAPTER_COMMIT" >&2
  exit 1
fi

echo "Building (macOS >= $DEPLOYMENT_TARGET, x86_64 + arm64)"
cmake -S "$WORK/src" -B "$WORK/build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_DEPLOYMENT_TARGET="$DEPLOYMENT_TARGET" \
  -DCMAKE_OSX_ARCHITECTURES="x86_64;arm64" >/dev/null
cmake --build "$WORK/build" --config Release -j "$(sysctl -n hw.ncpu)"

framework="$WORK/build/MediaRemoteAdapter.framework"
test -e "$framework/MediaRemoteAdapter" || { echo "framework binary missing in $framework" >&2; exit 1; }
test -f "$WORK/build/MediaRemoteAdapterTestClient" || { echo "test client missing" >&2; exit 1; }

rm -rf "$OUT"
mkdir -p "$OUT"
cp -L "$framework/MediaRemoteAdapter" "$OUT/MediaRemoteAdapter.dylib"
cp "$WORK/build/MediaRemoteAdapterTestClient" "$OUT/MediaRemoteAdapterTestClient"
# Strip CR in case the checkout has CRLF endings (fixed upstream in v0.9.1,
# kept as a guard): perl would otherwise fail with "bad interpreter".
tr -d '\r' < "$WORK/src/bin/mediaremote-adapter.pl" > "$OUT/mediaremote-adapter.pl"
license_file="$(ls "$WORK/src" | grep -i -m1 '^LICENSE' || true)"
test -n "$license_file" || { echo "license file missing in the adapter sources" >&2; exit 1; }
cp "$WORK/src/$license_file" "$OUT/LICENSE"
chmod 755 "$OUT/MediaRemoteAdapterTestClient" "$OUT/mediaremote-adapter.pl"
chmod 644 "$OUT/MediaRemoteAdapter.dylib" "$OUT/LICENSE"
printf '%s %s\n' "$ADAPTER_TAG" "$actual_commit" > "$OUT/VERSION"

# Ad-hoc re-sign the flattened binaries: the framework's signature sealed its
# bundle layout. Release signing (Developer ID) re-signs them with the app.
codesign --force --sign - "$OUT/MediaRemoteAdapter.dylib"
codesign --force --sign - "$OUT/MediaRemoteAdapterTestClient"

echo "Architectures:"
lipo -info "$OUT/MediaRemoteAdapter.dylib"
lipo -info "$OUT/MediaRemoteAdapterTestClient"

# Prove the system perl can load the staged framework. The layout the script
# expects (FOO.framework/FOO) is recreated here as the module does at runtime.
check_fw="$WORK/check/MediaRemoteAdapter.framework"
mkdir -p "$check_fw"
ln -s "$OUT/MediaRemoteAdapter.dylib" "$check_fw/MediaRemoteAdapter"
# Whether MediaRemote answers depends on the session (a headless CI runner may
# have no now-playing app), so only a load failure or a hang fails the build.
# `perl -e alarm` bounds the call: macOS has no `timeout` command.
status=0
output="$(/usr/bin/perl -e 'alarm shift; exec @ARGV' 30 \
  /usr/bin/perl "$OUT/mediaremote-adapter.pl" "$check_fw" get --no-artwork 2>&1)" || status=$?
echo "Adapter get (exit $status): ${output:0:300}"
if [ "$status" -eq 142 ]; then
  echo "Staged adapter did not answer within 30 s" >&2
  exit 1
fi
if printf '%s' "$output" | grep -q -E 'Failed to load framework|Framework not found|not found in|Provided path is not'; then
  echo "Staged adapter failed to load" >&2
  exit 1
fi
if [ "$status" -ne 0 ]; then
  echo "warning: adapter get exited with $status (MediaRemote may be unavailable in this session)" >&2
fi
echo "Staged mediaremote-adapter $ADAPTER_TAG in $OUT"
