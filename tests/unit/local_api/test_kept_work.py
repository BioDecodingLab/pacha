"""Media's way to keep or drop unsaved work, over Annotation's own tables (UC-02 E1.2, E14.2).

Each test opens Annotation's file in its own data folder, as the core does, and reads the rows
that the work leaves, since the work is no record (D-1050). The people are invented.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from typing import Final

import pytest

from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.tables import open_own_file
from pacha.local_api.kept_work import AnnotationKeptWork
from pacha.shared_kernel.dtos import (
    IndividualAnswer,
    SequenceAnswer,
    TrackAnswer,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import IndividualAnswerKind
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.support.module_files import ModuleFiles
from tests.support.partition_data import person

_NORA: Final = person("Nora")
_OLGA: Final = person("Olga")
_ANA: Final = person("Ana")
_SEQUENCE: Final = SequenceId(uuid.UUID(int=21))
_OTHER: Final = SequenceId(uuid.UUID(int=22))
_FIELD: Final = FieldOfASequenceId(uuid.UUID(int=31))
_ELSEWHERE: Final = FieldOfASequenceId(uuid.UUID(int=32))
_SAME_SEQUENCE: Final = FieldOfASequenceId(uuid.UUID(int=33))
_WORK: Final = UnsavedWork(
    tracks=(),
    track_answers=(
        TrackAnswer(track=TrackId(uuid.UUID(int=41)), field_answers=(), behaviour_spans=()),
    ),
    chosen_value=None,
)


class _Reviews:
    """Says which fields each person reviews, as Annotation's view of the assignments would."""

    def __init__(self, held: dict[PersonId, dict[FieldOfASequenceId, SequenceId]]) -> None:
        self._held = held

    def review_fields_of(self, member: PersonId) -> dict[FieldOfASequenceId, SequenceId]:
        return dict(self._held.get(member, {}))


@pytest.fixture(name="own")
def _own(module_files: ModuleFiles) -> Iterator[OwnFile]:
    with open_own_file(module_files.folder) as own:
        yield own


def _kept(own: OwnFile) -> AnnotationKeptWork:
    reviews = _Reviews({_OLGA: {_FIELD: _SEQUENCE, _ELSEWHERE: _OTHER}})
    return AnnotationKeptWork(LocalWorkTables(own), reviews)


def _rows(own: OwnFile, table: str) -> list[tuple[object, ...]]:
    statements = {
        "unsaved_answer": "SELECT annotator, sequence, answer FROM unsaved_answer ORDER BY 1, 2",
        "unsaved_field_work": (
            "SELECT member, field_of_a_sequence, work FROM unsaved_field_work ORDER BY 1, 2"
        ),
        "in the order kept": "SELECT field_of_a_sequence FROM unsaved_field_work ORDER BY place",
    }
    return [tuple(row) for row in own.connection.execute(statements[table])]


def test_a_member_who_reviews_nothing_keeps_the_answers_on_her_tracks(own: OwnFile) -> None:
    _kept(own).keep_unsaved_work(_NORA, _SEQUENCE, _WORK)

    ((annotator, sequence, text),) = _rows(own, "unsaved_answer")
    assert (annotator, sequence) == (str(_NORA), str(_SEQUENCE))
    kept = SequenceAnswer.model_validate_json(str(text))
    assert kept.track_answers == _WORK.track_answers
    assert (kept.blank, kept.comment, kept.time_on_screen) == (False, None, dt.timedelta(0))
    assert not _rows(own, "unsaved_field_work")


def test_a_reviewer_keeps_her_work_with_each_field_that_she_reviews_of_the_sequence(
    own: OwnFile,
) -> None:
    _kept(own).keep_unsaved_work(_OLGA, _SEQUENCE, _WORK)

    ((member, field, text),) = _rows(own, "unsaved_field_work")
    assert (member, field) == (str(_OLGA), str(_FIELD))
    assert UnsavedWork.model_validate_json(str(text)) == _WORK
    assert not _rows(own, "unsaved_answer")


def test_a_reviewer_of_two_fields_of_the_sequence_keeps_them_in_the_order_of_their_identifiers(
    own: OwnFile,
) -> None:
    # The view names the later identifier first, and its order is no rule.
    reviews = _Reviews({_OLGA: {_SAME_SEQUENCE: _SEQUENCE, _FIELD: _SEQUENCE}})

    AnnotationKeptWork(LocalWorkTables(own), reviews).keep_unsaved_work(_OLGA, _SEQUENCE, _WORK)

    assert _rows(own, "in the order kept") == [(str(_FIELD),), (str(_SAME_SEQUENCE),)]


def test_the_choice_for_an_animal_stays_on_the_window_and_writes_nothing(own: OwnFile) -> None:
    before = database_digest(own.connection)
    choice = IndividualAnswer(
        kind=IndividualAnswerKind.NOT_IDENTIFIABLE, individual=None, views=frozenset()
    )

    _kept(own).keep_unsaved_choice(_OLGA, TrackId(uuid.UUID(int=41)), choice)

    assert database_digest(own.connection) == before


def test_dropping_removes_her_answer_on_the_sequence_and_no_other_work(own: OwnFile) -> None:
    # Ana's answer on the same sequence stays, since each member keeps her own work.
    kept = _kept(own)
    for member, sequence in (
        (_NORA, _SEQUENCE),
        (_NORA, _OTHER),
        (_ANA, _SEQUENCE),
        (_OLGA, _SEQUENCE),
    ):
        kept.keep_unsaved_work(member, sequence, _WORK)
    others = [
        row for row in _rows(own, "unsaved_answer") if row[:2] != (str(_NORA), str(_SEQUENCE))
    ]

    kept.drop_unsaved_work(_NORA, _SEQUENCE)

    assert _rows(own, "unsaved_answer") == others
    assert len(_rows(own, "unsaved_field_work")) == 1


def test_dropping_a_sequence_with_no_kept_answer_changes_nothing(own: OwnFile) -> None:
    before = database_digest(own.connection)

    _kept(own).drop_unsaved_work(_NORA, _SEQUENCE)

    assert database_digest(own.connection) == before
