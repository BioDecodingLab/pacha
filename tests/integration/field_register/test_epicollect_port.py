"""Contract tests of EpicollectPort, run on the fake and on the adapter over a local server.

The fake of tests/support/field_register.py stands in for Epicollect5 in every other test of the
register, so it must answer as the adapter does (C12 of D-1066). Each contract test therefore
runs twice: once on the fake, once on ``EpicollectProject`` reading an invented project from a
local server on a port that the system chooses. The tests after the contract check what only
the adapter does: Epicollect5's limits, its tokens and a server that does not answer (D-363,
UC-13 V9.2).
"""

import dataclasses
import datetime as dt
import socket
import uuid
from collections.abc import Iterator
from typing import Final

import pytest

from pacha.field_register.client_apps import ClientApp
from pacha.field_register.domain import Entry, Station
from pacha.field_register.epicollect import (
    ClientApps,
    EpicollectProject,
    EpicollectRefusedError,
    EpicollectServer,
    EpicollectUnreachableError,
    Limits,
    Patience,
)
from pacha.field_register.ports import EpicollectAccessError, EpicollectPort
from pacha.shared_kernel.dtos import FormQuestion, ImportRequest, Period
from pacha.shared_kernel.enumerations import ConnectionFailure, VisitAction
from pacha.shared_kernel.identifiers import CameraId, OrganisationId, StationId
from tests.support.epicollect_server import (
    CLIENT_ID,
    CLIENT_SECRET,
    KEYS,
    FakePause,
    FakeReads,
    FixedApp,
    InventedProject,
    RunningServer,
    epicollect_server,
    raw_entry,
)
from tests.support.field_register import NOW, FakeEpicollect, entry, typed_time

UTC_MINUS_5: Final = dt.timedelta(hours=-5)
# The adapter asks for two entries a request, so three entries take two pages.
TWO_A_PAGE: Final = Limits(entries_per_request=2)
QUESTIONS: Final = [FormQuestion(position=n, title=key) for n, key in enumerate(KEYS.values(), 1)]
# An invented organisation and camera, which the register's file would hold.
_ORG: Final = uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f60e001")
_CAMERA: Final = uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f60e002")


class Arranged:
    """One side of the contract: the port, with the acts that arrange its project."""

    def __init__(self, port: EpicollectPort) -> None:
        """Keep the port."""
        self.port = port

    def add(self, *entries: Entry) -> None:
        """Put entries in the project."""
        raise NotImplementedError

    def remove(self, gone: Entry) -> None:
        """Take an entry out of the project, as a manager who deletes it."""
        raise NotImplementedError

    def refuse(self) -> None:
        """Make the project refuse every client app, as after its removal (UC-13 E9)."""
        raise NotImplementedError


class OnTheFake(Arranged):
    """The contract's side of the fake."""

    def __init__(self) -> None:
        """Hold a fake with the invented form's questions."""
        self.fake = FakeEpicollect(questions=list(QUESTIONS))
        super().__init__(self.fake)

    def add(self, *entries: Entry) -> None:
        """Put entries in the fake."""
        self.fake.add(*entries)

    def remove(self, gone: Entry) -> None:
        """Take an entry out of the fake."""
        del self.fake.entries[gone.id]

    def refuse(self) -> None:
        """Make the fake refuse every app."""
        self.fake.refusing = True


class OnTheAdapter(Arranged):
    """The contract's side of the adapter, over a local server."""

    def __init__(self, server: RunningServer, pause: FakePause) -> None:
        """Make the adapter over the server, with a clock that never really waits."""
        self.server = server
        apps = FixedApp(ClientApp(CLIENT_ID, CLIENT_SECRET))
        mechanism = EpicollectServer(server.address, apps, pause=pause, limits=TWO_A_PAGE)
        # Each read goes to the server, so a change of the project shows at the next read.
        super().__init__(
            EpicollectProject(mechanism, FakeReads(), now=lambda: NOW, pause=pause, keep_seconds=0)
        )

    def add(self, *entries: Entry) -> None:
        """Put entries in the server's project."""
        self.server.project.entries += [raw_entry(e) for e in entries]

    def remove(self, gone: Entry) -> None:
        """Take an entry out of the server's project."""
        project = self.server.project
        project.entries = [e for e in project.entries if e["ec5_uuid"] != gone.identifier]

    def refuse(self) -> None:
        """Make the server refuse every app and every token it gave."""
        self.server.project.apps.clear()
        self.server.project.tokens.clear()


