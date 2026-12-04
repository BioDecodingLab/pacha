#!/usr/bin/env bash
# Run the steps of scripts/nightly.sh, one after another or one beside the others (D-1119).
#
# Each step writes its log and its status into the folder that OUT names, and prints its own
# line as soon as it ends. The program on the node stops a run that passes its time limit. On
# 25 November 2026 it stopped the nightly run after 150 minutes, before the summary, so its log
# stayed empty and nobody could tell which steps had passed. With a line per step, the log
# holds every step that ended before the stop.

STEPS=()
BESIDE=()

# Run one step, write its status and print its line. The step's command decides its status. A
# step that waits in the queue of scripts/lib/browsers.sh notes its wait into the file that
# BROWSER_WAITS names, and its line and status give that wait after its time, so the run's log
# tells the wait apart from the step's run. Only such a step calls browser_waits_note, so a
# script without browser steps may leave scripts/lib/browsers.sh out.
_run_step() {
  local name=$1
  shift
  local began=$SECONDS
  local status=failed note=
  local BROWSER_WAITS=$OUT/$name.browser-waits
  if "$@" >"$OUT/$name.log" 2>&1; then
    status=passed
  fi
  if [ -s "$BROWSER_WAITS" ]; then
    note=$(browser_waits_note "$BROWSER_WAITS")
  fi
  echo "$status $((SECONDS - began)) $note" >"$OUT/$name.status"
  printf 'step %-22s %-7s %5ss%s\n' "$name" "$status" "$((SECONDS - began))" "${note:+  $note}"
}

# Run one step in the foreground, so the next step starts when it ends.
step() {
  STEPS+=("$1")
  _run_step "$@"
}

# Start one step in the background, so the next steps run beside it until wait_beside.
step_beside() {
  STEPS+=("$1")
  _run_step "$@" &
  BESIDE+=("$!")
}

# Wait until every step started by step_beside has ended.
wait_beside() {
  local pid
  # macOS's bash 3.2 reads an empty array as unset under `set -u`, and the tests run there too.
  for pid in ${BESIDE[@]+"${BESIDE[@]}"}; do
    wait "$pid"
  done
  BESIDE=()
}
