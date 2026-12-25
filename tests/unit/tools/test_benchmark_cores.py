"""Tests of the rule that chooses the CPUs of the benchmarks, other pinned steps and journeys.

The rule is the planner's of 27 November 2026, under D-1114, with the shared cache of 23 December
2026: the benchmarks take the highest CPU of each of four physical cores under one L3 cache, the
other pinned steps take every CPU of the other cores, and nothing is pinned below 16 CPUs or eight
cores. The arbiter of Phase 5 added the journeys' cores on 24 December 2026: the journeys take the
highest cores that are not timed, and the other checks keep the rest. The property tests generate
topologies with one to three hardware threads per core, CPU numbers in any order, an affinity that
may leave out CPUs, and CPUs whose topology cannot be read, and they spread the cores over caches
of any size.
"""

from collections.abc import Iterable
from dataclasses import dataclass

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from tools.benchmark_cores import (
    LEAST_CORES,
    LEAST_CPUS,
    JourneySplit,
    Part,
    Pins,
    cpu_groups,
    main,
    parse_cpu_list,
    plan_journey_split,
    plan_pins,
)

# The allocation of 27 November 2026: eight physical cores, each with two hardware threads.
NODE_CORES = tuple(
    frozenset(pair)
    for pair in ((5, 133), (6, 134), (8, 136), (9, 137), (10, 138), (11, 139), (12, 140), (13, 141))
)
NODE_AFFINITY = frozenset(cpu for core in NODE_CORES for cpu in core)
# The node's L3 caches each serve four cores, and only 8 to 11 lie whole in that allocation.
NODE_CACHES = (
    frozenset({5, 6, 133, 134}),
    frozenset({8, 9, 10, 11, 136, 137, 138, 139}),
    frozenset({12, 13, 140, 141}),
)


@dataclass(frozen=True)
class Topology:
    """A generated computer: its physical cores, the CPUs a process may use, and unread CPUs.

    Attributes:
        cores: Every physical core of the computer, each as all its CPUs.
        affinity: The CPUs that the process may use.
        unreadable: The CPUs whose list of siblings the kernel does not give.
    """

    cores: tuple[frozenset[int], ...]
    affinity: frozenset[int]
    unreadable: frozenset[int]

    def siblings(self, cpu: int) -> frozenset[int] | None:
        """Give the CPUs of a CPU's core, as the kernel's file would, or None when unread."""
        if cpu in self.unreadable:
            return None
        return next(core for core in self.cores if cpu in core)

    def usable_core_of(self, cpu: int) -> frozenset[int]:
        """Give the CPUs of a CPU's core that the process may use."""
        return next(core for core in self.cores if cpu in core) & self.affinity


@st.composite
def topologies(draw: st.DrawFn, least_cores: int = 1, least_threads: int = 1) -> Topology:
    """Draw a computer with numbered CPUs grouped in physical cores."""
    threads = draw(st.lists(st.integers(least_threads, 3), min_size=least_cores, max_size=12))
    numbers = draw(
        st.lists(st.integers(0, 255), min_size=sum(threads), max_size=sum(threads), unique=True)
    )
    cores = tuple(
        frozenset(numbers[sum(threads[:index]) : sum(threads[: index + 1])])
        for index in range(len(threads))
    )
    every_cpu = sorted(numbers)
    affinity = draw(
        st.one_of(st.just(frozenset(every_cpu)), st.frozensets(st.sampled_from(every_cpu)))
    )
    unreadable = draw(
        st.one_of(st.just(frozenset[int]()), st.frozensets(st.sampled_from(every_cpu)))
    )
    return Topology(cores=cores, affinity=affinity, unreadable=unreadable)


@st.composite
def core_lists(
    draw: st.DrawFn, least_cores: int = 0, least_cpus: int = 0
) -> tuple[frozenset[int], ...]:
    """Draw cores as physical_cores gives them: disjoint, non-empty sets of CPUs."""
    sizes = draw(
        st.lists(st.integers(1, 4), min_size=least_cores, max_size=14).filter(
            lambda sizes: sum(sizes) >= least_cpus
        )
    )
    numbers = draw(
        st.lists(st.integers(0, 511), min_size=sum(sizes), max_size=sum(sizes), unique=True)
    )
    return tuple(
        frozenset(numbers[sum(sizes[:index]) : sum(sizes[: index + 1])])
        for index in range(len(sizes))
    )


