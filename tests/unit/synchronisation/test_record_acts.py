"""Unit tests of the operations that a record shows can have written it (UC-10 E23, D-580).

The tests of threat RF-6 send each act under each role
(``tests/integration/security/test_rf_6.py``). These tests hold the boundaries of each line, the
types without one, and the bodies that no module writes, which a changed copy of PACHA may send.
"""

import uuid
from collections.abc import Mapping
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.shared_kernel.enumerations import FileState, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, make_record, new_record_id
from pacha.synchronisation.record_acts import LINES, WITHOUT_LINE, writers_of
from pacha.synchronisation.role_matrix import ROLE_MATRIX
from pacha.synchronisation.writers import WRITERS
from tests.support.clock import START, FakeClock
from tests.support.records import signer_for_test

_AUTHOR: Final = PersonId(uuid.UUID("7a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"))
_OTHER: Final = str(uuid.UUID("8b2c3d4e-5f6a-4b7c-9d8e-0f1a2b3c4d5e"))
_KEY: Final = signer_for_test().key
_REPAIR: Final[Mapping[str, JsonValue]] = {
    "file_state": "unreadable",
    "act": "send_sequence_to_repair",
    "media": _OTHER,
    "since": "2030-01-07T08:00:00Z",
}
_REPAIRS: Final = {"send_sequence_to_repair", "send_track_to_repair"}
_OUT_OF_THE_BATCH: Final = {"remove_sequence_from_batch"}
_TO_A_COLLEAGUE: Final = {"assign_batch", "reassign_assignment"}
_INDIVIDUAL_ANSWERS: Final = {"record_individual_answer", "record_sequence_answers"}
_USUAL_RUNS: Final = {"start_inference_run", "record_hpc_inference_run"}


def _record(kind: str, body: Mapping[str, JsonValue], *, replaces: bool = False) -> Record:
    made = make_record(
        FakeClock(START),
        record_type=kind,
        version=1,
        author=_AUTHOR,
        key=_KEY,
        body={},
        superseded_record=new_record_id(START) if replaces else None,
    )
    # A new record of some types gains a random value, and a blanked one holds nothing at all.
    return made.model_copy(update={"body": dict(body)})


def _all(kind: str, *, but: set[str] | None = None) -> set[str]:
    return set(WRITERS[kind]) - (but or set())


def _writers(record: Record, *, changes_readers: bool = False) -> set[str]:
    left = writers_of(record, changes_readers=changes_readers)
    assert left is not None  # Only a type that no operation writes gives None.
    return set(left)


def _without(key: str) -> dict[str, JsonValue]:
    return {name: value for name, value in _REPAIR.items() if name != key}


