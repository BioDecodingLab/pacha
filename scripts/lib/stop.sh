#!/usr/bin/env bash
# Stop a check run that a signal ends, so the run says why and leaves no check behind.
#
# On 17 November 2026 another shell on the node ran «pkill -f scripts/check.sh» while main's
# checks ran. The script and its subshells died at once without a line, so the program read
# main as failed with an empty log. The check «pre-commit» lost its parent and ran on alone,
# writing into build/checks/ (D-1119). scripts/check.sh calls stop_on_signal before its first
# check, and the trap then names the signal and stops the run's checks.

# Print the process id of every process below the given one, each before its own children.
# One snapshot of ps lists every process with its parent, so the walk costs one call however
# many checks run. A pgrep per process took 8 s for 36 checks on the node, and a second
# Ctrl-C went unheard all that time.
descendants() {
  ps -A -o pid= -o ppid= | awk -v root="$1" '
    function walk(parent, count, ids, index_) {
      count = split(children[parent], ids, " ")
      for (index_ = 1; index_ <= count; index_++) {
        print ids[index_]
        walk(ids[index_])
      }
    }
    { children[$2] = children[$2] " " $1 }
    END { walk(root) }'
}

# Name the signal, stop the run's checks and exit as a shell does when that signal kills it.
# A process whose parent died keeps its process group, as the check «pre-commit» did, so a
# run that leads its own group, as the program on the node starts it, stops that whole group.
# A run started inside another shell shares that shell's group, so it stops its descendants
# only and spares the shell.
stop_run() {
  local signal=$1
  local processes
  # The run itself ignores the signals from here on, so the TERM it sends to its own group and
  # a second Ctrl-C both leave it free to exit with its own status.
  trap '' INT TERM HUP
  echo "check.sh stopped on SIG$signal before its checks ended, so this run gives no verdict."
  processes=$(descendants "$$")
  if [ "$(ps -o pgid= -p "$$" | tr -d ' ')" = "$$" ]; then
    kill -TERM -- "-$$" 2>/dev/null
  fi
  if [ -n "$processes" ]; then
    # shellcheck disable=SC2086 # each process id must reach kill as an argument of its own.
    kill -TERM $processes 2>/dev/null
  fi
  exit $((128 + $(kill -l "$signal")))
}

# Trap the signals that end a run: Ctrl-C, kill and pkill, and a closed terminal.
stop_on_signal() {
  local signal
  for signal in INT TERM HUP; do
    # shellcheck disable=SC2064 # the trap must keep the signal's name of this pass.
    trap "stop_run $signal" "$signal"
  done
}
