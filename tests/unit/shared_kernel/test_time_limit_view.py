"""The days that a specialist's role grant gives her to answer an escalation (UC-19 main.1, D-270).

Each test arranges rows in Synchronisation's file of its own data folder, as the module's handler
would write them, and reads them back through the kernel's read-only time-limit view (D-1038).
"""

import datetime as dt
import uuid
from pathlib import Path

from pacha.shared_kernel.enumerations import Role, RoleGrantState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import TimeLimitView
from tests.support.clock import START, FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row


class _CountingClock(FakeClock):
    """A fake clock that counts how often the view asks it for the time."""

    def __init__(self) -> None:
        super().__init__(START)
        self.reads = 0

    def now(self) -> dt.datetime:
        self.reads += 1
        return super().now()


def _view(files: ModuleFiles, clock: FakeClock | None = None) -> TimeLimitView:
    return TimeLimitView(files.owner_file(Module.SYNCHRONISATION), clock or FakeClock(START))


def _grant(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A grant has its person, role, days and state, and a test may fix its identifier.
    files: ModuleFiles,
    person: PersonId,
    role: Role,
    days: int | None,
    state: RoleGrantState = RoleGrantState.GRANTED,
    *,
    number: int | None = None,
) -> None:
    # A grant's identifier is its record's identifier, which starts with the time that the record
    # was made, so the greater one is the later grant.
    row = {**grant_row(person, role, state), "escalation_days": days}
    if number is not None:
        row["id"] = uuid.UUID(int=number)
    files.arrange(Module.SYNCHRONISATION, "role_grant", row)


def test_a_specialist_has_the_days_of_her_grant(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.SPECIALIST, 14)

    days = _view(files).get_escalation_days(person)

    assert days == 14


def test_an_expert_has_no_time_limit_even_when_her_grant_names_days(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.EXPERT, 14)

    days = _view(files).get_escalation_days(person)

    assert days is None


def test_nobody_named_has_no_time_limit(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    assert _view(files).get_escalation_days(None) is None


def test_a_grant_that_a_removal_ended_gives_no_days(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.SPECIALIST, 14, RoleGrantState.WITHDRAWN)

    days = _view(files).get_escalation_days(person)

    assert days is None


def test_the_latest_specialist_grant_gives_the_days(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.SPECIALIST, 3, number=1)
    _grant(files, person, Role.SPECIALIST, 21, number=2)

    days = _view(files).get_escalation_days(person)

    assert days == 21


def test_the_latest_specialist_grant_decides_even_when_it_names_no_days(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.SPECIALIST, 3, number=1)
    _grant(files, person, Role.SPECIALIST, None, number=2)

    days = _view(files).get_escalation_days(person)

    assert days is None


def test_a_grant_that_ended_at_its_end_date_gives_no_days(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.SPECIALIST, 7, RoleGrantState.EXPIRED)

    days = _view(files).get_escalation_days(person)

    assert days is None


def test_an_earlier_grant_in_force_gives_the_days_when_the_latest_one_ended(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.SPECIALIST, 14, number=1)
    _grant(files, person, Role.SPECIALIST, 7, RoleGrantState.EXPIRED, number=2)

    days = _view(files).get_escalation_days(person)

    assert days == 14


def test_the_view_asks_the_clock_once_however_many_grants_have_an_end_date(
    tmp_path: Path,
) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.SPECIALIST, 7, RoleGrantState.EXPIRED, number=1)
    _grant(files, person, Role.SPECIALIST, 5, RoleGrantState.EXPIRED, number=2)
    clock = _CountingClock()

    days = _view(files, clock).get_escalation_days(person)

    assert (days, clock.reads) == (None, 1)


def test_a_grant_with_no_end_date_needs_no_time(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    person = PersonId(uuid.uuid4())
    _grant(files, person, Role.SPECIALIST, 14)
    clock = _CountingClock()

    days = _view(files, clock).get_escalation_days(person)

    assert (days, clock.reads) == (14, 0)
