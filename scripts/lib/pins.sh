#!/usr/bin/env bash
# Give the taskset prefix that pins the benchmarks or the nightly run's mutmut, from
# tools/benchmark_cores.py.
#
# scripts/check.sh and scripts/nightly.sh both pin their benchmarks, and the nightly run also
# pins mutmut beside them. The rule that picks the CPUs lives once, in the tool, and this file
# only turns the tool's list into a prefix (D-1119). The benchmarks take one hardware thread on
# each of four physical cores, and mutmut keeps off both threads of those cores, since two
# threads of one core share its execution units.

# Set the array named by the second argument to `taskset -c <cpus>` for the part that the first
# argument names, «benchmarks» or «others». The array stays empty where taskset is missing or
# the tool prints no CPU, as on a computer with fewer than 16 CPUs. The function fails when the
# tool fails, so a broken rule fails its step instead of timing a budget on any core. `read -a`
# sets the array by its name, which also works in macOS's bash 3.2.
pin_for() {
  local cpus=
  if command -v taskset >/dev/null; then
    cpus=$(uv run --no-sync python -m tools.benchmark_cores "$1") || return 1
  fi
  read -r -a "$2" <<<"${cpus:+taskset -c $cpus}"
}
