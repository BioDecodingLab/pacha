"""Run the list of scenarios over a throwaway project, with a real pytest run in its own process.

The tool starts pytest with its plugin, and pytest-bdd and pytest-xdist decide what each test
reports, so these tests run the whole path over a project of their own: a use-case page, one
feature file, and the step module and conftest that run it. Each test keeps its project in its
own folder (D-1047, D-1119).
"""

import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from tools.flow_coverage import NO_SCENARIO, NO_TEST, PLUGIN, main

REPOSITORY = Path(__file__).resolve().parents[3]

PAGE = """# UC-91 Count tapirs

The scenarios live in the [tests](../features/annotation/uc_91_count_tapirs.feature).

## Main flow

1. Coordinator opens the count.

## Variants

| Id | Variant | What changes |
|---|---|---|
| V1 | The count disagrees | The coordinator sees the difference. |
| V2 | An operation is missing | The count waits. |
| V3 | A count runs for two kinds of camera | One result for each. |
| V4 | The folder is missing | The count stops. |
| V5 | The folder stays open | The count leaves it. |
| V6 | A worker runs the count | The count says where it ran. |
| V7 | No camera is plugged in | The count waits for one. |

## Exceptions

- **E1:** the store is unreachable. The count waits.
"""

FEATURE = """@UC-91
Feature: Count tapirs

  @flow-main
  Scenario: The count passes
    Given a passing step

  @flow-V1
  Scenario: The count disagrees
    Given a passing step
    When a failing step

  @flow-V2 @waits
  Scenario: The count waits for an operation
    Given a passing step

  @flow-V3
  Scenario Outline: A count runs for each kind of camera
    Given a <kind> step

    Examples:
      | kind    |
      | passing |
      | failing |

  @flow-V4 @broken
  Scenario: The folder is missing before the count starts
    Given a passing step

  @flow-V5 @leaky
  Scenario: The count leaves the folder open
    Given a passing step

  @flow-V6
  Scenario: The count says where it ran
    Given a worker step

  @flow-V7 @nocamera
  Scenario: The count finds no camera before it starts
    Given a passing step
"""

STEPS = """
from pytest_bdd import given, parsers, scenarios, when

scenarios("../../features/annotation/uc_91_count_tapirs.feature")


@given(parsers.parse("a {kind} step"))
@when(parsers.parse("a {kind} step"))
def a_step(request, kind: str) -> None:
    if kind == "worker":
        where = "a worker" if hasattr(request.config, "workerinput") else "the main process"
        message = f"this runs in {where}"
        raise AssertionError(message)
    if kind == "failing":
        message = "the count is 3, not 4"
        raise AssertionError(message)
"""

# A step module that binds one scenario only, so that every test of the run passes.
PASSING_ONLY = """
from pytest_bdd import given, scenario


@scenario("../../features/annotation/uc_91_count_tapirs.feature", "The count passes")
def test_the_count_passes() -> None:
    pass


@given("a passing step")
def a_passing_step() -> None:
    pass
"""

# Two plain tests that no scenario made, as a helper test of a step module would be.
PLAIN_TESTS = """

import pytest


def test_a_plain_test_that_breaks():
    message = "a helper of the module broke"
    raise AssertionError(message)


@pytest.mark.skip(reason="not written yet")
def test_a_plain_test_that_waits():
    pass
"""

# The hook skips a waiting scenario as tests/acceptance/steps/conftest.py skips a pending one.
# The fixture breaks one scenario before its steps, skips another before them, and breaks a
# third after them.
CONFTEST = """
import pytest


def pytest_bdd_before_scenario(request, feature, scenario):
    if "waits" in scenario.tags:
        pytest.skip("pending: UC-91 flow V2 waits for count_tapirs\\nand then for list_tapirs")


@pytest.fixture(autouse=True)
def folder(request):
    if request.node.get_closest_marker("broken"):
        message = "the folder is missing"
        raise RuntimeError(message)
    if request.node.get_closest_marker("nocamera"):
        pytest.skip("no camera is plugged in")
    yield
    if request.node.get_closest_marker("leaky"):
        message = "the folder stayed open"
        raise RuntimeError(message)
"""

