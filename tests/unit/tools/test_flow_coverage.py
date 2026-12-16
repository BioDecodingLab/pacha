"""Tests of the list of scenarios that pass, fail or wait for their use cases (D-1047, D-1119)."""

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from pydantic import ValidationError

from tools.flow_coverage import (
    NO_SCENARIO,
    NO_TEST,
    Entry,
    FeatureLine,
    Outcome,
    Result,
    entries_of,
    feature_files,
    features_linked,
    heading,
    main,
    parse_results,
    render,
    step_module,
    use_cases_named,
    worst_by_scenario,
)
from tools.scenario_flows import FlowCode, Scenario, UseCaseCode

UC = UseCaseCode("UC-91")
PAGE = """# UC-91 Count tapirs

The detailed scenarios live in the [Gherkin
tests](../../tests/acceptance/features/annotation/uc_91_count_tapirs.feature), and [the
design](../design/count.md) holds the rest.

## Main flow

1. Coordinator opens the count.

## Variants

| Id | Variant | What changes |
|---|---|---|
| V1 | The count is empty | Nothing shows. |

## Exceptions

- **E1:** the store is unreachable. The count waits.
"""
FEATURE = """@UC-91
Feature: Count tapirs

  @flow-main
  Scenario: The coordinator opens the count
    Given a count

  @flow-V1
  Scenario: The count is empty
    Given no tapir
"""


def _result(
    path: Path, line: int | None, outcome: Outcome = Outcome.PASSING, reason: str = ""
) -> Result:
    scenario = None if line is None else FeatureLine(path, line)
    return Result("steps/test_count.py::test_x", scenario, outcome, reason)


def _flows(*codes: str) -> tuple[FlowCode, ...]:
    return tuple(FlowCode(code) for code in codes)


def _scenario(path: Path, line: int, name: str, *tags: str) -> Scenario:
    return Scenario(path, line, name, frozenset(tags))


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("feat(annotation): hand back a batch (UC-05)", ["UC-05"]),
        ("UC-12 and UC-05, then UC-12 again", ["UC-05", "UC-12"]),
        ("UC-123 is no such code, nor is UC-5 or AUC-05", []),
        ("Closes #785", []),
    ],
)
def test_a_text_names_the_use_cases_it_holds(text: str, named: list[str]) -> None:
    assert use_cases_named(text) == [UseCaseCode(code) for code in named]


def test_a_page_links_its_feature_file_even_when_the_link_text_wraps(tmp_path: Path) -> None:
    page = tmp_path / "docs" / "use-cases" / "UC-91.md"

    linked = features_linked(page, PAGE)

    assert linked == [tmp_path / "tests/acceptance/features/annotation/uc_91_count_tapirs.feature"]


def test_a_feature_file_that_two_links_name_counts_once(tmp_path: Path) -> None:
    text = "[a](../a.feature) and [b](../x/../a.feature)"

    assert features_linked(tmp_path / "docs" / "UC-91.md", text) == [tmp_path / "a.feature"]


def test_the_files_that_a_page_links_come_in_alphabetical_order(tmp_path: Path) -> None:
    # Six names in reverse order, since a set of paths gives them in an order that varies by run.
    names = ["f", "e", "d", "c", "b", "a"]
    text = ", ".join(f"[{name}](../{name}.feature)" for name in names)

    linked = features_linked(tmp_path / "docs" / "UC-91.md", text)

    assert linked == [tmp_path / f"{name}.feature" for name in sorted(names)]


def test_a_parenthesis_that_holds_a_space_is_no_link_target(tmp_path: Path) -> None:
    text = "[x](see the table.feature) and [y](../y.feature)"

    assert features_linked(tmp_path / "docs" / "UC-91.md", text) == [tmp_path / "y.feature"]


def test_a_file_name_in_parentheses_outside_a_link_is_no_link_target(tmp_path: Path) -> None:
    text = "The file (x.feature) is no link, and [y](../y.feature) is one."

    assert features_linked(tmp_path / "docs" / "UC-91.md", text) == [tmp_path / "y.feature"]


