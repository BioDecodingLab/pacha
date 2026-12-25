"""Tests of the benchmarks' pins against the kernel's topology files and through pins.sh.

tools/benchmark_cores.py reads each CPU's thread_siblings_list, and the shared_cpu_list of its L3
cache, under /sys/devices/system/cpu. The first tests lay out such a folder in a temporary folder,
and one reads the real kernel. The next ones source scripts/lib/pins.sh, as scripts/check.sh and
scripts/nightly.sh do, with a fake uv that records its arguments and prints a fixed list for each
part, and a fake taskset that records its own and runs the rest. The last ones run the pins of
check_benchmarks in check.sh and of the benchmarks and the mutation step in nightly.sh, with the
same fakes. One more runs the mutation step with a fake uv that notes the environment it gets.
"""

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tools.benchmark_cores import (
    Pins,
    pins_of_this_process,
    read_cache_sharers,
    read_siblings,
)

REPOSITORY = Path(__file__).resolve().parents[3]
PINS_LIBRARY = REPOSITORY / "scripts" / "lib" / "pins.sh"
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
NIGHTLY_SCRIPT = REPOSITORY / "scripts" / "nightly.sh"
BASH = shutil.which("bash") or "bash"
# The allocation of 27 November 2026: CPU n and CPU n + 128 are the two threads of one core, and
# each four cores, such as 8 to 11, share one L3 cache.
NODE_THREADS = (5, 6, 8, 9, 10, 11, 12, 13)
NODE_PINS = Pins(benchmarks=(136, 137, 138, 139), others=(5, 6, 12, 13, 133, 134, 140, 141))


def _write_siblings(system: Path, cpu: int, text: str) -> None:
    topology = system / f"cpu{cpu}" / "topology"
    topology.mkdir(parents=True)
    (topology / "thread_siblings_list").write_text(text, encoding="ascii")


def _write_cache_sharers(system: Path, cpu: int, text: str) -> None:
    cache = system / f"cpu{cpu}" / "cache" / "index3"
    cache.mkdir(parents=True)
    (cache / "shared_cpu_list").write_text(text, encoding="ascii")


def _node_system(system: Path) -> None:
    for core in NODE_THREADS:
        first = core - core % 4
        for cpu in (core, core + 128):
            _write_siblings(system, cpu, f"{core},{core + 128}\n")
            _write_cache_sharers(system, cpu, f"{first}-{first + 3},{first + 128}-{first + 131}\n")


def test_the_siblings_come_from_the_kernels_file_of_each_cpu(tmp_path: Path) -> None:
    _write_siblings(tmp_path, 5, "5,133\n")
    _write_siblings(tmp_path, 7, "6-7\n")

    assert read_siblings(5, tmp_path) == frozenset({5, 133})
    assert read_siblings(7, tmp_path) == frozenset({6, 7})


def test_the_cache_sharers_come_from_the_kernels_file_of_the_l3_cache(tmp_path: Path) -> None:
    _write_cache_sharers(tmp_path, 110, "108-111,236-239\n")

    sharers = read_cache_sharers(110, tmp_path)

    assert sharers == frozenset({108, 109, 110, 111, 236, 237, 238, 239})


@pytest.mark.parametrize("read", [read_siblings, read_cache_sharers])
def test_a_missing_or_malformed_file_names_no_cpu(
    read: Callable[[int, Path], frozenset[int] | None], tmp_path: Path
) -> None:
    _write_siblings(tmp_path, 9, "nine\n")
    _write_cache_sharers(tmp_path, 9, "nine\n")

    assert read(8, tmp_path) is None
    assert read(9, tmp_path) is None


def test_the_process_pins_by_the_node_files_it_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _node_system(tmp_path)
    affinity = {cpu for first in NODE_THREADS for cpu in (first, first + 128)}
    monkeypatch.setattr(os, "sched_getaffinity", lambda _pid: affinity, raising=False)

    assert pins_of_this_process(tmp_path) == NODE_PINS


def test_a_system_without_affinity_pins_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _node_system(tmp_path)
    monkeypatch.delattr(os, "sched_getaffinity", raising=False)

    assert pins_of_this_process(tmp_path) is None


def test_the_real_kernels_pins_keep_mutmut_off_the_benchmarks_cores() -> None:
    pins = pins_of_this_process()

    if pins is None:
        pytest.skip("this computer has too few CPUs or cores to pin, or gives no affinity")
    timed_cores = {cpu for timed in pins.benchmarks for cpu in read_siblings(timed) or {timed}}
    assert set(pins.benchmarks) | set(pins.others) <= _affinity()
    assert not timed_cores & set(pins.others)


def _affinity() -> set[int]:
    """Give the CPUs that this process may use, which Linux alone of PACHA's systems reports.

    pins_of_this_process returns None on macOS and Windows, so the test skips before it calls
    this function there. The function tests sys.platform, because mypy, which checks the code
    as each system, skips a call behind that test on the systems that lack it (D-1119).
    """
    if sys.platform == "linux":
        return os.sched_getaffinity(0)
    raise NotImplementedError(sys.platform)


