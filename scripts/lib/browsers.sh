#!/usr/bin/env bash
# The queue in front of the browsers, which scripts/check.sh and scripts/nightly.sh both use. It
# needs cache_root from scripts/lib/caches.sh, which the caller sources first.
#
# A browser step starts headless Chromium or Electron: the check «window-tests», whose stories
# run in Chromium, the journeys, the hook vitest of the check «pre-commit» and the nightly
# installer's smoke journey. Each test waits a fixed time for a page, a story or a module. On 3
# December 2026, up to four node checks and the coders' own runs drove browsers at once on the
# node's 64 CPUs, and window-tests or the journeys failed in 30 of 105 check runs that day,
# against 1 of 65 the day before. Their waits ran out in files that the failing branches had
# not changed (D-1119). A browser step therefore waits for its turn on one lock, which every
# worktree of the clone shares, the program's checks of main and the nightly run included, so
# one run drives browsers at a time. Each test keeps its own time limit; only the step's start
# waits.

# A turn holds the queue for one step. A check run takes up to three turns: the hook vitest,
# window-tests and the journeys; the nightly run takes three: window-tests, the journeys and
# the installer. In the check runs logged on the node from 12 November to 4 December 2026,
# window-tests passed 799 times in 54 s at the median, 118 s at the 90th percentile and 259 s
# at most, and the journeys in 84 s, 283 s and 568 s. The hook vitest runs a part of
# window-tests' tests, so a run's three turns last about 3 minutes at the median, 9 at that
# percentile and 18 at worst. A wait of 60 minutes therefore leaves room for about 6 runs ahead
# at that percentile, or 19 at the median. The program stops a check run after 240 minutes.
# A run whose hook vitest and journeys each wait the whole hour still ends within about 225
# minutes. That sum holds 51 minutes for the other hooks, 64 for the hook vitest's wait and
# turn, 32 for the hook cargo-deny's in the queue of scripts/lib/advisories.sh, 70 for the
# journeys' and 6 for the benchmarks. scripts/nightly.sh sets a shorter wait before it sources
# this file, since its steps in a row take about 75 minutes before any wait.
BROWSER_QUEUE_SECONDS=${BROWSER_QUEUE_SECONDS:-3600}

# Print the queue's lock file, in the folder of the lasting caches, which every worktree of the
# clone shares.
browser_queue_lock() {
  local root
  root=$(cache_root) || return 1
  echo "$root/browser-queue.lock"
}

# Add one turn's wait, in seconds, to the file that BROWSER_WAITS names, when it names one.
_note_browser_wait() {
  if [ -n "${BROWSER_WAITS:-}" ]; then
    echo "$1" >>"$BROWSER_WAITS"
  fi
}

# Run a browser step, such as `window_tests build/checks`, while it holds the queue, and return
# its status. The step's log gets its wait and its run on lines of their own, and
# _note_browser_wait keeps the wait for the summary of the calling script. A run that finds the
# queue still held after BROWSER_QUEUE_SECONDS fails without running the step. Without flock,
# as on macOS and Windows, or without the folder, the step runs at once, since only the node
# runs several checks beside each other.
in_browser_queue() {
  local lock
  if ! command -v flock >/dev/null; then
    echo "flock is missing, so the step starts its browsers without waiting for a turn"
    "$@"
    return
  fi
  if ! lock=$(browser_queue_lock) || ! mkdir -p "${lock%/*}"; then
    echo "the browser queue has no folder, so the step starts its browsers at once"
    "$@"
    return
  fi
  # The subshell takes the lock on its descriptor 9 before the step starts, so a wait that runs
  # out prints its own line, apart from any failure of the step. The step runs without that
  # descriptor, so a browser that it leaves behind never keeps the queue from the next run.
  (
    began=$SECONDS
    if ! flock --wait "$BROWSER_QUEUE_SECONDS" 9; then
      _note_browser_wait "$((SECONDS - began))"
      echo "the step did not start: other runs held $lock for $BROWSER_QUEUE_SECONDS s"
      exit 1
    fi
    waited=$((SECONDS - began))
    _note_browser_wait "$waited"
    echo "browser queue: the step waited $waited s for its turn"
    status=0
    "$@" 9>&- || status=$?
    echo "browser queue: the step ran $((SECONDS - began - waited)) s in its turn"
    exit "$status"
  ) 9>"$lock"
}

# Print the seconds that a step waited for the browsers, summed over its turns, as a note for
# its line in the summary, such as «waited 12 s for the browsers». The argument names the file
# of _note_browser_wait. A step that took no turn prints nothing.
browser_waits_note() {
  local total=0 seconds
  if [ ! -s "$1" ]; then
    return 0
  fi
  while read -r seconds; do
    total=$((total + seconds))
  done <"$1"
  echo "waited $total s for the browsers"
}
