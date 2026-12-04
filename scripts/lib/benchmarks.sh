#!/usr/bin/env bash
# The queue in front of the benchmarks' four CPUs, which scripts/check.sh and scripts/nightly.sh
# both use. It needs cache_root from scripts/lib/caches.sh, which the caller sources too.
#
# Each run of either script times its benchmarks on the four CPUs that tools/benchmark_cores.py
# picks from the run's affinity. Every session and check of the node had the same affinity on 4
# December 2026, so every run picked the same four CPUs, and two runs that time at once time each
# other's work too. That night, the nightly run timed its benchmarks from 02:24 to 02:47 and
# missed its budgets of QA-6 and QA-3, while a check run timed its own from 02:29 to 02:35; the
# nightly of 3 December had passed the same code (D-1119). The benchmark step therefore waits for
# its turn on one lock, which every worktree of the clone shares, the program's checks and the
# nightly run included, so one run times at a time. Every benchmark, budget and time limit stays;
# only the step's start waits. The rest of the node's load comes from the sessions and checks
# that the program starts, which only the program can keep off the benchmarks' CPUs.

# A turn holds the queue for one benchmark step. In 865 check runs logged on the node from 12
# November to 4 December 2026, the check «benchmarks» took 48 s at the median and 122 s at the
# 90th percentile. The nightly step, which adds the benchmarks marked `nightly`, took up to 36
# minutes, on 21 November. A check run therefore waits up to 40 minutes, which covers the
# longest nightly step and two check turns at that percentile. The program stops a check run
# after 240 minutes, so a run whose wait runs out still leaves its other checks 200 minutes.
# scripts/nightly.sh sets a shorter wait before it sources this file.
BENCHMARK_QUEUE_SECONDS=${BENCHMARK_QUEUE_SECONDS:-2400}

# Print the queue's lock file, in the folder of the lasting caches, which every worktree of the
# clone shares.
benchmark_queue_lock() {
  local root
  root=$(cache_root) || return 1
  echo "$root/benchmark-queue.lock"
}

# Run a benchmark step, such as `check_benchmarks`, while it holds the queue, and return its
# status. The step's log gets its wait and its run on lines of their own. A run that finds the
# queue still held after BENCHMARK_QUEUE_SECONDS fails without running the step, on a line apart
# from any missed budget. Without flock, as on macOS and Windows, or without the folder, the
# step runs at once, since only the node runs several checks beside each other.
in_benchmark_queue() {
  local lock
  if ! command -v flock >/dev/null; then
    echo "flock is missing, so the benchmarks start without waiting for a turn"
    "$@"
    return
  fi
  if ! lock=$(benchmark_queue_lock) || ! mkdir -p "${lock%/*}"; then
    echo "the benchmark queue has no folder, so the benchmarks start at once"
    "$@"
    return
  fi
  # The subshell takes the lock on its descriptor 9 before the step starts, so a wait that runs
  # out prints its own line. The step runs without that descriptor, so a process that it leaves
  # behind never keeps the queue from the next run.
  (
    began=$SECONDS
    if ! flock --wait "$BENCHMARK_QUEUE_SECONDS" 9; then
      echo "the benchmarks did not start: other runs held $lock for $BENCHMARK_QUEUE_SECONDS s"
      exit 1
    fi
    waited=$((SECONDS - began))
    echo "benchmark queue: the benchmarks waited $waited s for their turn"
    status=0
    "$@" 9>&- || status=$?
    echo "benchmark queue: the benchmarks ran $((SECONDS - began - waited)) s in their turn"
    exit "$status"
  ) 9>"$lock"
}
