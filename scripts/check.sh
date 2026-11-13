#!/usr/bin/env bash
# Run the pull-request checks of the test strategy in parallel and print a short summary.
#
# The checks cover the Python core, the Rust loops and the Electron window, whose checks live
# in scripts/lib/window.sh.
#
# The program on the node runs this script on every pull request, and every agent runs it
# before opening one (D-1119, D-1103). PACHA_CHECK_JOBS sets the number of test workers, six
# by default, as the strategy gives one check run six cores. Each check writes its log under
# build/checks/, and the script exits 1 when any check fails or writes no status. The Rust
# checks need cargo; scripts/install-rust-tools.sh adds the cargo subcommands they use. Later
# tasks add their tools as new checks here.
#
# Usage: PACHA_CHECK_JOBS=6 bash scripts/check.sh

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

# shellcheck source=scripts/lib/window.sh
. scripts/lib/window.sh

JOBS="${PACHA_CHECK_JOBS:-6}"
OUT=build/checks
CHECKS=()
# Allure Report 3.33.0, released on 5 November 2026, gathers each run into one page (D-1047).
ALLURE_VERSION=3.33.0

rm -rf "$OUT"
mkdir -p "$OUT"

# Licences that the shipped core may carry, as the locked packages name them: permissive
# licences and the MPL, a weak copyleft that keeps PACHA's Apache licence intact (TC-2). The
# tools may also carry the LGPL and the GPL, since they never ship. pip-licenses compares each
# name whole, because a fragment such as «MIT» also matches «permitted» inside a licence given
# as text. A new name therefore fails until a person adds it here with its reason.
SHIPPED_LICENCES=(
  "MIT" "MIT License"
  "BSD-2-Clause" "BSD-3-Clause" "BSD License"
  "Apache-2.0" "Apache Software License" "Apache-2.0 OR BSD-2-Clause"
  "PSF-2.0" "Python Software Foundation License"
  "MPL-2.0" "Mozilla Public License 2.0 (MPL 2.0)"
)
# The two exact GNU names keep out the AGPL, which the fragment «GPL» would admit.
TOOL_LICENCES=("${SHIPPED_LICENCES[@]}" "LGPL-2.1-or-later" "GPL-2.0-or-later")

# Join names with «;», the separator that pip-licenses reads in --allow-only.
joined() {
  local IFS=';'
  echo "$*"
}

# Run one check in the background; its log and its status land in build/checks/.
start() {
  local name=$1
  shift
  CHECKS+=("$name")
  (
    local began=$SECONDS
    if "$@" >"$OUT/$name.log" 2>&1; then
      echo "passed $((SECONDS - began))" >"$OUT/$name.status"
    else
      echo "failed $((SECONDS - began))" >"$OUT/$name.status"
    fi
  ) &
}

# The checks import the locked versions only, so every computer runs the same tools. The sync
# also builds the Rust loops into the core's environment with maturin (ADR-0010, D-1046).
if ! uv sync --frozen --quiet >"$OUT/install.log" 2>&1; then
  echo "uv sync failed; see $OUT/install.log"
  exit 1
fi
if ! window_install >>"$OUT/install.log" 2>&1; then
  echo "The window's install failed; see $OUT/install.log"
  exit 1
fi

# The Rust checks start in parallel, so their cargo subcommands must exist before any starts.
if ! bash scripts/install-rust-tools.sh >"$OUT/rust-tools.log" 2>&1; then
  echo "the Rust tools failed to install; see $OUT/rust-tools.log"
  exit 1
fi

run() {
  uv run --no-sync "$@"
}

check_pylint() {
  run pylint src tools || return 1
  # A test's name states its behaviour, and pytest hands each fixture in under its own
  # name, so these two messages would only repeat what the test already says.
  PYTHONPATH=. run pylint --disable=missing-function-docstring,redefined-outer-name tests
}

