"""Unit tests of the work that waits for an annotator on her home (UC-51 main.2).

Each test arranges rows in the files of Annotation, Media and Synchronisation, and asks the view
that the core gives to the shell. The rules that the answering screen and the list of answered
doubts share with the home are tested with those two.
"""

import datetime as dt
import uuid

import pytest

from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import (
    AnswerState,
    AssignmentState,
    FieldReaders,
    FieldState,
    PendingItemKind,
    Role,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, SequenceId, TrackId
from tests.support.clock import START
from tests.support.module_files import ModuleFiles
from tests.support.waiting_work import Held, WaitingWork


@pytest.fixture(name="work")
def _work(module_files: ModuleFiles) -> WaitingWork:
    return WaitingWork(module_files)


@pytest.fixture(name="annotator")
def _annotator(work: WaitingWork) -> PersonId:
    return work.person("Lorena Castillo", Role.ANNOTATOR)


@pytest.mark.parametrize("role", Role)
def test_nothing_waits_for_a_person_whom_no_row_names(work: WaitingWork, role: Role) -> None:
    # The home of a coordinator still counts the stages, which test_pending_work_coordinator
    # checks.
    member = work.person("Lorena Castillo", role)

    items = work.home(member, role)

    assert [each for each in items if each.kind is not PendingItemKind.WORK_BY_STAGE] == []


def test_her_batch_waits_with_its_sequences_left_and_its_time_limit(
    work: WaitingWork, annotator: PersonId
) -> None:
    # Of five sequences she answered one, another is Final, one is in repair and one left the
    # batch, so one is left.
    species = work.observation_field()
    left, answered, final, in_repair, moved_out = (work.sequence() for _ in range(5))
    work.answer(annotator, answered, work.row_of(answered, species))
    work.row_of(final, species, FieldState.FINAL)
    repair = {"sequence": in_repair, "in_repair": True}
    work.files.arrange(Module.ANNOTATION, "sequence_repair", repair)
    batch = work.annotation_batch(
        "EST26-0518-3c9e",
        annotator,
        [left, answered, final, in_repair],
        [species],
        Held(issued=6, limit=10),
    )
    moved = {"sequence": moved_out, "batch": batch, "held": False}
    work.files.arrange(Module.ANNOTATION, "batch_membership", moved)

    items = work.home(annotator, Role.ANNOTATOR)

    assert items == [
        PendingItem(
            kind=PendingItemKind.BATCH_SEQUENCES_LEFT,
            count=1,
            waited_days=6,
            time_limit=START + dt.timedelta(days=4),
            subject="EST26-0518-3c9e",
            warning=None,
        )
    ]


def test_an_answered_sequence_waits_only_while_she_left_work_open_on_it(
    work: WaitingWork, annotator: PersonId
) -> None:
    # She accepted a proposal on each of two sequences, left the first open and set the second
    # aside. The answering screen gives back the first alone, so her home counts one (UC-02 E2.1).
    species = work.observation_field()
    left_open, aside = work.sequence(), work.sequence()
    for each in (left_open, aside):
        work.answer(annotator, each, work.row_of(each, species))
    batch = work.annotation_batch("EST26-0518-3c9e", annotator, [left_open, aside], [species])
    work.leave_open(annotator, batch, left_open)
    work.set_aside(annotator, aside)

    (item,) = work.home(annotator, Role.ANNOTATOR)

    assert item.count == 1


def test_each_batch_she_holds_carries_its_own_time_limit(
    work: WaitingWork, annotator: PersonId
) -> None:
    species = work.observation_field()
    later, nearest, without = (work.sequence() for _ in range(3))
    work.annotation_batch("EST26-0518-3c9e", annotator, [later], [species], Held(3, limit=9))
    work.annotation_batch("EST26-0520-77a1", annotator, [nearest], [species], Held(2, limit=3))
    work.annotation_batch("EST26-0522-0d4f", annotator, [without], [species], Held(1))

    items = work.home(annotator, Role.ANNOTATOR)

    assert {each.subject: each.time_limit for each in items} == {
        "EST26-0518-3c9e": START + dt.timedelta(days=6),
        "EST26-0520-77a1": START + dt.timedelta(days=1),
        "EST26-0522-0d4f": None,
    }


@pytest.mark.parametrize(
    ("held", "waited"),
    [
        (Held(issued=6, last_answer=2), 2),
        # She answered offline on a computer whose estimated time runs a day ahead (D-371).
        (Held(issued=6, last_answer=-1), 0),
    ],
    ids=["from her last answer", "never less than no day"],
)
def test_the_wait_of_her_batch_counts_from_her_last_answer(
    work: WaitingWork, annotator: PersonId, held: Held, waited: int
) -> None:
    species = work.observation_field()
    work.annotation_batch("EST26-0518-3c9e", annotator, [work.sequence()], [species], held)

    (item,) = work.home(annotator, Role.ANNOTATOR)

    assert item.waited_days == waited


def test_a_batch_with_no_sequence_left_gives_no_item(
    work: WaitingWork, annotator: PersonId
) -> None:
    species = work.observation_field()
    answered = work.sequence()
    work.answer(annotator, answered, work.row_of(answered, species))
    work.annotation_batch("EST26-0518-3c9e", annotator, [answered], [species])

    assert work.home(annotator, Role.ANNOTATOR) == []


@pytest.mark.parametrize(
    "held",
    [Held(arrived=False), Held(state=AssignmentState.HANDED_BACK)],
    ids=["a take that has not arrived", "a batch that she handed back"],
)
def test_a_batch_that_is_not_hers_now_gives_no_item(
    work: WaitingWork, annotator: PersonId, held: Held
) -> None:
    species = work.observation_field()
    work.annotation_batch("EST26-0518-3c9e", annotator, [work.sequence()], [species], held)

    assert work.home(annotator, Role.ANNOTATOR) == []


def test_the_batch_of_another_annotator_gives_her_no_item(
    work: WaitingWork, annotator: PersonId
) -> None:
    other = work.person("Valeria Montes", Role.ANNOTATOR)
    species = work.observation_field()
    work.annotation_batch("EST26-0518-3c9e", other, [work.sequence()], [species])

    assert work.home(annotator, Role.ANNOTATOR) == []


def test_the_answers_to_her_doubts_wait_as_one_item_for_each_sequence(
    work: WaitingWork, annotator: PersonId
) -> None:
    # The reply on the species came 9 days ago and the field became Final 5 days ago, so she can
    # read it since 5 days ago. The number was Final before its two replies, the first of which
    # came 6 days ago.
    expert = work.person("Irene Vásquez", Role.EXPERT)
    species, number = work.observation_field(), work.observation_field()
    sequence = work.sequence()
    for asked, final, replies in ((species, 5, (9,)), (number, 7, (6, 1))):
        row = work.row_of(sequence, asked, FieldState.FINAL, final_days_ago=final)
        work.answer(annotator, sequence, row, flagged=True)
        for days in replies:
            work.message(expert, row, to=annotator, days=days)

    items = work.home(annotator, Role.ANNOTATOR)

    assert items == [
        PendingItem(
            kind=PendingItemKind.ANSWER_TO_DOUBT,
            count=2,
            waited_days=6,
            time_limit=None,
            subject="EST03_R1-0001",
            warning=None,
        )
    ]


def test_a_reply_on_two_animals_waits_since_the_last_of_them_became_final(
    work: WaitingWork, annotator: PersonId
) -> None:
    # The reply came 10 days ago, and she reads it only once both animals are Final (D-717).
    expert = work.person("Irene Vásquez", Role.EXPERT)
    sequence, species = work.sequence(), work.observation_field()
    for final in (6, 2):
        animal = TrackId(uuid.uuid4())
        row = work.row_of(sequence, species, FieldState.FINAL, final_days_ago=final, track=animal)
        work.answer(annotator, sequence, row, flagged=True)
        work.message(expert, row, days=10)

    (item,) = work.home(annotator, Role.ANNOTATOR)

    assert (item.count, item.waited_days) == (1, 2)


def test_a_reply_waits_when_she_replaced_one_flagged_answer_with_another(
    work: WaitingWork, annotator: PersonId
) -> None:
    expert = work.person("Irene Vásquez", Role.EXPERT)
    sequence = work.sequence()
    row = work.row_of(sequence, work.observation_field(), FieldState.FINAL, final_days_ago=2)
    work.answer(annotator, sequence, row, flagged=True, state=AnswerState.SUPERSEDED)
    work.answer(annotator, sequence, row, flagged=True)
    work.message(expert, row, days=2)

    (item,) = work.home(annotator, Role.ANNOTATOR)

    assert (item.kind, item.count) == (PendingItemKind.ANSWER_TO_DOUBT, 1)


def test_a_doubt_that_nobody_replied_to_gives_no_item(
    work: WaitingWork, annotator: PersonId
) -> None:
    sequence = work.sequence()
    row = work.row_of(sequence, work.observation_field(), FieldState.FINAL, final_days_ago=1)
    work.answer(annotator, sequence, row, flagged=True)

    assert work.home(annotator, Role.ANNOTATOR) == []


def test_a_reply_that_she_opened_gives_no_item(work: WaitingWork, annotator: PersonId) -> None:
    # She answered three times: the first answer was replaced and the second was removed, both
    # before she opened a reply, and the reply that she opened is on the third.
    expert = work.person("Irene Vásquez", Role.EXPERT)
    sequence = work.sequence()
    row = work.row_of(sequence, work.observation_field(), FieldState.FINAL, final_days_ago=2)
    work.answer(annotator, sequence, row, flagged=True, state=AnswerState.SUPERSEDED)
    removed = work.answer(annotator, sequence, row, flagged=True)
    work.remove(removed)
    work.answer(annotator, sequence, row, flagged=True, opened=True)
    work.message(expert, row, days=2)

    assert work.home(annotator, Role.ANNOTATOR) == []


def test_a_reply_on_a_field_kept_from_her_roles_gives_no_item(
    work: WaitingWork, annotator: PersonId
) -> None:
    coordinator = work.person("Beatriz Lozano", Role.COORDINATOR)
    sequence = work.sequence()
    kept = work.observation_field(FieldReaders.COORDINATORS_ONLY)
    row = work.row_of(sequence, kept, FieldState.FINAL, final_days_ago=2)
    work.answer(annotator, sequence, row, flagged=True)
    work.message(coordinator, row, days=1)

    assert work.home(annotator, Role.ANNOTATOR) == []


def test_a_sequence_that_media_does_not_hold_yet_waits_without_its_name(
    work: WaitingWork, annotator: PersonId
) -> None:
    # Annotation's records of the sequence arrived before Media's record of the import.
    expert = work.person("Irene Vásquez", Role.EXPERT)
    sequence = SequenceId(uuid.uuid4())
    row = work.row_of(sequence, work.observation_field(), FieldState.FINAL, final_days_ago=2)
    work.answer(annotator, sequence, row, flagged=True)
    work.message(expert, row, days=1)

    (item,) = work.home(annotator, Role.ANNOTATOR)

    assert (item.count, item.subject) == (1, None)
