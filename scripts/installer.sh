#!/usr/bin/env bash
# Build PACHA's installer for the system that runs this script, and test what it carries: the
# window, the core and rclone.
#
# Each system builds its own installer, because the packed core runs only on the system and the
# processor that built it (D-1104): an AppImage on Linux (C48 of D-1075), an installer for the
# person alone on Windows (C46) and a disk image for Apple silicon on macOS (C47). The
# steps follow the order of the parts (D-1050, D-263):
#   1. fetch rclone and FFmpeg's libraries under the LGPL, each pinned by its SHA-256; on macOS,
#      where no one publishes those libraries, build them from FFmpeg's pinned source;
#   2. build the core's own environment, without tools or training pack (C49 of D-1075), with
#      PyAV built from its source against that FFmpeg, since PyAV's wheels link GPL encoders;
#   3. pack the core with PyInstaller, then the window, the core and rclone with
#      electron-builder;
#   4. check the licences of what the installer carries, install it into a folder of its own,
#      test the packed core there, and run the smoke journey on the installed PACHA;
#   5. build two more installers, versions 0.1.0 and 0.1.1, with a throwaway release key, and
#      update the first to the second at its next start, as a person's PACHA does (D-592). The
#      shipped installer carries the repository's public half and never this key.
# The folder build/installer keeps the environment, the parts and PyInstaller's cache between
# runs, so a second run rebuilds only what changed. The nightly run calls this script on the node,
# and a version tag calls it on GitHub's machines through .github/workflows/installers.yml.
#
# Usage: bash scripts/installer.sh [REPORTS]   (the reports go to build/installer/reports)
# PACHA_VERSION, when set, gives the installer its version, as a version tag names it.

set -euo pipefail

cd "$(dirname "$0")/.."

# shellcheck source=scripts/lib/window.sh
. scripts/lib/window.sh
# shellcheck source=scripts/lib/licences.sh
. scripts/lib/licences.sh

# The names follow electron-builder's options --linux, --win and --mac.
case "$(uname -s)" in
  Linux) SYSTEM=linux ;;
  MINGW* | MSYS*) SYSTEM=win ;;
  Darwin) SYSTEM=mac ;;
  *)
    echo "PACHA builds no installer on $(uname -s) (D-1104)."
    exit 1
    ;;
esac

# Makes a folder and prints its absolute path. macOS's realpath lacks the option -m.
folder() {
  mkdir -p "$1"
  (cd "$1" && pwd)
}
# Prints a path as Windows programs read it, with a drive letter, since Python and Node take the
# paths of their environment variables as they are; other systems keep the path.
native() {
  if [ "$SYSTEM" = win ]; then
    cygpath -m "$1"
  else
    printf '%s\n' "$1"
  fi
}
# Prints the one file that a pattern names, or fails when the build left none or several.
only_one() {
  if [ "$#" -ne 1 ] || [ ! -e "$1" ]; then
    echo "expected one file, found: $*" >&2
    return 1
  fi
  printf '%s\n' "$1"
}

# Absolute paths, since the window's steps run from its own folder.
BUILD=$(folder build/installer)
PARTS=$BUILD/parts
VENV=$BUILD/venv
DIST=$BUILD/dist
rm -rf "${1:-$BUILD/reports}" "$DIST" "$BUILD/installed"
REPORTS=$(folder "${1:-$BUILD/reports}")
INSTALLED=$(folder "$BUILD/installed")
if [ "$SYSTEM" = win ]; then
  PYTHON=$VENV/Scripts/python.exe
  PYINSTALLER=$VENV/Scripts/pyinstaller.exe
else
  PYTHON=$VENV/bin/python
  PYINSTALLER=$VENV/bin/pyinstaller
fi
# ONNX Runtime's wheel for Apple silicon needs macOS 14, so whatever this script compiles on
# macOS targets macOS 14 too; without it, the core would need the macOS of the machine that
# built it.
if [ "$SYSTEM" = mac ]; then
  export MACOSX_DEPLOYMENT_TARGET=14.0
fi

