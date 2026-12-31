"""The flags that the records of a model's weights give, judged on arrival (D-370, D-853).

A deletion counts only when its author held a role of the operation's row at the arrival
stamp, a waiting record changes nothing, and a record handled twice leaves the same rows
(C52 of D-1079, D-1091).
"""

from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.weights import (
    FILE_DELETED_FOR_GOOD,
    MODEL,
    MODEL_REMOVAL,
    WEIGHTS_DELETION,
    ModelWeights,
    WeightsHandler,
)
from pacha.synchronisation.weights import HANDLERS as WEIGHTS_HANDLERS
from tests.support.bus import by_decision, stamp_at
from tests.support.weights import (
    ANNOTATOR,
    DETECTOR,
    EXPERT,
    PRACTITIONER,
    act,
    computer,
    grant,
    removal,
)


def _flags(
    *, registered: bool = True, retired: bool = False, removed: bool = False, gone: bool = False
) -> list[ModelWeights]:
    return [ModelWeights(DETECTOR, registered, retired, removed, gone)]


def test_a_counted_registration_asks_every_computer_for_the_weights(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))

        assert here.weights() == _flags()
        assert here.weights()[0].wanted


def test_a_refused_registration_asks_for_nothing(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR), verdict=Verdict.NOT_COUNTED)

        assert here.weights() == []


def test_an_experts_deletion_retires_the_weights_and_keeps_the_model(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(grant(EXPERT, Role.EXPERT), act(MODEL, PRACTITIONER, DETECTOR))

        here.arrive(act(WEIGHTS_DELETION, EXPERT, DETECTOR))

        assert here.weights() == _flags(retired=True)
        assert not here.weights()[0].wanted


def test_a_practitioners_removal_removes_the_model(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(grant(PRACTITIONER, Role.ML_PRACTITIONER), act(MODEL, PRACTITIONER, DETECTOR))

        here.arrive(act(MODEL_REMOVAL, PRACTITIONER, DETECTOR))

        assert here.weights() == _flags(removed=True)


@pytest.mark.parametrize(
    ("record_type", "author", "role"),
    [
        (WEIGHTS_DELETION, ANNOTATOR, Role.ANNOTATOR),
        # Only an ML practitioner deletes a model (UC-28 V1), so an expert's removal is outside.
        (MODEL_REMOVAL, EXPERT, Role.EXPERT),
    ],
)
def test_a_deletion_outside_its_authors_roles_counts_for_nothing(
    tmp_path: Path, record_type: str, author: PersonId, role: Role
) -> None:
    with computer(tmp_path) as here:
        here.arrive(grant(author, role), act(MODEL, PRACTITIONER, DETECTOR))

        here.arrive(act(record_type, author, DETECTOR))

        assert here.weights() == _flags()


def test_a_role_removed_before_the_arrival_stamp_refuses_the_deletion(tmp_path: Path) -> None:
    granted = grant(EXPERT, Role.EXPERT)
    with computer(tmp_path) as here:
        # The grant lands at minute 1 and its removal at minute 2, at the removal's own instant,
        # so the deletion that lands at minute 4 meets no expert role.
        here.arrive(granted, removal(granted, stamp_at(2)), act(MODEL, PRACTITIONER, DETECTOR))

        here.arrive(act(WEIGHTS_DELETION, EXPERT, DETECTOR))

        assert here.weights() == _flags()


@pytest.mark.parametrize(
    ("record_type", "author", "role", "flags"),
    [
        (WEIGHTS_DELETION, EXPERT, Role.EXPERT, _flags(retired=True)),
        (MODEL_REMOVAL, PRACTITIONER, Role.ML_PRACTITIONER, _flags(removed=True)),
        (WEIGHTS_DELETION, ANNOTATOR, Role.ANNOTATOR, _flags()),
    ],
    ids=["a former expert", "a former practitioner", "never a role of the operation"],
)
def test_a_deletion_that_a_decision_counts_needs_a_role_that_its_author_had_held(
    tmp_path: Path, record_type: str, author: PersonId, role: Role, flags: list[ModelWeights]
) -> None:
    granted = grant(author, role)
    with computer(tmp_path) as here:
        here.arrive(granted, removal(granted, stamp_at(2)), act(MODEL, PRACTITIONER, DETECTOR))

        here.arrive(by_decision(act(record_type, author, DETECTOR)))

        assert here.weights() == flags


def test_a_refused_deletion_leaves_the_weights_on_every_computer(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(grant(EXPERT, Role.EXPERT), act(MODEL, PRACTITIONER, DETECTOR))

        here.arrive(act(WEIGHTS_DELETION, EXPERT, DETECTOR), verdict=Verdict.NOT_COUNTED)

        assert here.weights() == _flags()


def test_a_record_that_the_file_left_for_good_marks_it_gone(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(grant(EXPERT, Role.EXPERT), act(MODEL, PRACTITIONER, DETECTOR))
        here.arrive(act(WEIGHTS_DELETION, EXPERT, DETECTOR))

        here.arrive(act(FILE_DELETED_FOR_GOOD, EXPERT, DETECTOR))

        assert here.weights() == _flags(retired=True, gone=True)


def test_a_waiting_deletion_changes_nothing_until_it_arrives(tmp_path: Path) -> None:
    deletion = act(WEIGHTS_DELETION, EXPERT, DETECTOR)
    with computer(tmp_path) as here:
        here.arrive(grant(EXPERT, Role.EXPERT), act(MODEL, PRACTITIONER, DETECTOR))
        handler = WEIGHTS_HANDLERS[WEIGHTS_DELETION](here.own)
        assert isinstance(handler, WeightsHandler)

        with here.own.transaction():
            handler.handle(deletion, None)

        assert here.weights() == _flags()


@pytest.mark.parametrize(
    "made",
    [
        act(MODEL, PRACTITIONER, DETECTOR, version=2),
        act(MODEL, PRACTITIONER, DETECTOR).model_copy(update={"body": {"id": "not-a-model"}}),
        act(MODEL, PRACTITIONER, DETECTOR).model_copy(update={"body": {"id": 7}}),
    ],
    ids=["a later version", "an identifier that does not read", "a number in place of one"],
)
def test_a_record_that_does_not_read_changes_nothing(tmp_path: Path, made: Record) -> None:
    with computer(tmp_path) as here:
        here.arrive(made)

        assert here.weights() == []


def test_a_record_handled_twice_changes_nothing(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(grant(EXPERT, Role.EXPERT), act(MODEL, PRACTITIONER, DETECTOR))
        deletion = act(WEIGHTS_DELETION, EXPERT, DETECTOR)
        here.arrive(deletion)
        before = database_digest(here.own.connection)
        handler = WEIGHTS_HANDLERS[WEIGHTS_DELETION](here.own)
        assert isinstance(handler, WeightsHandler)
        (arrived,) = (
            item
            for item in here.history.arrivals.values()
            if item.record.identifier == deletion.identifier
        )

        with here.own.transaction():
            handler.handle(arrived.record, arrived.key)

        assert database_digest(here.own.connection) == before


def test_after_a_restart_the_subscriber_resumes_from_its_checkpoint(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(grant(EXPERT, Role.EXPERT), act(MODEL, PRACTITIONER, DETECTOR))
        history, minute = here.history, here.minute
    with computer(tmp_path) as restarted:
        restarted.history, restarted.minute = history, minute
        reads = history.reads

        restarted.arrive(act(WEIGHTS_DELETION, EXPERT, DETECTOR))

        assert restarted.weights() == _flags(retired=True)
        # One read after the checkpoint, and no replay of the records before it.
        assert history.reads == reads + 1