@st.composite
def cores_under_caches(
    draw: st.DrawFn, least_cores: int = LEAST_CORES
) -> tuple[tuple[frozenset[int], ...], tuple[frozenset[int], ...]]:
    """Draw cores that the rule pins, and the caches above them; a core may lie under none."""
    cores = draw(core_lists(least_cores=least_cores, least_cpus=LEAST_CPUS))
    places = draw(st.lists(st.integers(0, 3), min_size=len(cores), max_size=len(cores)))
    caches = tuple(
        frozenset(
            cpu for core, place in zip(cores, places, strict=True) if place == n for cpu in core
        )
        for n in range(1, 4)
    )
    return cores, tuple(cache for cache in caches if cache)


@dataclass(frozen=True)
class SplitRun:
    """A generated check run whose journeys got cores of their own.

    Attributes:
        cores: Every physical core of the run, each as its usable CPUs.
        caches: The L3 caches above the cores.
        asked: The number of cores that the journeys asked for.
        benchmarks: The timed CPUs of the same run without the split.
        split: The CPUs of the journeys and of the other checks.
    """

    cores: tuple[frozenset[int], ...]
    caches: tuple[frozenset[int], ...]
    asked: int
    benchmarks: tuple[int, ...]
    split: JourneySplit


@st.composite
def split_runs(draw: st.DrawFn) -> SplitRun:
    """Draw a run with room for the journeys' cores beside those of the other checks."""
    asked = draw(st.integers(1, 5))
    cores, caches = draw(cores_under_caches(least_cores=LEAST_CORES + asked))
    pins, split = plan_pins(cores, caches), plan_journey_split(cores, caches, asked)
    # The eight cores that remain may still hold fewer than 16 CPUs, which sets nothing aside.
    assume(pins is not None and split is not None)
    assert pins is not None
    assert split is not None
    return SplitRun(cores, caches, asked, pins.benchmarks, split)


def _sorted_cores(cores: Iterable[frozenset[int]]) -> list[frozenset[int]]:
    return sorted(cores, key=min)


def _numbered_cores(*sizes: int) -> tuple[frozenset[int], ...]:
    """Give cores of the given sizes, whose CPUs count up from 0 in the order of the cores."""
    return tuple(
        frozenset(range(sum(sizes[:index]), sum(sizes[: index + 1]))) for index in range(len(sizes))
    )


def test_the_node_of_27_november_times_under_the_one_cache_that_lies_whole_in_it() -> None:
    node = Topology(NODE_CORES, NODE_AFFINITY, unreadable=frozenset())

    pins = plan_pins(cpu_groups(NODE_AFFINITY, node.siblings), NODE_CACHES)

    assert pins == Pins(benchmarks=(136, 137, 138, 139), others=(5, 6, 12, 13, 133, 134, 140, 141))


def test_a_computer_whose_topology_cannot_be_read_treats_each_cpu_as_a_core() -> None:
    cores = cpu_groups(NODE_AFFINITY, lambda _cpu: None)

    pins = plan_pins(cores, caches=cores)

    assert len(cores) == len(NODE_AFFINITY)
    assert pins == Pins(benchmarks=(138, 139, 140, 141), others=tuple(sorted(NODE_AFFINITY)[:-4]))


def test_fifteen_cpus_pin_nothing() -> None:
    cores = tuple(frozenset({cpu}) for cpu in range(LEAST_CPUS - 1))

    assert plan_pins(cores, caches=()) is None


def test_sixteen_cpus_on_seven_cores_pin_nothing() -> None:
    cores = _numbered_cores(3, 3, 2, 2, 2, 2, 2)

    assert sum(len(core) for core in cores) == LEAST_CPUS
    assert plan_pins(cores, caches=()) is None


def test_ten_cores_give_the_journeys_the_two_below_the_four_timed_ones() -> None:
    split = plan_journey_split(_numbered_cores(*[2] * 10), caches=(), journey_cores=2)

    assert split == JourneySplit(journeys=(8, 9, 10, 11), checks=(*range(8), *range(12, 20)))