# The tools need the development packages but not the training pack, which only slows a fresh
# machine down. --inexact keeps the training pack where an environment already holds it.
uv sync --frozen --quiet --inexact --no-group training
run() {
  uv run --no-sync "$@"
}

# FFmpeg's libraries for macOS, built from the pinned source as the FFmpeg-Builds project builds
# them for Linux and Windows: under the LGPL, version 3, with no GPL code and no non-free code.
# The one outside library is macOS's own zlib, so nothing from the machine's installed packages
# enters the core (TC-2). The build keeps no debug symbols. Its stamp holds the source's digest,
# the options and the target, so a second run with all three unchanged builds nothing.
FFMPEG_OPTIONS=(
  --enable-version3 --enable-shared --disable-static --disable-programs --disable-doc
  --disable-debug --disable-autodetect --enable-zlib
)
build_ffmpeg() {
  run python -m tools.installer_parts ffmpeg-source "$PARTS" >/dev/null
  local source wanted stamp=$PARTS/ffmpeg/.pacha-build
  source=$(folder "$PARTS/ffmpeg-source")
  wanted="$(cat "$source/.pacha-sha256") ${FFMPEG_OPTIONS[*]} macOS $MACOSX_DEPLOYMENT_TARGET"
  if [ -f "$stamp" ] && [ "$(cat "$stamp")" = "$wanted" ]; then
    return
  fi
  rm -rf "$PARTS/ffmpeg" "$PARTS/ffmpeg-build"
  local prefix
  prefix=$(folder "$PARTS/ffmpeg")
  (
    cd "$(folder "$PARTS/ffmpeg-build")" &&
      "$source/configure" --prefix="$prefix" "${FFMPEG_OPTIONS[@]}" &&
      make -j "$(sysctl -n hw.ncpu)" &&
      make install
  )
  rm -rf "$PARTS/ffmpeg-build"
  # The LGPL, version 3, completes the GPL, version 3, so both texts travel with the libraries.
  cat "$source/COPYING.LGPLv3" "$source/COPYING.GPLv3" >"$prefix/LICENSE.txt"
  echo "$wanted" >"$stamp"
}

run python -m tools.installer_parts rclone "$PARTS" >/dev/null
if [ "$SYSTEM" = mac ]; then
  build_ffmpeg
else
  run python -m tools.installer_parts ffmpeg "$PARTS" >/dev/null
fi
FFMPEG=$(folder "$PARTS/ffmpeg")
# PyAV's build reads FFmpeg's headers through pkg-config on Linux and macOS, and through MSVC's
# variables INCLUDE and LIB on Windows. Every later step loads FFmpeg's libraries from the same
# folder, which PyInstaller then copies into the core. On macOS, each library records its full
# path, so PyAV finds it without a variable.
export PKG_CONFIG_PATH="$FFMPEG/lib/pkgconfig"
case $SYSTEM in
  linux) export LD_LIBRARY_PATH="$FFMPEG/lib" ;;
  win)
    INCLUDE="$(cygpath -w "$FFMPEG/include");${INCLUDE:-}"
    LIB="$(cygpath -w "$FFMPEG/lib");${LIB:-}"
    export INCLUDE LIB PATH="$FFMPEG/bin:$PATH"
    ;;
  mac) ;;
esac

# uv checks every package against the lock file, PyAV's source archive included.
UV_PROJECT_ENVIRONMENT=$(native "$VENV") uv sync --frozen --quiet --no-default-groups --group installer \
  --no-binary-package av --reinstall-package av
if [ "$SYSTEM" = win ]; then
  # Python on Windows looks for the libraries of an extension only in the folders that it names
  # itself, so the build environment names FFmpeg's folder at its start. PyAV then loads for the
  # checks below and for PyInstaller, which imports PyAV while it packs the core.
  printf 'import os; os.add_dll_directory(%s)\n' "'$(cygpath -m "$FFMPEG/bin")'" \
    >"$VENV/Lib/site-packages/pacha-ffmpeg.pth"
