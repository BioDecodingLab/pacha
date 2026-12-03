"""Tests of the check that each flow of a use case has its scenario (D-1047, D-412)."""

from pathlib import Path, PureWindowsPath

import pytest
from gherkin.errors import ParserError

from tools.scenario_flows import (
    MAIN,
    MAIN_LIST,
    FlowCode,
    Scenario,
    UseCaseCode,
    accepted_flows,
    check,
    flow_of,
    main,
    read_flows,
    read_scenarios,
)

PAGE = """# UC-91 Count tapirs

## Main flow

1. Coordinator opens the count.

## Variants

| Id | Variant | What changes |
|---|---|---|
| V1 | The count is empty | Nothing shows. |
| V2 | The count is late | A notice shows. |

## Exceptions

- **E1:** the store is unreachable. The count waits.

## Rules

| V9 | not a flow, since it sits outside the flow sections | - |
"""

FEATURE = """@UC-91
Feature: Count tapirs

  Background:
    Given an invented organisation

  @flow-main
  Scenario: The coordinator opens the count
    Given a count

  Rule: Late and empty counts

    @flow-V1
    Scenario: The count is empty
      Given no tapir

    @flow-V2
    Scenario Outline: The count is late
      Given <days> days of delay

      @flow-V2
      Examples:
        | days |
        | 3    |
"""


def _flows(*codes: str) -> frozenset[FlowCode]:
    return frozenset(FlowCode(code) for code in codes)


def _scenario(*tags: str) -> Scenario:
    return Scenario(Path("count.feature"), 7, "a scenario", frozenset(tags))


CRUDL_PAGE = """# UC-92 Manage nests

## Basic paths

1. Create: Coordinator gives the nest's code.
2. Update: Coordinator corrects its code.

## Exceptions

- **E1:** the code exists. The system refuses it.
"""

CRUDL_HEADINGS = """# UC-93 Manage burrows

## Main flow

Listing: the burrows by area.

### Create

1. The coordinator gives the burrow's area.

### Retrieve

1. The coordinator selects a burrow.
"""

PAGES = {
    UseCaseCode("UC-91"): _flows("main", "V1", "V2", "E1"),
    UseCaseCode("UC-92"): _flows("main-create", "main-update", "E1"),
}


def test_a_page_lists_its_main_flow_variants_and_exceptions() -> None:
    assert read_flows(PAGE) == _flows("main", "V1", "V2", "E1")


def test_each_numbered_basic_path_is_a_flow_of_its_own() -> None:
    assert read_flows(CRUDL_PAGE) == _flows("main-create", "main-update", "E1")


def test_each_subheading_of_the_main_flow_is_a_path_and_the_listing_is_not_required() -> None:
    assert read_flows(CRUDL_HEADINGS) == _flows("main-create", "main-retrieve")


def test_a_path_named_outside_the_main_flow_is_no_flow() -> None:
    page = "## Main flow\n\n1. The coordinator opens it.\n\n## Rules\n\n### Create\n"

    assert read_flows(page) == _flows("main")


def test_a_page_without_a_main_flow_section_lists_no_main_flow() -> None:
    assert read_flows("## Variants\n\n| V1 | a variant | - |\n") == _flows("V1")


def test_the_listing_is_accepted_only_beside_basic_paths() -> None:
    assert accepted_flows(_flows("main-create", "E1")) == _flows("main-create", "E1", MAIN_LIST)
    assert accepted_flows(_flows("main", "E1")) == _flows("main", "E1")


def test_a_scenario_inherits_the_tags_of_its_feature_and_rule() -> None:
    scenarios = read_scenarios(Path("count.feature"), FEATURE)

    assert [sorted(scenario.tags) for scenario in scenarios] == [
        ["@UC-91", "@flow-main"],
        ["@UC-91", "@flow-V1"],
        ["@UC-91", "@flow-V2"],
    ]
    assert scenarios[0].place == "count.feature:8"


def test_an_empty_feature_file_holds_no_scenario() -> None:
    assert not read_scenarios(Path("empty.feature"), "")


def test_a_file_that_is_not_gherkin_fails() -> None:
    with pytest.raises(ParserError):
        read_scenarios(Path("broken.feature"), "Feature: a\n  Scenario: b\n    Given c\n  Oops\n")


@pytest.mark.parametrize(
    ("tag", "flow"),
    [
        ("@flow-main", MAIN),
        ("@flow-main-create", "main-create"),
        ("@flow-main-retrieve", "main-retrieve"),
        ("@flow-main-update", "main-update"),
        ("@flow-main-delete", "main-delete"),
        ("@flow-main-list", MAIN_LIST),
        ("@flow-V12", "V12"),
        ("@flow-E3", "E3"),
        ("@main", None),
        ("@V1", None),
        ("@flow-Main", None),
        ("@flow-main.create", None),
        ("@flow-main-copy", None),
        ("@flow-X1", None),
        ("@wip", None),
    ],
)
def test_each_tag_maps_to_its_flow(tag: str, flow: str | None) -> None:
    assert flow_of(tag) == flow


