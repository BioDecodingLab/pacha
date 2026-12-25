#!/usr/bin/env bash
# The queue in front of the browsers, which scripts/check.sh and scripts/nightly.sh both use. It
# needs cache_root from scripts/lib/caches.sh, which the caller sources first.
#
# A browser step starts headless Chromium or Electron: the check «window-tests», whose stories
# run in Chromium, the journeys, the nightly installer's smoke journey and the hook vitest, which
# scripts/lib/hooks.sh runs. Each test waits a fixed time for a page, a story or a module. On 3
# December 2026, up to four node checks and the coders' own runs drove browsers at once on the
# node's 64 CPUs, and window-tests or the journeys failed in 30 of 105 check runs that day,
# against 1 of 65 the day before. Their waits ran out in files that the failing branches had
# not changed (D-1119). A browser step therefore waits for its turn on one lock, which every
# worktree of the clone shares, the program's checks of main and the nightly run included, so
# one run drives browsers at a time. Each test keeps its own time limit; only the step's start
# waits. The journeys of a run that gives them cores of their own take no turn, as
# scripts/check.sh explains above check_journeys (D-1114).

# A turn holds the queue for one step. A check run takes up to two turns, one for window-tests and
# one for the journeys unless they have cores of their own. It takes a third for the hook vitest
# when it tries every hook, since the check «pre-commit» otherwise leaves that hook out (D-1114).
# The nightly run takes four: window-tests, the journeys, the installer and the hook vitest. In the
# check runs logged on the node from 12 November to 4 December 2026, window-tests passed 799 times
# in 54 s at the median, 118 s at the 90th percentile and 259 s at most, and the journeys in 84 s,
# 283 s and 568 s. The hook vitest runs the same tests as window-tests at most, so a run's three
# turns last about 3 minutes at the median, 9 at that percentile and 18 at worst. A wait of 60
# minutes therefore leaves room for about 6 runs ahead at that percentile, or 19 at the median. The
# program stops a check run after 240 minutes. A run that tries every hook, and whose hook vitest
# and journeys each wait the whole hour, still ends within about 235 minutes. That sum holds 51
# minutes for the other hooks, 64 for the hook vitest's wait and turn, 44 for the hook cargo-deny's
# in the queue of scripts/lib/advisories.sh with three failed downloads of its database, 70 for the
# journeys' and 6 for the benchmarks. scripts/nightly.sh sets a shorter wait before it sources this
# file, since its steps in a row take about 75 minutes before any wait.
BROWSER_QUEUE_SECONDS=${BROWSER_QUEUE_SECONDS:-3600}

# A run of the program is a run whose environment sets PACHA_CHECK_JOBS; the program sets it on
# the check of a pull request, the check of main, the merge queue's check and the nightly run.
# An own run is any other run, such as a coder's whole run before the commit. The runs of the
# program gate each merge, yet flock hands a freed lock to any of its waiters. On 16 December
# 2026, the checks of pull requests waited 26,798 s for the browsers in 41 runs, 11 minutes a
# run, and the merge queue's check of one pull request waited 876 s for window-tests and 1,361 s
# for the journeys. A waiting run of the program now takes the next turn before any waiting own
# run, as the arbiter ruled on 17 December 2026 under D-1114. No turn in progress is cut short,
# flock still orders the runs of the program among themselves, and each wait keeps its limit.
#
# Each run of the program holds a second lock file, the program's file, in shared mode from the
# start of its wait to the end of its turn, so any number of them can wait at once. An own run
# tries every BROWSER_POLL_SECONDS to take that file in exclusive mode and then the queue, both
# without waiting, and lets go of the file once it holds the queue. An own run therefore starts a
# step only while the queue is free and no run of the program waits for the queue or holds it.
BROWSER_POLL_SECONDS=${BROWSER_POLL_SECONDS:-5}

# A step whose subshell sets this variable to any text has cores of its own, so no other check of
# its run slows its waits, and in the queue it would only wait for window-tests of that run. The
# assignment clears a value that the environment may hold, which would let every step of the run
# pass the queue.
STEP_HAS_OWN_CORES=

# Succeed in a run of the program, whose environment sets PACHA_CHECK_JOBS to the number of its
# test workers; fail in an own run.
run_of_the_program() {
  [ -n "${PACHA_CHECK_JOBS:-}" ]
}

# Print the queue's lock file, in the folder of the lasting caches, which every worktree of the
# clone shares.
browser_queue_lock() {
  local root
  root=$(cache_root) || return 1
  echo "$root/browser-queue.lock"
}