fi
# Each FFmpeg library names its own licence, so no system's core loads FFmpeg built under the GPL.
"$PYTHON" -c 'import sys, av._core as core
outside = {name: meta["license"] for name, meta in core.library_meta.items()
           if not meta["license"].startswith("LGPL")}
sys.exit(f"FFmpeg libraries outside the LGPL: {outside}" if outside else 0)'
"$PYINSTALLER" --noconfirm --log-level WARN --distpath "$BUILD" \
  --workpath "$BUILD/pyinstaller" installer/core.spec

# Prints one file of a package's metadata in the build environment, such as its licence file.
licence_file() {
  "$PYTHON" -c 'import importlib.metadata as m, sys
print(m.distribution(sys.argv[1]).read_text(sys.argv[2]) or "")' "$@"
}
# Fails unless that file holds a text. The search runs inside Python, because «grep -q» stops
# reading at its first match, and a long licence file then breaks the pipe under pipefail.
licence_holds() {
  "$PYTHON" -c 'import importlib.metadata as m, sys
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
"$PYTHON" -c 'import sys; from PIL import Image
Image.open(sys.argv[1]).resize((512, 512), Image.Resampling.LANCZOS).save(sys.argv[2])' \
  window/src/renderer/assets/pacha-mark.png "$BUILD/icon.png"

# The installer carries the release key's public half beside the window, which hands it to the
# core. A build chooses its half in PACHA_RELEASE_PUBLIC_HALF, or takes the one that the
# repository names. While the repository's half is empty, a build without the variable makes
# the core refuse every version (C50 of D-1075).
RELEASE_KEY=$(folder "$BUILD/release")
if [ -n "${PACHA_RELEASE_PUBLIC_HALF:-}" ]; then
  printf '%s' "$PACHA_RELEASE_PUBLIC_HALF" >"$RELEASE_KEY/public-half.txt"
else
  run python -c 'from pacha.desktop_shell.release_key import PUBLIC_HALF; print(PUBLIC_HALF, end="")' \
    >"$RELEASE_KEY/public-half.txt"
fi

BUILDER_OPTIONS=("--$SYSTEM" --publish never)
if [ -n "${PACHA_VERSION:-}" ]; then
  BUILDER_OPTIONS+=("-c.extraMetadata.version=$PACHA_VERSION")
fi
# The installer's name must carry the version that the build was given: the tag's, or the
# window's own on the node. An installer that lost the tag's version then fails the steps below
# instead of shipping as 0.0.0.
VERSION=${PACHA_VERSION:-$(node -p 'require("./window/package.json").version')}
window_install
(
  cd "$WINDOW" &&
    npx --no-install electron-vite build &&
    npx --no-install electron-builder "${BUILDER_OPTIONS[@]}"
)

# Install what a person downloads, and test the installed copy. The core's tests read the
# resources folder, which holds the core, rclone and the licences.
case $SYSTEM in
  linux)
    # An AppImage runs where it lies, without an install (C48 of D-1075). Its folder beside it
    # holds the same files that the AppImage carries.
    INSTALLER=$(only_one "$DIST"/PACHA-"$VERSION"-*.AppImage)
    APP=$INSTALLER
    RESOURCES=$DIST/linux-unpacked/resources
    ;;
  win)
    # /S installs without questions, for the person alone (C46 of D-1075), into the folder that
    # /D names; NSIS reads /D only as the last option and without quotes. MSYS2_ARG_CONV_EXCL
    # keeps Git Bash from turning «/S» into a drive's path.
    INSTALLER=$(only_one "$DIST"/PACHA-"$VERSION"-*.exe)
    MSYS2_ARG_CONV_EXCL='*' "$INSTALLER" /S "/D=$(cygpath -w "$INSTALLED")"
    APP=$INSTALLED/PACHA.exe
    RESOURCES=$INSTALLED/resources
    ;;
  mac)
    # A person opens the disk image and drags PACHA.app out of it; the script copies it out.
    INSTALLER=$(only_one "$DIST"/PACHA-"$VERSION"-*.dmg)
    MOUNT=$(mktemp -d)
    hdiutil attach -nobrowse -readonly -mountpoint "$MOUNT" "$INSTALLER" >/dev/null
    cp -R "$MOUNT/PACHA.app" "$INSTALLED/"
    hdiutil detach "$MOUNT" >/dev/null
    # The core needs the macOS it was compiled for, so macOS itself must refuse to open PACHA on
    # an older system; the disk image states that system, as electron-builder.yml sets it.
    MINIMUM=$(/usr/libexec/PlistBuddy -c 'Print :LSMinimumSystemVersion' \
      "$INSTALLED/PACHA.app/Contents/Info.plist")
    if [ "$MINIMUM" != "$MACOSX_DEPLOYMENT_TARGET" ]; then
      echo "PACHA.app opens on macOS $MINIMUM, but its core needs $MACOSX_DEPLOYMENT_TARGET." >&2
      exit 1
    fi
    APP=$INSTALLED/PACHA.app/Contents/MacOS/PACHA
    RESOURCES=$INSTALLED/PACHA.app/Contents/Resources
    ;;
