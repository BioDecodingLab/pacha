"""Unit tests of the work that waits for a coordinator on her home (UC-51 main.2).

Each test arranges rows in the files of Annotation, Media and Synchronisation, and asks the view
that the core gives to the shell.
"""

import uuid

import pytest

from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BatchState,
    FieldState,
    PendingItemKind,
    Role,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, TrackId
from tests.support.module_files import ModuleFiles
from tests.support.waiting_work import Held, WaitingWork


@pytest.fixture(name="work")
def _work(module_files: ModuleFiles) -> WaitingWork:
    return WaitingWork(module_files)


@pytest.fixture(name="coordinator")
def _coordinator(work: WaitingWork) -> PersonId:
    return work.person("Beatriz Lozano", Role.COORDINATOR)


def _waiting(work: WaitingWork, coordinator: PersonId) -> list[PendingItem]:
    # The counts by stage always show, so the tests of the other kinds leave them out.
    items = work.home(coordinator, Role.COORDINATOR)
    return [each for each in items if each.kind is not PendingItemKind.WORK_BY_STAGE]


def _stages(work: WaitingWork, coordinator: PersonId) -> dict[str | None, int]:
    items = work.home(coordinator, Role.COORDINATOR)
    return {each.subject: each.count for each in items if each not in _waiting(work, coordinator)}


def _hold(work: WaitingWork, holder: PersonId, held: Held, code: str = "EST26-0518-3c9e") -> None:
    work.annotation_batch(code, holder, [work.sequence()], [work.observation_field()], held)


def test_a_silent_assignment_waits_with_its_person_its_batch_and_its_days(
    work: WaitingWork, coordinator: PersonId
) -> None:
    # The batch has a time limit, which binds its holder and asks nothing of the coordinator.
    _hold(work, work.person("Lorena Castillo", Role.ANNOTATOR), Held(25, 19, limit=30))

    items = _waiting(work, coordinator)

    assert items == [
        PendingItem(
            kind=PendingItemKind.IDLE_ASSIGNMENT,
            count=1,
            waited_days=19,
            time_limit=None,
            subject="Lorena Castillo, EST26-0518-3c9e",
            warning=None,
        )
    ]


@pytest.mark.parametrize(
    ("setting", "waited", "listed"),
    [(None, 13, False), (None, 14, True), (7, 6, False), (7, 7, True)],
)
def test_an_assignment_waits_from_the_last_day_of_the_notice_on(
    work: WaitingWork, coordinator: PersonId, setting: int | None, waited: int, *, listed: bool
) -> None:
    # The notice comes after 14 days while no coordinator set other days (UC-07 V7).
    if setting is not None:
        settings = {"assignment_idle_days": setting}
        work.files.arrange(Module.ANNOTATION, "organisation_settings", settings)
    _hold(work, work.person("Lorena Castillo", Role.ANNOTATOR), Held(waited))

    assert bool(_waiting(work, coordinator)) is listed


@pytest.mark.parametrize(
    "held",
    [Held(20, arrived=False), Held(20, state=AssignmentState.HANDED_BACK)],
    ids=["a take that has not arrived", "an assignment that ended"],
)
def test_an_assignment_that_nobody_works_now_gives_no_item(
    work: WaitingWork, coordinator: PersonId, held: Held
) -> None:
    _hold(work, work.person("Lorena Castillo", Role.ANNOTATOR), held)

    assert _waiting(work, coordinator) == []


@pytest.mark.parametrize("known", [False, True], ids=["no record of her", "no name in her record"])
def test_a_silent_assignment_names_its_batch_alone_while_its_person_has_no_name_here(
    work: WaitingWork, coordinator: PersonId, *, known: bool
) -> None:
    # The assignment arrived before the record or the file of Synchronisation that names her.
    holder = work.person("", Role.ANNOTATOR) if known else PersonId(uuid.uuid4())
    _hold(work, holder, Held(15))

    (item,) = _waiting(work, coordinator)

    assert item.subject == "EST26-0518-3c9e"


def test_the_fields_that_need_another_expert_wait_as_one_count(
    work: WaitingWork, coordinator: PersonId
) -> None:
    # Of three marked fields, one waits with two entries, one with an entry beside an older one
    # that ended, and one with no entry. A fourth field waits for any expert.
    sequence = work.sequence()
    twice, once, _ = (
        work.row_of(sequence, work.observation_field(), needs_another_expert=True) for _ in range(3)
    )
    for row, days in ((twice, 4), (twice, 11), (once, 2)):
        work.queue(row, days)
    work.queue(once, 15, waiting=False)
    work.queue(work.row_of(sequence, work.observation_field()), 20)

    items = _waiting(work, coordinator)

    assert items == [
        PendingItem(
            kind=PendingItemKind.FIELD_NEEDING_ANOTHER_EXPERT,
            count=3,
            waited_days=11,
            time_limit=None,
            subject=None,
            warning=None,
        )
    ]


