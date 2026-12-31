"""Tests of tools/mutation_run.py against the real mutmut, on an invented project (D-1119).

The project holds four scored functions, two of which call a third, tests that kill some of
their mutants, a test that kills none, and a test that reaches no scored function. Some runs take
other tests instead, such as two that share a pool of threads. mutmut belongs to the group
«nightly», so these tests run in the nightly run and skip where the group is not installed.
"""

import contextlib
import json
import os
import signal
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Final

import pytest
from pydantic import BaseModel, ConfigDict

pytest.importorskip("mutmut", reason="only the nightly run installs mutmut (D-1119)")

# Windows has no process groups to kill. mypy, which checks the code as Windows too, follows only
# a test of sys.platform, and mutmut itself never runs there, so the line above skips the module.
assert sys.platform != "win32"

REPOSITORY: Final = Path(__file__).resolve().parents[3]
# Both runs start in the project's folder with two workers. mutmut's own script does no more than
# the first line does.
MUTMUT_ALONE: Final = "from mutmut.__main__ import cli; cli(['run', '--max-children', '2'])"
TOOL: Final = "from tools.mutation_run import main; main(['2'])"
# mutmut's own command takes names of mutants, which the tool's main never passes, so this run
# gives it the tool's runner.
TOOL_ON_THE_MUTANTS_OF_THE_QUORUM: Final = """
from tools.mutation_run import PytestRunner, SharingRunner, command

command.get_mutant_runner = lambda workers: SharingRunner(workers, PytestRunner())
command.cli(["run", "--max-children", "2", "scored.rule.x_has_quorum*"])
"""
SETTINGS: Final = """
[tool.mutmut]
source_paths = ["src/scored/"]
pytest_add_cli_args_test_selection = ["tests/"]
"""
SCORED: Final = """
def points(votes: int, weight: int) -> int:
    if votes > 2:
        return votes * weight
    return 0


def points_of_both(first: int, second: int) -> int:
    return points(first, 2) + points(second, 2)


def points_of_an_expert(votes: int) -> int:
    return points(votes, 3)


def has_quorum(answers: int) -> bool:
    return answers > 2
"""
TESTS: Final = """
import os
from pathlib import Path

import pytest

from scored.rule import has_quorum, points, points_of_an_expert, points_of_both


def _note(event: str) -> None:
    with Path(os.environ["EVENTS"]).open("a", encoding="utf-8") as events:
        events.write(event + "\\n")


_note("the module loads")


@pytest.fixture(autouse=True)
def _note_each_run(request: pytest.FixtureRequest) -> None:
    run = {"stats": "timed", "": "proved clean"}.get(os.environ["MUTANT_UNDER_TEST"])
    if run:
        _note(f"{request.node.originalname} {run}")


def test_three_votes_count() -> None:
    assert points(3, 2) == 6


def test_the_points_of_both_add_up() -> None:
    assert points_of_both(3, 4) == 14


def test_a_vote_of_an_expert_weighs_three() -> None:
    assert points_of_an_expert(4) == 12


def test_three_answers_make_a_quorum() -> None:
    assert has_quorum(3)


def test_the_points_are_a_number() -> None:
    assert isinstance(points(1, 2), int)


@pytest.mark.parametrize("votes", [1, 2])
def test_that_never_reaches_the_rule(votes: int) -> None:
    assert votes < 3
"""
# rayon, the library behind the media digests, also starts its threads at its first call and keeps
# them until the process ends. A copy of the process has the pool and none of its threads.
TESTS_WITH_A_POOL: Final = """
from concurrent.futures import ThreadPoolExecutor

from scored.rule import points

POOL = ThreadPoolExecutor(1)


def test_that_starts_the_thread_and_never_reaches_the_rule() -> None:
    assert POOL.submit(int).result() == 0


def test_the_points_are_a_number() -> None:
    assert isinstance(POOL.submit(points, 1, 2).result(), int)
"""
# The tests 0 and 8 each wait for the other, in the timing and in the clean run, so a run passes
# only when two workers take shares at once. A split for one worker would put both in one share.
MEETING_TESTS: Final = """
import os
import time
from pathlib import Path

from scored.rule import points, points_of_an_expert, points_of_both


def _meet(own: str, other: str) -> None:
    run = {"stats": "the timing", "": "the clean run"}.get(os.environ["MUTANT_UNDER_TEST"])
    if run is None:
        return
    project = Path(os.environ["EVENTS"]).parent
    (project / f"{own} met in {run}").touch()
    limit = time.monotonic() + 60
    while not (project / f"{other} met in {run}").exists():
        assert time.monotonic() < limit, f"the {other} test never ran beside the {own}"
        time.sleep(0.01)


def test_0() -> None:
    _meet("first", "second")
    assert points_of_both(3, 4) == 14


def test_8() -> None:
    _meet("second", "first")
    assert points_of_an_expert(4) == 12
""" + "".join(
    f"\n\ndef test_{number}() -> None:\n    assert points(3, 2) == 6\n"
    for number in (1, 2, 3, 4, 5, 6, 7, 9)
)
TEST_THAT_CANNOT_FAIL: Final = """
import contextlib

from scored.rule import points


def test_that_suppresses_every_exception() -> None:
    with contextlib.suppress(Exception):
        points(3, 2)
"""
# A run keeps its tests' files in the folder «tests» of its own folder, which lies beside those of
# the other runs under way.
TEST_THAT_NOTES_THE_FOLDERS: Final = """
import os
from pathlib import Path

from scored.rule import points


def test_the_points_are_a_number(tmp_path: Path) -> None:
    own = tmp_path.parents[1]
    others = len(list(own.parent.iterdir())) - 1
    with Path(os.environ["EVENTS"]).open("a", encoding="utf-8") as events:
        events.write(f"{own} beside {others}\\n")
    assert isinstance(points(1, 2), int)
"""
# mutmut kills a mutant that still runs a second after its time limit. The test kills its own
# process under one mutant, which leaves the same files behind.
TEST_KILLED_UNDER_ONE_MUTANT: Final = """
import os
import signal
from pathlib import Path

from scored.rule import points


def test_the_points_are_a_number(tmp_path: Path) -> None:
    (tmp_path / "points").write_text(str(points(1, 2)), encoding="utf-8")
    if os.environ["MUTANT_UNDER_TEST"] == "scored.rule.x_points__mutmut_1":
        os.kill(os.getpid(), signal.SIGKILL)
"""
TEST_THAT_KILLS_NO_MUTANT: Final = """
from scored.rule import points


def test_the_points_are_a_number() -> None:
    assert isinstance(points(1, 2), int)
"""
ERROR_AS_ONE_MUTANT_ENDS: Final = """
import os


def pytest_sessionfinish() -> None:
    if os.environ["MUTANT_UNDER_TEST"] == "scored.rule.x_points__mutmut_1":
        raise OSError("the run could not end")
"""
# A program that a test started may still write into the run's folder as the run ends, and the
# system then refuses to delete the folder, as this stand-in does every time.
TEST_WHOSE_FILES_STAY: Final = """
import errno
import os
from pathlib import Path

from scored.rule import points


def _refuse(*_arguments: object, **_options: object) -> None:
    raise OSError(errno.ENOTEMPTY, "the folder is not empty")


def test_the_points_are_a_number(tmp_path: Path) -> None:
    assert isinstance(points(1, 2), int)
    os.rmdir = _refuse
"""
SURVIVED: Final = 0
CAUGHT: Final = 1
REACHED_BY_NO_TEST: Final = 33


