#!/usr/bin/env bash
# Build PACHA's AppImage on Linux and test what it carries: the window, the core and rclone.
#
# The steps follow the order of the parts (D-1050, D-263, C48 of D-1075):
#   1. fetch rclone and FFmpeg's libraries under the LGPL, each pinned by its SHA-256;
#   2. build the core's own environment, without tools or training pack (C49 of D-1075), with
#      PyAV built from its source against that FFmpeg, since PyAV's wheels link GPL encoders;
#   3. pack the core with PyInstaller, then the window and both parts with electron-builder;
#   4. check the licences of what the AppImage carries, test the packed core, and run the
#      smoke journey on the AppImage under xvfb-run.
# The folder build/installer keeps the environment, the parts and PyInstaller's cache between
# runs, so a second run rebuilds only what changed. The nightly run calls this script, and the
# task that builds the three installers on GitHub's machines extends it (D-1104).
#
# Usage: bash scripts/installer.sh [REPORTS]   (the reports go to build/installer/reports)

set -euo pipefail

cd "$(dirname "$0")/.."

# shellcheck source=scripts/lib/window.sh
. scripts/lib/window.sh
# shellcheck source=scripts/lib/licences.sh
. scripts/lib/licences.sh

if [ "$(uname -s)" != Linux ]; then
  echo "This script builds the AppImage on Linux; Windows and macOS build on GitHub (D-1104)."
  exit 1
fi

BUILD=build/installer
PARTS=$BUILD/parts
VENV=$BUILD/venv
DIST=$BUILD/dist
REPORTS=$(realpath -m "${1:-$BUILD/reports}")
rm -rf "$REPORTS" "$DIST"
mkdir -p "$REPORTS"

uv sync --frozen --quiet
run() {
  uv run --no-sync "$@"
}

run python -m tools.installer_parts rclone "$PARTS"
FFMPEG=$(realpath "$(run python -m tools.installer_parts ffmpeg "$PARTS")")
# PyAV's build reads FFmpeg's headers through pkg-config, and every later step loads FFmpeg's
# libraries from the same folder, which PyInstaller then copies into the core.
export PKG_CONFIG_PATH="$FFMPEG/lib/pkgconfig"
export LD_LIBRARY_PATH="$FFMPEG/lib"

# uv checks every package against the lock file, PyAV's source archive included.
UV_PROJECT_ENVIRONMENT=$VENV uv sync --frozen --quiet --no-default-groups --group installer \
  --no-binary-package av --reinstall-package av
"$VENV/bin/pyinstaller" --noconfirm --log-level WARN --distpath "$BUILD" \
  --workpath "$BUILD/pyinstaller" installer/core.spec

# Prints one file of a package's metadata in the build environment, such as its licence file.
licence_file() {
  "$VENV/bin/python" -c 'import importlib.metadata as m, sys
print(m.distribution(sys.argv[1]).read_text(sys.argv[2]) or "")' "$@"
}
# Fails unless that file holds a text. The search runs inside Python, because «grep -q» stops
# reading at its first match, and a long licence file then breaks the pipe under pipefail.
licence_holds() {
  "$VENV/bin/python" -c 'import importlib.metadata as m, sys
sys.exit(sys.argv[3] not in (m.distribution(sys.argv[1]).read_text(sys.argv[2]) or ""))' "$@"
}
# The LGPL asks that the licences of libheif and libde265, which pi-heif bundles, travel with
# them, so electron-builder copies pi-heif's licence files beside FFmpeg's (TC-2).
HEIF_LICENCES=$BUILD/licences/pi-heif
rm -rf "$BUILD/licences"
mkdir -p "$HEIF_LICENCES"
licence_file pi-heif licenses/LICENSE.txt >"$HEIF_LICENCES/LICENSE.txt"
licence_file pi-heif licenses/LICENSES_bundled.txt >"$HEIF_LICENCES/LICENSES_bundled.txt"

# electron-builder needs an icon of at least 512 px for every system; the mark has 176 px.
"$VENV/bin/python" -c 'import sys; from PIL import Image
Image.open(sys.argv[1]).resize((512, 512), Image.Resampling.LANCZOS).save(sys.argv[2])' \
  window/src/renderer/assets/pacha-mark.png "$BUILD/icon.png"

window_install
(
  cd "$WINDOW" &&
    npx --no-install electron-vite build &&
    npx --no-install electron-builder --linux --publish never
)
APPIMAGE=$(realpath "$DIST"/PACHA-*.AppImage)
UNPACKED=$(realpath "$DIST/linux-unpacked")

# PyInstaller packs whatever the build environment holds and the core imports, so every package
# of that environment passes a check, setuptools too, which pip-licenses hides without
# --with-system. Peewee, the packages under the LGPL and the packing tools have checks of their
# own below. Peewee names no licence in its metadata, so its licence file must hold MIT.
run pip-licenses --python "$VENV/bin/python" --from=mixed --with-system \
  --allow-only="$(joined "${SHIPPED_LICENCES[@]}")" \
  --ignore-packages "${UNNAMED_LICENCES[@]}" "${LGPL_PACKAGES[@]}" "${PACKING_TOOLS[@]}"
licence_holds peewee licenses/LICENSE "$MIT_TEXT"
# pi-heif may carry the LGPL because each library that it bundles is under the LGPL, as its own
# notice lists them; a bundled library under the GPL, such as x265, fails here.
run pip-licenses --python "$VENV/bin/python" --from=mixed --allow-only="$LGPL_LICENCE" \
  --packages "${LGPL_PACKAGES[@]}"
[ "$(grep '^License:' "$HEIF_LICENCES/LICENSES_bundled.txt" | sort -u)" = "License: LGPLv3" ]
# PyInstaller's bootloader starts the packed core. PyInstaller's metadata names only the GPL,
# and its licence file adds the exception that lets any program carry the bootloader.
run pip-licenses --python "$VENV/bin/python" --from=mixed --allow-only="$PYINSTALLER_LICENCE" \
  --packages pyinstaller
licence_holds pyinstaller licenses/COPYING.txt "$BOOTLOADER_EXCEPTION"
run pip-licenses --python "$VENV/bin/python" --from=mixed --allow-only="$HOOKS_LICENCE" \
  --packages pyinstaller-hooks-contrib
licence_holds pyinstaller-hooks-contrib licenses/LICENSE "$RUNTIME_HOOKS_APACHE"
# The npm packages inside the AppImage's archive, which electron-builder took from the window's
# production packages.
npx --prefix "$WINDOW" --no-install asar extract "$UNPACKED/resources/app.asar" "$REPORTS/app"
(
  IFS=';'
  cd "$WINDOW" &&
    npx --no-install license-checker-rseidelsohn --start "$REPORTS/app" --production \
      --excludePrivatePackages --onlyAllow "${WINDOW_SHIPPED_LICENCES[*]}" --summary
)

# The tests of the packed core run on the copy inside the AppImage's folder, and the journey
# runs the AppImage itself. Without FUSE, as in the node's container, the AppImage unpacks
# itself into a temporary folder and runs from there.
PACHA_PACKED_CORE="$UNPACKED/resources/core/pacha-core" run pytest -m installer -p no:cacheprovider \
  -p no:randomly tests/integration/installer
(
  cd "$WINDOW" &&
    PACHA_INSTALLED_APP="$APPIMAGE" PACHA_E2E_OUTPUT="$REPORTS/journeys" \
      xvfb-run -a -s "-screen 0 1920x1080x24" \
      npx --no-install playwright test e2e/installed-app.spec.ts
)
echo "The AppImage passed: $APPIMAGE"
