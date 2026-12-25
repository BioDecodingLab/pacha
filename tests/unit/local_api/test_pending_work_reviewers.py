"""Unit tests of the work that waits for an expert and a specialist on their home (UC-51 main.2).

Each test arranges rows in the files of Annotation, Media and Synchronisation, and asks the view
that the core gives to the shell. The rule of which doubts a review batch still leaves for its
holder is tested with the review screen, which shares it.
"""

import datetime as dt
import uuid

import pytest

from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import FieldReaders, PendingItemKind, Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId, TrackId
from tests.support.clock import START
from tests.support.module_files import ModuleFiles
from tests.support.waiting_work import Held, WaitingWork


@pytest.fixture(name="work")
def _work(module_files: ModuleFiles) -> WaitingWork:
    return WaitingWork(module_files)


@pytest.fixture(name="expert")
def _expert(work: WaitingWork) -> PersonId:
    return work.person("Irene Vásquez", Role.EXPERT)


@pytest.fixture(name="specialist")
def _specialist(work: WaitingWork) -> PersonId:
    return work.person("Teresa Ortega", Role.SPECIALIST)


def _doubt(work: WaitingWork) -> FieldOfASequenceId:
    # A doubtful field of a new sequence, which waits in the review queue.
    row = work.row_of(work.sequence(), work.observation_field())
    work.queue(row)
    return row


@pytest.mark.parametrize(
    ("role", "kind"),
    [
        (Role.EXPERT, PendingItemKind.REVIEW_BATCH_DOUBTS),
        (Role.SPECIALIST, PendingItemKind.NAMED_REVIEW_BATCH),
    ],
)
def test_a_review_batch_waits_with_its_doubts_left_and_its_time_limit(
    work: WaitingWork, role: Role, kind: PendingItemKind
) -> None:
    # She answered one of the three doubts of her batch.
    member = work.person("Irene Vásquez", role)
    answered, *left = (_doubt(work) for _ in range(3))
    work.answer(member, work.sequences[0], answered)
    work.review_batch("EST25-0930-rev1", member, [answered, *left], Held(4, 1, limit=7))

    items = work.home(member, role)

    assert items == [
        PendingItem(
            kind=kind,
            count=2,
            waited_days=1,
            time_limit=START + dt.timedelta(days=3),
            subject="EST25-0930-rev1",
            warning=None,
        )
    ]


def test_each_review_batch_counts_its_own_doubts_and_carries_its_own_limit(
    work: WaitingWork, specialist: PersonId
) -> None:
    work.review_batch("EST25-0930-rev1", specialist, [_doubt(work)], Held(2, limit=9))
    two = [_doubt(work), _doubt(work)]
    work.review_batch("EST25-0930-rev2", specialist, two, Held(1, limit=3))

    items = work.home(specialist, Role.SPECIALIST)

    assert {each.subject: (each.count, each.time_limit) for each in items} == {
        "EST25-0930-rev1": (1, START + dt.timedelta(days=7)),
        "EST25-0930-rev2": (2, START + dt.timedelta(days=2)),
    }


def test_a_review_batch_with_every_doubt_answered_gives_no_item(
    work: WaitingWork, expert: PersonId
) -> None:
    doubt = _doubt(work)
    work.answer(expert, work.sequences[0], doubt)
    work.review_batch("EST25-0930-rev1", expert, [doubt])

    assert work.home(expert, Role.EXPERT) == []


@pytest.mark.parametrize(
    ("beside", "counts"),
    [(Role.EXPERT, []), (Role.SPECIALIST, [1])],
    ids=["another expert is active", "she is the only expert"],
)
def test_a_doubt_whose_answers_she_showed_waits_for_her_only_while_no_other_expert_is_active(
    work: WaitingWork, expert: PersonId, beside: Role, counts: list[int]
) -> None:
    work.person("Noemí Cárdenas", beside)
    doubt = _doubt(work)
    work.review_batch("EST25-0930-rev1", expert, [doubt])
    work.show(expert, work.sequences[0], doubt)

    assert [item.count for item in work.home(expert, Role.EXPERT)] == counts


def test_the_review_batch_of_another_expert_gives_her_no_item(
    work: WaitingWork, expert: PersonId
) -> None:
    other = work.person("Noemí Cárdenas", Role.EXPERT)
    work.review_batch("EST25-0930-rev1", other, [_doubt(work)])

    assert work.home(expert, Role.EXPERT) == []


