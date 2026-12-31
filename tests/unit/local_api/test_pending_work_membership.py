"""Unit tests of the acts and the members that wait on a home (UC-51 main.2, CE-7, UC-44 E2).

Each test arranges rows in the files of Synchronisation and membership and of Annotation, and asks
the view that the core gives to the shell.
"""

import datetime as dt
from typing import Final, Required, TypedDict

import pytest

from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import (
    NotCountedReason,
    PendingItemKind,
    PersonStatus,
    Role,
    RoleGrantState,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.records import PERSON
from tests.support.clock import START
from tests.support.key_registrations import record_file_of
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.waiting_membership import WaitingMembership, person_record, record_made
from tests.support.waiting_work import WaitingWork, days_ago

_BATCH: Final = "EST26-0518-3c9e"


class _AnswerFacts(TypedDict, total=False):
    """The facts of one answer that differ from a late answer, as the scene's method takes them."""

    days: Required[int | None]
    reason: NotCountedReason | None
    blanked: bool
    replaced: int | None
    counted: bool


@pytest.fixture(name="work")
def _work(module_files: ModuleFiles) -> WaitingWork:
    return WaitingWork(module_files)


@pytest.fixture(name="membership")
def _membership(work: WaitingWork) -> WaitingMembership:
    return WaitingMembership(work)


@pytest.fixture(name="coordinator")
def _coordinator(work: WaitingWork) -> PersonId:
    return work.person("Beatriz Lozano", Role.COORDINATOR)


@pytest.fixture(name="author")
def _author(work: WaitingWork) -> PersonId:
    return work.person("Lorena Castillo", Role.ANNOTATOR)


def _of_kind(
    work: WaitingWork, member: PersonId, kind: PendingItemKind, role: Role = Role.COORDINATOR
) -> list[PendingItem]:
    return [each for each in work.home(member, role) if each.kind is kind]


def _groups(work: WaitingWork, coordinator: PersonId) -> dict[str | None, int]:
    items = _of_kind(work, coordinator, PendingItemKind.LATE_ACTS_GROUP)
    return {each.subject: each.count for each in items}


# The end of a specialist's access -----------------------------------------------------------


def test_a_specialist_sees_the_latest_end_of_her_access(
    work: WaitingWork, membership: WaitingMembership
) -> None:
    specialist = work.person("Elsa Prado")
    membership.specialist_until(specialist, days_ago(-20))
    membership.specialist_until(specialist, days_ago(-90))
    membership.specialist_until(work.person("Mirta Salas"), days_ago(-400))

    items = work.home(specialist, Role.SPECIALIST)

    assert items == [
        PendingItem(
            kind=PendingItemKind.ACCESS_ENDING,
            count=1,
            waited_days=None,
            time_limit=days_ago(-90),
            subject=None,
            warning=None,
        )
    ]


@pytest.mark.parametrize("other_end", [None, days_ago(1)], ids=["no end", "an end in the past"])
def test_no_end_shows_for_access_that_has_none_ahead(
    work: WaitingWork, membership: WaitingMembership, other_end: dt.datetime | None
) -> None:
    specialist = work.person("Elsa Prado")
    membership.specialist_until(specialist, other_end)
    if other_end is None:
        # The grant without an end outlasts the one that ends.
        membership.specialist_until(specialist, days_ago(-20))

    assert not work.home(specialist, Role.SPECIALIST)


def test_the_end_of_a_withdrawn_grant_and_of_another_role_does_not_show(
    work: WaitingWork, membership: WaitingMembership
) -> None:
    specialist = work.person("Elsa Prado")
    # Neither of the other two grants has an end, which would hide the item.
    membership.specialist_until(specialist, days_ago(-20))
    withdrawn = grant_row(specialist, Role.SPECIALIST, RoleGrantState.WITHDRAWN)
    work.files.arrange(Module.SYNCHRONISATION, "role_grant", withdrawn)
    work.files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(specialist, Role.ANNOTATOR))

    (item,) = work.home(specialist, Role.SPECIALIST)

    assert item.time_limit == days_ago(-20)


# The acts that do not count -----------------------------------------------------------------


def test_late_acts_wait_in_one_item_for_each_person_batch_and_reason(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId, author: PersonId
) -> None:
    batch, other = work.open_batch(_BATCH), work.open_batch("EST26-0601-b2d4")
    membership.uncounted_answer(author, batch, 2)
    membership.uncounted_answer(author, batch, 6)
    membership.uncounted_answer(author, other, 1)
    closed = NotCountedReason.GIVEN_AFTER_HER_ANSWERS_CLOSED
    membership.uncounted_answer(author, batch, 1, reason=closed)
    membership.uncounted_answer(coordinator, batch, 1)

    assert _groups(work, coordinator) == {
        f"Lorena Castillo, {_BATCH}, assignment closed": 2,
        "Lorena Castillo, EST26-0601-b2d4, assignment closed": 1,
        f"Lorena Castillo, {_BATCH}, given after her answers closed": 1,
        f"Beatriz Lozano, {_BATCH}, assignment closed": 1,
    }
    first = _of_kind(work, coordinator, PendingItemKind.LATE_ACTS_GROUP)[0]
    assert (first.count, first.waited_days, first.time_limit) == (2, 6, None)


