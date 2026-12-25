#!/usr/bin/env bash
# The licences that PACHA's Python packages may carry, which scripts/check.sh and
# scripts/installer.sh both check with pip-licenses (TC-2).

# Licences that the shipped core may carry, as the locked packages name them: permissive
# licences and the MPL, a weak copyleft that keeps PACHA's Apache licence intact (TC-2). The
# tools may also carry the LGPL and the GPL, since they never ship. pip-licenses compares each
# name whole, because a fragment such as «MIT» also matches «permitted» inside a licence given
# as text. A new name therefore fails until a person adds it here with its reason. MIT-CMU is
# the licence of Pillow, which reads the photos (D-1048): a permissive licence that asks only to
# keep its notice with the code, so it ships beside Apache-2.0 code (TC-2).
SHIPPED_LICENCES=(
  "MIT" "MIT License" "MIT-CMU"
  "BSD-2-Clause" "BSD-3-Clause" "BSD License"
  "Apache-2.0" "Apache Software License" "Apache-2.0 OR BSD-2-Clause"
  "PSF-2.0" "Python Software Foundation License"
  "MPL-2.0" "Mozilla Public License 2.0 (MPL 2.0)"
  # cryptography signs the record files, and cffi comes with it; both licences are permissive
  # and approved by the OSI, as TC-2 asks (D-581).
  "Apache-2.0 OR BSD-3-Clause" "MIT-0"
  # ONNX Runtime runs the models in the worker and brings NumPy and protobuf (C49 of D-1075).
  # protobuf names the BSD-3-Clause licence in words. NumPy joins its BSD-3-Clause licence with
  # those of the code it bundles: 0BSD, MIT, Zlib and CC0, which gives that code to the public
  # domain. Each lets PACHA ship it beside Apache-2.0 code (TC-2).
  "3-Clause BSD License" "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"
  # The training pack ships to computers that train (S5 of D-1061). PyTorch joins Apache-2.0
  # with the licences of the code it bundles: Apache-2.0 with LLVM's exception, BSD, the Boost
  # licence, ISC, MIT and Zlib, each permissive and approved by the OSI. torchvision's metadata
  # says only «BSD», and its licence file holds the BSD-3-Clause text (TC-2).
  "Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib"
  "BSD"
  # frictionless brings typer, and typer brings shellingham, whose metadata names the ISC
  # licence. The ISC licence is permissive and approved by the OSI, so it ships beside
  # Apache-2.0 code (TC-2).
  "ISC License (ISCL)"
  # frictionless also brings chardet, which guesses a table's encoding and whose 7.x series is
  # under the zero-clause BSD licence. That licence is permissive, approved by the OSI and asks
  # for nothing, so it ships beside Apache-2.0 code (TC-2).
  "0BSD"
)

# The LGPL lets a program under any licence ship a library that it loads as a file of its own,
# which a person may replace, as the core ships FFmpeg's libraries (TC-2). A Python package under
# the LGPL would sit inside the core's archive, where nobody can replace it, so the shipped list
# leaves the LGPL out and admits it only for the packages named here. pi-heif reads HEIC photos
# (D-1048): its metadata names the LGPL of libheif and libde265, which it bundles as libraries.
LGPL_PACKAGES=(pi-heif)
LGPL_LICENCE="GNU Lesser General Public License v3 (LGPLv3)"

# text-unidecode comes with python-slugify, which frictionless needs to validate Camtrap DP
# packages (D-1050, QA-7). It offers its code under the Artistic License or the GPL, at the user's
# choice, and its last release dates from 2019. PACHA takes the Artistic License, an OSI-approved
# licence that lets the package ship beside Apache-2.0 code (TC-2; the planner's decision of
# 3 December 2026). pip-licenses reads the three names that the package's metadata gives, so the
# checks admit those names for this package alone.
CHOICE_PACKAGES=(text-unidecode) # Dual-licensed Artistic or GPL; PACHA takes the Artistic License (TC-2).
CHOICE_LICENCES=("Artistic License" "GNU General Public License (GPL)" "GNU General Public License v2 or later (GPLv2+)")

# The two exact GNU names keep out the AGPL, which the fragment «GPL» would admit.
TOOL_LICENCES=("${SHIPPED_LICENCES[@]}" "$LGPL_LICENCE" "LGPL-2.1-or-later" "GPL-2.0-or-later")

# Join names with «;», the separator that pip-licenses reads in --allow-only.
joined() {
  local IFS=';'
  echo "$*"
}

# The metadata of Peewee and of sqlcipher3 names no licence, so pip-licenses reads each as UNKNOWN.
# The checks read the licence file of each package instead and leave both out of the lists.
# Peewee's file holds the MIT text. sqlcipher3 gives PACHA the lock on its local files (D-880), and
# its file holds the zlib licence. Its wheels also carry SQLCipher under the BSD-3-Clause licence,
# as the header of SQLCipher's source says, and OpenSSL under Apache-2.0. The OSI approves all
# four licences, and each lets the package ship beside Apache-2.0 code (TC-2).
UNNAMED_LICENCES=(peewee sqlcipher3)
MIT_TEXT="Permission is hereby granted, free of charge, to any person obtaining a copy"
ZLIB_TEXT="Permission is granted to anyone to use this software for any purpose,"
# The text that the licence file of each package above must hold, in the same order.
UNNAMED_TEXTS=("$MIT_TEXT" "$ZLIB_TEXT")

# PyInstaller and its hooks pack the core. Both have checks of their own in scripts/installer.sh,
# so the check of the build environment leaves them out.
PACKING_TOOLS=(pyinstaller pyinstaller-hooks-contrib)
# The community hooks name both the GPL and the Apache licence. Their licence file puts the
# runtime hooks, the only hooks that the packed core carries, under the Apache licence (TC-2).
HOOKS_LICENCE="Apache Software License"
RUNTIME_HOOKS_APACHE="files are licensed under the Apache-2.0 whose terms are found in the section"

# PyInstaller's bootloader starts the packed core, so it ships inside the installer. PyInstaller's
# metadata names the GPL alone, while its licence file grants the exception below: any program
# may carry the bootloader under its own licence, so PACHA keeps its Apache licence (TC-2).
PYINSTALLER_LICENCE="GNU General Public License v2 (GPLv2)"
BOOTLOADER_EXCEPTION="authors give you unlimited permission to link or embed compiled bootloader"
