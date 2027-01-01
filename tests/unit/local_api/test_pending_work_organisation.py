"""Unit tests of what the organisation itself asks of its coordinators on their home (UC-51 main.2).

The home shows the places of the organisation's client (UC-44 E14), the reminder to renew its
secret (UC-46 V3), the steps left after the founding (UC-46 main.4) and the yearly line on the
register's notes (UC-51 V6).
"""

import datetime as dt

import pytest

from pacha.field_register.pending_reads import yearly_notes_line
from pacha.field_register.records import NOTES_ANSWER
from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import (
    ClientAudience,
    FileState,
    ItemWarning,
    PendingItemKind,
    PersonStatus,
    Role,
    StorageKind,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ClientId, PersonId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.guide import ChecklistStep
from pacha.synchronisation.records import PERSON, PERSON_REMOVAL
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.waiting_membership import (
    CLIENT,
    ORGANISATION,
    WaitingMembership,
    record_made,
)
from tests.support.waiting_work import WaitingWork

_NEW_CLIENT = ClientId("llano-alto-2.apps.example")
_EXPIRY = dt.date(2030, 3, 8)
_REMINDED_FROM = dt.datetime(2030, 1, 7, tzinfo=dt.UTC)
"""The first instant of the day 60 days before ``_EXPIRY``, on which the fake clock starts."""


@pytest.fixture(name="work")
def _work(module_files: ModuleFiles) -> WaitingWork:
    return WaitingWork(module_files)


@pytest.fixture(name="membership")
def _membership(work: WaitingWork) -> WaitingMembership:
    return WaitingMembership(work)


@pytest.fixture(name="coordinator")
def _coordinator(work: WaitingWork) -> PersonId:
    return work.person("Beatriz Lozano", Role.COORDINATOR)


def _of_kind(work: WaitingWork, coordinator: PersonId, kind: PendingItemKind) -> list[PendingItem]:
    return [each for each in work.home(coordinator, Role.COORDINATOR) if each.kind is kind]


# The places of the client -------------------------------------------------------------------


def _places(work: WaitingWork, coordinator: PersonId) -> list[tuple[int, ItemWarning | None]]:
    items = _of_kind(work, coordinator, PendingItemKind.CLIENT_PLACES_USED)
    return [(each.count, each.warning) for each in items]


def _member(membership: WaitingMembership, name: str = "Celso Rivas") -> PersonId:
    member = membership.work.person(name)
    membership.computer(member)
    return member


@pytest.mark.parametrize(
    ("used", "warning"),
    [
        (79, None),
        (80, ItemWarning.CLIENT_PLACES_NEAR_LIMIT),
        (99, ItemWarning.CLIENT_PLACES_NEAR_LIMIT),
        (100, ItemWarning.CLIENT_FULL),
    ],
)
def test_the_places_used_warn_from_the_80th_on_and_call_the_client_full_at_the_100th(
    work: WaitingWork,
    membership: WaitingMembership,
    coordinator: PersonId,
    used: int,
    warning: ItemWarning | None,
) -> None:
    membership.founded(coordinator, client=CLIENT)
    membership.client(coordinator, 365)
    for place in range(used):
        _member(membership, f"Member {place}")

    assert _places(work, coordinator) == [(used, warning)]


def test_a_second_computer_takes_no_place_and_a_person_who_left_keeps_hers(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.founded(coordinator, client=CLIENT)
    membership.client(coordinator, 365)
    membership.computer(_member(membership), "second laptop")
    gone, deleted = _member(membership, "Mirta Salas"), _member(membership, "Pilar Ponce")
    membership.status(gone, PersonStatus.INACTIVE, 9)
    membership.arrived(PERSON_REMOVAL, coordinator, 8, person=str(deleted))
    work.person("Zoe Marin")  # A coordinator recorded her, and she has not signed up.

    assert _places(work, coordinator) == [(3, None)]


@pytest.mark.parametrize("waiting", [False, True], ids=["arrived", "still waiting"])
def test_a_new_client_counts_only_the_people_who_sign_in_through_it(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId, *, waiting: bool
) -> None:
    membership.founded(coordinator, client=CLIENT)
    membership.client(coordinator, 365)
    names = ("left before", "deleted before", "came back", "left after", "stayed")
    left, deleted, returned, later, _ = (_member(membership, name) for name in names)
    membership.status(left, PersonStatus.INACTIVE, 60)
    membership.arrived(PERSON_REMOVAL, coordinator, 59, person=str(deleted))
    membership.status(returned, PersonStatus.INACTIVE, 58)
    membership.client(coordinator, 0 if waiting else 30, client=_NEW_CLIENT, waiting=waiting)
    membership.client(coordinator, -1, client=_NEW_CLIENT)  # A new secret for the same client.
    membership.status(returned, PersonStatus.ACTIVE, 20)
    # A new name carries no status, so it brings nobody back.
    membership.arrived(PERSON, coordinator, 15, person=str(left), display_name="M. Salas")
    if not waiting:
        membership.status(later, PersonStatus.INACTIVE, 10)

    assert _places(work, coordinator) == [(3, None)]


def test_a_return_that_arrives_after_the_leaving_takes_a_place_whichever_was_made_first(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.founded(coordinator, client=CLIENT)
    membership.client(coordinator, 365)
    member = _member(membership)
    membership.status(member, PersonStatus.INACTIVE, 50)
    membership.client(coordinator, 30, client=_NEW_CLIENT)

    # The return was made before the leaving, and its file waited longer for its stamps (D-597).
    membership.status(member, PersonStatus.ACTIVE, 20, made=55)

    assert _places(work, coordinator) == [(1, None)]


def test_a_refused_change_of_status_gives_no_place_back(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.founded(coordinator, client=CLIENT)
    membership.client(coordinator, 365)
    member = _member(membership)
    inactive = PersonStatus.INACTIVE.value
    refused = Verdict.NOT_COUNTED
    membership.arrived(PERSON, member, 60, verdict=refused, person=str(member), status=inactive)
    membership.client(coordinator, 30, client=_NEW_CLIENT)

    assert _places(work, coordinator) == [(1, None)]


@pytest.mark.parametrize(
    ("audience", "storage", "counted"),
    [
        (ClientAudience.EXTERNAL, None, True),
        (ClientAudience.INTERNAL, StorageKind.GOOGLE_DRIVE, False),
        (None, StorageKind.GOOGLE_DRIVE, True),
        (None, StorageKind.ONE_DRIVE, False),
        (None, None, False),
    ],
)
def test_only_an_external_google_client_has_places(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per table column.
    work: WaitingWork,
    membership: WaitingMembership,
    coordinator: PersonId,
    audience: ClientAudience | None,
    storage: StorageKind | None,
    *,
    counted: bool,
) -> None:
    membership.founded(coordinator, client=CLIENT)
    membership.client(coordinator, 365, audience=audience)
    if storage is not None:
        folder = {"id": 1, "root": "Mi unidad/PACHA · Bosque", "storage": storage}
        work.files.arrange(Module.SYNCHRONISATION, "organisation_folder", folder)

    assert bool(_places(work, coordinator)) is counted


def test_an_organisation_without_a_client_has_neither_places_nor_a_secret(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.founded(coordinator)

    kinds = {each.kind for each in work.home(coordinator, Role.COORDINATOR)}

    assert kinds == {PendingItemKind.WORK_BY_STAGE, PendingItemKind.FOUNDING_STEPS_LEFT}


# The secret of the client -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "expiry", "reminded"),
    [
        (_REMINDED_FROM, _EXPIRY, True),
        (_REMINDED_FROM - dt.timedelta(seconds=1), _EXPIRY, False),
        (_REMINDED_FROM + dt.timedelta(days=90), _EXPIRY, True),
        (_REMINDED_FROM, None, False),
    ],
    ids=["60 days ahead", "a second earlier", "expired", "without an end"],
)
def test_the_reminder_to_renew_the_secret_starts_60_days_before(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per table column.
    work: WaitingWork,
    membership: WaitingMembership,
    coordinator: PersonId,
    start: dt.datetime,
    expiry: dt.date | None,
    *,
    reminded: bool,
) -> None:
    membership.founded(coordinator, client=CLIENT)
    membership.client(coordinator, 365, expiry=expiry)
    work.clock = FakeClock(start)

    items = _of_kind(work, coordinator, PendingItemKind.CLIENT_SECRET_RENEWAL)

    assert [(each.count, each.time_limit, each.subject) for each in items] == (
        [(1, dt.datetime.combine(expiry, dt.time(), dt.UTC), None)] if expiry and reminded else []
    )


def test_a_new_secret_ends_the_reminder(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.founded(coordinator, client=CLIENT)
    membership.client(coordinator, 365, expiry=_EXPIRY)
    membership.client(coordinator, 1, expiry=dt.date(2032, 1, 1))

    assert not _of_kind(work, coordinator, PendingItemKind.CLIENT_SECRET_RENEWAL)


# The steps left after the founding ----------------------------------------------------------


def _steps(work: WaitingWork, coordinator: PersonId) -> list[str | None]:
    items = _of_kind(work, coordinator, PendingItemKind.FOUNDING_STEPS_LEFT)
    return [each.subject for each in items]


def test_every_step_waits_after_the_founding(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.founded(coordinator)
    work.files.arrange(
        Module.ANNOTATION, "consensus_rule", {"number": 1, "organisation_ruled": ORGANISATION}
    )

    assert _steps(work, coordinator) == list(ChecklistStep)


@pytest.mark.parametrize(
    ("step", "trace"),
    [
        (
            "WriteConfidentialityCommitment",
            (
                Module.SYNCHRONISATION,
                "confidentiality_commitment",
                {"record": "a record", "organisation": ORGANISATION},
            ),
        ),
        ("InvitePeople", (Module.SYNCHRONISATION, "person", {"status": PersonStatus.ACTIVE})),
        ("GiveSpeciesTable", (Module.ANNOTATION, "species", {})),
        ("ImportCameraRegister", (Module.FIELD_REGISTER, "camera", {})),
        ("ConnectEpicollect", (Module.FIELD_REGISTER, "epicollect_connection", {})),
        ("ImportCardArchive", (Module.MEDIA, "card_medium", {})),
        (
            "ReviewConsensusRule",
            (Module.ANNOTATION, "consensus_rule", {"number": 2, "organisation_ruled": "1"}),
        ),
    ],
)
def test_a_step_leaves_the_home_once_its_owner_holds_its_trace(
    work: WaitingWork,
    membership: WaitingMembership,
    coordinator: PersonId,
    step: str,
    trace: tuple[Module, str, dict[str, object]],
) -> None:
    membership.founded(coordinator)
    before = _steps(work, coordinator)

    work.files.arrange(*trace)

    assert set(before) - set(_steps(work, coordinator)) == {step}


def test_a_card_without_a_medium_leaves_its_step_waiting(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    # Media keeps the row of such a card, which it never imported (UC-52 V1.1).
    membership.founded(coordinator)
    work.files.arrange(Module.MEDIA, "card", {"label": "EST03_R1"})

    assert ChecklistStep.IMPORT_CARD_ARCHIVE in _steps(work, coordinator)


def test_no_step_waits_before_the_founding_record_arrives(
    work: WaitingWork, coordinator: PersonId
) -> None:
    assert not _steps(work, coordinator)


# The yearly line on the register's notes ----------------------------------------------------


def _line(work: WaitingWork, coordinator: PersonId) -> list[tuple[int, int | None]]:
    items = _of_kind(work, coordinator, PendingItemKind.REGISTER_NOTES_YEARLY_LINE)
    return [(each.count, each.waited_days) for each in items]


def test_the_first_yearly_line_counts_the_notes_in_use(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.kept_answers(3)
    membership.kept_answers(1, FileState.IN_THE_RECYCLE_BIN)
    membership.kept_answers(1, FileState.ERASED)

    assert _line(work, coordinator) == [(3, None)]
    assert not work.home(coordinator, Role.EXPERT)


def test_no_line_shows_while_the_register_keeps_no_note_in_use(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.kept_answers(2, FileState.IN_THE_RECYCLE_BIN)

    assert not _line(work, coordinator)


@pytest.mark.parametrize(
    ("answered", "line"),
    [(364, []), (365, [(1, 0)]), (375, [(1, 10)])],
    ids=["a day less than a year ago", "a year ago", "a year and ten days ago"],
)
def test_the_line_returns_a_year_after_its_last_answer(
    work: WaitingWork,
    membership: WaitingMembership,
    coordinator: PersonId,
    answered: int,
    line: list[tuple[int, int | None]],
) -> None:
    membership.kept_answers(1)
    membership.arrived(NOTES_ANSWER, coordinator, 800)
    membership.arrived(NOTES_ANSWER, coordinator, answered)
    membership.arrived("Answer", coordinator, 2)  # A counted act that answers no line.

    assert _line(work, coordinator) == line


@pytest.mark.parametrize(
    ("answered", "returns"),
    [
        (dt.date(2027, 11, 4), dt.date(2028, 11, 4)),
        (dt.date(2028, 2, 29), dt.date(2029, 2, 28)),
    ],
    ids=["a year with a 29 February", "answered on 29 February"],
)
def test_the_line_returns_on_the_same_calendar_day_or_on_28_february(
    work: WaitingWork, membership: WaitingMembership, answered: dt.date, returns: dt.date
) -> None:
    membership.kept_answers(1)
    answered_at = dt.datetime.combine(answered, dt.time(9), dt.UTC)
    morning = dt.datetime.combine(returns, dt.time(8), dt.UTC)

    with work.files.owner_file(Module.FIELD_REGISTER).reading() as connection:
        lines = [
            yearly_notes_line(connection, answered_at, now)
            for now in (morning - dt.timedelta(days=1), morning)
        ]

    assert [bool(line) for line in lines] == [False, True]


def test_an_answer_that_waits_closes_the_line_and_a_refused_one_does_not(
    work: WaitingWork, membership: WaitingMembership, coordinator: PersonId
) -> None:
    membership.kept_answers(1)
    membership.arrived(NOTES_ANSWER, coordinator, 3, verdict=Verdict.NOT_COUNTED)
    membership.append(record_made("Answer", coordinator, 2))  # An act that answers no line.
    before = _line(work, coordinator)

    membership.append(record_made(NOTES_ANSWER, coordinator, 1))

    assert (before, _line(work, coordinator)) == ([(1, None)], [])