@pytest.mark.parametrize("role", [Role.EXPERT, Role.SPECIALIST])
def test_a_sequence_escalated_twice_waits_once_with_its_nearest_time_limit(
    work: WaitingWork, role: Role
) -> None:
    # Two experts escalated one field each of the same sequence to her.
    member = work.person("Teresa Ortega", role)
    sequence = work.sequence()
    first, second = (work.row_of(sequence, work.observation_field()) for _ in range(2))
    work.queue(first)
    work.queue(second)
    work.escalate(member, [first], Held(5, limit=14))
    work.escalate(member, [second], Held(3, limit=7))

    items = work.home(member, role)

    assert items == [
        PendingItem(
            kind=PendingItemKind.ESCALATED_SEQUENCE,
            count=1,
            waited_days=5,
            time_limit=START + dt.timedelta(days=4),
            subject="EST03_R1-0001",
            warning=None,
        )
    ]


def test_an_escalation_without_a_time_limit_leaves_the_limit_of_the_other(
    work: WaitingWork, specialist: PersonId
) -> None:
    sequence = work.sequence()
    for limit in (None, 7):
        row = work.row_of(sequence, work.observation_field())
        work.queue(row)
        work.escalate(specialist, [row], Held(3, limit=limit))

    (item,) = work.home(specialist, Role.SPECIALIST)

    assert item.time_limit == START + dt.timedelta(days=4)


def test_an_escalation_of_a_field_that_has_not_arrived_leaves_her_other_work_on_the_home(
    work: WaitingWork, specialist: PersonId
) -> None:
    # The record of the escalation arrived before the one that creates its field's row (D-1091).
    work.escalate(specialist, [FieldOfASequenceId(uuid.uuid4())])
    work.escalate(specialist, [_doubt(work)])

    (item,) = work.home(specialist, Role.SPECIALIST)

    assert (item.kind, item.subject) == (PendingItemKind.ESCALATED_SEQUENCE, "EST03_R1-0001")


def test_each_escalated_sequence_waits_as_an_item_of_its_own(
    work: WaitingWork, specialist: PersonId
) -> None:
    work.escalate(specialist, [_doubt(work), _doubt(work)], Held(2))

    items = work.home(specialist, Role.SPECIALIST)

    assert {(each.subject, each.count, each.time_limit) for each in items} == {
        ("EST03_R1-0001", 1, None),
        ("EST03_R1-0002", 1, None),
    }


def test_an_escalated_sequence_that_she_answered_gives_no_item(
    work: WaitingWork, specialist: PersonId
) -> None:
    doubt = _doubt(work)
    work.escalate(specialist, [doubt])
    work.answer(specialist, work.sequences[0], doubt)

    assert work.home(specialist, Role.SPECIALIST) == []


@pytest.mark.parametrize("role", [Role.EXPERT, Role.SPECIALIST])
def test_a_conversation_waits_with_the_messages_that_name_her(
    work: WaitingWork, role: Role
) -> None:
    # Three messages about two fields of one sequence name her, the oldest from 8 days ago.
    member = work.person("Irene Vásquez", role)
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    sequence = work.sequence()
    species, number = (work.row_of(sequence, work.observation_field()) for _ in range(2))
    work.message(annotator, species, to=member, days=3)
    work.message(annotator, number, to=member, days=8)
    work.message(annotator, number, to=member, days=1)

    items = work.home(member, role)

    assert items == [
        PendingItem(
            kind=PendingItemKind.CONVERSATION_NAMING_HER,
            count=3,
            waited_days=8,
            time_limit=None,
            subject="EST03_R1-0001",
            warning=None,
        )
    ]


def test_a_message_waits_until_she_writes_about_the_same_field_after_it(
    work: WaitingWork, expert: PersonId
) -> None:
    # She wrote about the species 4 days ago, between its two messages, and about the number 2
    # days ago, after its only message. The message about the sex came after her last one.
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    sequence = work.sequence()
    species, number, sex = (work.row_of(sequence, work.observation_field()) for _ in range(3))
    work.message(annotator, species, to=expert, days=6)
    work.message(expert, species, days=4)
    work.message(annotator, species, to=expert, days=3)
    work.message(annotator, number, to=expert, days=5)
    work.message(expert, number, days=2)
    work.message(annotator, sex, to=expert, days=7)

    (item,) = work.home(expert, Role.EXPERT)

    assert (item.count, item.waited_days) == (2, 7)


def test_her_reply_on_one_sequence_leaves_the_same_field_of_another_waiting(
    work: WaitingWork, expert: PersonId
) -> None:
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    species = work.observation_field()
    waiting, replied = (work.row_of(work.sequence(), species) for _ in range(2))
    work.message(annotator, waiting, to=expert, days=5)
    work.message(annotator, replied, to=expert, days=5)
    work.message(expert, replied, days=1)

    (item,) = work.home(expert, Role.EXPERT)

    assert (item.subject, item.count) == ("EST03_R1-0001", 1)