esac
only_one "$APP" >/dev/null
CORE=$RESOURCES/core/pacha-core
if [ "$SYSTEM" = win ]; then
  CORE=$CORE.exe
fi

# PyInstaller packs whatever the build environment holds and the core imports, so every package
# of that environment passes a check, setuptools too, which pip-licenses hides without
# --with-system. Peewee, the packages under the LGPL and the packing tools have checks of their
# own below. A package that names no licence in its metadata must hold the expected text in its
# licence file.
run pip-licenses --python "$(native "$PYTHON")" --from=mixed --with-system \
  --allow-only="$(joined "${SHIPPED_LICENCES[@]}")" \
  --ignore-packages "${UNNAMED_LICENCES[@]}" "${LGPL_PACKAGES[@]}" "${CHOICE_PACKAGES[@]}" \
  "${PACKING_TOOLS[@]}"
for index in "${!UNNAMED_LICENCES[@]}"; do
  licence_holds "${UNNAMED_LICENCES[$index]}" licenses/LICENSE "${UNNAMED_TEXTS[$index]}"
done
# pi-heif may carry the LGPL because each library that it bundles is under the LGPL, as its own
# notice lists them; a bundled library under the GPL, such as x265, fails here.
run pip-licenses --python "$(native "$PYTHON")" --from=mixed --allow-only="$LGPL_LICENCE" \
  --packages "${LGPL_PACKAGES[@]}"
[ "$(grep '^License:' "$HEIF_LICENCES/LICENSES_bundled.txt" | sort -u)" = "License: LGPLv3" ]
# text-unidecode offers the Artistic License or the GPL, and PACHA takes the Artistic License, so
# only its own three names pass here (TC-2; the planner's decision of 3 December 2026).
run pip-licenses --python "$(native "$PYTHON")" --from=mixed \
  --allow-only="$(joined "${CHOICE_LICENCES[@]}")" --packages "${CHOICE_PACKAGES[@]}"
# PyInstaller's bootloader starts the packed core. PyInstaller's metadata names only the GPL,
# and its licence file adds the exception that lets any program carry the bootloader.
run pip-licenses --python "$(native "$PYTHON")" --from=mixed \
  --allow-only="$PYINSTALLER_LICENCE" --packages pyinstaller
licence_holds pyinstaller licenses/COPYING.txt "$BOOTLOADER_EXCEPTION"
run pip-licenses --python "$(native "$PYTHON")" --from=mixed --allow-only="$HOOKS_LICENCE" \
  --packages pyinstaller-hooks-contrib
licence_holds pyinstaller-hooks-contrib licenses/LICENSE "$RUNTIME_HOOKS_APACHE"
# The npm packages inside the installed archive, which electron-builder took from the window's
# production packages.
npx --prefix "$WINDOW" --no-install asar extract "$(native "$RESOURCES/app.asar")" \
  "$(native "$REPORTS/app")"
(
  IFS=';'
  cd "$WINDOW" &&
    npx --no-install license-checker-rseidelsohn --start "$(native "$REPORTS/app")" \
      --production --excludePrivatePackages --onlyAllow "${WINDOW_SHIPPED_LICENCES[*]}" --summary
)