def test_every_flow_with_its_scenario_passes() -> None:
    scenarios = [
        *(_scenario("@UC-91", f"@flow-{code}") for code in ("main", "V1", "V2", "E1")),
        *(_scenario("@UC-92", f"@flow-{code}") for code in ("main-create", "main-update", "E1")),
    ]

    assert check(scenarios, PAGES, every_use_case=True) == []


def test_the_listing_of_a_crudl_use_case_passes_beside_its_paths() -> None:
    scenarios = [
        _scenario("@UC-92", f"@flow-{code}")
        for code in ("main-create", "main-update", "main-list", "E1")
    ]

    assert check(scenarios, PAGES, every_use_case=False) == []


def test_a_path_without_its_scenario_fails() -> None:
    scenarios = [_scenario("@UC-92", "@flow-main-create"), _scenario("@UC-92", "@flow-E1")]

    assert check(scenarios, PAGES, every_use_case=False) == ["UC-92: no scenario for main-update"]


def test_a_flow_without_a_scenario_fails() -> None:
    scenarios = [_scenario("@UC-91", "@flow-main"), _scenario("@UC-91", "@flow-V1")]

    assert check(scenarios, PAGES, every_use_case=False) == ["UC-91: no scenario for E1, V2"]


def test_a_use_case_without_scenarios_fails_only_when_every_one_must_have_them() -> None:
    assert check([], PAGES, every_use_case=False) == []
    assert check([], PAGES, every_use_case=True) == [
        "UC-91: no scenario yet",
        "UC-92: no scenario yet",
    ]


@pytest.mark.parametrize(
    ("tags", "problem"),
    [
        (("@flow-main",), "needs one tag such as @UC-14 (found none)"),
        (
            ("@UC-91", "@UC-92", "@flow-main"),
            "needs one tag such as @UC-14 (found @UC-91, @UC-92)",
        ),
        (("@UC-91",), "needs a flow tag such as @flow-main, @flow-V1 or @flow-E2"),
        (("@UC-91", "@V1"), "needs a flow tag such as @flow-main, @flow-V1 or @flow-E2"),
        (("@UC-90", "@flow-main"), "@UC-90 has no page docs/use-cases/UC-90.md for its flows"),
        (("@UC-91", "@flow-V9"), "UC-91 lists no flow V9 in docs/use-cases/UC-91.md"),
        (("@UC-91", "@flow-main-list"), "UC-91 lists no flow main-list in docs/use-cases/UC-91.md"),
        (("@UC-92", "@flow-main"), "UC-92 lists no flow main in docs/use-cases/UC-92.md"),
        (
            ("@UC-92", "@flow-main-delete"),
            "UC-92 lists no flow main-delete in docs/use-cases/UC-92.md",
        ),
    ],
)
def test_a_badly_tagged_scenario_fails(tags: tuple[str, ...], problem: str) -> None:
    problems = check([_scenario(*tags)], PAGES, every_use_case=False)

    assert problems[0].startswith("count.feature:7: ")
    assert problems[0].endswith(problem)


def test_a_message_names_the_page_with_a_slash_on_a_system_whose_folders_use_a_backslash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tools.scenario_flows.USE_CASES", PureWindowsPath("docs/use-cases"))

    problems = check([_scenario("@UC-91", "@flow-V9")], PAGES, every_use_case=False)

    assert problems[0].endswith("UC-91 lists no flow V9 in docs/use-cases/UC-91.md")


def test_main_reads_the_folders(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pages = tmp_path / "use-cases"
    pages.mkdir()
    (pages / "UC-91.md").write_text(PAGE)
    features = tmp_path / "features" / "annotation"
    features.mkdir(parents=True)
    (features / "count.feature").write_text(FEATURE)
    arguments = ["--features", str(tmp_path / "features"), "--use-cases", str(pages)]

    assert main(arguments) == 1
    assert "UC-91: no scenario for E1" in capsys.readouterr().out


def test_main_passes_before_any_feature_file_exists(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pages = tmp_path / "use-cases"
    pages.mkdir()
    (pages / "UC-91.md").write_text(PAGE)
    arguments = ["--features", str(tmp_path / "absent"), "--use-cases", str(pages)]

    assert main(arguments) == 0
    assert main([*arguments, "--all"]) == 1
    assert "0 scenarios over 0 of 1 use cases" in capsys.readouterr().out


def test_main_reports_a_file_that_is_not_gherkin(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pages = tmp_path / "use-cases"
    pages.mkdir()
    features = tmp_path / "features"
    features.mkdir()
    (features / "broken.feature").write_text("Scenario without a feature\n")

    assert main(["--features", str(features), "--use-cases", str(pages)]) == 1
    assert "not valid Gherkin" in capsys.readouterr().out


def test_the_repository_pages_list_the_paths_of_manage_cameras() -> None:
    flows = read_flows(Path("docs/use-cases/UC-12.md").read_text(encoding="utf-8"))

    paths = {flow for flow in flows if flow.startswith("main")}
    assert paths == {"main-create", "main-retrieve", "main-update", "main-delete"}


def test_the_repository_pages_list_the_flows_of_import_media() -> None:
    flows = read_flows(Path("docs/use-cases/UC-14.md").read_text(encoding="utf-8"))

    variants = {f"V{number}" for number in range(1, 16)}
    exceptions = {f"E{number}" for number in range(2, 20)}
    assert flows == _flows("main", *variants, *exceptions)