def _features(tmp_path: Path, *names: str) -> Path:
    folder = tmp_path / "features"
    for name in names:
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(FEATURE)
    return folder


def test_a_linked_file_that_exists_is_the_use_cases_file(tmp_path: Path) -> None:
    features = _features(
        tmp_path, "annotation/uc_91_count_tapirs.feature", "annotation/uc_91_x.feature"
    )
    page = tmp_path / "docs" / "use-cases" / "UC-91.md"
    link = "[tests](../../features/annotation/uc_91_count_tapirs.feature)"

    assert feature_files(page, link, UC, features) == [
        features / "annotation/uc_91_count_tapirs.feature"
    ]


@pytest.mark.parametrize(
    "text", ["No link here.", "[gone](../../features/annotation/gone.feature)"]
)
def test_a_page_without_a_link_to_an_existing_file_falls_back_to_the_files_own_name(
    tmp_path: Path, text: str
) -> None:
    features = _features(
        tmp_path, "annotation/uc_91_count_tapirs.feature", "media/uc_92_other.feature"
    )
    page = tmp_path / "docs" / "use-cases" / "UC-91.md"

    assert feature_files(page, text, UC, features) == [
        features / "annotation/uc_91_count_tapirs.feature"
    ]


def test_the_files_that_the_fallback_finds_come_in_alphabetical_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    features = _features(
        tmp_path,
        "media/uc_91_c.feature",
        "annotation/uc_91_b.feature",
        "annotation/uc_91_a.feature",
    )
    rglob = Path.rglob
    # A folder lists its files in an order that differs by system, so this one lists them in the
    # reverse of the alphabet, and the fallback must sort them itself.
    monkeypatch.setattr(
        Path, "rglob", lambda self, pattern: iter(sorted(rglob(self, pattern), reverse=True))
    )

    found = feature_files(tmp_path / "UC-91.md", "", UC, features)

    assert found == [
        features / "annotation/uc_91_a.feature",
        features / "annotation/uc_91_b.feature",
        features / "media/uc_91_c.feature",
    ]


def test_a_use_case_with_no_feature_file_has_none(tmp_path: Path) -> None:
    features = _features(tmp_path, "media/uc_92_other.feature")

    assert feature_files(tmp_path / "UC-91.md", "", UC, features) == []


def test_a_step_module_sits_in_the_steps_folder_of_its_features_folder(tmp_path: Path) -> None:
    feature = tmp_path / "features" / "media" / "uc_14_import_media.feature"

    module = step_module(feature, tmp_path / "features", tmp_path / "steps")

    assert module == tmp_path / "steps" / "media" / "test_uc_14_import_media.py"


def _line(**changes: object) -> str:
    fields = {
        "nodeid": "steps/test_count.py::test_a",
        "feature": "/work/count.feature",
        "line": 12,
        "outcome": "passed",
        "reason": "",
    }
    return json.dumps(fields | changes)


def test_the_results_file_gives_one_result_for_each_line() -> None:
    text = "\n".join(
        [
            _line(),
            _line(outcome="skipped", reason="pending: waits for count"),
            _line(feature=None, line=None, outcome="failed", reason="RuntimeError: boom"),
            "",
        ]
    )

    results = parse_results(text)

    assert [(r.scenario, r.outcome, r.reason) for r in results] == [
        (FeatureLine(Path("/work/count.feature").resolve(), 12), Outcome.PASSING, ""),
        (
            FeatureLine(Path("/work/count.feature").resolve(), 12),
            Outcome.PENDING,
            "pending: waits for count",
        ),
        (None, Outcome.FAILING, "RuntimeError: boom"),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        _line(outcome="error"),
        _line(line="12"),
        _line(workerid="gw0"),
        json.dumps({"nodeid": "x"}),
    ],
)
def test_a_line_that_is_not_the_plugins_is_refused(text: str) -> None:
    with pytest.raises(ValidationError):
        parse_results(text)


def test_a_feature_name_without_a_line_gives_no_place() -> None:
    assert parse_results(_line(line=None))[0].scenario is None