PYTEST_INI = """[pytest]
filterwarnings =
    ignore::pytest.PytestUnknownMarkWarning
"""


def _arguments(root: Path) -> list[str]:
    return [
        "--use-cases",
        str(root / "use-cases"),
        "--features",
        str(root / "features"),
        "--steps",
        str(root / "steps"),
    ]


def _project(root: Path, steps: str = STEPS) -> list[str]:
    files = {
        "use-cases/UC-91.md": PAGE,
        "features/annotation/uc_91_count_tapirs.feature": FEATURE,
        "steps/annotation/test_uc_91_count_tapirs.py": steps,
        "steps/conftest.py": CONFTEST,
        "pytest.ini": PYTEST_INI,
    }
    for name, text in files.items():
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(textwrap.dedent(text).lstrip() if name.endswith(".py") else text)
    return _arguments(root)


def _by_flow(output: str) -> dict[str, str]:
    """Map the flow of each line of the list to the line, without its indent."""
    lines = re.finditer(r"^  (\w+  UC-91  (?P<flow>[\w-]+) .*)$", output, flags=re.MULTILINE)
    return {line["flow"]: line[1] for line in lines}


@pytest.mark.parametrize(
    ("jobs", "where"),
    [(["--jobs", "0"], "the main process"), (["--jobs", "2"], "a worker"), ([], "a worker")],
    ids=["alone", "workers", "by default"],
)
def test_each_scenario_shows_what_its_tests_did(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], jobs: list[str], where: str
) -> None:
    arguments = _project(tmp_path)

    status = main(["UC-91", *jobs, *arguments])

    output = capsys.readouterr().out
    by_flow = _by_flow(output)
    assert status == 0
    assert output.splitlines()[0] == "UC-91: 1 passing, 5 failing, 3 pending"
    # A reason of several lines would break the list's one line for each scenario, and every
    # test here belongs to a scenario, so none shows apart.
    stray = [line for line in output.splitlines() if not line.startswith(("  ", "UC-91: "))]
    assert stray == []
    assert by_flow["main"].startswith("passing  UC-91  main")
    assert by_flow["main"].endswith("uc_91_count_tapirs.feature:5)")
    assert by_flow["V1"].startswith("failing  ")
    assert by_flow["V1"].endswith(" - AssertionError: the count is 3, not 4")
    assert by_flow["V2"].endswith(" - pending: UC-91 flow V2 waits for count_tapirs")
    assert by_flow["V3"].startswith("failing  ")
    assert by_flow["V3"].endswith(" - AssertionError: the count is 3, not 4")
    assert by_flow["V4"].startswith("failing  ")
    assert by_flow["V4"].endswith(" - RuntimeError: the folder is missing")
    assert by_flow["V5"].startswith("failing  ")
    assert by_flow["V5"].endswith(" - RuntimeError: the folder stayed open")
    assert by_flow["V6"].endswith(f" - AssertionError: this runs in {where}")
    assert by_flow["V7"].startswith("pending  ")
    assert by_flow["V7"].endswith(" - no camera is plugged in")
    assert by_flow["E1"].endswith(f"  {NO_SCENARIO}")


