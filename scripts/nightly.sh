#!/usr/bin/env bash
# Run the slow checks of the test strategy on main and print a short summary (D-1119).
#
# The program on the node runs this script once a night. The script runs the Python tests
# twice with two seeds, so a test that depends on order or chance shows as flaky. Those runs
# include the tests marked network and private_data, and Hypothesis draws more examples.
# The script then runs the benchmarks, mutmut over Annotation and over Synchronisation and
# membership, and pip-audit for newly published flaws. For the Rust loops it runs proptest
# with more cases, cargo-fuzz on each target, cargo-mutants over the whole crate and
# cargo-deny for newly published flaws. The window's tests and journeys follow, the journeys
# with one retry so a flaky one shows, then npm audit. PACHA_CHECK_JOBS sets the number of
# test workers, twelve by default, as the strategy gives the nightly run twelve cores. The
# script exits 1 when any step fails or writes no status. Later tasks add their tools as
# new steps here.
#
# Usage: PACHA_CHECK_JOBS=12 bash scripts/nightly.sh

set -uo pipefail

# All agents on the node run under one account, whose soft limit of processes is 4,096. Linux
# lets a process start a thread only while the account runs fewer threads than that limit.
# rclone, a Go program, stops at its start when it cannot make a thread, and the cloud store's
# tests then fail. The run raises its soft limit to the hard limit, which needs no privilege
# and changes no check (D-1119). The line comes first and uses bash's builtin, which reads the
# hard limit itself, so the script starts no process before the lift.
ulimit -S -u hard

cd "$(dirname "$0")/.." || exit 1
ROOT=$PWD

# shellcheck source=scripts/lib/window.sh
. scripts/lib/window.sh

JOBS="${PACHA_CHECK_JOBS:-12}"
OUT=build/nightly
STEPS=()
FIRST_SEED=$(date +%s)
SECOND_SEED=$((FIRST_SEED + 1))
# Allure Report 3.33.0, released on 5 November 2026, gathers each run into one page (D-1047).
ALLURE_VERSION=3.33.0

rm -rf "$OUT" mutants
mkdir -p "$OUT"

# Run one step in the foreground; its log and its status land in build/nightly/.
step() {
  local name=$1
  shift
  STEPS+=("$name")
  local began=$SECONDS
  if "$@" >"$OUT/$name.log" 2>&1; then
    echo "passed $((SECONDS - began))" >"$OUT/$name.status"
  else
    echo "failed $((SECONDS - began))" >"$OUT/$name.status"
  fi
}

# The nightly group adds mutmut, which the pull-request checks never install.
if ! uv sync --frozen --all-groups --quiet >"$OUT/install.log" 2>&1; then
  echo "uv sync failed; see $OUT/install.log"
  exit 1
fi

# The tests read DuckDB's sqlite extension from this folder, as in scripts/check.sh, because
# PACHA never downloads it while it runs (C17 of D-1066). mutmut runs the tests from its copy in
# mutants/, which holds no build/ folder, so the variable names the folder by its full path.
export PACHA_DUCKDB_EXTENSIONS="$ROOT/build/duckdb-extensions"
if ! uv run --no-sync python -m tools.duckdb_extensions "$PACHA_DUCKDB_EXTENSIONS" \
  >>"$OUT/install.log" 2>&1; then
  echo "DuckDB's sqlite extension failed to install; see $OUT/install.log"
  exit 1
fi

# cargo-fuzz and its nightly toolchain join the cargo subcommands of the pull-request checks.
if ! bash scripts/install-rust-tools.sh --fuzz >"$OUT/rust-tools.log" 2>&1; then
  echo "the Rust tools failed to install; see $OUT/rust-tools.log"
  exit 1
fi

run() {
  uv run --no-sync "$@"
}

# Each run keeps Hypothesis's example database, so a rare failure repeats the next night.
# The benchmarks run alone in their own step, so these runs skip them.
tests_with_seed() {
  local seed=$1
  # A test marked installer needs the packed core, which the step «installer» builds and tests.
  HYPOTHESIS_PROFILE=nightly run pytest -n "$JOBS" --dist worksteal --benchmark-skip \
    -m "not installer" --randomly-seed="$seed" \
    --alluredir="$OUT/allure-results"
}

benchmarks() {
  local pin=()
  local cores
  cores=$(run python -c 'import os; print(",".join(map(str, sorted(os.sched_getaffinity(0))[-4:])))')
  if command -v taskset >/dev/null && [ "$(nproc)" -ge 16 ]; then
    pin=(taskset -c "$cores")
  fi
  "${pin[@]}" uv run --no-sync pytest -p no:xdist -p no:cacheprovider --benchmark-only -q
}