def test_a_disputed_blank_needs_another_expert_without_an_entry_in_the_review_queue(
    work: WaitingWork, coordinator: PersonId
) -> None:
    # The organisation has no expert, so the blank stands Final and opens no entry (D-941).
    blank = work.observation_field()
    work.row_of(work.sequence(), blank, FieldState.FINAL, needs_another_expert=True)

    (item,) = _waiting(work, coordinator)

    assert (item.kind, item.count, item.waited_days) == (
        PendingItemKind.FIELD_NEEDING_ANOTHER_EXPERT,
        1,
        None,
    )


def test_one_field_of_two_sequences_needs_another_expert_twice(
    work: WaitingWork, coordinator: PersonId
) -> None:
    species = work.observation_field()
    for _ in range(2):
        work.row_of(work.sequence(), species, needs_another_expert=True)

    (item,) = _waiting(work, coordinator)

    assert item.count == 2


def test_one_field_of_two_animals_needs_another_expert_once_with_the_longer_wait(
    work: WaitingWork, coordinator: PersonId
) -> None:
    sequence, species = work.sequence(), work.observation_field()
    for days in (2, 4):
        animal = TrackId(uuid.uuid4())
        work.queue(work.row_of(sequence, species, needs_another_expert=True, track=animal), days)

    (item,) = _waiting(work, coordinator)

    assert (item.count, item.waited_days) == (1, 4)


def test_a_field_of_an_animal_that_a_coordinator_removed_needs_no_expert(
    work: WaitingWork, coordinator: PersonId
) -> None:
    # The field of the whole sequence names no animal, so the removal leaves it on the list.
    sequence, removed = work.sequence(), TrackId(uuid.uuid4())
    for animal, days in ((removed, 9), (None, 3)):
        asked = work.observation_field()
        row = work.row_of(sequence, asked, needs_another_expert=True, track=animal)
        work.queue(row, days)
    work.remove(removed)

    (item,) = _waiting(work, coordinator)

    assert (item.count, item.waited_days) == (1, 3)


def test_every_stage_shows_its_count_even_when_nothing_is_there(
    work: WaitingWork, coordinator: PersonId
) -> None:
    items = work.home(coordinator, Role.COORDINATOR)

    assert [(each.kind, each.subject, each.count, each.waited_days) for each in items] == [
        (PendingItemKind.WORK_BY_STAGE, "OpenBatches", 0, None),
        (PendingItemKind.WORK_BY_STAGE, "DoubtsInReview", 0, None),
        (PendingItemKind.WORK_BY_STAGE, "FinalFields", 0, None),
    ]


def test_the_open_batches_count_leaves_out_ended_and_review_batches(
    work: WaitingWork, coordinator: PersonId
) -> None:
    work.open_batch("EST26-0518-3c9e")
    work.open_batch("EST26-0520-77a1")
    work.open_batch("EST26-0511-b204", BatchState.COMPLETE)
    work.review_batch("EST25-0930-rev1", work.person("Irene Vásquez", Role.EXPERT), [])

    assert _stages(work, coordinator)["OpenBatches"] == 2


def test_the_doubts_in_review_count_each_field_of_a_sequence_once(
    work: WaitingWork, coordinator: PersonId
) -> None:
    # The first field is answered once per animal. Both animals of the first sequence are in
    # doubt, and so is the one animal of the second.
    first, second = work.sequence(), work.sequence()
    per_animal = work.observation_field()
    for sequence in (first, first, second):
        work.queue(work.row_of(sequence, per_animal, track=TrackId(uuid.uuid4())))
    work.queue(work.row_of(first, work.observation_field()))

    assert _stages(work, coordinator)["DoubtsInReview"] == 3


def test_a_field_counts_as_final_once_every_animal_it_describes_is_final(
    work: WaitingWork, coordinator: PersonId
) -> None:
    # Field by field: Final for each of two whole sequences; Final for both animals; Final for one
    # animal of two; and Final for the one animal left, since a coordinator removed the other's
    # track.
    sequence, removed = work.sequence(), TrackId(uuid.uuid4())
    whole, both, one_of_two, one_left = (work.observation_field() for _ in range(4))
    for each in (sequence, work.sequence()):
        work.row_of(each, whole, FieldState.FINAL)
    for asked in (both, one_of_two, one_left):
        work.row_of(sequence, asked, FieldState.FINAL, track=TrackId(uuid.uuid4()))
    work.row_of(sequence, both, FieldState.FINAL, track=TrackId(uuid.uuid4()))
    work.row_of(sequence, one_of_two, FieldState.OPEN, track=TrackId(uuid.uuid4()))
    work.row_of(sequence, one_left, FieldState.OPEN, track=removed)
    work.remove(removed)

    assert _stages(work, coordinator)["FinalFields"] == 4
