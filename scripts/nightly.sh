#!/usr/bin/env bash
# Run the slow checks of the test strategy on main and print a short summary (D-1119).
#
# The program on the node runs this script once a night. The script runs the Python tests
# twice with two seeds, so a test that depends on order or chance shows as flaky. Those runs
# include the tests marked network and private_data, and Hypothesis draws more examples.
# The script then runs the benchmarks, mutmut over Annotation and over Synchronisation and
# membership, and pip-audit for newly published flaws. PACHA_CHECK_JOBS sets the number of
# test workers, twelve by default, as the strategy gives the nightly run twelve cores. The
# script exits 1 when any step fails or writes no status. Later tasks add their tools as
# new steps here.
#
# Usage: PACHA_CHECK_JOBS=12 bash scripts/nightly.sh

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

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

run() {
  uv run --no-sync "$@"
}

# Each run keeps Hypothesis's example database, so a rare failure repeats the next night.
# The benchmarks run alone in their own step, so these runs skip them.
tests_with_seed() {
  local seed=$1
  HYPOTHESIS_PROFILE=nightly run pytest -n "$JOBS" --dist worksteal --benchmark-skip \
    --randomly-seed="$seed" \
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
  uv export --frozen --all-groups --format requirements-txt --no-emit-project --quiet \
    -o "$OUT/requirements.txt" || return 1
  run pip-audit -r "$OUT/requirements.txt" --disable-pip --require-hashes \
    --progress-spinner off
}

step "tests-seed-$FIRST_SEED" tests_with_seed "$FIRST_SEED"
step "tests-seed-$SECOND_SEED" tests_with_seed "$SECOND_SEED"
step benchmarks benchmarks
step mutation mutation
step pip-audit audit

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
grep -h '^mutation: ' "$OUT/mutation.log" | sed 's/^/  /'
echo "  $REPORT"

if [ "$failed" -ne 0 ]; then
  echo "Some nightly steps failed."
  exit 1
fi
echo "Every nightly step passed."