# Print the wall clock in microseconds, which times each wait and turn of the queue. bash's SECONDS
# counts whole seconds of the wall clock, so a span read from it gains a second whenever a tick of
# the clock falls inside it. On 18 December 2026, a turn taken at once from a free queue logged a
# wait of 1 s that way, and the test of that line failed on main (D-1119). bash 5.0 and later give
# EPOCHREALTIME, such as 1797620497.952000, whose decimal sign follows the locale, so only its
# digits are kept. An older bash lacks that variable, so the queue falls back to SECONDS there and
# still ends each wait, with readings that may gain a second.
_microseconds_now() {
  if [ -n "${EPOCHREALTIME:-}" ]; then
    echo "${EPOCHREALTIME//[!0-9]/}"
  else
    echo "$((SECONDS * 1000000))"
  fi
}

# Print the whole seconds since a reading of _microseconds_now, rounded down, so a span of 0.4 s
# gives 0 whether or not a tick falls inside it.
_seconds_since() {
  echo "$((($(_microseconds_now) - $1) / 1000000))"
}

# Add one turn's wait, in seconds, to the file that BROWSER_WAITS names, when it names one.
_note_browser_wait() {
  if [ -n "${BROWSER_WAITS:-}" ]; then
    echo "$1" >>"$BROWSER_WAITS"
  fi
}

# Wait until the run holds the queue on descriptor 9, and succeed; the program's file is on
# descriptor 8. A run of the program takes that file in shared mode, which it keeps until its
# subshell ends, and then waits for the queue; each flock fails after BROWSER_QUEUE_SECONDS. An
# own run holds the file in exclusive mode only while it tries the queue once, so that shared
# lock waits a few milliseconds at most. An own run fails once its tries have lasted
# BROWSER_QUEUE_SECONDS. Its sleeps last whole seconds, at most the time that its wait has left
# rounded up, so its last try comes at that limit or within a second after it, whatever
# BROWSER_POLL_SECONDS says.
_take_browser_turn() {
  local started left
  if run_of_the_program; then
    flock --shared --wait "$BROWSER_QUEUE_SECONDS" 8 && flock --wait "$BROWSER_QUEUE_SECONDS" 9
    return
  fi
  started=$(_microseconds_now)
  until _own_turn_taken; do
    left=$((BROWSER_QUEUE_SECONDS - $(_seconds_since "$started")))
    if [ "$left" -le 0 ]; then
      return 1
    fi
    sleep "$((left < BROWSER_POLL_SECONDS ? left : BROWSER_POLL_SECONDS))"
  done
}

# Try once, without waiting, to take the turn of an own run: the program's file in exclusive
# mode, which no run of the program may hold, then the queue. Succeed once the run holds the
# queue. The program's file is let go either way, so a run of the program can start its wait at
# once, ahead of every own run that waits after this turn.
_own_turn_taken() {
  local status=1
  flock --nonblock 8 || return 1
  flock --nonblock 9 && status=0
  flock --unlock 8
  return "$status"
}

# Run a browser step, such as `window_tests build/checks`, while it holds the queue, and return
# its status. The step's log gets its wait, with the class of its run, and its run on lines of
# their own, and _note_browser_wait keeps the wait for the summary of the calling script. A run
# that cannot take its turn within BROWSER_QUEUE_SECONDS fails without running the step. A step
# with cores of its own runs at once. So does any step without flock, as on macOS and Windows, or
# without the folder, since only the node runs several checks beside each other.
in_browser_queue() {
  local lock class="an own run" held
  if [ -n "$STEP_HAS_OWN_CORES" ]; then
    echo "the step has cores of its own, so it starts its browsers without waiting for a turn"
    "$@"
    return
  fi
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
  held="for $BROWSER_QUEUE_SECONDS s, other runs held $lock or a run of the program waited for it"
  if run_of_the_program; then
    class="a run of the program"
    held="other runs held $lock for $BROWSER_QUEUE_SECONDS s"
  fi
  # The subshell takes its locks on descriptors 8 and 9 before the step starts, so a wait that
  # runs out prints its own line, apart from any failure of the step. The step runs without
  # either descriptor, so a browser that it leaves behind never keeps the queue from the next
  # run, nor an own run from its turn.
  (
    began=$(_microseconds_now)
    if ! _take_browser_turn; then
      _note_browser_wait "$(_seconds_since "$began")"
      echo "the step did not start: $held"
      exit 1
    fi
    waited=$(_seconds_since "$began")
    turn=$(_microseconds_now)
    _note_browser_wait "$waited"
    echo "browser queue: the step waited $waited s for its turn, as $class"
    status=0
    "$@" 8>&- 9>&- || status=$?
    echo "browser queue: the step ran $(_seconds_since "$turn") s in its turn"
    exit "$status"
  ) 8>"${lock%.lock}-program.lock" 9>"$lock"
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