check_tests() {
  # No retries: a red check means a real failure or a flaky test, never a pass by luck.
  # Tests of outside services and of the organisation's real files run only at night, even
  # when PACHA_PRIVATE_DATA is set, because the strategy keeps both out of these checks (D-1119).
  # The benchmarks run alone after the other checks, so this run skips them.
  run pytest -n "$JOBS" --dist worksteal -m "not network and not private_data" --benchmark-skip \
    -p no:cacheprovider \
    --cov --cov-branch --cov-report=term --cov-report="json:$OUT/coverage.json" \
    --alluredir="$OUT/allure-results" || return 1
  run python -m tools.coverage_floors "$OUT/coverage.json" | tee "$OUT/coverage-floors.txt"
}

check_audit() {
  # The Rust loops come from this repository, so they have no hash to require; cargo-deny
  # audits their crates instead.
  uv export --frozen --all-groups --format requirements-txt --no-emit-project --no-emit-local \
    --quiet -o "$OUT/requirements.txt" || return 1
  run pip-audit -r "$OUT/requirements.txt" --disable-pip --require-hashes \
    --progress-spinner off
}

check_licences() {
  local shipped
  shipped=$(uv export --frozen --no-default-groups --format requirements-txt \
    --no-emit-project --no-hashes --quiet | sed -n 's/^\([A-Za-z0-9._-]*\)==.*/\1/p')
  # shellcheck disable=SC2086 # the list must split into one argument per package.
  run pip-licenses --from=mixed --allow-only="$(joined "${SHIPPED_LICENCES[@]}")" \
    --packages $shipped || return 1
  run pip-licenses --from=mixed --allow-only="$(joined "${TOOL_LICENCES[@]}")"
}

# The repository's README stays out: it centres the logo with HTML, which markdownlint
# refuses, and C31 of D-1070 asks CI to check the pages of docs/.
check_markdown() {
  npx --no-install markdownlint-cli2 "docs/**/*.md" "src/**/*.md" "tests/**/*.md" "rust/*.md" \
    "window/**/*.md" "#window/node_modules"
}

RUST=rust/Cargo.toml
FUZZ=rust/fuzz/Cargo.toml

check_rust_format() {
  cargo fmt --manifest-path "$RUST" --check || return 1
  cargo fmt --manifest-path "$FUZZ" --check
}

# clippy reads the crate twice: with the Python binding, as maturin builds it, and without,
# as cargo test builds it. The fuzz targets compile on the stable toolchain too.
check_clippy() {
  cargo clippy --manifest-path "$RUST" --all-targets --all-features -- -D warnings || return 1
  cargo clippy --manifest-path "$RUST" --all-targets -- -D warnings || return 1
  cargo clippy --manifest-path "$FUZZ" --all-targets -- -D warnings
}

# proptest draws 256 cases per property here and 4,096 in the nightly run (D-1119).
check_cargo_test() {
  PROPTEST_CASES=256 cargo test --manifest-path "$RUST" -- --test-threads=4
}

# cargo-mutants tests only the lines of rust/src that this branch changed since main,
# committed or not; the nightly run tests the whole crate (D-1119). A file that git does not
# track yet enters the diff whole. Any missed mutant fails the check.
check_rust_mutants() {
  local base
  local diff="$OUT/rust-src.diff"
  if ! base=$(git merge-base HEAD origin/main 2>/dev/null ||
    git merge-base HEAD main 2>/dev/null); then
    echo "no main branch to compare with, so every mutant of the crate runs"
    run_cargo_mutants
    return
  fi
  (
    cd rust || exit 1
    git diff --relative "$base" -- src
    git ls-files --others --exclude-standard -- src | while read -r file; do
      git diff --no-index -- /dev/null "$file"
    done
  ) >"$diff"
  if [ ! -s "$diff" ]; then
    echo "rust/src is unchanged since main, so no mutant runs"
    return 0
  fi
  run_cargo_mutants --in-diff "$diff"
}