@pytest.mark.parametrize(
    ("outcomes", "worst"),
    [
        ([Outcome.PASSING, Outcome.FAILING, Outcome.PENDING], Outcome.FAILING),
        ([Outcome.PASSING, Outcome.PENDING], Outcome.PENDING),
        ([Outcome.PENDING, Outcome.FAILING], Outcome.FAILING),
        ([Outcome.PASSING, Outcome.PASSING], Outcome.PASSING),
    ],
)
def test_the_worst_result_of_a_scenario_decides_it(outcomes: list[Outcome], worst: Outcome) -> None:
    path = Path("/work/count.feature")

    kept = worst_by_scenario(_result(path, 12, outcome) for outcome in outcomes)

    assert kept[FeatureLine(path, 12)].outcome is worst


def test_of_two_equal_worst_results_the_first_gives_the_reason() -> None:
    path = Path("/work/count.feature")
    results = [
        _result(path, 12, Outcome.FAILING, "first row"),
        _result(path, 12, Outcome.PASSING),
        _result(path, 12, Outcome.FAILING, "second row"),
    ]

    assert worst_by_scenario(results)[FeatureLine(path, 12)].reason == "first row"


def test_scenarios_keep_their_own_results_and_a_result_without_a_scenario_drops_out() -> None:
    path = Path("/work/count.feature")

    kept = worst_by_scenario(
        [_result(path, 3), _result(path, 9, Outcome.PENDING), _result(path, None)]
    )

    assert {place.line: result.outcome for place, result in kept.items()} == {
        3: Outcome.PASSING,
        9: Outcome.PENDING,
    }


def test_each_scenario_takes_its_flows_and_its_result_and_the_missing_flows_follow_in_order(
    tmp_path: Path,
) -> None:
    file = tmp_path / "count.feature"
    scenarios = [
        _scenario(file, 4, "Opens", "@UC-91", "@flow-main"),
        _scenario(file, 8, "Is empty", "@UC-91", "@flow-V1", "@flow-V2"),
        _scenario(file, 12, "Waits", "@UC-91", "@flow-E1"),
        _scenario(file, 16, "Never ran", "@UC-91", "@flow-E2"),
    ]
    results = {
        FeatureLine(file.resolve(), 4): _result(file, 4),
        FeatureLine(file.resolve(), 8): _result(
            file, 8, Outcome.FAILING, "AssertionError: 3 is not 4"
        ),
        FeatureLine(file.resolve(), 12): _result(
            file, 12, Outcome.PENDING, "pending: waits for count"
        ),
    }
    flows = frozenset(map(FlowCode, ("main", "V1", "E1", "E2", "E3", "E4", "E5", "E6", "V7")))

    entries = entries_of(UC, flows, scenarios, results)

    assert [(e.flows, e.outcome, e.name, e.reason) for e in entries] == [
        (("main",), Outcome.PASSING, "Opens", ""),
        (("V1", "V2"), Outcome.FAILING, "Is empty", "AssertionError: 3 is not 4"),
        (("E1",), Outcome.PENDING, "Waits", "pending: waits for count"),
        (("E2",), Outcome.PENDING, "Never ran", NO_TEST),
        *[((flow,), Outcome.PENDING, NO_SCENARIO, "") for flow in ("E3", "E4", "E5", "E6", "V7")],
    ]
    assert entries[0].place == f"{file}:4"
    assert entries[-1].place is None


def test_a_scenario_without_a_flow_tag_lists_no_flow_and_hides_none_of_the_page(
    tmp_path: Path,
) -> None:
    file = tmp_path / "count.feature"

    entries = entries_of(
        UC, frozenset({FlowCode("main")}), [_scenario(file, 4, "Opens", "@UC-91")], {}
    )

    assert [(e.flows, e.name) for e in entries] == [((), "Opens"), (("main",), NO_SCENARIO)]


def test_a_line_gives_its_state_use_case_flows_name_place_and_reason() -> None:
    entry = Entry(
        UC, _flows("V1", "V2"), Outcome.PENDING, "Waits", "count.feature:8", "pending: waits"
    )

    assert render(entry) == "pending  UC-91  V1, V2       Waits (count.feature:8) - pending: waits"