# mutmut stops with an error when the code holds no mutant, so its status decides nothing.
# The score tool decides, and it fails when mutmut wrote no .meta file, since mutmut then
# never read the code and the score of D-1119 would go unchecked.
mutation() {
  run mutmut run --max-children 8
  run mutmut export-cicd-stats
  run python -m tools.mutation_score mutants
}

audit() {
  # The Rust loops come from this repository, so they have no hash to require; the step
  # rust-audit checks their crates.
  uv export --frozen --all-groups --format requirements-txt --no-emit-project --no-emit-local \
    --quiet -o "$OUT/requirements.txt" || return 1
  run pip-audit -r "$OUT/requirements.txt" --disable-pip --require-hashes \
    --progress-spinner off
}

RUST=rust/Cargo.toml
# The date matches FUZZ_TOOLCHAIN in scripts/install-rust-tools.sh.
FUZZ_TOOLCHAIN=nightly-2026-11-10

# proptest draws 4,096 cases per property at night, against 256 in the pull-request checks.
rust_tests() {
  PROPTEST_CASES=4096 cargo test --manifest-path "$RUST"
}

# Each target runs for 600 seconds with two jobs (D-1119). libFuzzer writes its job logs into
# the current folder, so the targets run from build/nightly/fuzz; the corpus and any crash
# input stay in rust/fuzz, which git ignores, so the next night starts from the corpus.
rust_fuzz() {
  local target
  local status=0
  mkdir -p "$OUT/fuzz"
  for target in record_file vote digests; do
    (
      cd "$OUT/fuzz" || exit 1
      cargo "+$FUZZ_TOOLCHAIN" fuzz run --fuzz-dir "$ROOT/rust/fuzz" "$target" -- \
        -max_total_time=600 -jobs=2
    ) || status=1
  done
  return "$status"
}

# cargo-mutants exits with 2 when a mutant survives and with 3 when a mutant hangs; the score
# tool then weighs the mutants against the 90% of D-1119. Any other failing status means the
# run itself broke, such as 4 when cargo test fails before any mutant, so the step fails.
rust_mutation() {
  local status=0
  cargo mutants --dir rust -j 3 --output "$OUT" || status=$?
  case $status in
    0 | 2 | 3) ;;
    *)
      echo "cargo-mutants failed with status $status; $OUT/mutants.out/debug.log says why"
      return 1
      ;;
  esac
  run python -m tools.rust_mutation_score "$OUT/mutants.out/outcomes.json"
}

rust_audit() {
  cargo deny --manifest-path "$RUST" check advisories
}

step "tests-seed-$FIRST_SEED" tests_with_seed "$FIRST_SEED"
step "tests-seed-$SECOND_SEED" tests_with_seed "$SECOND_SEED"
step benchmarks benchmarks
step mutation mutation
step pip-audit audit
step rust-tests rust_tests
step rust-fuzz rust_fuzz
step rust-mutation rust_mutation
step rust-audit rust_audit
step window-install window_install
step window-tests window_tests "$OUT"
# The design-system journeys open this build of the catalogue.
step storybook window_storybook "$OUT"
# The nightly run gives the journeys six of its twelve cores, as the strategy's table says.
PACHA_E2E_WORKERS=6 step journeys window_journeys "$OUT" 1
step npm-audit window_audit "$OUT"
# The AppImage's build and its smoke tests run each night, so a change that breaks the package
# shows the next morning rather than at the release gate on GitHub's machines (D-1119, D-1104).
step installer bash scripts/installer.sh "$OUT/installer"

# The page helps a reader and gates nothing, so a failure to make it changes no verdict.
if npx --yes "allure@$ALLURE_VERSION" generate "$OUT/allure-results" \
  --output "$OUT/allure-report" >"$OUT/report.log" 2>&1; then
  REPORT="Allure report: $OUT/allure-report/index.html"
else
  REPORT="No Allure report; see $OUT/report.log"
fi

# Each step's status starts as «missing», so a step that left no status file fails the run;
# read would otherwise keep the verdict of the step before.
failed=0
echo
echo "PACHA nightly run, $JOBS test workers:"
for name in "${STEPS[@]}"; do
  status=missing
  seconds=-
  read -r status seconds <"$OUT/$name.status"
  printf '  %-22s %-7s %5ss\n' "$name" "$status" "$seconds"
  if [ "$status" != passed ]; then
    failed=1
    echo "    see $OUT/$name.log"
  fi
done
grep -s -h -e '^mutation: ' -e '^rust mutation: ' "$OUT/mutation.log" "$OUT/rust-mutation.log" |
  sed 's/^/  /'
echo "  $REPORT"

if [ "$failed" -ne 0 ]; then
  echo "Some nightly steps failed."
  exit 1
fi
echo "Every nightly step passed."