# A mutant that makes a test hang counts as caught (D-1119). cargo-mutants exits with 3 for
# such a mutant and with 2 for a missed one, and reports 3 when both occur. Status 3 therefore
# passes only when the list of missed mutants exists and is empty; any other status but 0
# fails.
run_cargo_mutants() {
  local status=0
  local missed="$OUT/mutants.out/missed.txt"
  cargo mutants --dir rust -j 2 --output "$OUT" "$@" || status=$?
  if [ "$status" -eq 3 ] && [ -f "$missed" ] && [ ! -s "$missed" ]; then
    echo "a mutant made a test hang, which counts as caught, and no mutant was missed"
    return 0
  fi
  return "$status"
}

# stubtest imports the built module and compares each function with the stub that mypy reads.
check_stubtest() {
  run python -m mypy.stubtest pacha_loops --allowlist rust/stubtest-allowlist.txt
}

start ruff-lint run ruff check .
start ruff-format run ruff format --check .
start mypy run mypy
start pylint check_pylint
start bandit run bandit -q -c pyproject.toml -r src tools
start import-linter run lint-imports
start tests check_tests
start pip-audit check_audit
start pip-licenses check_licences
start markdownlint check_markdown
start actionlint run actionlint
start rust-format check_rust_format
start clippy check_clippy
start cargo-test check_cargo_test
start cargo-deny cargo deny --manifest-path "$RUST" check
start cargo-mutants check_rust_mutants
start stubtest check_stubtest
start window-types window_types
start window-eslint window_lint
start window-prettier window_format
start window-generated window_generated
start window-tests window_tests "$OUT"
start storybook window_storybook "$OUT"
start journeys window_journeys "$OUT" 0
start npm-audit window_audit
start npm-licences window_licences
wait

# The benchmarks run alone and pinned to four cores, because pytest-benchmark switches
# itself off under pytest-xdist and other work would distort its timings (D-1119). The pin
# takes the last four cores that this process may use, and the script pins only where
# taskset exists and the process may use at least 16 cores, as on the node.
check_benchmarks() {
  local pin=()
  local cores
  cores=$(run python -c 'import os; print(",".join(map(str, sorted(os.sched_getaffinity(0))[-4:])))')
  if command -v taskset >/dev/null && [ "$(nproc)" -ge 16 ]; then
    pin=(taskset -c "$cores")
  fi
  "${pin[@]}" uv run --no-sync pytest -p no:xdist -p no:cacheprovider \
    -m "not network and not private_data" --benchmark-only -q
}
start benchmarks check_benchmarks
wait

# The page helps a reader and gates nothing, so a failure to make it changes no verdict.
if npx --yes "allure@$ALLURE_VERSION" generate "$OUT/allure-results" \
  --output "$OUT/allure-report" >"$OUT/report.log" 2>&1; then
  REPORT="Allure report: $OUT/allure-report/index.html"
else
  REPORT="No Allure report; see $OUT/report.log"
fi

# Each check's status starts as «missing», so a check that died before it wrote its status
# file fails the run; read would otherwise keep the verdict of the check before.
failed=0
echo
echo "PACHA checks, $JOBS test workers:"
for name in "${CHECKS[@]}"; do
  status=missing
  seconds=-
  read -r status seconds <"$OUT/$name.status"
  printf '  %-16s %-7s %4ss\n' "$name" "$status" "$seconds"
  if [ "$status" != passed ]; then
    failed=1
  fi
done

if [ "$failed" -ne 0 ]; then
  for name in "${CHECKS[@]}"; do
    status=missing
    # The summary above already reported a missing status file, so this read stays quiet.
    read -r status _ 2>/dev/null <"$OUT/$name.status"
    if [ "$status" != passed ]; then
      echo
      echo "--- $name: last 40 lines of $OUT/$name.log"
      tail -n 40 "$OUT/$name.log"
    fi
  done
  echo
  echo "Some checks failed."
  exit 1
fi

sed 's/^/  coverage of /' "$OUT/coverage-floors.txt"
echo "  $REPORT"
echo "Every check passed."
