#!/usr/bin/env bash
# Install the cargo subcommands that the Rust checks need, at the versions of the test strategy.
#
# scripts/check.sh and scripts/nightly.sh run this script before their checks (D-1119). cargo
# installs a missing or outdated tool once into its own folder, and later runs find it there,
# so only the first run on a computer waits for the build. The option --fuzz adds cargo-fuzz
# and the nightly toolchain that cargo-fuzz needs, which only the nightly run uses.
#
# Usage: bash scripts/install-rust-tools.sh [--fuzz]

set -uo pipefail

# Each tool with the version that the test strategy names and its release date (D-1051):
# cargo-deny 0.20.2 of 9 July 2026 and cargo-mutants 27.1.0 of 2 June 2026.
TOOLS=("cargo-deny@0.20.2" "cargo-mutants@27.1.0")
# cargo-fuzz 0.13.2 of 9 June 2026. libFuzzer's sanitizers need a nightly Rust, and a fixed
# date keeps every night on the same compiler.
FUZZ_TOOL="cargo-fuzz@0.13.2"
FUZZ_TOOLCHAIN="nightly-2026-11-10"

if ! command -v cargo >/dev/null; then
  echo "cargo is missing: install Rust 1.99.1 with rustup first"
  exit 1
fi

if [ "${1:-}" = "--fuzz" ]; then
  TOOLS+=("$FUZZ_TOOL")
  if ! rustup run "$FUZZ_TOOLCHAIN" rustc --version >/dev/null 2>&1; then
    rustup toolchain install "$FUZZ_TOOLCHAIN" --profile minimal || exit 1
  fi
fi

for tool in "${TOOLS[@]}"; do
  name=${tool%@*}
  version=${tool#*@}
  # cargo finds its subcommands in its own folder, which need not be on the PATH.
  if ! cargo "${name#cargo-}" --version 2>/dev/null | grep -qx "$name $version"; then
    echo "installing $tool"
    cargo install --locked --quiet "$tool" || exit 1
  fi
done
