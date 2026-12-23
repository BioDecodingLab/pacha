"""Choose the CPUs that time the benchmarks and the CPUs that the run's other pinned steps take.

The test strategy times the benchmarks on four pinned cores, so that their timings approach the
reference laptop of TC-4, which has four CPU cores (D-1119 in docs/decisions.md, under «Rules of
the code»). Linux numbers each hardware thread as a CPU, and on the node each physical core runs
two of them, which share the core's execution units. Work on one thread can therefore slow a
benchmark on the other, and the old pin gave the nightly run's mutmut the other threads of the
timed cores. The planner decided the rule below on 27 November 2026, reopenable under D-1114
(docs/decisions.md, under «How the coding runs»), and the shared cache of point 1 joined it on 23
December 2026:

1. The benchmarks take four physical cores that share one L3 cache, the largest cache of the
   chip, and on each of them its highest CPU, so ONNX Runtime still runs four threads. Among the
   caches that hold four usable cores, the rule takes the one with the highest CPU number, and
   its four highest cores. Where no cache holds four, it takes the four highest cores of all.
2. The other pinned steps take every CPU of the other cores, and neither thread of a timed core.
3. Nothing is pinned when the process may use fewer than 16 CPUs or fewer than eight physical
   cores. A CPU whose topology cannot be read joins the core of a readable sibling that lists
   it, and otherwise counts as a core of its own.

The shared cache keeps all four cores at work. In the nightly run of 23 December 2026, the four
highest cores lay two and two under two caches, and the detector took 4.9 s a photo where QA-3
allows 2.88 s. In a repeat, another job of the node filled the rest of one cache, and Linux left
the detector's four threads on the two cores of the other. Four cores of one cache took 1.9 s.

scripts/lib/pins.sh turns the printed list into a taskset prefix for both scripts. The tool prints
the CPUs of one part on one line, which stays empty where the rule pins nothing. For the CPUs of
the nightly run of 27 November 2026, it prints the following:

    python -m tools.benchmark_cores benchmarks    # 136,137,138,139
    python -m tools.benchmark_cores others        # 5,6,12,13,133,134,140,141
"""

import argparse
import os
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final

SYSTEM_CPUS: Final = Path("/sys/devices/system/cpu")
# The rule pins only a process that may use 16 CPUs on eight physical cores or more, as on the
# node: four timed cores need four more for mutmut beside them, and a smaller computer, such as
# an agent's laptop, pins nothing.
LEAST_CPUS: Final = 16
LEAST_CORES: Final = 8
# TC-4's reference laptop has four CPU cores.
TIMED_CORES: Final = 4

type Siblings = Callable[[int], frozenset[int] | None]
"""Gives the CPUs that share a core, or a cache, with a CPU; None when the kernel names none."""


class Part(Enum):
    """The part of a run whose CPUs the tool prints."""

    BENCHMARKS = "benchmarks"
    OTHERS = "others"


@dataclass(frozen=True)
class Pins:
    """The CPUs of each part of a run; the two parts share no physical core.

    Attributes:
        benchmarks: One CPU on each of the four timed cores, in ascending order.
        others: Every CPU of the other cores, in ascending order.
    """

    benchmarks: tuple[int, ...]
    others: tuple[int, ...]

    def of(self, part: Part) -> tuple[int, ...]:
        """Give the CPUs of one part.

        Args:
            part: The benchmarks or the other pinned steps.

        Returns:
            The part's CPUs, in ascending order.
        """
        return self.benchmarks if part is Part.BENCHMARKS else self.others


def parse_cpu_list(text: str) -> frozenset[int]:
    """Read a CPU list in the kernel's list format, such as «5,133» or «0-1,4».

    Args:
        text: The list, as a file of the kernel's topology holds it.

    Returns:
        The CPUs that the list names.

    Raises:
        ValueError: The text is not a list of CPU numbers and ranges.
    """
    cpus: set[int] = set()
    for item in text.strip().split(","):
        first, _, last = item.partition("-")
        low = int(first)
        high = int(last) if last else low
        if not 0 <= low <= high:
            msg = f"{item!r} is no CPU range"
            raise ValueError(msg)
        cpus.update(range(low, high + 1))
    return frozenset(cpus)


def read_siblings(cpu: int, system: Path = SYSTEM_CPUS) -> frozenset[int] | None:
    """Read the CPUs that share a physical core with one CPU, the CPU itself included.

    Args:
        cpu: The CPU's number.
        system: The kernel's folder of CPUs, replaced in tests.

    Returns:
        The CPUs of the core, or None when the kernel gives no readable list.
    """
    return _read_cpu_list(system / f"cpu{cpu}" / "topology" / "thread_siblings_list")


