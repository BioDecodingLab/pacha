#!/usr/bin/env bash
# Run the slow checks of the test strategy on main and print a short summary (D-1119).
#
# The program on the node runs this script once a night. The script runs the Python tests
# twice with two seeds, so a test that depends on order or chance shows as flaky. Those runs
# include the tests marked network and private_data, and Hypothesis draws more examples.
# The script then runs the benchmarks, mutmut over the consensus rule and the record checks,
# and pip-audit for newly published flaws. For the Rust loops it runs proptest with more
# cases, cargo-fuzz on each target and cargo-mutants over the whole crate, then the whole of
# cargo-deny's check on the loops and on the fuzz crate. The window's tests and journeys follow, the
# journeys with one retry so a flaky one shows, then npm audit of the window's packages and of
# commitlint's, and the AppImage. These audits read every package each night, because
# scripts/check.sh skips its checks of dependencies on a branch that changes none of their inputs
# (D-1114). The hooks of .pre-commit-config.yaml come last, since scripts/check.sh leaves out each
# hook that one of its checks covers and nothing else would show a hook that no longer starts
# (D-1114). mutmut runs beside the other steps, since it takes longer than all of them together.
# PACHA_CHECK_JOBS sets the number of test workers, twelve by default, as the strategy gives the
# nightly run twelve cores. Each step prints its line when it ends. The script exits 1 when any
# step fails or writes no status. Later tasks add their tools as new steps here.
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
# shellcheck source=scripts/lib/steps.sh
. scripts/lib/steps.sh
# shellcheck source=scripts/lib/advisories.sh
. scripts/lib/advisories.sh
# shellcheck source=scripts/lib/pins.sh
. scripts/lib/pins.sh
# shellcheck source=scripts/lib/caches.sh
. scripts/lib/caches.sh
# The nightly run's browser steps each wait at most 30 minutes for a turn, against an hour in
# scripts/check.sh. The program stops a nightly run after 360 minutes and a check run after 240.
# The steps in a row, which run beside the mutation step, took about 75 minutes on 4 December
# 2026, before the step «hooks» joined them. Their three browser waits and rust-audit's wait in the
# advisory queue, 30 minutes too, may all run out. When rust-audit also fails to download its
# advisory database for both crates three times, 14 minutes in all, the steps end within about 212
# minutes. «hooks» adds up to 129: 51 for the slowest other hooks, as in the sum of
# scripts/lib/browsers.sh for a check run, 34 for the hook vitest's wait and turn, and 44 for the
# hook cargo-deny's wait and three failed attempts. All steps in a row therefore end within about
# 341 minutes and print their lines, while mutmut beside them may run longer.
BROWSER_QUEUE_SECONDS=${BROWSER_QUEUE_SECONDS:-1800}
# shellcheck source=scripts/lib/browsers.sh
. scripts/lib/browsers.sh
# shellcheck source=scripts/lib/hooks.sh
. scripts/lib/hooks.sh

JOBS="${PACHA_CHECK_JOBS:-12}"
OUT=build/nightly
FIRST_SEED=$(date +%s)
SECOND_SEED=$((FIRST_SEED + 1))
# Allure Report 3.33.0, released on 5 November 2026, gathers each run into one page (D-1047).
ALLURE_VERSION=3.33.0

rm -rf "$OUT" mutants
mkdir -p "$OUT"

# The nightly group adds mutmut, which the pull-request checks never install. As in
# scripts/check.sh, the sync installs Peewee again, because uv deletes the file of Peewee's types
# when it takes types-peewee out of an environment from before 22 December 2026 (D-1105).
if ! uv sync --frozen --all-groups --quiet --reinstall-package peewee >"$OUT/install.log" 2>&1; then
  echo "uv sync failed; see $OUT/install.log"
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

