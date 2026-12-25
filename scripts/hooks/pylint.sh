#!/usr/bin/env bash
# Run Pylint on the core, the tools and the tests, as the pre-commit hook «pylint» and the check
# «pylint» of scripts/check.sh do (D-1047).
#
# Pylint reads the core with the tools in one part and the tests in another, since the tests take
# options of their own. The two parts run at once. On the loaded node of 24 December 2026, they took
# 239 s and 592 s side by side, and one after the other they would take 831 s (D-1114). Neither
# part takes the option --jobs, because with several jobs Pylint reports messages that a serial
# run does not, such as W9006, an exception that a docstring leaves out.
#
# A test's name states its behaviour, and pytest hands each fixture in under its own name, so
# for the tests two messages would only repeat what the test already says: a missing function
# docstring and a fixture's name that matches an outer one.
#
# macOS runs this script with bash 3.2, which has no `wait -n`.

set -euo pipefail

cd "$(dirname "$0")/../.."

# Two parts that wrote to one output at once would mix their lines, so each writes a file.
OUTPUTS=$(mktemp -d)
trap 'rm -rf "$OUTPUTS"' EXIT

# Stop both parts and end as a shell does when the given signal kills it. Bash lets the background
# processes of a script ignore Ctrl-C, so without this trap a person who stops a commit would leave
# Pylint running for minutes. The script ignores every further signal, so it ends with the status of
# the first. The wait lets the script end only once both parts have ended.
stop_parts() {
  local signal=$1
  trap '' INT TERM HUP
  # shellcheck disable=SC2046 # each process id must reach kill as an argument of its own.
  kill -TERM $(jobs -p) 2>/dev/null || true
  wait
  exit $((128 + $(kill -l "$signal")))
}
trap 'stop_parts INT' INT
trap 'stop_parts TERM' TERM
trap 'stop_parts HUP' HUP

uv run --frozen --quiet pylint src tools >"$OUTPUTS/core" 2>&1 &
CORE=$!
PYTHONPATH=. uv run --frozen --quiet pylint \
  --disable=missing-function-docstring,redefined-outer-name tests >"$OUTPUTS/tests" 2>&1 &
TESTS=$!

STATUS=0
wait "$CORE" || STATUS=1
cat "$OUTPUTS/core"
wait "$TESTS" || STATUS=1
cat "$OUTPUTS/tests"
exit "$STATUS"