def test_a_passing_line_has_no_reason_and_a_missing_flow_has_no_place() -> None:
    passing = Entry(UC, _flows("main"), Outcome.PASSING, "Opens", "count.feature:4", "")
    missing = Entry(UC, _flows("E3"), Outcome.PENDING, NO_SCENARIO, None, "")

    assert render(passing) == "passing  UC-91  main         Opens (count.feature:4)"
    assert render(missing) == f"pending  UC-91  E3           {NO_SCENARIO}"


def test_an_entry_without_a_flow_shows_a_dash() -> None:
    assert render(Entry(UC, (), Outcome.FAILING, "Opens", None, "boom")) == (
        "failing  UC-91  -            Opens - boom"
    )


def test_a_heading_counts_the_entries_of_each_outcome() -> None:
    entries = [
        Entry(UC, _flows("main"), outcome, "x", None, "")
        for outcome in (Outcome.PASSING, Outcome.PASSING, Outcome.FAILING, Outcome.PENDING)
    ]

    assert heading(UC, entries) == "UC-91: 2 passing, 1 failing, 1 pending"


def _project(tmp_path: Path) -> list[str]:
    texts = {
        "use-cases/UC-91.md": PAGE,
        "features/annotation/uc_91_count_tapirs.feature": FEATURE,
    }
    for name, text in texts.items():
        written = tmp_path / name
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_text(text)
    return [
        "--use-cases",
        str(tmp_path / "use-cases"),
        "--features",
        str(tmp_path / "features"),
        "--steps",
        str(tmp_path / "steps"),
    ]