# The benchmarks time their budgets on one hardware thread of each of four physical cores, as the
# strategy's four cores approach the reference laptop of TC-4 (D-1119). mutmut, which runs beside
# them, takes only the other cores. Two threads of one core share its execution units, so work on
# a timed core's other thread can slow its benchmark, and the old pin gave mutmut those threads.
# tools/benchmark_cores.py holds the rule for both pins and pins nothing on a computer with fewer
# than 16 CPUs or eight physical cores. When the rule fails, the run stops before its first step,
# so neither the benchmarks nor mutmut run on every CPU of the run.
BENCHMARK_PIN=()
OTHER_PIN=()
if ! pin_for benchmarks BENCHMARK_PIN || ! pin_for others OTHER_PIN; then
  echo "tools/benchmark_cores.py failed to choose the CPUs of the benchmarks and of mutmut"
  exit 1
fi

benchmarks() {
  ${BENCHMARK_PIN[@]+"${BENCHMARK_PIN[@]}"} uv run --no-sync pytest -p no:xdist \
    -p no:cacheprovider --benchmark-only -q
}

# tools/mutation_run.py runs mutmut and splits its timing among the workers. mutmut stops with an
# error when the code holds no mutant, so its status decides nothing. The score tool decides,
# and it fails when mutmut wrote no .meta file, since mutmut then never read the code and the
# score of D-1119 would go unchecked. The variables have the reasons and the values of
# check_tests in scripts/check.sh: one thread for each library that would start one per CPU, and
# no reading of git's configuration in the home folder as each mutant's pytest starts. On
# 1 January 2027, 18 workers had tested 9,232 of 10,259 mutants when the program stopped the run
# at its limit of 360 minutes, and the whole step would have taken about 410. At the same rate,
# 28 workers need about 270 minutes. They keep about 19 of the job's 120 processors at work, since
# a mutant's tests also wait for timers, for other programs and for the disk (D-1119).
mutation() {
  local -x OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 GIT_CONFIG_GLOBAL=/dev/null
  ${OTHER_PIN[@]+"${OTHER_PIN[@]}"} uv run --no-sync python -m tools.mutation_run 28
  run mutmut export-cicd-stats
  run python -m tools.mutation_score mutants
}

RUST=rust/Cargo.toml
FUZZ=rust/fuzz/Cargo.toml
# The date matches FUZZ_TOOLCHAIN in scripts/install-rust-tools.sh.
FUZZ_TOOLCHAIN=nightly-2026-11-10

# proptest draws 4,096 cases per property at night, against 256 in the pull-request checks.
rust_tests() {
  PROPTEST_CASES=4096 cargo test --manifest-path "$RUST"
}