# The journey needs a screen. Linux machines without one, such as the node, lend it a virtual one,
# and the machines of Windows and macOS have their own. Without FUSE, as in the node's container,
# the AppImage unpacks itself into a temporary folder and runs from there.
SCREEN=()
if [ "$SYSTEM" = linux ]; then
  SCREEN=(xvfb-run -a -s "-screen 0 1920x1080x24")
fi
# Every start of the core asks the system's secure store for the key of its files (D-880), and a
# build machine may have no such store. keyring reads the name of another store from a file of its
# own, which also names the folder that holds it, so the packed core takes the tests' store and
# carries no code of the tests. The script never touches a file that a person wrote there.
KEYRING_CONFIG=$(run python -c \
  'from keyring.util.platform_ import config_root; print(config_root().as_posix())')/keyringrc.cfg
if [ -e "$KEYRING_CONFIG" ]; then
  echo "$KEYRING_CONFIG exists, and the installer's tests need their own; move yours away." >&2
  exit 1
fi
trap 'rm -f "$KEYRING_CONFIG"' EXIT
mkdir -p "$(dirname "$KEYRING_CONFIG")"
cat >"$KEYRING_CONFIG" <<CONFIG
[backend]
default-keyring=tests.support.file_keyring.FileKeyring
keyring-path=$(native "$PWD")
CONFIG
PACHA_PACKED_CORE=$(native "$CORE") run pytest -m installer -p no:cacheprovider -p no:randomly \
  tests/integration/installer
(
  cd "$WINDOW" &&
    PACHA_INSTALLED_APP=$(native "$APP") PACHA_E2E_OUTPUT=$(native "$REPORTS/journeys") \
      ${SCREEN[@]+"${SCREEN[@]}"} npx --no-install playwright test e2e/installed-app.spec.ts
)

# The update test installs version 0.1.1 over version 0.1.0 with the real window, core and release
# check. Both test installers carry a throwaway public half in place of the repository's, and the
# window's build output serves them both, so electron-builder alone runs again (D-592). The half
# that the installer ships goes back into its file when the script ends, whether the test passes
# or fails, so a later electron-builder run on this machine never packs the throwaway half.
UPDATE=$(folder "$BUILD/update-test")
rm -rf "$UPDATE"
UPDATE=$(folder "$UPDATE")
run python -m tools.update_test_key "$(native "$UPDATE")"
cp "$RELEASE_KEY/public-half.txt" "$UPDATE/shipped-public-half.txt"
cp "$UPDATE/public-half.txt" "$RELEASE_KEY/public-half.txt"
trap 'rm -f "$KEYRING_CONFIG"
  cp "$UPDATE/shipped-public-half.txt" "$RELEASE_KEY/public-half.txt"' EXIT
case $SYSTEM in
  linux) EXTENSION=AppImage ;;
  win) EXTENSION=exe ;;
  mac) EXTENSION=dmg ;;
esac
for UPDATE_VERSION in 0.1.0 0.1.1; do
  (
    cd "$WINDOW" &&
      npx --no-install electron-builder "--$SYSTEM" --publish never \
        "-c.extraMetadata.version=$UPDATE_VERSION" \
        "-c.directories.output=$(native "$UPDATE/dist-$UPDATE_VERSION")"
  )
done
(
  PACHA_UPDATE_SYSTEM=$SYSTEM \
    PACHA_UPDATE_FROM=$(native "$(only_one "$UPDATE"/dist-0.1.0/PACHA-0.1.0-*."$EXTENSION")") \
    PACHA_UPDATE_TO=$(native "$(only_one "$UPDATE"/dist-0.1.1/PACHA-0.1.1-*."$EXTENSION")") \
    PACHA_UPDATE_SEED=$(native "$UPDATE/seed.hex") \
    ${SCREEN[@]+"${SCREEN[@]}"} \
    uv run --no-sync pytest -m installer -p no:cacheprovider -p no:randomly \
    tests/integration/installer/test_update.py
)
echo "The installer passed: $INSTALLER"
