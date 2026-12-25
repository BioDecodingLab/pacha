"""Tests of the rules that every acceptance step obeys before it reaches a binding (D-1119)."""

import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.service import Publication
from tests.acceptance.steps.scenario import (
    PENDING,
    Cqs,
    FeatureTable,
    GherkinStep,
    Keyword,
    Operation,
    RunningScenario,
    Step,
    StepRow,
    keeps_skeleton_body,
    opener_of,
    pending_operations,
    perform,
)

SKELETON = Operation("get_activity_pattern", Cqs.QUERY, "publication", "Publication")
OTHER_SKELETON = Operation("get_survey_period", Cqs.QUERY, "field_register", "FieldRegister")
UC_05 = "annotation/uc_05_hand_back_a_batch.feature"


def skeleton() -> None:
    """Hold the body that the skeleton generator writes."""
    raise NotImplementedError


def skeleton_with_message() -> None:
    raise NotImplementedError(filled.__name__)


def filled() -> int:
    """Hold a body of its own."""
    return 1


def ask_skeleton() -> None:
    """Call the operation as a binding would, through the service class."""
    # A skeleton raises before it reads its four arguments, so each may be None.
    method: Callable[..., object] = Publication.get_activity_pattern
    method(object.__new__(Publication), None, None, None, None)


def body(*arguments: object) -> None:
    """Stand for an operation's filled body."""
    del arguments


def step(keyword: Keyword, *operations: Operation, text: str = "Nora hands back") -> Step:
    row = StepRow(7, keyword, text, ("main.3",), operations) if operations else None
    parsed = GherkinStep(text, 7, {}, None, None)
    return Step("UC-05", "main", "A hand-back", keyword, parsed, row)


class World:
    """A world whose binding does what each test tells it, and counts its state in bytes."""

    def __init__(self, act: Callable[[], object] = filled, *, holds: bool = True) -> None:
        """Keep what the binding does at each step and whether each Then holds."""
        self.act = act
        self.held = holds
        self.state = b""

    def given(self, step: Step) -> None:
        """Do the test's act."""
        del step
        self.act()

    def when(self, step: Step) -> None:
        """Do the test's act."""
        del step
        self.act()

    def then(self, step: Step) -> bool:
        """Do the test's act and answer as the test chose."""
        del step
        self.act()
        return self.held

    def snapshot(self) -> bytes:
        """Return the state that the test set."""
        return self.state


def test_a_body_that_only_raises_is_a_skeleton_with_or_without_a_message_or_a_docstring() -> None:
    assert keeps_skeleton_body(skeleton)
    assert keeps_skeleton_body(skeleton_with_message)
    assert keeps_skeleton_body(skeleton.__code__)


def test_a_body_of_its_own_or_a_function_without_source_is_no_skeleton() -> None:
    assert not keeps_skeleton_body(filled)
    assert not keeps_skeleton_body(len)


def test_every_generated_operation_of_the_core_still_counts_as_a_skeleton() -> None:
    assert pending_operations((SKELETON, OTHER_SKELETON)) == (
        "get_activity_pattern",
        "get_survey_period",
    )


@given(
    st.text(alphabet=st.characters(blacklist_characters='"«»'), max_size=20),
    st.text(alphabet=st.characters(blacklist_characters='"«»'), max_size=20),
)
def test_quoted_reads_double_quotes_and_guillemets_in_order(first: str, second: str) -> None:
    found = step(Keyword.GIVEN, text=f'annotator "{first}" holds «{second}»').quoted
    assert found == (first, second)


def test_numbers_skips_quoted_texts_and_keeps_thousands_and_decimals() -> None:
    found = step(
        Keyword.THEN, text='Nora has 31 answers in batch "KUY26-0518" of 4,000 and 0.84'
    ).numbers
    assert found == ("31", "4,000", "0.84")


def test_a_step_without_a_row_realises_nothing_and_names_no_operation() -> None:
    plain = step(Keyword.GIVEN)
    assert (plain.text, plain.realises, plain.operations) == ("Nora hands back", (), ())


def test_a_when_that_calls_the_operation_of_its_row_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Publication, "get_activity_pattern", body)
    perform(World(ask_skeleton), step(Keyword.WHEN, SKELETON))


def test_a_when_that_skips_the_operation_of_its_row_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Publication, "get_activity_pattern", body)
    with pytest.raises(AssertionError, match="did not call get_activity_pattern"):
        perform(World(), step(Keyword.WHEN, SKELETON))


def test_a_then_that_does_not_hold_fails() -> None:
    with pytest.raises(AssertionError, match="does not hold"):
        perform(World(holds=False), step(Keyword.THEN))


def test_a_then_that_changes_the_state_it_reads_fails() -> None:
    world = World()

    def change() -> None:
        world.state = b"changed"

    world.act = change
    with pytest.raises(AssertionError, match="changed the state"):
        perform(world, step(Keyword.THEN))