@pytest.mark.parametrize(
    ("sizes", "asked", "set_aside"),
    [
        pytest.param([2] * 10, 2, True, id="sixteen-cpus-on-eight-cores-remain"),
        pytest.param([2] * 10, 3, False, id="fourteen-cpus-on-seven-cores-remain"),
        pytest.param([3] * 10, 3, False, id="twenty-one-cpus-on-seven-cores-remain"),
        pytest.param(
            [1, 2, 2, 2, 2, 2, 2, 2, 2], 1, False, id="fifteen-cpus-on-eight-cores-remain"
        ),
        # Six of the ten cores are not timed, so a request for seven must not wrap around to one.
        pytest.param([2] * 10, 7, False, id="one-core-more-than-the-untimed-ones"),
    ],
)
def test_cores_are_set_aside_only_where_sixteen_cpus_on_eight_cores_remain(
    *, sizes: list[int], asked: int, set_aside: bool
) -> None:
    split = plan_journey_split(_numbered_cores(*sizes), caches=(), journey_cores=asked)

    assert (split is not None) == set_aside


def test_an_unread_cpu_joins_the_core_of_the_sibling_that_lists_it() -> None:
    topology = Topology(NODE_CORES, NODE_AFFINITY, unreadable=frozenset({138}))

    cores = cpu_groups(NODE_AFFINITY, topology.siblings)

    assert _sorted_cores(cores) == _sorted_cores(NODE_CORES)


@pytest.mark.parametrize(
    ("text", "cpus"),
    [("5,133\n", {5, 133}), ("0-3,8", {0, 1, 2, 3, 8}), ("7", {7}), ("2-2", {2})],
)
def test_a_cpu_list_names_its_cpus_and_ranges(text: str, cpus: set[int]) -> None:
    assert parse_cpu_list(text) == cpus


@pytest.mark.parametrize("text", ["", "\n", "a", "3-1", "1-2-3", "-1", "4,", "1,,2"])
def test_a_malformed_cpu_list_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match=r"."):
        parse_cpu_list(text)


@given(topologies())
def test_cores_as_read_split_only_a_core_whose_every_usable_cpu_was_unread(
    topology: Topology,
) -> None:
    expected: list[frozenset[int]] = []
    for core in topology.cores:
        usable = core & topology.affinity
        if usable - topology.unreadable:
            expected.append(usable)
        else:
            expected.extend(frozenset({cpu}) for cpu in usable)

    cores = cpu_groups(topology.affinity, topology.siblings)

    assert list(cores) == _sorted_cores(expected)


@given(core_lists())
def test_the_plan_pins_nothing_below_its_least_cpus_or_cores(
    cores: tuple[frozenset[int], ...],
) -> None:
    too_small = sum(len(core) for core in cores) < LEAST_CPUS or len(cores) < LEAST_CORES

    pins = plan_pins(cores, caches=())

    assert (pins is None) == too_small


@given(cores_under_caches())
def test_the_benchmarks_take_the_four_highest_cores_of_the_highest_cache_that_holds_four(
    computer: tuple[tuple[frozenset[int], ...], tuple[frozenset[int], ...]],
) -> None:
    cores, caches = computer
    roomy = [cache for cache in caches if sum(core <= cache for core in cores) >= 4]
    # Without a cache that holds four cores, the rule chooses among all the cores.
    chosen_from = max(roomy, key=max) if roomy else frozenset().union(*cores)

    pins = plan_pins(cores, caches)

    assert pins is not None
    timed = [core for core in cores if max(core) in pins.benchmarks]
    rest = [core for core in cores if core not in timed]
    assert len(pins.benchmarks) == len(timed) == 4
    assert list(pins.benchmarks) == sorted(max(core) for core in timed)
    assert all(core <= chosen_from for core in timed)
    assert all(max(core) < min(pins.benchmarks) for core in rest if core <= chosen_from)
    assert list(pins.others) == sorted(cpu for core in rest for cpu in core)


@given(split_runs())
def test_the_journeys_get_the_number_of_whole_cores_asked_for_the_highest_untimed_ones(
    run: SplitRun,
) -> None:
    journeys = [core for core in run.cores if core & set(run.split.journeys)]
    untimed = [core for core in run.cores if max(core) not in run.benchmarks]
    left = [core for core in untimed if core not in journeys]

    assert len(journeys) == run.asked
    assert list(run.split.journeys) == sorted(cpu for core in journeys for cpu in core)
    assert all(core in untimed for core in journeys)
    assert all(max(core) < min(max(taken) for taken in journeys) for core in left)


@given(split_runs())
def test_the_journeys_and_the_other_checks_together_hold_every_cpu_once(run: SplitRun) -> None:
    every_cpu = sorted(cpu for core in run.cores for cpu in core)

    assert sorted(run.split.journeys + run.split.checks) == every_cpu