@pytest.fixture
def pause() -> FakePause:
    return FakePause()


@pytest.fixture
def server() -> Iterator[RunningServer]:
    with epicollect_server() as running:
        yield running


@pytest.fixture(params=["fake", "adapter"])
def side(request: pytest.FixtureRequest, server: RunningServer, pause: FakePause) -> Arranged:
    return OnTheFake() if request.param == "fake" else OnTheAdapter(server, pause)


def _request(period: Period | None = None) -> ImportRequest:
    return ImportRequest(
        register_file=None, period=period, utc_offset=UTC_MINUS_5, surveys=frozenset()
    )


def _season() -> list[Entry]:
    """Give a placement, a revision and a retrieval of CAM 207, typed in January 2026."""
    return [
        entry(1, VisitAction.PLACEMENT, typed_time(2026, 1, 2, 10, 0)),
        entry(2, VisitAction.REVISION, typed_time(2026, 1, 9, 11, 30), camera_on=False),
        entry(3, VisitAction.RETRIEVAL, typed_time(2026, 1, 16, 9, 45)),
    ]


def test_a_refused_client_app_raises_the_access_error(side: Arranged) -> None:
    side.refuse()

    with pytest.raises(EpicollectAccessError):
        side.port.check_access(CLIENT_ID, CLIENT_SECRET)


def test_a_read_gives_every_entry_of_the_project_once_across_its_pages(side: Arranged) -> None:
    side.add(*_season())

    read = side.port.read_entries(_request())

    assert read == _season()


def test_a_period_keeps_the_entries_that_the_phone_created_on_its_days(side: Arranged) -> None:
    # The phone creates the last revision at 22:05 UTC on 15 January, the period's last day.
    last_day = entry(4, VisitAction.REVISION, typed_time(2026, 1, 15, 17, 0))
    side.add(*_season(), last_day)
    second_week = Period(start=dt.date(2026, 1, 9), end=dt.date(2026, 1, 15))

    read = side.port.read_entries(_request(second_week))

    assert [found.identifier for found in read] == [_season()[1].identifier, last_day.identifier]


def test_the_form_s_questions_come_by_position(side: Arranged) -> None:
    questions = side.port.read_questions(None)

    assert questions == QUESTIONS


def test_an_entry_that_the_project_no_longer_holds_is_no_longer_found(side: Arranged) -> None:
    placement, revision, retrieval = _season()
    side.add(placement, revision, retrieval)
    side.remove(revision)

    held = [side.port.has_entry(e.identifier) for e in (placement, revision, retrieval)]

    assert held == [True, False, True]


def test_the_chosen_entries_come_whole_and_no_other(side: Arranged) -> None:
    placement, revision, retrieval = _season()
    side.add(placement, revision, retrieval)

    read = side.port.read_chosen_entries({placement.id, retrieval.id})

    assert sorted(read, key=lambda e: e.identifier) == [placement, retrieval]


def test_a_read_notes_its_time_and_a_refused_read_its_reason(side: Arranged) -> None:
    side.add(*_season())
    side.port.read_entries(_request())
    side.refuse()

    with pytest.raises(EpicollectAccessError):
        side.port.read_entries(_request())

    state = side.port.read_state()
    assert (state.last_read_at, state.failure) == (NOW, ConnectionFailure.ACCESS_REFUSED)


@dataclasses.dataclass
class _ReplaceableApp:
    """The client app that the coordinators' folder gives, which a coordinator may replace."""

    app: ClientApp

    def current(self) -> ClientApp | None:
        """Give the folder's app now."""
        return self.app