def test_a_failing_test_that_no_scenario_made_shows_apart_and_a_skipped_one_does_not(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = _project(tmp_path, steps=STEPS + PLAIN_TESTS)

    main(["UC-91", "--jobs", "0", *arguments])

    output = capsys.readouterr().out
    outside = [
        line for line in output.splitlines() if line.startswith("failing  outside any scenario: ")
    ]
    assert len(outside) == 1
    assert outside[0].endswith(
        "::test_a_plain_test_that_breaks - AssertionError: a helper of the module broke"
    )
    assert "test_a_plain_test_that_waits" not in output


def test_a_run_in_which_every_test_passes_still_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = _project(tmp_path, steps=PASSING_ONLY)

    status = main(["UC-91", "--jobs", "0", *arguments])

    output = capsys.readouterr().out
    assert status == 0
    assert "pytest stopped" not in output
    assert output.splitlines()[0] == "UC-91: 1 passing, 0 failing, 8 pending"
    assert _by_flow(output)["main"].startswith("passing  UC-91  main")


def test_folders_given_as_relative_paths_still_match_the_scenarios_that_pytest_ran(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _project(tmp_path)
    monkeypatch.chdir(tmp_path)
    # The pytest process starts in the project's folder, so it finds the plugin through the path.
    monkeypatch.setenv("PYTHONPATH", str(REPOSITORY))

    main(
        [
            "UC-91",
            "--jobs",
            "0",
            "--use-cases",
            "use-cases",
            "--features",
            "features",
            "--steps",
            "steps",
        ]
    )

    assert _by_flow(capsys.readouterr().out)["main"].startswith("passing  UC-91  main")


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows makes a symbolic link only with a privilege"
)
def test_folders_reached_through_a_symbolic_link_still_match_the_scenarios_that_pytest_ran(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    real = tmp_path / "real"
    real.mkdir()
    _project(real)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)

    main(["UC-91", "--jobs", "0", *_arguments(link)])

    assert _by_flow(capsys.readouterr().out)["main"].startswith("passing  UC-91  main")


def test_a_run_leaves_no_cache_folder_in_the_project(tmp_path: Path) -> None:
    arguments = _project(tmp_path)

    main(["UC-91", "--jobs", "0", *arguments])

    assert not (tmp_path / ".pytest_cache").exists()


def test_a_pytest_that_loads_the_plugin_without_its_option_writes_no_file(tmp_path: Path) -> None:
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (tmp_path / "test_plain.py").write_text("def test_plain():\n    pass\n")
    environment = os.environ | {"PYTHONPATH": str(REPOSITORY)}

    result = subprocess.run(  # noqa: S603 -- the test runs pytest of this interpreter on its own folder.
        [sys.executable, "-m", "pytest", "-p", PLUGIN, "-p", "no:cacheprovider", "-q"],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
        env=environment,
    )

    assert result.returncode == 0
    # Other plugins leave folders, such as .benchmarks; the results file would be a plain file.
    assert sorted(path.name for path in tmp_path.iterdir() if path.is_file()) == [
        "pytest.ini",
        "test_plain.py",
    ]


def test_without_folder_options_the_tool_lists_a_use_case_of_the_repository(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(REPOSITORY)

    status = main(["UC-05", "--jobs", "0"])

    output = capsys.readouterr().out
    # The counts change as the operations of UC-05 are built, so the heading is checked by its
    # form; a folder that the defaults get wrong shows as a problem line, a crash or NO_TEST.
    assert status == 0
    assert re.fullmatch(r"UC-05: \d+ passing, \d+ failing, \d+ pending", output.splitlines()[0])
    assert NO_TEST not in output


def test_pytest_stopping_before_it_reports_fails_the_list_and_shows_why(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = _project(tmp_path, steps='raise RuntimeError("the module is broken")\n')

    status = main(["UC-91", "--jobs", "0", *arguments])

    output = capsys.readouterr().out
    assert status == 1
    assert output.startswith("pytest stopped with status 2 before it reported:")
    assert "the module is broken" in output
    # The lines that pytest printed sit under the first line, which says why they show.
    assert all(line.startswith("  ") for line in output.splitlines()[1:])
    assert "UC-91: " not in output


def test_what_pytest_writes_to_its_error_stream_shows_when_it_stops_before_it_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = _project(tmp_path)
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = --no-such-option\n")

    status = main(["UC-91", "--jobs", "0", *arguments])

    output = capsys.readouterr().out
    assert status == 1
    assert output.startswith("pytest stopped with status 4 before it reported:")
    assert "unrecognized arguments: --no-such-option" in output


def test_a_step_module_that_holds_no_test_leaves_every_scenario_pending(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = _project(tmp_path, steps="# No scenario is bound yet.\n")

    status = main(["UC-91", "--jobs", "0", *arguments])

    output = capsys.readouterr().out
    assert status == 0
    assert output.splitlines()[0] == "UC-91: 0 passing, 0 failing, 9 pending"
    assert output.count(f" - {NO_TEST}") == 8
