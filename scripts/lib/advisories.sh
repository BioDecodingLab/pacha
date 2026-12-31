#!/usr/bin/env bash
# The audits of the dependencies' published flaws that scripts/check.sh and scripts/nightly.sh
# share: the queue in front of cargo-deny's advisory database, python_audit, which runs pip-audit
# and judges its report, and commitlint_audit, which runs npm audit on commitlint's packages.
#
# cargo-deny keeps the database of known flaws in $CARGO_HOME/advisory-dbs, one copy that every
# worktree on the computer shares. Each run locks that copy for its whole check, and a run that
# waits 60 s for the lock fails; cargo-deny 0.20.2 offers no option to wait longer. One
# cargo-deny on the loaded node took 94 s, and between 19:11 and 19:14 on 27 November 2026
# three check runs, which then ran the hook cargo-deny too, failed it on the lock (D-1119). A
# run of these scripts therefore first waits for its turn on a lock of its own, beside the
# database, and starts cargo-deny only once no other run holds that lock. Every run still fetches
# the database and checks every crate; only its start waits.

# A turn holds the queue for one command. The check «cargo-deny» takes one turn for rust/ and
# then one for rust/fuzz/, and the nightly audit reads both crates in one turn. The hook cargo-deny
# runs only when scripts/lib/hooks.sh tries every hook, and it also checks both crates in one turn.
# In 633 check runs logged on the node, the check «cargo-deny», which then read rust/ alone, took
# 6 s at the median, 13 s at the 90th percentile and 136 s at most, cargo-deny's own wait for its
# lock included. A turn of one crate thus lasts about 13 s at that percentile and 136 s at worst,
# and a turn over both crates about 26 s and 270 s. A wait of 30 minutes therefore leaves room for
# about 70 turns of two crates ahead, or 6 of the slowest.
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

# cargo-deny downloads the advisory database from github.com before it reads any crate, and a
# failed download ends the run. Between 19:48 and 20:00 on 17 December 2026, four check runs of
# the node, the check of main among them, failed cargo-deny on «Failed to connect to github.com
# port 443 after 130 s». A fifth run, which ended at 20:18, downloaded the database, and a sixth
# failed at 20:19. A failing command whose output names a failed download therefore runs again
# after a pause, at most ADVISORY_FETCH_ATTEMPTS times in all.
#
# A retried command passes only through an attempt that downloads the database and finds
# nothing in the crates it reads, so a retry never turns a finding into a pass (D-1119). The
# hook cargo-deny and the nightly audit read both crates in one attempt, so a failed download for
# rust/fuzz/ also repeats the check of rust/. A check that passed hides no failure when it runs
# again. While github.com stays out of reach, a turn of one crate lasts about 7.5 minutes, three
# attempts of 130 s and two pauses, and a turn over both crates about 14.
ADVISORY_FETCH_ATTEMPTS=${ADVISORY_FETCH_ATTEMPTS:-3}
ADVISORY_FETCH_PAUSE_SECONDS=${ADVISORY_FETCH_PAUSE_SECONDS:-30}
# cargo-deny 0.20.2 prints this text when git cannot download the database, and then checks
# nothing.
ADVISORY_FETCH_FAILURE="failed to fetch advisory database"

# Run a cargo-deny command, and run it again while it fails on the download of the advisory
# database, up to ADVISORY_FETCH_ATTEMPTS times; print its output and return its last status.
# A run of these scripts calls it inside the queue, as `in_advisory_queue with_fetch_retries
# cargo deny ...`, so the attempts share one turn and one wait.
with_fetch_retries() {
  local output attempt=1 status
  output=$(mktemp) || return 1
  while true; do
    # The output goes to a file first, since only its text tells a failed download apart from
    # a finding.
    if "$@" >"$output" 2>&1; then status=0; else status=$?; fi
    cat "$output"
    if [ "$status" -eq 0 ] || ! grep -q -F "$ADVISORY_FETCH_FAILURE" "$output"; then
      break
    fi
    if [ "$attempt" -ge "$ADVISORY_FETCH_ATTEMPTS" ]; then
      echo "cargo-deny could not download its advisory database in $attempt attempts"
      break
    fi
    echo "cargo-deny could not download its advisory database in attempt $attempt of" \
      "$ADVISORY_FETCH_ATTEMPTS; the next attempt starts in $ADVISORY_FETCH_PAUSE_SECONDS s"
    sleep "$ADVISORY_FETCH_PAUSE_SECONDS"
    attempt=$((attempt + 1))
  done
  rm -f "$output"
  return "$status"
}

# Audit every locked package from PyPI, the tools' included, into the folder of the run's
# reports, and judge each flaw with tools/pip_audit_exceptions.py: a flaw passes only while no
# fixed release exists and audit-exceptions.json lists it (D-1114). Both scripts define `run`,
# which starts a command in the project's environment.
python_audit() {
  local out=$1
  # The Rust loops come from this repository, so they have no hash to require; cargo-deny
  # audits their crates instead.
  uv export --frozen --all-groups --format requirements-txt --no-emit-project --no-emit-local \
    --quiet -o "$out/requirements.txt" || return 1
  # pip-audit exits 1 on a flaw and on a failure of its own alike, so the filter gives the
  # verdict. The report of an earlier run goes first: without a new one, the filter fails.
  rm -f "$out/pip-audit.json"
  run pip-audit -r "$out/requirements.txt" --disable-pip --require-hashes \
    --progress-spinner off --format json --output "$out/pip-audit.json"
  run python -m tools.pip_audit_exceptions audit-exceptions.json "$out/pip-audit.json"
}

# Audit the locked packages of commitlint, which never ship: npm audit fails on a known flaw of
# high or critical severity, as the window's rule for tools asks (D-1119). npm reads the lock file
# alone, so the nightly run needs no install of these packages.
commitlint_audit() {
  npm --prefix tools/commitlint audit --audit-level=high
}