def read_cache_sharers(cpu: int, system: Path = SYSTEM_CPUS) -> frozenset[int] | None:
    """Read the CPUs that share an L3 cache with one CPU, the CPU itself included.

    Args:
        cpu: The CPU's number.
        system: The kernel's folder of CPUs, replaced in tests.

    Returns:
        The CPUs under the cache, or None on a computer without an L3 cache or a readable list.
    """
    # The kernel numbers a CPU's caches from 0. The first level has two, one for data and one for
    # instructions, so index 3 is the L3 cache.
    return _read_cpu_list(system / f"cpu{cpu}" / "cache" / "index3" / "shared_cpu_list")


def _read_cpu_list(path: Path) -> frozenset[int] | None:
    try:
        return parse_cpu_list(path.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return None


def cpu_groups(affinity: Iterable[int], siblings: Siblings) -> tuple[frozenset[int], ...]:
    """Group the CPUs that the process may use by the physical core, or the cache, they share.

    A CPU without a readable list still joins the group of a sibling that lists it, so the
    choice keeps both threads of a core together whenever one of them can be read.

    Args:
        affinity: The CPUs that the process may use.
        siblings: Gives the CPUs of a CPU's core or cache, or None when it cannot be read.

    Returns:
        The groups, each as its CPUs within the affinity, ordered by their lowest CPU.
    """
    usable = frozenset(affinity)
    groups: list[frozenset[int]] = []
    for cpu in sorted(usable):
        group = {cpu} | ((siblings(cpu) or frozenset()) & usable)
        for known in [known for known in groups if known & group]:
            groups.remove(known)
            group |= known
        groups.append(frozenset(group))
    return tuple(sorted(groups, key=min))


def plan_pins(cores: Sequence[frozenset[int]], caches: Sequence[frozenset[int]]) -> Pins | None:
    """Apply the rule at the head of this file to the cores of a process.

    Args:
        cores: The physical cores, each as its usable CPUs; no CPU lies on two cores.
        caches: The L3 caches, each as the usable CPUs under it; no CPU lies under two caches.

    Returns:
        The CPUs of each part, or None when the process has too few CPUs or cores to pin.
    """
    if sum(len(core) for core in cores) < LEAST_CPUS or len(cores) < LEAST_CORES:
        return None
    timed = _timed_cores(cores, caches)
    rest = [core for core in cores if core not in timed]
    return Pins(
        benchmarks=tuple(sorted(max(core) for core in timed)),
        others=tuple(sorted(cpu for core in rest for cpu in core)),
    )


def _timed_cores(
    cores: Sequence[frozenset[int]], caches: Sequence[frozenset[int]]
) -> list[frozenset[int]]:
    """Choose the four timed cores, all under one L3 cache wherever a cache holds four."""
    ranked = sorted(cores, key=max)
    by_cache = [[core for core in ranked if core <= cache] for cache in caches]
    roomy = [sharing for sharing in by_cache if len(sharing) >= TIMED_CORES]
    # Each list keeps the rank of its cores, so its last core holds its highest CPU.
    return max(roomy, key=lambda sharing: max(sharing[-1]), default=ranked)[-TIMED_CORES:]


def pins_of_this_process(system: Path = SYSTEM_CPUS) -> Pins | None:
    """Choose the pins for the CPUs that this process may use.

    Args:
        system: The kernel's folder of CPUs, replaced in tests.

    Returns:
        The CPUs of each part, or None where the system gives no affinity, as on macOS and
        Windows, or the rule pins nothing.
    """
    affinity = getattr(os, "sched_getaffinity", None)
    if affinity is None:
        return None
    usable = affinity(0)
    return plan_pins(
        cpu_groups(usable, lambda cpu: read_siblings(cpu, system)),
        cpu_groups(usable, lambda cpu: read_cache_sharers(cpu, system)),
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Print the CPUs of one part as a comma-separated list, or nothing.

    Args:
        argv: The command-line arguments without the program's name.

    Returns:
        0, since a computer that cannot be pinned prints an empty list.
    """
    # The raw formatter keeps the docstring's lines, so --help shows each example command on a
    # line of its own instead of folding both into one paragraph.
    parser = argparse.ArgumentParser(
        prog="python -m tools.benchmark_cores",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("part", type=Part, help="«benchmarks» or «others»")
    arguments = parser.parse_args(argv)
    pins = pins_of_this_process()
    cpus = pins.of(arguments.part) if pins else ()
    print(",".join(map(str, cpus)))  # noqa: T201 -- scripts/lib/pins.sh reads this list.
    return 0


if __name__ == "__main__":
    sys.exit(main())