def test_the_acts_after_an_ended_access_join_the_answers_that_annotation_keeps(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId, author: PersonId
) -> None:
    # Her refused answer reaches Annotation without a reason, her answer on a restricted field with
    # one, and her refused message never reaches it.
    batch = work.open_batch(_BATCH)
    refused = membership.refused(author, 3, may_count=True)
    membership.uncounted_answer(author, batch, 3, reason=None, record=refused)
    membership.uncounted_answer(author, batch, 2, reason=NotCountedReason.ROLE_OR_ACCESS_ENDED)
    membership.refused(author, 1, may_count=True)
    # An answer to a question outside any batch has no assignment, so it joins the message.
    membership.uncounted_answer(author, None, 1, reason=NotCountedReason.ROLE_OR_ACCESS_ENDED)

    assert _groups(work, coordinator) == {
        f"Lorena Castillo, {_BATCH}, role or access ended": 2,
        "Lorena Castillo, role or access ended": 2,
    }


@pytest.mark.parametrize(
    "facts",
    [
        {"days": None},
        {"days": 2, "counted": True},
        {"days": 2, "replaced": 3},
        {"days": 2, "reason": NotCountedReason.DISCARDED_BY_A_COORDINATOR},
        {"days": 2, "reason": NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES},
        {"days": 2, "reason": None},
    ],
    ids=[
        "an answer that waits",
        "an answer that counts",
        "an answer that came after its author was replaced",
        "an answer that a coordinator discarded",
        "an answer that names an animal of a corrected species",
        "an answer that the arrival check refused for good",
    ],
)
def test_an_answer_that_asks_nothing_of_a_coordinator_joins_no_group(
    work: WaitingWork,
    membership: WaitingMembership,
    coordinator: PersonId,
    author: PersonId,
    facts: _AnswerFacts,
) -> None:
    membership.uncounted_answer(author, work.open_batch(_BATCH), **facts)

    assert not _groups(work, coordinator)


@pytest.mark.parametrize(
    "facts",
    [
        {"days": 2, "reason": NotCountedReason.FAILED_THE_CONSISTENCY_RULES},
        # Blanking takes the text out of the shared folder alone, so its value can still count.
        {"days": 2, "reason": NotCountedReason.ASSIGNMENT_CLOSED, "blanked": True},
    ],
    ids=["an answer that failed the consistency rules", "an answer whose text was blanked"],
)
def test_an_answer_that_a_coordinator_may_still_count_waits_in_a_group(
    work: WaitingWork,
    membership: WaitingMembership,
    coordinator: PersonId,
    author: PersonId,
    facts: _AnswerFacts,
) -> None:
    membership.uncounted_answer(author, work.open_batch(_BATCH), **facts)

    assert _groups(work, coordinator) == {f"Lorena Castillo, {_BATCH}, {facts['reason']}": 1}


def test_a_refused_answer_of_a_replaced_author_joins_no_group(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId, author: PersonId
) -> None:
    batch = work.open_batch(_BATCH)
    late = membership.refused(author, 3, may_count=True)
    membership.uncounted_answer(author, batch, 3, reason=None, record=late, replaced=5)

    assert not _groups(work, coordinator)


def test_an_answer_that_came_before_its_author_was_replaced_still_waits(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId, author: PersonId
) -> None:
    # The coordinator made the reassignment 5 days ago, before the answer arrived, but it arrived
    # after the answer, and the arrivals decide (UC-10 E19).
    restricted = NotCountedReason.ROLE_OR_ACCESS_ENDED
    batch = work.open_batch(_BATCH)
    membership.uncounted_answer(author, batch, 4, reason=restricted, replaced=3)

    assert _groups(work, coordinator) == {f"Lorena Castillo, {_BATCH}, role or access ended": 1}


@pytest.mark.parametrize("row_left", [False, True], ids=["deleted", "anonymised"])
def test_a_late_act_of_a_person_without_a_name_waits_all_the_same(
    work: WaitingWork,
    membership: WaitingMembership,
    coordinator: PersonId,
    author: PersonId,
    *,
    row_left: bool,
) -> None:
    membership.uncounted_answer(author, work.open_batch(_BATCH), 2)
    work.files.remove(Module.SYNCHRONISATION, "person", str(author))
    if row_left:
        nameless = {"id": author, "status": PersonStatus.INACTIVE, "display_name": None}
        work.files.arrange(Module.SYNCHRONISATION, "person", nameless)

    assert _groups(work, coordinator) == {f"{_BATCH}, assignment closed": 1}