def _fake_tools(
    folder: Path,
    *,
    benchmarks: str = "",
    others: str = "",
    failing: str | None = None,
    taskset: bool = True,
) -> Path:
    """Write a fake uv, and a fake taskset if asked, into a folder that becomes the whole PATH.

    Args:
        folder: The folder to create.
        benchmarks: The list that the fake tool prints for the benchmarks.
        others: The list that the fake tool prints for the other pinned steps.
        failing: The part for which the fake tool ends with status 1, if any.
        taskset: Whether to write the fake taskset.

    Returns:
        The file in which each fake writes one line per call, its name first for taskset.
    """
    folder.mkdir()
    calls = folder / "calls"
    uv = folder / "uv"
    branches = "".join(
        f'  *"tools.benchmark_cores {part}") printf "%s\\n" "{cpus}"; '
        f"exit {1 if part == failing else 0} ;;\n"
        for part, cpus in (("benchmarks", benchmarks), ("others", others))
    )
    uv.write_text(
        f'#!/bin/sh\necho "$*" >> "{calls}"\ncase "$*" in\n{branches}esac\n', encoding="utf-8"
    )
    uv.chmod(0o755)
    if taskset:
        fake_taskset = folder / "taskset"
        fake_taskset.write_text(
            f'#!/bin/sh\necho "taskset $*" >> "{calls}"\nshift 2\nexec "$@"\n', encoding="utf-8"
        )
        fake_taskset.chmod(0o755)
    return calls


def _calls(calls: Path) -> list[str]:
    return calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []


def _pin_for(folder: Path, part: str) -> subprocess.CompletedProcess[str]:
    """Call pin_for inside a function with a local array, as check_benchmarks does."""
    script = (
        '. "$1"\n'
        "caller() {\n"
        "  local pin=(stale)\n"
        '  pin_for "$2" pin || return 3\n'
        '  printf "<%s>\\n" "${pin[@]}"\n'
        "}\n"
        'caller "$@"; status=$?\n'
        'echo "global ${pin-unset}"\n'
        'exit "$status"\n'
    )
    return subprocess.run(  # noqa: S603 -- the test runs its own script in bash.
        [BASH, "-c", script, "run", str(PINS_LIBRARY), part],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": str(folder)},
        timeout=60,
    )


# The program runs both scripts only on the node and on Linux or macOS machines, and bash with a
# shell's fake programs needs a POSIX system, so these tests skip the Windows job (D-1119).
needs_posix = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake programs are POSIX shell scripts"
)


@needs_posix
def test_pin_for_prefixes_taskset_with_the_cpus_that_the_tool_prints(tmp_path: Path) -> None:
    calls = _fake_tools(tmp_path / "bin", benchmarks="138,139,140,141")

    shown = _pin_for(tmp_path / "bin", "benchmarks")

    assert shown.returncode == 0
    assert shown.stdout.splitlines() == ["<taskset>", "<-c>", "<138,139,140,141>", "global unset"]
    assert _calls(calls) == ["run --no-sync python -m tools.benchmark_cores benchmarks"]


@needs_posix
def test_pin_for_gives_no_prefix_when_the_tool_prints_no_cpu(tmp_path: Path) -> None:
    _fake_tools(tmp_path / "bin")

    shown = _pin_for(tmp_path / "bin", "others")

    assert shown.returncode == 0
    assert shown.stdout.splitlines() == ["<>", "global unset"]


@needs_posix
def test_pin_for_asks_nothing_where_taskset_is_missing(tmp_path: Path) -> None:
    calls = _fake_tools(tmp_path / "bin", benchmarks="138,139,140,141", taskset=False)

    shown = _pin_for(tmp_path / "bin", "benchmarks")

    assert shown.returncode == 0
    assert shown.stdout.splitlines() == ["<>", "global unset"]
    assert _calls(calls) == []


@needs_posix
def test_pin_for_fails_when_the_tool_fails(tmp_path: Path) -> None:
    _fake_tools(tmp_path / "bin", failing="benchmarks")

    shown = _pin_for(tmp_path / "bin", "benchmarks")

    assert shown.returncode == 3


def _shell_part(script: Path, first_line: str, last_line: str) -> str:
    """Give the lines of a script from one whole line to the first whole line after it.

    Args:
        script: The script to read.
        first_line: The part's first line, such as a function's opening line.
        last_line: The part's last line, such as the closing brace of that function.

    Returns:
        The part, both lines included.
    """
    text = script.read_text(encoding="utf-8")
    pattern = rf"^{re.escape(first_line)}$.*?^{re.escape(last_line)}$"
    match = re.search(pattern, text, re.MULTILINE | re.DOTALL)
    assert match, f"{script.name} holds no part from «{first_line}» to «{last_line}»"
    return match[0]


def _run_parts(folder: Path, parts: list[str], then: str) -> subprocess.CompletedProcess[str]:
    """Run parts of a script after pins.sh, with the scripts' shell options, then one command."""
    script = 'set -uo pipefail\n. "$1"\n' + "\n".join(parts) + f"\n{then}\n"
    return subprocess.run(  # noqa: S603 -- the test runs parts of the repository's scripts in bash.
        [BASH, "-c", script, "run", str(PINS_LIBRARY)],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": str(folder)},
        timeout=60,
    )