class _Learned(BaseModel):
    """What mutmut keeps of its timing in mutmut-stats.json."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    duration_by_test: dict[str, float]
    tests_by_mangled_function_name: dict[str, frozenset[str]]
    function_dependencies: dict[str, frozenset[str]]


def _project(folder: Path, tests: str = TESTS) -> Path:
    (folder / "src" / "scored").mkdir(parents=True)
    (folder / "tests").mkdir()
    (folder / "pyproject.toml").write_text(SETTINGS, encoding="utf-8")
    (folder / "src" / "scored" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "src" / "scored" / "rule.py").write_text(SCORED, encoding="utf-8")
    (folder / "tests" / "test_rule.py").write_text(tests, encoding="utf-8")
    return folder


def _run(project: Path, code: str) -> subprocess.CompletedProcess[str]:
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(project),
        "PYTHONPATH": str(REPOSITORY),
        "EVENTS": str(project / "events"),
        # Two mutmut runs of one user would otherwise share pytest's folder in the system's own.
        "TMPDIR": str(project),
    }
    with subprocess.Popen(  # noqa: S603 -- the test runs this repository's tool and mutmut.
        [sys.executable, "-c", code],
        cwd=project,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    ) as process:
        try:
            output, errors = process.communicate(timeout=120)
        finally:
            # mutmut's own processes outlive a mutmut that the time limit stops, so the test ends
            # their whole group (C18 of D-1066). After a normal end, the group is already gone.
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
    return subprocess.CompletedProcess(process.args, process.returncode, output, errors)


def _events(project: Path) -> Counter[str]:
    return Counter((project / "events").read_text(encoding="utf-8").splitlines())


def _verdicts(project: Path) -> dict[str, int | None]:
    meta = project / "mutants" / "src" / "scored" / "rule.py.meta"
    verdicts = json.loads(meta.read_text(encoding="utf-8"))["exit_code_by_key"]
    assert isinstance(verdicts, dict)
    return verdicts


def _learned(project: Path) -> _Learned:
    stats = (project / "mutants" / "mutmut-stats.json").read_text(encoding="utf-8")
    return _Learned.model_validate_json(stats)


def test_each_mutant_gets_the_verdict_that_mutmut_alone_gives(tmp_path: Path) -> None:
    alone = _project(tmp_path / "alone")
    shared = _project(tmp_path / "shared")

    of_mutmut = _run(alone, MUTMUT_ALONE)
    of_tool = _run(shared, TOOL)

    assert of_mutmut.returncode == 0, of_mutmut.stdout + of_mutmut.stderr
    assert of_tool.returncode == 0, of_tool.stdout + of_tool.stderr
    assert set(_verdicts(alone).values()) == {0, 1}
    assert _verdicts(shared) == _verdicts(alone)
    of_one, of_both = _learned(alone), _learned(shared)
    assert of_one.tests_by_mangled_function_name
    assert of_both.tests_by_mangled_function_name == of_one.tests_by_mangled_function_name
    assert of_both.function_dependencies == of_one.function_dependencies
    # The times set each mutant's limit. A test without one would lower its mutants' limits to a
    # minute, and a slow survivor would count as caught.
    assert of_both.duration_by_test.keys() == of_one.duration_by_test.keys()
    assert min(of_both.duration_by_test.values()) > 0


def test_two_workers_take_shares_at_once_in_the_timing_and_in_the_clean_run(tmp_path: Path) -> None:
    project = _project(tmp_path / "project", MEETING_TESTS)

    ended = _run(project, TOOL)

    # Each file shows that its test ran, and the run passes only when the two tests met.
    assert ended.returncode == 0, ended.stdout + ended.stderr
    assert {file.name for file in project.glob("* met in *")} == {
        "first met in the timing",
        "second met in the timing",
        "first met in the clean run",
        "second met in the clean run",
    }


def test_the_facts_that_two_workers_learn_about_one_function_are_joined(tmp_path: Path) -> None:
    # The two callers of points run in the two tests that meet, so no worker sees both callers.
    project = _project(tmp_path / "project", MEETING_TESTS)

    ended = _run(project, TOOL)

    assert ended.returncode == 0, ended.stdout + ended.stderr
    learned = _learned(project)
    assert learned.function_dependencies["scored.rule.x_points"] == {
        "scored.rule.x_points_of_both",
        "scored.rule.x_points_of_an_expert",
    }
    assert learned.tests_by_mangled_function_name["scored.rule.x_points"] == {
        f"tests/test_rule.py::test_{number}" for number in range(10)
    }


def test_only_a_test_that_judges_a_mutant_runs_again_before_the_first_mutant(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path / "project")

    ended = _run(project, TOOL)

    assert ended.returncode == 0, ended.stdout + ended.stderr
    runs = {event: times for event, times in _events(project).items() if event.startswith("test_")}
    judges = (
        "test_three_votes_count",
        "test_the_points_of_both_add_up",
        "test_a_vote_of_an_expert_weighs_three",
        "test_three_answers_make_a_quorum",
        "test_the_points_are_a_number",
    )
    assert runs == {
        **{f"{judge} timed": 1 for judge in judges},
        **{f"{judge} proved clean": 1 for judge in judges},
        # Its two cases, once each.
        "test_that_never_reaches_the_rule timed": 2,
    }


def test_the_whole_run_loads_a_test_module_once(tmp_path: Path) -> None:
    project = _project(tmp_path / "project")

    ended = _run(project, TOOL)

    assert ended.returncode == 0, ended.stdout + ended.stderr
    assert _events(project)["the module loads"] == 1


def test_a_function_that_runs_as_a_module_loads_is_judged_only_by_the_tests_that_reach_it(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path / "project", TESTS + "\n\nAT_LOAD = has_quorum(3)\n")

    ended = _run(project, TOOL)

    assert ended.returncode == 0, ended.stdout + ended.stderr
    judges = _learned(project).tests_by_mangled_function_name["scored.rule.x_has_quorum"]
    assert judges == {"tests/test_rule.py::test_three_answers_make_a_quorum"}


def test_a_later_run_times_only_the_tests_that_are_new(tmp_path: Path) -> None:
    project = _project(tmp_path / "project")
    first = _run(project, TOOL)
    (project / "events").unlink()
    with (project / "tests" / "test_rule.py").open("a", encoding="utf-8") as tests:
        tests.write("\n\ndef test_a_new_one() -> None:\n    assert points(4, 2) == 8\n")

    second = _run(project, TOOL)

    assert first.returncode == 0, first.stdout + first.stderr
    assert second.returncode == 0, second.stdout + second.stderr
    timed = {event: times for event, times in _events(project).items() if event.endswith("timed")}
    assert timed == {"test_a_new_one timed": 1}


def test_a_run_of_named_mutants_proves_only_their_tests_clean(tmp_path: Path) -> None:
    project = _project(tmp_path / "project")

    ended = _run(project, TOOL_ON_THE_MUTANTS_OF_THE_QUORUM)

    assert ended.returncode == 0, ended.stdout + ended.stderr
    proved = {event for event in _events(project) if event.endswith("proved clean")}
    assert proved == {"test_three_answers_make_a_quorum proved clean"}


def test_a_surviving_mutant_never_waits_for_a_thread_that_an_earlier_run_started(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path / "project", TESTS_WITH_A_POOL)

    ended = _run(project, TOOL)

    # A test that waits for a missing thread holds its mutant until the time limit, and the score
    # would count the mutant as caught.
    assert ended.returncode == 0, ended.stdout + ended.stderr
    assert set(_verdicts(project).values()) == {SURVIVED, REACHED_BY_NO_TEST}


@pytest.mark.parametrize("run", ["stats", ""], ids=["timing", "clean run"])
def test_a_test_that_fails_without_a_mutant_stops_the_run_and_is_named(
    tmp_path: Path, run: str
) -> None:
    failing = (
        "\n\ndef test_that_fails() -> None:\n"
        "    points(1, 1)\n"
        f'    assert os.environ["MUTANT_UNDER_TEST"] != "{run}"\n'
    )
    project = _project(tmp_path / "project", TESTS + failing)

    ended = _run(project, TOOL)

    assert ended.returncode == 1
    assert "FAILED tests/test_rule.py::test_that_fails" in ended.stdout
    assert set(_verdicts(project).values()) == {None}


def test_a_test_module_that_fails_to_load_stops_the_run_and_shows_why(tmp_path: Path) -> None:
    project = _project(tmp_path / "project", TESTS + "\n\nimport a_module_that_is_missing\n")

    ended = _run(project, TOOL)

    assert ended.returncode == 1
    assert "No module named 'a_module_that_is_missing'" in ended.stdout
    assert "failed to collect stats" in ended.stdout
    assert set(_verdicts(project).values()) == {None}


def test_a_run_stops_when_no_test_fails_while_every_scored_function_does(tmp_path: Path) -> None:
    project = _project(tmp_path / "project", TEST_THAT_CANNOT_FAIL)

    ended = _run(project, TOOL)

    assert ended.returncode == 1
    assert "Unable to force test failures" in ended.stdout
    assert set(_verdicts(project).values()) == {None}


def test_each_run_keeps_its_files_in_a_folder_of_its_own_that_goes_as_the_run_ends(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path / "project", TEST_THAT_NOTES_THE_FOLDERS)

    ended = _run(project, TOOL)

    assert ended.returncode == 0, ended.stdout + ended.stderr
    noted = [event.split(" beside ") for event in _events(project)]
    # In one folder, a run deletes the files of the runs beside it, and a mutant whose tests lose
    # their files counts as caught (D-1119). The seven runs are the timing, the clean run, the
    # forced-fail run and those of the four mutants of points.
    assert len({own for own, _ in noted}) == 7
    # Two workers run, so a third folder would be one that an ended run left. A night tests
    # thousands of mutants, and the files of one run can take more than 100 MB.
    assert max(int(others) for _, others in noted) <= 1


def test_the_tool_removes_the_files_of_a_mutant_that_was_killed(tmp_path: Path) -> None:
    project = _project(tmp_path / "project", TEST_KILLED_UNDER_ONE_MUTANT)

    ended = _run(project, TOOL)

    assert ended.returncode == 0, ended.stdout + ended.stderr
    assert _verdicts(project)["scored.rule.x_points__mutmut_1"] == -signal.SIGKILL
    assert {entry.name for entry in project.iterdir()} == {
        "mutants",
        "pyproject.toml",
        "src",
        "tests",
    }


def test_an_error_in_the_run_of_one_mutant_leaves_the_folders_of_the_others(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path / "project", TEST_THAT_KILLS_NO_MUTANT)
    (project / "tests" / "conftest.py").write_text(ERROR_AS_ONE_MUTANT_ENDS, encoding="utf-8")

    ended = _run(project, TOOL)

    # Without its folder, the run of a later mutant could not start, and the mutant would count
    # as caught.
    assert ended.returncode == 0, ended.stdout + ended.stderr
    verdicts = _verdicts(project)
    assert verdicts.pop("scored.rule.x_points__mutmut_1") == CAUGHT
    assert set(verdicts.values()) == {SURVIVED, REACHED_BY_NO_TEST}


def test_files_that_cannot_be_deleted_change_no_verdict(tmp_path: Path) -> None:
    project = _project(tmp_path / "project", TEST_WHOSE_FILES_STAY)

    ended = _run(project, TOOL)

    assert ended.returncode == 0, ended.stdout + ended.stderr
    assert set(_verdicts(project).values()) == {SURVIVED, REACHED_BY_NO_TEST}