def _adapter(
    server: RunningServer,
    pause: FakePause,
    reads: FakeReads | None = None,
    *,
    keep_seconds: float = 0.0,
    apps: ClientApps | None = None,
) -> EpicollectProject:
    """Make the adapter over a server; each read asks the server unless a test keeps reads."""
    apps = apps or FixedApp(ClientApp(CLIENT_ID, CLIENT_SECRET))
    mechanism = EpicollectServer(server.address, apps, pause=pause, patience=Patience(tries=3))
    return EpicollectProject(
        mechanism, reads or FakeReads(), now=lambda: NOW, pause=pause, keep_seconds=keep_seconds
    )


def test_a_reached_limit_waits_as_long_as_epicollect_asks_then_reads(
    server: RunningServer, pause: FakePause
) -> None:
    server.project.entries = [raw_entry(e) for e in _season()]
    server.project.limit_answers = 1

    read = _adapter(server, pause).read_entries(_request())

    assert (len(read), pause.waits) == (3, [7.0])


def test_a_limit_that_stays_reached_ends_the_read_as_unreachable(
    server: RunningServer, pause: FakePause
) -> None:
    adapter = _adapter(server, pause)
    adapter.check_access(CLIENT_ID, CLIENT_SECRET)
    server.project.limit_answers = 10

    with pytest.raises(EpicollectUnreachableError):
        adapter.read_entries(_request())

    assert (pause.waits, adapter.read_state().failure) == (
        [7.0, 7.0, 7.0],
        ConnectionFailure.UNREACHABLE,
    )


def test_the_sixth_read_in_a_minute_waits_until_the_first_is_a_minute_old(
    server: RunningServer, pause: FakePause
) -> None:
    adapter = _adapter(server, pause)
    for _ in range(6):
        adapter.read_questions(None)
        pause.now += 1.0

    assert pause.waits == [55.0]


def test_a_token_serves_until_a_minute_before_its_end_then_a_new_sign_in_follows(
    server: RunningServer, pause: FakePause
) -> None:
    adapter = _adapter(server, pause)
    adapter.read_questions(None)
    pause.now += 7200 - 60 - 1
    adapter.read_questions(None)
    first = server.project.sign_ins()
    pause.now += 2
    adapter.read_questions(None)

    assert (first, server.project.sign_ins()) == (1, 2)


def test_a_token_that_epicollect_drops_leads_to_one_new_sign_in(
    server: RunningServer, pause: FakePause
) -> None:
    adapter = _adapter(server, pause)
    adapter.read_questions(None)
    server.project.tokens.clear()

    questions = adapter.read_questions(None)

    assert (questions, server.project.sign_ins()) == (QUESTIONS, 2)


def test_a_replaced_client_app_signs_in_again_before_the_next_read_asks_for_entries(
    server: RunningServer, pause: FakePause
) -> None:
    server.project.entries = [raw_entry(e) for e in _season()]
    apps = _ReplaceableApp(ClientApp(CLIENT_ID, CLIENT_SECRET))
    adapter = _adapter(server, pause, apps=apps)
    adapter.read_entries(_request())
    first = len(server.project.asked)
    # Another coordinator replaces the app (UC-13 V13.2): Epicollect5 accepts only the new one,
    # and the old app's token stays in force until its end.
    server.project.apps = {("4013", "new-invented-secret")}
    apps.app = ClientApp("4013", "new-invented-secret")

    read = adapter.read_entries(_request())

    methods = [method for method, _, _ in server.project.asked[first:]]
    assert (len(read), methods[0], server.project.sign_ins()) == (3, "POST", 2)


def test_a_server_that_does_not_answer_is_unreachable_after_three_tries(pause: FakePause) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        closed = f"http://127.0.0.1:{taken.getsockname()[1]}"
    adapter = _adapter(RunningServer(closed, InventedProject()), pause)

    with pytest.raises(EpicollectUnreachableError):
        adapter.check_access(CLIENT_ID, CLIENT_SECRET)

    assert pause.waits == [2.0, 4.0]


def test_a_computer_that_keeps_no_client_app_is_refused_before_any_request(
    server: RunningServer, pause: FakePause
) -> None:
    mechanism = EpicollectServer(server.address, FixedApp(None), pause=pause)
    adapter = EpicollectProject(mechanism, FakeReads(), now=lambda: NOW, pause=pause)

    with pytest.raises(EpicollectRefusedError):
        adapter.read_questions(None)

    assert server.project.asked == []