@given(split_runs())
def test_the_rule_read_from_the_cpus_of_the_other_checks_times_on_the_same_four(
    run: SplitRun,
) -> None:
    left = frozenset(run.split.checks)
    cores = [core for core in run.cores if core <= left]
    caches = [cache & left for cache in run.caches if cache & left]

    pins = plan_pins(cores, caches)

    assert pins is not None
    assert pins.benchmarks == run.benchmarks


@given(topologies(least_cores=LEAST_CORES, least_threads=2))
def test_no_other_pinned_cpu_shares_a_readable_core_with_a_benchmark(topology: Topology) -> None:
    pins = plan_pins(cpu_groups(topology.affinity, topology.siblings), caches=())

    assume(pins is not None)
    assert pins is not None
    read = [cpu for cpu in pins.benchmarks if topology.usable_core_of(cpu) - topology.unreadable]
    assert set(pins.benchmarks) | set(pins.others) <= topology.affinity
    assert len({min(topology.usable_core_of(cpu)) for cpu in read}) == len(read)
    assert all(not topology.usable_core_of(cpu) & set(pins.others) for cpu in read)
    assert all(cpu == max(topology.usable_core_of(cpu)) for cpu in read)


@pytest.mark.parametrize(
    ("part", "printed"),
    [(Part.BENCHMARKS, "138,139,140,141\n"), (Part.OTHERS, "5,6,8,9,133,134,136,137\n")],
)
def test_the_tool_prints_the_cpus_of_the_part_it_is_asked_for(
    part: Part, printed: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    node = Pins(benchmarks=(138, 139, 140, 141), others=(5, 6, 8, 9, 133, 134, 136, 137))
    monkeypatch.setattr("tools.benchmark_cores.pins_of_this_process", lambda: node)

    status = main([part.value])

    assert status == 0
    assert capsys.readouterr().out == printed


@pytest.mark.parametrize(
    ("part", "printed"), [(Part.JOURNEYS, "4,5,132,133\n"), (Part.CHECKS, "6,7,134,135\n")]
)
def test_the_tool_prints_each_part_of_the_split_for_the_cores_it_is_given(
    part: Part, printed: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    splits = {2: JourneySplit(journeys=(4, 5, 132, 133), checks=(6, 7, 134, 135))}
    monkeypatch.setattr("tools.benchmark_cores.journey_split_of_this_process", splits.get)

    status = main([part.value, "--cores=2"])

    assert status == 0
    assert capsys.readouterr().out == printed


@pytest.mark.parametrize("arguments", [["benchmarks"], ["checks", "--cores=8"]])
def test_the_tool_prints_an_empty_line_where_nothing_is_pinned_or_set_aside(
    arguments: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("tools.benchmark_cores.pins_of_this_process", lambda: None)
    monkeypatch.setattr(
        "tools.benchmark_cores.journey_split_of_this_process", lambda _journey_cores: None
    )

    status = main(arguments)

    assert status == 0
    assert capsys.readouterr().out == "\n"


# The last value is a full-width 8, which int() reads as 8.
@pytest.mark.parametrize(
    "cores", ["0", "00", "-1", "1.5", "eight", "", " 8", "1_0", "--help", "\uff18"]
)
def test_the_tool_refuses_a_number_of_cores_that_is_no_whole_number_of_at_least_1(
    cores: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["checks", f"--cores={cores}"])

    assert stop.value.code == 2
    assert f"«{cores}» is no whole number of at least 1" in capsys.readouterr().err


@pytest.mark.parametrize("arguments", [["journeys"], ["checks"], ["others", "--cores=8"]])
def test_only_the_parts_of_the_split_take_a_number_of_cores_and_both_need_it(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(arguments)

    assert stop.value.code == 2
    assert "«journeys» and «checks» need --cores" in capsys.readouterr().err


def test_the_help_shows_each_example_command_on_a_line_of_its_own(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--help"])

    lines = [line.strip() for line in capsys.readouterr().out.splitlines()]
    assert stop.value.code == 0
    assert "python -m tools.benchmark_cores benchmarks    # 136,137,138,139" in lines
    assert "python -m tools.benchmark_cores others        # 5,6,12,13,133,134,140,141" in lines
    assert "python -m tools.benchmark_cores journeys --cores=2    # 8,9,10,11" in lines