@pytest.mark.parametrize(
    ("kind", "body", "left"),
    [
        # Media reads a repair only from the three keys together, beside an unreadable file.
        *(
            pytest.param("CardMedium", _without(key), _all("CardMedium", but=_REPAIRS), id=key)
            for key in ("act", "media", "since", "file_state")
        ),
        pytest.param(
            "CardMedium",
            {**_REPAIR, "file_state": "lost"},
            _all("CardMedium", but=_REPAIRS),
            id="a lost photo with the keys of a repair",
        ),
        *(
            pytest.param("CardMedium", {**_REPAIR, "file_state": state}, {_REPAIR["act"]}, id=label)
            for state, label in {
                FileState.IN_THE_RECYCLE_BIN.value: "a repair that names a photo in «Papelera»",
                FileState.ERASED.value: "a repair that names an erased photo",
            }.items()
        ),
        pytest.param(
            "CardMedium",
            {**_REPAIR, "act": "change_file_state"},
            {"change_file_state"},
            id="a restore of a photo that was damaged before «Papelera»",
        ),
        pytest.param(
            "CardMedium",
            {**_REPAIR, "act": ["send_sequence_to_repair"]},
            set(),
            id="a repair by a list of acts",
        ),
        pytest.param(
            "Sequence",
            {"withdrawn": "1"},
            _all("Sequence", but=_OUT_OF_THE_BATCH),
            id="a mark of withdrawal that is a text",
        ),
        pytest.param(
            "BatchAssignment",
            {"holder": str(_AUTHOR)},
            _all("BatchAssignment"),
            id="her own assignment",
        ),
        *(
            pytest.param("BatchAssignment", body, _TO_A_COLLEAGUE, id=f"an assignment of {holder}")
            for holder, body in {
                "nobody": {"batch": _OTHER},
                "a null holder": {"holder": None},
                "her identifier in capitals": {"holder": str(_AUTHOR).upper()},
            }.items()
        ),
        pytest.param(
            "Individual",
            {"species": _OTHER, "code": None, "deleted_at": None},
            _all("Individual"),
            id="an individual without a code",
        ),
        *(
            pytest.param(
                "Individual",
                {key: value},
                _all("Individual", but=_INDIVIDUAL_ANSWERS),
                id=f"an individual with {key} «{value}»",
            )
            # Annotation shows an individual with an empty code as confirmed, since only a missing
            # one marks a proposal.
            for key, value in (
                ("code", "OC-07"),
                ("code", ""),
                ("deleted_at", "2030-01-07T08:00:00Z"),
            )
        ),
        *(
            pytest.param(
                "SurveyForCoordinators",
                body,
                _all("SurveyForCoordinators", but={"update_survey"}),
                id=f"a survey with {change}",
            )
            for change, body in {
                "a deployment added": {"added_deployments": [_OTHER], "removed_deployments": []},
                "a deployment removed": {"added_deployments": [], "removed_deployments": [_OTHER]},
                "a deletion time": {"deleted_at": "2030-01-07T08:00:00Z"},
            }.items()
        ),
        pytest.param(
            "SurveyForCoordinators",
            {"added_deployments": [], "removed_deployments": [], "deleted_at": None},
            _all("SurveyForCoordinators"),
            id="a survey that keeps its deployments",
        ),
        pytest.param(
            "Message",
            {"author": _OTHER, "flagged_answer": _OTHER},
            set(),
            id="a doubt in another person's name",
        ),
        pytest.param(
            "Message",
            {"text": "The tail looks too short.", "flagged_answer": None},
            {"write_message", "doubt_field", "escalate_fields"},
            id="a message that names no author",
        ),
        pytest.param(
            "NotPublicMark",
            {"set_by": None, "lifted_by": None},
            _all("NotPublicMark", but={"lift_not_public_mark"}),
            id="a mark that nobody lifted",
        ),
        pytest.param("InferenceRun", {"id": _OTHER}, _USUAL_RUNS, id="a run without its settings"),
        *(
            pytest.param(
                "InferenceRun",
                {"uses_usual_settings": False, "started_by": starter},
                left,
                id=f"a recompute that {who} started",
            )
            for who, starter, left in (
                ("its author", str(_AUTHOR), {"recompute_proposals"}),
                ("a colleague", _OTHER, _USUAL_RUNS),
            )
        ),
        *(
            pytest.param("Answer", body, set(), id=f"an answer by {answerer}")
            for answerer, body in {
                "nobody": {"classified_by": None, "blanked": False},
                "another person": {"classified_by": _OTHER, "picked_views": [_OTHER]},
            }.items()
        ),
        pytest.param(
            "Answer",
            {"classified_by": _OTHER, "blanked": True},
            {"restrict_observation_field"},
            id="a blanking of another person's answer",
        ),
        # Every role that answers may name an individual and pick views of it (UC-02 V15.2).
        pytest.param(
            "Answer",
            {"named_individual": _OTHER, "picked_views": [_OTHER]},
            _all("Answer", but={"restrict_observation_field"}),
            id="an answer that names an individual",
        ),
        pytest.param(
            "RemovalRecord",
            {"removed": _OTHER, "act": None},
            set(WRITERS["ReferencePhoto"]),
            id="a removed photo whose act is null",
        ),
        # A computer reports only its own person's media, whatever role lets her hold a batch.
        pytest.param(
            "MediaShortfall",
            {"person": str(_AUTHOR)},
            set(WRITERS["MediaShortfall"]),
            id="a shortfall of her own media",
        ),
        pytest.param(
            "MediaShortfall", {"person": _OTHER}, set(), id="a shortfall of another person's media"
        ),
    ],
)
def test_a_record_keeps_the_operations_that_can_have_written_its_body(
    kind: str, body: dict[str, JsonValue], left: set[str]
) -> None:
    assert _writers(_record(kind, body)) == left