def test_a_read_within_the_kept_minute_asks_epicollect_nothing_more(
    server: RunningServer, pause: FakePause
) -> None:
    server.project.entries = [raw_entry(e) for e in _season()]
    adapter = _adapter(server, pause, keep_seconds=60.0)
    adapter.read_entries(_request())
    asked = len(server.project.asked)

    held = adapter.has_entry(_season()[0].identifier)

    assert (held, len(server.project.asked)) == (True, asked)


def test_the_entries_of_a_station_and_the_entry_of_a_visit_follow_name_and_reading(
    server: RunningServer, pause: FakePause
) -> None:
    station = Station.create(code="Upper lookout", organisation=OrganisationId(_ORG))
    camera = CameraId(_CAMERA)
    elsewhere = dataclasses.replace(_season()[0], identifier="elsewhere", gps_reading=None)
    elsewhere = dataclasses.replace(elsewhere, station_name="Lower ford")
    server.project.entries = [raw_entry(e) for e in [*_season(), elsewhere]]
    reads = FakeReads(listed=[station], labels={camera: {"CAM 207"}})
    adapter = _adapter(server, pause, reads)

    of_station = adapter.read_entries_of_station(station.id, None, None)
    found = adapter.find_entry(camera, station.id, dt.date(2026, 1, 9), VisitAction.REVISION)

    assert ([e.identifier for e in of_station], found) == (
        [e.identifier for e in _season()],
        _season()[1].id,
    )


def test_a_visit_of_another_station_action_or_camera_finds_no_entry(
    server: RunningServer, pause: FakePause
) -> None:
    station = Station.create(code="Upper lookout", organisation=OrganisationId(_ORG))
    camera, other = CameraId(_CAMERA), CameraId(_ORG)
    server.project.entries = [raw_entry(e) for e in _season()]
    reads = FakeReads(listed=[station], labels={camera: {"CAM 207"}, other: {"CAM 208"}})
    adapter = _adapter(server, pause, reads)
    day = dt.date(2026, 1, 9)

    found = [
        adapter.find_entry(camera, StationId(_CAMERA), day, VisitAction.REVISION),
        adapter.find_entry(camera, station.id, day, VisitAction.RETRIEVAL),
        adapter.find_entry(other, station.id, day, VisitAction.REVISION),
    ]

    assert found == [None, None, None]


def test_a_limit_that_asks_for_a_long_wait_waits_one_minute_at_most(
    server: RunningServer, pause: FakePause
) -> None:
    server.project.limit_answers, server.project.retry_after = 1, "900"

    _adapter(server, pause).read_questions(None)

    assert pause.waits == [60.0]


def test_two_faults_of_the_server_are_followed_by_a_third_try_that_reads(
    server: RunningServer, pause: FakePause
) -> None:
    server.project.entries = [raw_entry(e) for e in _season()]
    server.project.fault_answers = 2

    read = _adapter(server, pause).read_entries(_request())

    assert (len(read), pause.waits) == (3, [2.0, 4.0])


def test_a_server_that_keeps_failing_ends_the_read_as_unreachable_after_three_tries(
    server: RunningServer, pause: FakePause
) -> None:
    adapter = _adapter(server, pause)
    adapter.check_access(CLIENT_ID, CLIENT_SECRET)
    server.project.fault_answers = 3

    with pytest.raises(EpicollectUnreachableError):
        adapter.read_entries(_request())

    gets = [path for method, path, _ in server.project.asked if method == "GET"]
    assert (len(gets), pause.waits, adapter.read_state().failure) == (
        3,
        [2.0, 4.0],
        ConnectionFailure.UNREACHABLE,
    )


def test_a_reply_that_pacha_cannot_read_ends_the_read_as_unreachable(
    server: RunningServer, pause: FakePause
) -> None:
    # A page in HTML says nothing of the client app, so the read is unreachable: the window
    # shows no refusal of the app (UC-13 E9), and the local API answers 503 (row FREPI-9).
    adapter = _adapter(server, pause)
    adapter.check_access(CLIENT_ID, CLIENT_SECRET)
    server.project.unreadable_answers = 1

    with pytest.raises(EpicollectUnreachableError, match="cannot read"):
        adapter.read_entries(_request())

    assert adapter.read_state().failure is ConnectionFailure.UNREACHABLE