def _check_benchmarks() -> str:
    return _shell_part(CHECK_SCRIPT, "check_benchmarks() {", "}")


def _nightly_pins() -> str:
    return _shell_part(NIGHTLY_SCRIPT, "BENCHMARK_PIN=()", "fi")


@needs_posix
def test_check_benchmarks_times_the_benchmarks_on_the_cpus_of_the_rule(tmp_path: Path) -> None:
    calls = _fake_tools(tmp_path / "bin", benchmarks="138,139,140,141")

    shown = _run_parts(tmp_path / "bin", [_check_benchmarks()], "check_benchmarks")

    asked, pinned, timed = _calls(calls)
    assert shown.returncode == 0
    assert asked == "run --no-sync python -m tools.benchmark_cores benchmarks"
    assert pinned.startswith("taskset -c 138,139,140,141 uv run --no-sync pytest ")
    assert "--benchmark-only" in timed
    assert timed == pinned.removeprefix("taskset -c 138,139,140,141 uv ")


@needs_posix
def test_check_benchmarks_fails_before_any_benchmark_when_the_rule_fails(tmp_path: Path) -> None:
    calls = _fake_tools(tmp_path / "bin", benchmarks="138,139,140,141", failing="benchmarks")

    shown = _run_parts(tmp_path / "bin", [_check_benchmarks()], "check_benchmarks")

    assert shown.returncode != 0
    assert _calls(calls) == ["run --no-sync python -m tools.benchmark_cores benchmarks"]


@needs_posix
def test_the_nightly_pins_the_benchmarks_and_mutmut_to_the_cpus_of_each_part(
    tmp_path: Path,
) -> None:
    # The two parts print different lists, so a pin that reaches the wrong array or the wrong
    # step shows. The nightly's own `run` comes along, since the mutation step calls it.
    calls = _fake_tools(tmp_path / "bin", benchmarks="138,139,140,141", others="5,6,133,134")
    parts = [
        _shell_part(NIGHTLY_SCRIPT, "run() {", "}"),
        _nightly_pins(),
        _shell_part(NIGHTLY_SCRIPT, "benchmarks() {", "}"),
        _shell_part(NIGHTLY_SCRIPT, "mutation() {", "}"),
    ]

    shown = _run_parts(tmp_path / "bin", parts, "benchmarks && mutation")

    pinned = [call.split()[:9] for call in _calls(calls) if call.startswith("taskset ")]
    assert shown.returncode == 0
    assert pinned == [
        ["taskset", "-c", "138,139,140,141", "uv", "run", "--no-sync", "pytest", "-p", "no:xdist"],
        [
            "taskset",
            "-c",
            "5,6,133,134",
            "uv",
            "run",
            "--no-sync",
            "python",
            "-m",
            "tools.mutation_run",
        ],
    ]


@needs_posix
def test_the_mutation_step_hands_its_tool_one_thread_a_library_and_no_git_configuration(
    tmp_path: Path,
) -> None:
    # Without the limits, each process of the step held 113 threads on 24 December 2026, one per
    # CPU. The fake uv shows what a process receives, since a variable that the step sets and
    # never exports reaches none.
    folder = tmp_path / "bin"
    folder.mkdir()
    received = folder / "received"
    uv = folder / "uv"
    uv.write_text(
        '#!/bin/sh\ncase "$*" in\n*tools.mutation_run*)\n'
        '  echo "$OPENBLAS_NUM_THREADS $OMP_NUM_THREADS $RAYON_NUM_THREADS $GIT_CONFIG_GLOBAL"'
        f' > "{received}" ;;\nesac\n',
        encoding="utf-8",
    )
    uv.chmod(0o755)
    parts = [
        _shell_part(NIGHTLY_SCRIPT, "run() {", "}"),
        _shell_part(NIGHTLY_SCRIPT, "mutation() {", "}"),
    ]

    shown = _run_parts(folder, parts, "mutation")

    assert shown.returncode == 0, shown.stderr
    assert received.read_text(encoding="utf-8").split() == ["1", "1", "1", "/dev/null"]


@needs_posix
@pytest.mark.parametrize("failing", ["benchmarks", "others"])
def test_the_nightly_stops_before_its_first_step_when_the_rule_fails(
    tmp_path: Path, failing: str
) -> None:
    _fake_tools(tmp_path / "bin", benchmarks="138,139,140,141", others="5,6", failing=failing)
    nightly = NIGHTLY_SCRIPT.read_text(encoding="utf-8")
    first_step = re.search(r"^step(_beside)? ", nightly, re.MULTILINE)

    shown = _run_parts(tmp_path / "bin", [_nightly_pins()], 'echo "first step"')

    assert shown.returncode == 1
    assert shown.stdout.splitlines() == [
        "tools/benchmark_cores.py failed to choose the CPUs of the benchmarks and of mutmut"
    ]
    assert first_step
    assert nightly.index(_nightly_pins()) < first_step.start()
