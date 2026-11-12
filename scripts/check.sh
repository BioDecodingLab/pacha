#!/usr/bin/env bash
# Run the pull-request checks of the test strategy in parallel and print a short summary.
#
# The program on the node runs this script on every pull request, and every agent runs it
# before opening one (D-1119, D-1103). The check «pre-commit» runs every hook of
# .pre-commit-config.yaml on the whole repository, so a pull request meets the rules that
# each of its commits met; «commit-messages» runs the hooks of commit messages on each commit
# of the branch. PACHA_CHECK_JOBS sets the number of test workers, six by default, as the
# strategy gives one check run six cores. Each check writes its log under build/checks/, and
# the script exits 1 when any check fails or writes no status. Later tasks add a static tool
# as a hook in .pre-commit-config.yaml, and a test suite as a new check here.
#
# Usage: PACHA_CHECK_JOBS=6 bash scripts/check.sh

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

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

# The checks import the locked versions only, so every computer runs the same tools.
if ! uv sync --frozen --quiet >"$OUT/install.log" 2>&1; then
  echo "uv sync failed; see $OUT/install.log"
  exit 1
fi

run() {
  uv run --no-sync "$@"
}

# --all-files reads the files as they are on disk, and it keeps pre-commit from stashing
# changes that are not staged, which would disturb the checks that run beside it.
check_hooks() {
  run pre-commit run --all-files --color never
}

# Each commit of the branch since it left main is a Conventional Commit that names nobody
# (C21 of D-1066, D-1082). The hooks of the stage commit-msg judge each message in turn.
check_commit_messages() {
  local base commit failed=0
  base=$(git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main) || return 1
  for commit in $(git rev-list --no-merges "$base..HEAD"); do
    echo "commit $commit"
    git log -1 --format=%B "$commit" >"$OUT/commit-message.txt"
    run pre-commit run --all-files --color never --hook-stage commit-msg \
      --commit-msg-filename "$OUT/commit-message.txt" || failed=1
  done
  return "$failed"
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
  uv export --frozen --all-groups --format requirements-txt --no-emit-project --quiet \
    -o "$OUT/requirements.txt" || return 1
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

start pre-commit check_hooks
start commit-messages check_commit_messages
start tests check_tests
start pip-audit check_audit
start pip-licenses check_licences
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