def test_a_given_that_reaches_a_skeleton_reports_pending() -> None:
    arrange = World(ask_skeleton)
    with pytest.raises(
        pytest.skip.Exception, match=f"^{PENDING} .*Publication.get_activity_pattern"
    ):
        perform(arrange, step(Keyword.GIVEN))


def perform_or_fail_on_skip(world: World, performed: Step) -> None:
    """Perform a step, and fail where the runtime reports it pending."""
    # pytest.raises lets a skip through, so a broken rule would only turn the test skipped.
    # The test fails instead: a binding's own error must never hold its scenario pending (D-1114).
    try:
        perform(world, performed)
    except pytest.skip.Exception as skipped:
        pytest.fail(f"a binding's own error was reported as pending: {skipped.msg}")


def test_a_not_implemented_error_outside_the_core_is_the_bindings_fault() -> None:
    with pytest.raises(NotImplementedError):
        perform_or_fail_on_skip(World(skeleton), step(Keyword.WHEN))


@pytest.mark.parametrize(
    "tags",
    [
        {"UC-05"},
        {"flow-main"},
        {"UC-05", "UC-06", "flow-main"},
        {"UC-05", "flow-main", "flow-V1"},
    ],
)
def test_a_scenario_needs_one_use_case_tag_and_one_flow_tag(tags: set[str]) -> None:
    with pytest.raises(pytest.fail.Exception, match="needs one use-case tag and one flow tag"):
        RunningScenario.from_tags(UC_05, "A hand-back", frozenset(tags), frozenset())


def one_row_table(feature: str) -> FeatureTable:
    """Stand for a feature's table with one row on line 7, so no test needs a committed one."""
    row = StepRow(7, Keyword.WHEN, "Nora hands back", ("main.3",), (SKELETON,))
    return FeatureTable(feature, "UC-05", {7: row})


def test_a_scenario_waits_for_the_operations_of_its_rows_and_names_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tests.acceptance.steps.scenario.table_of", one_row_table)
    tags = frozenset({"UC-05", "flow-main"})
    reason = RunningScenario.from_tags(UC_05, "A hand-back", tags, frozenset({7})).pending_reason()
    assert reason == f"{PENDING} UC-05 flow main waits for get_activity_pattern, still skeletons"


def test_a_scenario_whose_operations_have_bodies_is_not_pending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tests.acceptance.steps.scenario.table_of", one_row_table)
    monkeypatch.setattr("tests.acceptance.steps.scenario.keeps_skeleton_body", body)
    tags = frozenset({"UC-05", "flow-main"})
    assert (
        RunningScenario.from_tags(UC_05, "A hand-back", tags, frozenset({7})).pending_reason()
        is None
    )


def test_a_use_case_without_a_binding_fails_with_the_path_to_write(tmp_path: Path) -> None:
    del tmp_path
    # UC-99 is no use case, so no later task can write its binding and empty the test.
    with pytest.raises(
        pytest.fail.Exception, match=r"write tests/scenario_bindings/annotation/uc_99\.py"
    ):
        opener_of("annotation", "UC-99")


@pytest.fixture
def bindings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Make a package of bindings of this test's own, so that no test writes into tests/.

    The package leaves sys.modules after the test. `mutmut run` alone runs the tests twice in one
    interpreter, and pytest deletes the oldest numbered temporary folders, which every run on
    the computer shares; a cached package would then point the next run at a folder that is
    gone, and its import would fail (D-1119).
    """
    package = re.sub(r"\W", "_", f"bindings_{tmp_path.name}")
    folder = tmp_path / package / "annotation"
    folder.mkdir(parents=True)
    for init in (folder.parent / "__init__.py", folder / "__init__.py"):
        init.write_text("", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr("tests.acceptance.steps.scenario.BINDINGS", package)
    yield folder
    for name in [name for name in sys.modules if name.partition(".")[0] == package]:
        del sys.modules[name]


def test_a_binding_that_imports_a_missing_module_shows_its_own_error(bindings: Path) -> None:
    (bindings / "uc_05.py").write_text("import a_module_nobody_wrote\n", encoding="utf-8")
    with pytest.raises(ModuleNotFoundError, match="a_module_nobody_wrote"):
        opener_of("annotation", "UC-05")


def test_a_binding_without_open_world_fails_and_one_with_it_gives_it(bindings: Path) -> None:
    (bindings / "uc_05.py").write_text("OPEN = None\n", encoding="utf-8")
    (bindings / "uc_06.py").write_text("def open_world(folder):\n    return folder\n", "utf-8")
    with pytest.raises(pytest.fail.Exception, match="has no function open_world"):
        opener_of("annotation", "UC-05")
    assert opener_of("annotation", "UC-06").__name__ == "open_world"
