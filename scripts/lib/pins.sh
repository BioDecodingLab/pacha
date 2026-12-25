#!/usr/bin/env bash
# Hand the CPU lists of tools/benchmark_cores.py to taskset, for the benchmarks, the nightly run's
# mutmut and the window's journeys.
#
# scripts/check.sh and scripts/nightly.sh both pin their benchmarks, and the nightly run also
# pins mutmut beside them. The rule that picks the CPUs lives once, in the tool, and this file
# only passes the tool's lists on (D-1119). The benchmarks take one hardware thread on each of
# four physical cores, and mutmut keeps off both threads of those cores, since two threads of one
# core share its execution units.
#
# A run of scripts/check.sh whose environment sets PACHA_JOURNEY_CORES, such as 8, gives the
# journeys that number of physical cores, and its other checks keep off them. The journeys can then
# run beside those checks, and each still ends within its time limit. The arbiter ruled the variable
# on 24 December 2026 under D-1114. Eight cores are 16 CPUs on the node, where each core runs two
# hardware threads.

# Set the array named by the second argument to `taskset -c <cpus>` for the part that the first
# argument names, «benchmarks» or «others». The array stays empty where taskset is missing or
# the tool prints no CPU, as on a computer with fewer than 16 CPUs. The function fails when the
# tool fails, so a broken rule fails its step instead of timing a budget on any core. `read -a`
# sets the array by its name, which also works in macOS's bash 3.2.
pin_for() {
  local cpus=
  if command -v taskset >/dev/null; then
    cpus=$(_cpus_of "$1") || return 1
  fi
  read -r -a "$2" <<<"${cpus:+taskset -c $cpus}"
}

# Print the tool's list for a part, such as `_cpus_of journeys --cores=8`.
_cpus_of() {
  uv run --no-sync python -m tools.benchmark_cores "$@"
}

# The journeys' CPUs while the run sets cores aside for them, and empty while the journeys wait for
# the other checks. The assignment clears a value that the environment may hold.
JOURNEY_CPUS=

# Set aside the cores that PACHA_JOURNEY_CORES asks for. The calling shell moves to the CPUs of the
# other checks, which every check that it starts later inherits, and JOURNEY_CPUS keeps the
# journeys' CPUs for move_to_journey_cores. The function reads both lists before the move, because
# the tool chooses among the CPUs of the shell that calls it.
#
# Without the variable, the function changes nothing. Where taskset is missing, as on macOS, or
# where too few CPUs would remain for the other checks, it prints the reason and changes nothing.
# It fails when the tool refuses the variable's value, and when the tool or taskset fails, so a
# wrong value stops the run instead of silently bringing the slower order.
set_journey_cores_aside() {
  local cores=${PACHA_JOURNEY_CORES:-} checks journeys
  if [ -z "$cores" ]; then
    return 0
  fi
  checks=$(_cpus_of checks "--cores=$cores") || return 1
  journeys=$(_cpus_of journeys "--cores=$cores") || return 1
  if ! command -v taskset >/dev/null; then
    echo "taskset is missing, so the journeys wait for the other checks"
    return 0
  fi
  if [ -z "$checks" ]; then
    echo "with $cores cores for the journeys, fewer than 16 CPUs or eight physical cores would" \
      "remain for the other checks, so the journeys wait for them"
    return 0
  fi
  _move_shell_to "$checks" || return 1
  JOURNEY_CPUS=$journeys
  echo "the journeys run on the CPUs $journeys, and the other checks on $checks"
}

# Move the calling subshell, and whatever it starts later, to the journeys' CPUs. Only a run whose
# JOURNEY_CPUS holds a list may call this function.
move_to_journey_cores() {
  _move_shell_to "$JOURNEY_CPUS"
}

# Move the calling shell to a list of CPUs. In a subshell, $$ still names the script's main shell,
# so the function reads BASHPID. macOS's bash 3.2 lacks that variable, but no run on macOS calls the
# function, because macOS has no taskset. taskset prints the old and the new list, which no one
# reads.
_move_shell_to() {
  taskset -cp "$1" "$BASHPID" >/dev/null
}
