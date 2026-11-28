#!/usr/bin/env bash
# The queue in front of cargo-deny's advisory database, which scripts/check.sh and
# scripts/nightly.sh both use.
#
# cargo-deny keeps the database of known flaws in $CARGO_HOME/advisory-dbs, one copy that every
# worktree on the computer shares. Each run locks that copy for its whole check, and a run that
# waits 60 s for the lock fails; cargo-deny 0.20.2 offers no option to wait longer. One
# cargo-deny on the loaded node took 94 s, and between 19:11 and 19:14 on 27 November 2026
# three check runs failed their hook cargo-deny on the lock (D-1119). A run of these scripts
# therefore first waits for its turn on a lock of its own, beside the database, and starts
# cargo-deny only once no other run holds that lock. Every run still fetches the database and
# checks every crate; only its start waits.

# A turn holds the queue for every cargo-deny of one step, each on one crate. The check
# «cargo-deny» and the nightly audit check rust/; the hook cargo-deny of the check «pre-commit»
# checks rust/ and then rust/fuzz/. In 633 check runs logged on the node, the check «cargo-deny»
# took 6 s at the median, 13 s at the 90th percentile and 136 s at most, cargo-deny's own wait
# for its lock included. A turn of the hook thus lasts about 26 s at that percentile and 270 s
# at worst, so 30 minutes leave room for about 70 such turns ahead, or 6 of the slowest.
ADVISORY_QUEUE_SECONDS=${ADVISORY_QUEUE_SECONDS:-1800}

# Run a command, such as `cargo deny check`, while it holds the queue, and return its status.
# A run that finds the queue still held after ADVISORY_QUEUE_SECONDS fails without running the
# command. Without flock, as on macOS, the command runs at once, since only the node runs
# several checks beside each other.
in_advisory_queue() {
  if ! command -v flock >/dev/null; then
    "$@"
    return
  fi
  local folder="${CARGO_HOME:-$HOME/.cargo}/advisory-dbs"
  mkdir -p "$folder" || return 1
  # The subshell takes the lock on its file descriptor 9 before the command starts, so a wait
  # that runs out prints its own line, apart from any failure of the command.
  (
    if ! flock --wait "$ADVISORY_QUEUE_SECONDS" 9; then
      echo "cargo-deny did not start: other runs held $folder/pacha-queue.lock for $ADVISORY_QUEUE_SECONDS s"
      exit 1
    fi
    "$@"
  ) 9>"$folder/pacha-queue.lock"
}