def test_the_refused_acts_wait_in_one_item_apart_from_the_late_ones(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId, author: PersonId
) -> None:
    membership.refused(author, 2, may_count=False)
    membership.refused(author, 8, may_count=False)
    membership.refused(author, 11, may_count=True)

    items = _of_kind(work, coordinator, PendingItemKind.REFUSED_ACTS)

    assert items == [
        PendingItem(
            kind=PendingItemKind.REFUSED_ACTS,
            count=2,
            waited_days=8,
            time_limit=None,
            subject=None,
            warning=None,
        )
    ]
    assert _groups(work, coordinator) == {"Lorena Castillo, role or access ended": 1}


# The members awaiting a role ----------------------------------------------------------------


def _signed_up(membership: WaitingMembership, name: str, days: int) -> PersonId:
    member = membership.work.person(name)
    membership.arrived(PERSON, member, days, person=str(member), language="Spanish")
    return member


def _awaiting(name: str, days: int) -> PendingItem:
    return PendingItem(
        kind=PendingItemKind.MEMBER_AWAITING_ROLE,
        count=1,
        waited_days=days,
        time_limit=None,
        subject=name,
        warning=None,
    )


def test_each_member_awaiting_a_role_waits_since_she_signed_up(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    _signed_up(membership, "Noa Vidal", 12)
    member = _signed_up(membership, "Celso Rivas", 5)
    # A later change of her record and a refused one leave the day of her sign-up.
    membership.arrived(PERSON, member, 1, person=str(member), language="Spanish")
    membership.arrived(
        PERSON, member, 9, verdict=Verdict.NOT_COUNTED, person=str(member), language="Spanish"
    )

    items = _of_kind(work, coordinator, PendingItemKind.MEMBER_AWAITING_ROLE)

    by_name = sorted(items, key=lambda item: str(item.subject))
    assert by_name == [_awaiting("Celso Rivas", 5), _awaiting("Noa Vidal", 12)]


def test_a_wait_that_starts_ahead_of_the_clock_shows_no_negative_days(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    _signed_up(membership, "Celso Rivas", -2)

    (item,) = _of_kind(work, coordinator, PendingItemKind.MEMBER_AWAITING_ROLE)

    assert item.waited_days == 0


@pytest.mark.parametrize("sent", [False, True], ids=["in the outbox", "in a file without stamps"])
def test_a_person_recorded_here_awaits_no_role_while_her_record_waits(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId, *, sent: bool
) -> None:
    # An earlier file of this computer was accepted and holds no lines any more, as on any computer
    # that has sent work. The home must not read it as a file that waits.
    membership.arrived(PERSON, coordinator, 30, person=str(coordinator), language="Spanish")
    # The access check leaves her out in the same two cases, since a coordinator recorded her.
    record = person_record(work.person("Celso Rivas"), coordinator)
    if sent:
        _send_without_stamps(membership, coordinator, record, own=True)
    else:
        membership.append(record)

    assert not _of_kind(work, coordinator, PendingItemKind.MEMBER_AWAITING_ROLE)


def test_a_record_that_arrived_no_longer_waits_while_the_outbox_still_holds_it(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    # PACHA stopped before the outbox let the record go. The record arrived not counted, so the
    # person stands on her own sign-up, and the access check names her too.
    record = person_record(work.person("Celso Rivas"), coordinator)
    membership.append(record)
    row = {"id": record.identifier, "line": fingerprint_of(encode_record(record))}
    membership.work.files.arrange(
        Module.SYNCHRONISATION, "record", row | {"verdict": Verdict.NOT_COUNTED}
    )

    assert _of_kind(work, coordinator, PendingItemKind.MEMBER_AWAITING_ROLE)


def test_a_waiting_file_of_another_computer_tells_nothing_of_this_one(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    record = person_record(work.person("Celso Rivas"), coordinator)
    _send_without_stamps(membership, coordinator, record, own=False)

    assert _of_kind(work, coordinator, PendingItemKind.MEMBER_AWAITING_ROLE)


def _send_without_stamps(
    membership: WaitingMembership, author: PersonId, record: Record, *, own: bool
) -> None:
    key = ComputerKey.create(author, clock=membership.work.clock)
    written = record_file_of(key, [record])
    if own:
        # The outbox remembers every key under which this computer made a record.
        other = record_made("Answer", author, 1)
        membership.append(other.model_copy(update={"key": key.computer_key}))
    row = {
        "path": "shared/1",
        "file_key": key.computer_key,
        "state": FileState.WAITING_FOR_STAMPS,
        "seen_at": START,
        "content": written.content.decode(),
    }
    membership.work.files.arrange(Module.SYNCHRONISATION, "received_file", row)