def test_the_messages_on_one_field_of_two_sequences_wait_as_two_items(
    work: WaitingWork, expert: PersonId
) -> None:
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    species = work.observation_field()
    for _ in range(2):
        work.message(annotator, work.row_of(work.sequence(), species), to=expert)

    items = work.home(expert, Role.EXPERT)

    assert {(each.subject, each.count) for each in items} == {
        ("EST03_R1-0001", 1),
        ("EST03_R1-0002", 1),
    }


def test_her_reply_on_one_animal_answers_the_message_on_another_animal_of_the_field(
    work: WaitingWork, expert: PersonId
) -> None:
    # The conversation reads a field as a whole, whichever animal a message lies on.
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    sequence, species = work.sequence(), work.observation_field()
    one, other = (work.row_of(sequence, species, track=TrackId(uuid.uuid4())) for _ in range(2))
    work.message(annotator, one, to=expert, days=3)
    work.message(expert, other, days=1)

    assert work.home(expert, Role.EXPERT) == []


@pytest.mark.parametrize(
    ("erased", "counted", "waiting"),
    [(False, False, 1), (True, True, 0)],
    ids=["a reply that did not count", "a reply that was erased"],
)
def test_only_a_reply_of_hers_that_counted_answers_a_message(
    work: WaitingWork, expert: PersonId, *, erased: bool, counted: bool, waiting: int
) -> None:
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    row = work.row_of(work.sequence(), work.observation_field())
    work.message(annotator, row, to=expert, days=3)
    work.message(expert, row, days=1, erased=erased, counted=counted)

    assert len(work.home(expert, Role.EXPERT)) == waiting


@pytest.mark.parametrize(
    ("erased", "counted"),
    [(True, True), (False, False)],
    ids=["a message that was erased", "a message that did not count"],
)
def test_a_message_that_says_nothing_to_her_gives_no_item(
    work: WaitingWork, expert: PersonId, *, erased: bool, counted: bool
) -> None:
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    row = work.row_of(work.sequence(), work.observation_field())
    work.message(annotator, row, to=expert, erased=erased, counted=counted)

    assert work.home(expert, Role.EXPERT) == []


def test_a_message_that_names_another_person_gives_her_no_item(
    work: WaitingWork, expert: PersonId
) -> None:
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    other = work.person("Noemí Cárdenas", Role.EXPERT)
    row = work.row_of(work.sequence(), work.observation_field())
    work.message(annotator, row, to=other)
    work.message(annotator, row)

    assert work.home(expert, Role.EXPERT) == []


def test_a_message_on_a_field_kept_from_her_roles_gives_no_item(
    work: WaitingWork, expert: PersonId
) -> None:
    coordinator = work.person("Beatriz Lozano", Role.COORDINATOR)
    kept = work.observation_field(FieldReaders.COORDINATORS_ONLY)
    work.message(coordinator, work.row_of(work.sequence(), kept), to=expert)

    assert work.home(expert, Role.EXPERT) == []


def test_a_message_on_a_field_kept_from_her_roles_adds_nothing_to_the_count_of_its_sequence(
    work: WaitingWork, expert: PersonId
) -> None:
    # A count of 2 would tell her that the kept field holds something (D-955).
    coordinator = work.person("Beatriz Lozano", Role.COORDINATOR)
    sequence = work.sequence()
    kept = work.observation_field(FieldReaders.COORDINATORS_ONLY)
    work.message(coordinator, work.row_of(sequence, work.observation_field()), to=expert, days=4)
    work.message(coordinator, work.row_of(sequence, kept), to=expert, days=1)

    (item,) = work.home(expert, Role.EXPERT)

    assert (item.count, item.waited_days) == (1, 4)


def test_an_expert_who_also_coordinates_sees_the_message_on_a_field_kept_to_coordinators(
    work: WaitingWork,
) -> None:
    # What she may read depends on every role she holds, not only on the one whose work is asked.
    member = work.person("Noemí Cárdenas", Role.EXPERT, Role.COORDINATOR)
    coordinator = work.person("Beatriz Lozano", Role.COORDINATOR)
    kept = work.observation_field(FieldReaders.COORDINATORS_ONLY)
    work.message(coordinator, work.row_of(work.sequence(), kept), to=member)

    (item,) = work.home(member, Role.EXPERT)

    assert item.kind is PendingItemKind.CONVERSATION_NAMING_HER