def _ten_sign_ins_a_minute_apart(server: RunningServer, pause: FakePause) -> EpicollectProject:
    adapter = _adapter(server, pause)
    for _ in range(10):
        adapter.check_access(CLIENT_ID, CLIENT_SECRET)
        pause.now += 60.0
    return adapter


def test_an_eleventh_sign_in_within_an_hour_fails_before_it_reaches_epicollect(
    server: RunningServer, pause: FakePause
) -> None:
    adapter = _ten_sign_ins_a_minute_apart(server, pause)

    with pytest.raises(EpicollectUnreachableError, match="next in 3000 s"):
        adapter.check_access(CLIENT_ID, CLIENT_SECRET)

    assert (server.project.sign_ins(), pause.waits) == (10, [])


def test_a_sign_in_an_hour_after_the_first_of_ten_reaches_epicollect(
    server: RunningServer, pause: FakePause
) -> None:
    adapter = _ten_sign_ins_a_minute_apart(server, pause)
    pause.now += 3000.0

    adapter.check_access(CLIENT_ID, CLIENT_SECRET)

    assert server.project.sign_ins() == 11


@pytest.mark.parametrize(
    "retry_after", [None, "Fri, 27 Nov 2026 18:00:00 GMT"], ids=["no header", "a date"]
)
def test_a_limit_without_a_wait_in_seconds_waits_one_minute(
    server: RunningServer, pause: FakePause, retry_after: str | None
) -> None:
    server.project.limit_answers, server.project.retry_after = 1, retry_after

    _adapter(server, pause).read_questions(None)

    assert pause.waits == [60.0]


def test_a_visit_with_two_matching_entries_finds_the_earliest(
    server: RunningServer, pause: FakePause
) -> None:
    # The fake looks a visit's entry up in a table, so only the adapter holds this rule. The
    # phone created the earlier visit's entry last, at 21:00 UTC against 20:05 UTC, so an order
    # by the phone's clock fails: the typed time orders a camera's visits (rule 1 of D-652).
    station = Station.create(code="Upper lookout", organisation=OrganisationId(_ORG))
    camera = CameraId(_CAMERA)
    later = entry(5, VisitAction.REVISION, typed_time(2026, 1, 9, 15, 0))
    earlier = entry(
        6,
        VisitAction.REVISION,
        typed_time(2026, 1, 9, 8, 0),
        created_at=dt.datetime(2026, 1, 9, 21, 0, tzinfo=dt.UTC),
    )
    server.project.entries = [raw_entry(e) for e in [*_season(), later, earlier]]
    reads = FakeReads(listed=[station], labels={camera: {"CAM 207"}})

    found = _adapter(server, pause, reads).find_entry(
        camera, station.id, dt.date(2026, 1, 9), VisitAction.REVISION
    )

    assert found == earlier.id


def test_a_visit_s_entry_is_found_on_its_typed_day_and_not_on_the_phone_s_day_in_utc(
    server: RunningServer, pause: FakePause
) -> None:
    # Typed at 19:30 on 15 January at UTC minus five, the phone created the entry at 00:35 UTC
    # on 16 January; the visit's day is the typed one (UC-13 E15.1).
    station = Station.create(code="Upper lookout", organisation=OrganisationId(_ORG))
    camera = CameraId(_CAMERA)
    evening = entry(8, VisitAction.REVISION, typed_time(2026, 1, 15, 19, 30))
    server.project.entries = [raw_entry(e) for e in [*_season(), evening]]
    adapter = _adapter(server, pause, FakeReads(listed=[station], labels={camera: {"CAM 207"}}))

    found = [
        adapter.find_entry(camera, station.id, dt.date(2026, 1, day), VisitAction.REVISION)
        for day in (15, 16)
    ]

    assert (evening.created_at.date(), found) == (dt.date(2026, 1, 16), [evening.id, None])