@pytest.mark.parametrize(
    ("kind", "body", "refused"),
    [
        # A later version of a proposed individual is no answer that proposes one (UC-49).
        pytest.param("Individual", {"code": None}, _INDIVIDUAL_ANSWERS, id="individual"),
        # Restoring a survey clears its deletion time, and only its deployments tell more.
        pytest.param("Survey", {"deleted_at": None}, set(), id="survey"),
        pytest.param("Survey", {"removed_deployments": [_OTHER]}, {"update_survey"}, id="regroup"),
        pytest.param("InferenceRun", {"uses_usual_settings": False}, set(), id="recompute"),
    ],
)
def test_a_record_that_supersedes_another_keeps_the_operations_that_change_one(
    kind: str, body: dict[str, JsonValue], refused: set[str]
) -> None:
    assert _writers(_record(kind, body, replaces=True)) == _all(kind, but=refused)


def test_each_type_whose_operations_admit_different_roles_has_a_line_or_a_reason_without_one() -> (
    None
):
    mixed = {
        kind
        for kind, operations in WRITERS.items()
        if len({tuple(_admitted(operation)) for operation in operations}) > 1
    }

    assert mixed == LINES.keys() | WITHOUT_LINE.keys()
    assert not LINES.keys() & WITHOUT_LINE.keys()


def _admitted(operation: str) -> list[Role]:
    return [role for role in Role if ROLE_MATRIX.admits(operation, {role})]


@pytest.mark.parametrize("kind", sorted(WRITERS))
def test_a_blanked_record_keeps_every_operation_of_its_type(kind: str) -> None:
    # A blanking leaves the envelope alone, and the modules read nothing from it (D-953).
    assert _writers(_record(kind, {}, replaces=True)) == set(WRITERS[kind])


@pytest.mark.parametrize("kind", ["Deployment", *sorted(WITHOUT_LINE)])
def test_a_type_without_a_line_keeps_every_operation_whatever_its_body_holds(kind: str) -> None:
    assert _writers(_record(kind, {"act": "lost", "author": _OTHER})) == set(WRITERS[kind])


def test_a_type_that_no_operation_writes_has_no_writers_to_give() -> None:
    assert writers_of(_record("Invented", {"n": 1}), changes_readers=False) is None


# The keys that the lines read, so that most drawn bodies reach a rule of some line.
_READ_KEYS: Final = [
    "act",
    "added_deployments",
    "author",
    "blanked",
    "classified_by",
    "code",
    "deleted_at",
    "file_state",
    "flagged_answer",
    "holder",
    "lifted_by",
    "media",
    "readers",
    "removed_deployments",
    "since",
    "started_by",
    "uses_usual_settings",
    "withdrawn",
]
_VALUES: Final = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.sampled_from(["unreadable", "send_track_to_repair", "every member", str(_AUTHOR), ""])
    | st.text(max_size=8),
    lambda values: (
        st.lists(values, max_size=3) | st.dictionaries(st.text(max_size=4), values, max_size=3)
    ),
    max_leaves=6,
)
_BODIES: Final = st.dictionaries(
    st.sampled_from(_READ_KEYS) | st.text(max_size=6), _VALUES, max_size=8
)


@given(
    kind=st.sampled_from(sorted(LINES)),
    body=_BODIES,
    replaces=st.booleans(),
    changes_readers=st.booleans(),
)
def test_no_body_adds_an_operation_to_its_type_or_stops_the_check(
    kind: str, body: dict[str, JsonValue], *, replaces: bool, changes_readers: bool
) -> None:
    record = _record(kind, body, replaces=replaces)

    assert _writers(record, changes_readers=changes_readers) <= set(WRITERS[kind])