# Each target runs for 600 seconds with two jobs (D-1119), and the three run at once, since a
# target's time is fixed: the step takes about 11 minutes where it took 31. libFuzzer writes its job
# logs into the current folder, so each target runs from its own folder in build/nightly/fuzz,
# beside its log. The corpus and any crash input stay in rust/fuzz, which git ignores, so the
# next night starts from the corpus.
rust_fuzz() {
  local target
  local status=0
  local runs=()
  for target in record_file vote digests; do
    mkdir -p "$OUT/fuzz/$target"
    (
      cd "$OUT/fuzz/$target" || exit 1
      cargo "+$FUZZ_TOOLCHAIN" fuzz run --fuzz-dir "$ROOT/rust/fuzz" "$target" -- \
        -max_total_time=600 -jobs=2
    ) >"$OUT/fuzz/$target.log" 2>&1 &
    runs+=("$target:$!")
  done
  for target in "${runs[@]}"; do
    if ! wait "${target#*:}"; then
      echo "the fuzz target ${target%%:*} failed; see $OUT/fuzz/${target%%:*}.log"
      status=1
    fi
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

# Run the whole of cargo-deny's check on the loops and on the fuzz crate. A finding in the loops
# still lets the fuzz crate's check run, so one night names the faults of both.
deny_both_crates() {
  local manifest status=0
  for manifest in "$RUST" "$FUZZ"; do
    cargo deny --manifest-path "$manifest" check || status=1
  done
  return "$status"
}

# The check «cargo-deny» of scripts/check.sh skips a branch that changes none of its inputs, so
# this step shows a flaw or a yanked version that came out since the last change (D-1114).
# The step waits in the queue of scripts/lib/advisories.sh, since agents' check runs share the
# advisory database through the night, and runs again within its turn while a download of that
# database fails. Both crates share one turn: a second turn could wait 30 minutes more and take
# the night past the program's limit of 360.
rust_audit() {
  in_advisory_queue with_fetch_retries deny_both_crates
}

# The program stops a nightly run after 360 minutes. On 25 November 2026 its limit was 150, and
# the steps in a row passed it, since the mutation step alone takes longer than the others
# together (D-1119). The mutation step therefore starts first and runs beside them, on the cores
# that the benchmarks leave free.
# At its start, mutmut copies src/, tools/ and tests/ into mutants/, while the first test step
# writes byte-code there: each worker writes a temporary .pyc file and then renames it. A file
# that vanishes during the copy stops mutmut, and the night then tests no mutant (D-1119).
# Python and pytest's assertion rewriter therefore keep the run's byte-code under this folder.
export PYTHONPYCACHEPREFIX="$ROOT/build/pycache"
step_beside mutation mutation
step "tests-seed-$FIRST_SEED" tests_with_seed "$FIRST_SEED"
step "tests-seed-$SECOND_SEED" tests_with_seed "$SECOND_SEED"
step benchmarks benchmarks
step pip-audit python_audit "$OUT"
step rust-tests rust_tests
step rust-fuzz rust_fuzz
step rust-mutation rust_mutation
step rust-audit rust_audit
step window-install window_install
step window-texts window_texts
# The window's properties draw from the night's first seed, where the pull-request checks keep
# one fixed seed, so each night draws other values and a failure prints its seed (D-1119).
# The steps that start Chromium or Electron wait for their turn in the queue of
# scripts/lib/browsers.sh, since agents' check runs drive browsers through the night.
PACHA_FAST_CHECK_SEED="$FIRST_SEED" step window-tests in_browser_queue window_tests "$OUT"
# The design-system journeys open this build of the catalogue.
step storybook window_storybook "$OUT"
# The nightly run gives the journeys six of its twelve cores, as the strategy's table says.
PACHA_E2E_WORKERS=6 step journeys in_browser_queue window_journeys "$OUT" 1
step npm-audit window_audit "$OUT"
step commitlint-audit commitlint_audit
# The AppImage's build and its smoke tests run each night, so a change that breaks the package
# shows the next morning rather than at the release gate on GitHub's machines (D-1119, D-1104).
# The step runs beside the mutation step, so the installer's minutes overlap mutmut's within the
# program's 360 minutes.
# installer.sh syncs the project's packages with --inexact, which keeps mutmut installed. Its
# smoke journey starts the installed Electron, so the step takes a turn in the browser queue.
step installer in_browser_queue bash scripts/installer.sh "$OUT/installer"
# Every hook of the stage «pre-commit» reads every tracked file, as when scripts/check.sh tries the
# hooks whole. The step needs the window's packages, which window-install installs. It takes its
# own turns in the queues of the browsers and of the advisories. It runs last, so a night that the
# program stops loses first the step whose tools the pull-request checks run anyway (D-1114).
step hooks try_every_hook
wait_beside

# The page helps a reader and gates nothing, so a failure to make it changes no verdict.
if npx --yes "allure@$ALLURE_VERSION" generate "$OUT/allure-results" \
  --output "$OUT/allure-report" >"$OUT/report.log" 2>&1; then
  REPORT="Allure report: $OUT/allure-report/index.html"
else
  REPORT="No Allure report; see $OUT/report.log"
fi

# Each step's status starts as «missing», so a step that left no status file fails the run;
# read would otherwise keep the verdict of the step before. A browser step's line gives its wait
# for the browsers after its time.
failed=0
echo
echo "PACHA nightly run, $JOBS test workers:"
for name in "${STEPS[@]}"; do
  status=missing
  seconds=-
  note=
  read -r status seconds note <"$OUT/$name.status"
  printf '  %-22s %-7s %5ss%s\n' "$name" "$status" "$seconds" "${note:+  $note}"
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