def test_main_names_no_use_case_when_none_is_given(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert capsys.readouterr().out == "flow coverage: no use case is named\n"


@pytest.mark.parametrize("word", ["UC-5", "UC-05 UC-12", "UC-05x"])
def test_main_refuses_a_word_that_is_no_use_case_code(
    capsys: pytest.CaptureFixture[str], word: str
) -> None:
    with pytest.raises(SystemExit):
        main([word])
    assert f"{word!r} is no use case code such as UC-05" in capsys.readouterr().err


def test_main_lists_every_scenario_pending_while_no_step_module_runs_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    arguments = _project(tmp_path)

    def no_run(*_: object) -> None:
        message = "pytest runs when a step module exists, and none does"
        raise AssertionError(message)

    monkeypatch.setattr("tools.flow_coverage.run_scenarios", no_run)

    assert main(["UC-91", *arguments]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "UC-91: 0 passing, 0 failing, 3 pending"
    assert lines[1].startswith("  pending  UC-91  main ")
    assert lines[1].endswith(f" - {NO_TEST}")
    assert lines[2].startswith("  pending  UC-91  V1 ")
    assert lines[3] == f"  pending  UC-91  E1           {NO_SCENARIO}"


def test_main_reads_the_use_cases_that_a_file_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    message = tmp_path / "message.txt"
    message.write_text("feat(annotation): count tapirs (UC-91, UC-99)\n\nCloses #1\n")

    assert main(["--named-in", str(message), *_project(tmp_path)]) == 0

    output = capsys.readouterr().out
    assert output.splitlines()[0].startswith("UC-99: no page ")
    assert "UC-91: 0 passing, 0 failing, 3 pending" in output


def test_main_names_a_feature_file_that_is_not_gherkin(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = _project(tmp_path)
    (tmp_path / "features" / "annotation" / "uc_91_count_tapirs.feature").write_text("Scenario:\n")

    assert main(["UC-91", *arguments]) == 0

    out = capsys.readouterr().out
    assert "uc_91_count_tapirs.feature: not valid Gherkin: " in out
    assert "UC-91: 0 passing, 0 failing, 3 pending" in out


def test_a_scenario_of_another_use_case_in_the_same_file_stays_out_of_the_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = _project(tmp_path)
    feature = tmp_path / "features" / "annotation" / "uc_91_count_tapirs.feature"
    feature.write_text(
        "Feature: Two use cases\n\n"
        "  @UC-91 @flow-main\n  Scenario: Ours\n    Given x\n\n"
        "  @UC-92 @flow-main\n  Scenario: Another\n    Given x\n"
    )

    assert main(["UC-91", *arguments]) == 0

    output = capsys.readouterr().out
    assert "Ours" in output
    assert "Another" not in output


def test_main_reads_a_file_with_a_byte_that_is_not_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    message = tmp_path / "message.txt"
    message.write_bytes(b"feat: count tapirs \xff UC-91\n")

    assert main(["--named-in", str(message), *_project(tmp_path)]) == 0

    assert "UC-91: 0 passing, 0 failing, 3 pending" in capsys.readouterr().out


def test_the_use_cases_are_listed_in_alphabetical_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Six codes in reverse order, since a set gives them in an order that varies by run; no page
    # exists for any of them, so each prints its own line.
    codes = [f"UC-0{number}" for number in range(6, 0, -1)]

    main([*codes, *_project(tmp_path)])

    lines = capsys.readouterr().out.splitlines()
    assert [line[:5] for line in lines] == sorted(codes)


def test_the_step_modules_run_in_alphabetical_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Six files in reverse order, since a set of paths gives them in an order that varies by run.
    names = [f"uc_91_{letter}" for letter in "fedcba"]
    arguments = _project(tmp_path)
    links = ", ".join(f"[{name}](../features/annotation/{name}.feature)" for name in names)
    (tmp_path / "use-cases" / "UC-91.md").write_text(f"# UC-91\n\n{links}\n")
    for name in names:
        feature = tmp_path / "features" / "annotation" / f"{name}.feature"
        feature.write_text(FEATURE)
        step_module = tmp_path / "steps" / "annotation" / f"test_{name}.py"
        step_module.parent.mkdir(parents=True, exist_ok=True)
        step_module.write_text("")
    ran: list[Path] = []

    def run(modules: Sequence[Path], results: Path, _jobs: int) -> subprocess.CompletedProcess[str]:
        ran.extend(modules)
        results.write_text("")
        return subprocess.CompletedProcess([], 5, "", "")

    monkeypatch.setattr("tools.flow_coverage.run_scenarios", run)

    main(["UC-91", *arguments])

    assert ran == [tmp_path / "steps" / "annotation" / f"test_{name}.py" for name in sorted(names)]


def test_the_step_modules_of_every_named_use_case_run_in_one_pytest_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arguments = _project(tmp_path)
    (tmp_path / "use-cases" / "UC-92.md").write_text(
        "# UC-92\n\n[tests](../features/annotation/uc_92_other.feature)\n"
    )
    (tmp_path / "features" / "annotation" / "uc_92_other.feature").write_text(
        FEATURE.replace("@UC-91", "@UC-92")
    )
    modules = [
        tmp_path / "steps" / "annotation" / f"test_{name}.py"
        for name in ("uc_91_count_tapirs", "uc_92_other")
    ]
    for module in modules:
        module.parent.mkdir(parents=True, exist_ok=True)
        module.write_text("")
    runs: list[list[Path]] = []

    def run(given: Sequence[Path], results: Path, _jobs: int) -> subprocess.CompletedProcess[str]:
        runs.append(list(given))
        results.write_text("")
        return subprocess.CompletedProcess([], 5, "", "")

    monkeypatch.setattr("tools.flow_coverage.run_scenarios", run)

    main(["UC-91", "UC-92", *arguments])

    assert runs == [modules]


def test_the_last_twenty_lines_of_pytests_output_show_when_it_stops_before_it_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    arguments = _project(tmp_path)
    module = tmp_path / "steps" / "annotation" / "test_uc_91_count_tapirs.py"
    module.parent.mkdir(parents=True)
    module.write_text("")
    output = "".join(f"line {number}\n" for number in range(1, 31))

    def run(
        _modules: Sequence[Path], _results: Path, _jobs: int
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess([], 2, output, "")

    monkeypatch.setattr("tools.flow_coverage.run_scenarios", run)

    status = main(["UC-91", *arguments])

    assert status == 1
    assert capsys.readouterr().out.splitlines() == [
        "pytest stopped with status 2 before it reported:",
        *[f"  line {number}" for number in range(11, 31)],
    ]
