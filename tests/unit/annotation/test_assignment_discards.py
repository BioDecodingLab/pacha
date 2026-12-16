"""The discard of one assignment's answers reaches the consensus rule and nothing else (UC-07).

The first tests run in a world that holds the founding rule, under which three annotators who
agree make a field Final (D-691), so the rule's reaction to a discard shows in the field's
state. The property test checks which answers count after any discard, whichever command made it
(UC-07 V2.1, V5.1; CE-7, D-967).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tests.support.annotation import PartitionWorld
from tests.support.assignment_acts import AssignmentActScene
from tests.support.consensus import Voter, VoteScene

_FINAL = ("Final", 4.158882, 0, None)
# The two answers that stay still agree, so the field is Open and needs one more annotator.
_ONE_SHORT = ("Open", 2.772588, 1, None)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[tuple[VoteScene, Voter]]:
    """A founded organisation whose three annotators agree on both fields, the first one done."""
    with PartitionWorld.open(tmp_path / "world") as world:
        made = VoteScene.found(world)
        first = made.first
        for voter in (first, made.annotator(), made.annotator()):
            made.answer(voter)
        made.arrive_written()
        assert made.state() == _FINAL
        assert made.state(count=True)[0] == "Final"
        yield made, first


def test_a_discard_of_one_field_reopens_that_field_only(
    scene: tuple[VoteScene, Voter],
) -> None:
    votes, first = scene
    votes.world.service.end_batch(first.person, first.assignment)
    votes.arrive_written()

    votes.world.service.discard_assignment_answers(
        first.person, first.assignment, "counted from the wrong photos", {votes.answers.number}
    )
    # The discard shows only once its record arrived, so the count is Final until then.
    assert votes.state(count=True)[0] == "Final"
    votes.arrive_written()

    assert votes.state(count=True) == _ONE_SHORT
    assert votes.state() == _FINAL
    assert votes.world.rows("SELECT COUNT(*) FROM field_of_a_sequence_final_values") == [(1,)]


def test_a_cancellation_that_discards_a_field_reopens_it_and_closes_the_assignment(
    scene: tuple[VoteScene, Voter],
) -> None:
    votes, first = scene
    votes.world.service.cancel_assignment(
        first.person, first.assignment, "stopped answering", {votes.answers.listed}
    )
    votes.arrive_written()

    assert votes.state() == _ONE_SHORT
    assert votes.state(count=True) == ("Final", 4.158882, 0, 2.0)
    assert votes.world.rows("SELECT state FROM assignment WHERE id = ?", str(first.assignment)) == [
        ("Cancelled",)
    ]


def test_a_cancellation_that_keeps_every_answer_leaves_both_fields_final(
    scene: tuple[VoteScene, Voter],
) -> None:
    votes, first = scene
    votes.world.service.cancel_assignment(
        first.person, first.assignment, "stopped answering", set()
    )
    votes.arrive_written()

    assert votes.state() == _FINAL
    assert votes.state(count=True)[0] == "Final"


@settings(
    max_examples=12, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    named=st.sets(st.sampled_from([0, 1])),
    cancels=st.booleans(),
    another_answered=st.booleans(),
)
def test_the_answers_counted_after_a_discard_are_those_counted_before_less_the_discarded(
    tmp_path_factory: pytest.TempPathFactory,
    named: set[int],
    *,
    cancels: bool,
    another_answered: bool,
) -> None:
    with PartitionWorld.open(tmp_path_factory.mktemp("discards")) as world:
        scene = AssignmentActScene.open(world, complete=not cancels)
        if another_answered:
            scene.second_annotator()
        fields = [(scene.listed, scene.number)[position] for position in sorted(named)]
        before, history = _ids(world, counted=True), _ids(world, counted=False)
        discarded = {answer for field in fields for answer in scene.answers_on(field)}

        if cancels:
            scene.cancel(*fields)
        else:
            scene.discard(*fields)
        scene.act.land()

        assert _ids(world, counted=True) == before - discarded
        # The history keeps every answer, counted or not (CE-7).
        assert _ids(world, counted=False) == history


def _ids(world: PartitionWorld, *, counted: bool) -> set[str]:
    """Read the identifiers of the answers that count, or of every answer."""
    statement = "SELECT id FROM answer WHERE counted = 1" if counted else "SELECT id FROM answer"
    return {str(row[0]) for row in world.rows(statement)}
