"""Integration tests of the exchange queries of UC-10 over the module's real SQLite file.

Each test writes the rows of the exchange log, the received files and the refused acts as the
exchange writes them, then reads them through the service.
"""

import datetime as dt
import uuid
from collections.abc import Collection
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import FieldStateChange, RecordFileRef
from pacha.shared_kernel.enumerations import ExchangeOutcome as ShownOutcome
from pacha.shared_kernel.enumerations import (
    FieldState,
    RefusedActReason,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.views import ExchangeLog
from pacha.synchronisation.changed_fields import FieldsOfAnExchange
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.exchange_store import ExchangeOutcome, FileState
from pacha.synchronisation.schedule import clock_trigger
from tests.support.exchange_queries import IKER, IKER_KEY, at, key_of, log, refuse, upload
from tests.support.exchange_world import PERSON, SHARED, world_in
from tests.support.founding import DETAILS, PLACE, FoundingWorld, access, founder_id
from tests.support.founding import founding_world as open_founding
from tests.support.people import record_by


def _founded(world: FoundingWorld) -> FoundingWorld:
    world.service.found_organisation(access(), PLACE, DETAILS)
    return world


def test_the_report_counts_the_acts_refused_from_files_first_seen_during_the_exchange(
    tmp_path: Path,
) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 5)), ExchangeOutcome.COMPLETED, (2, 5))
        # Every file was stamped at 8:30, before the exchange, so only the first sight counts.
        for seen in (at(8, 59), at(9, 0), at(9, 5), at(9, 6)):
            refuse(world, record_by(world, IKER, "Answer", {"value": "Venado"}), (at(8, 30), seen))

        report = world.service.get_exchange_report(founder_id(world))

        assert (report.records_sent, report.records_received) == (2, 5)
        assert report.records_not_counted == 2


def test_the_report_names_a_file_missing_from_a_series(tmp_path: Path) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED)
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO received_file (path, file_key, folder, number, fingerprint, state,"
                " seen_at) VALUES ('shared/records/iker-0002.jsonl', ?, 'shared', 2, 'ab', ?, ?)",
                (IKER_KEY, to_column(FileState.ACCEPTED), to_column(at(9, 0))),
            )

        report = world.service.get_exchange_report(founder_id(world))

        assert report.files_missing == (
            RecordFileRef(computer_key=IKER_KEY, folder="shared", number=1),
        )


def test_the_report_counts_the_media_checked_from_its_exchange_to_the_next_one(
    tmp_path: Path,
) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED)
        log(world, (at(9, 4), at(9, 5)), ExchangeOutcome.STOPPED)
        for checked in (at(8, 59, 59), at(9, 0), at(9, 3), at(9, 4)):
            upload(world, checked)

        report = world.service.get_exchange_report(founder_id(world))

        assert (report.synchronised_at, report.media_sent) == (at(9, 1), 2)


def test_the_report_of_the_last_exchange_counts_every_medium_checked_from_its_start(
    tmp_path: Path,
) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED)
        for checked in (at(8, 59, 59), at(9, 0), at(9, 3)):
            upload(world, checked)

        report = world.service.get_exchange_report(founder_id(world))

        # No exchange follows the one that completed, so every upload from its start is its own.
        assert report.media_sent == 2


def test_the_refused_acts_come_in_arrival_order_and_an_unreadable_one_names_no_record(
    tmp_path: Path,
) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        later = record_by(world, IKER, "Answer", {"value": "Puma"})
        earlier = record_by(world, IKER, "Mystery", {})
        refuse(world, later, (at(9, 10), at(9, 12)), RefusedActReason.KEY_REVOKED)
        refuse(world, earlier, (at(9, 5), at(9, 12)), RefusedActReason.UNREADABLE)

        acts = world.service.list_refused_acts(founder_id(world))

        assert [(act.reason, act.record) for act in acts] == [
            (RefusedActReason.UNREADABLE, None),
            (RefusedActReason.KEY_REVOKED, later.identifier),
        ]
        assert [act.arrived_at for act in acts] == [at(9, 5), at(9, 10)]


def test_a_repeated_copy_of_a_file_lists_its_refused_act_once(tmp_path: Path) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        refuse(world, record_by(world, IKER, "Answer", {"value": "Puma"}), (at(9, 5), at(9, 5)))
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO received_file (path, file_key, folder, number, fingerprint, state,"
                " reason, arrived_at, seen_at, content) SELECT 'copy/' || path, file_key, folder,"
                " number, fingerprint, ?, reason, arrived_at, seen_at, content FROM received_file",
                (to_column(FileState.REPEATED),),
            )

        assert len(world.service.list_refused_acts(founder_id(world))) == 1


def test_a_completed_last_exchange_leaves_the_figures_current(tmp_path: Path) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.UNREACHABLE)
        log(world, (at(9, 5), at(9, 6)), ExchangeOutcome.COMPLETED)

        state = world.service.get_last_synchronisation(founder_id(world))

        assert (state.last_synchronised_at, state.figures_may_be_out_of_date) == (at(9, 6), False)


@pytest.mark.parametrize(
    "outcome", [ExchangeOutcome.FULL, ExchangeOutcome.REFUSED, ExchangeOutcome.STOPPED]
)
def test_a_last_exchange_that_reached_the_store_but_did_not_complete_leaves_the_figures_out_of_date(
    tmp_path: Path, outcome: ExchangeOutcome
) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED)
        log(world, (at(9, 5), at(9, 6)), outcome)

        state = world.service.get_last_synchronisation(founder_id(world))

        # The store was reached, yet no other person's records arrived after 9:01 (UC-10 E3).
        assert (state.last_synchronised_at, state.figures_may_be_out_of_date) == (at(9, 1), True)


def test_the_time_of_a_key_counts_only_the_exchanges_logged_under_it(tmp_path: Path) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED)

        assert world.service.get_last_synchronisation_time(ComputerKeyId("ab" * 32)) is None
        assert world.service.get_last_synchronisation_time(key_of(world)) == at(9, 1)


def test_the_queries_of_the_last_exchange_refuse_a_computer_that_never_exchanged(
    tmp_path: Path,
) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        member = founder_id(world)

        for query in (
            world.service.get_exchange_report,
            world.service.get_exchange_status,
            world.service.get_last_synchronisation,
        ):
            with pytest.raises(UnknownIdentifierError):
                query(member)
        assert world.service.get_outbox_summary(member).offline_for == dt.timedelta(0)


@pytest.mark.parametrize(
    "outcome", [ExchangeOutcome.FULL, ExchangeOutcome.REFUSED, ExchangeOutcome.STOPPED]
)
def test_the_time_offline_counts_from_the_last_exchange_that_reached_the_store(
    tmp_path: Path, outcome: ExchangeOutcome
) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED)
        log(world, (at(9, 30), at(9, 35)), outcome)
        log(world, (at(9, 40), at(9, 41)), ExchangeOutcome.UNREACHABLE)
        world.clock.advance(at(10, 30) - world.clock.now())

        summary = world.service.get_outbox_summary(founder_id(world))

        # The full, refusing or stopped store was reached at 9:35, though nothing completed
        # since 9:01, so the person has been offline for 55 minutes and needs no reminder.
        assert (summary.offline_for, summary.reminder_due) == (dt.timedelta(minutes=55), False)


def test_the_report_and_the_status_of_an_exchange_that_did_not_complete(tmp_path: Path) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED, (2, 5))
        log(world, (at(9, 20), at(9, 21)), ExchangeOutcome.REFUSED)

        report = world.service.get_exchange_report(founder_id(world))
        status = world.service.get_exchange_status(founder_id(world))

        # The refused exchange leaves no report, and the status says why (UC-10 E3.1).
        assert (report.synchronised_at, report.records_sent) == (at(9, 1), 2)
        assert (status.outcome, status.last_exchange_succeeded_at) == (
            ShownOutcome.STORE_REFUSED,
            at(9, 1),
        )


def test_a_computer_restored_before_its_last_send_asks_for_a_new_key_until_an_exchange_runs(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        sender = world.computer("sender")
        restored = world.computer("restored", signer=sender.signer)
        # The restored log ends with an exchange that completed before the backup was made.
        restored.synchronise()
        world.advance()
        sender.append()
        sender.synchronise()
        restored.append()
        world.advance()
        with pytest.raises(KeyFilesNotRemembered):
            restored.synchronise(SynchronisationTrigger.CLOCK, SynchronisationScope.RECORDS_ONLY)
        refused = restored.service.get_exchange_status(PERSON).outcome
        # The store loses the sender's file, so the restored computer remembers all it holds.
        store = world.store
        # pylint: disable-next=no-member  # World.store gives the fake store, whose files are a dict.
        for path in list(store.files):
            store.remove_file(path)
        world.advance()
        restored.synchronise(SynchronisationTrigger.CLOCK)
        ran = restored.service.get_exchange_status(PERSON).outcome

    # A clock exchange logs nothing when it meets UC-10 E12, so the status asks the person for a
    # new key over the completed exchange that the log ends with, until an exchange of this
    # computer runs again (D-581).
    assert (refused, ran) == (ShownOutcome.NEW_KEY_NEEDED, ShownOutcome.SUCCEEDED)


def test_a_send_that_breaks_off_after_the_store_answered_stops_halfway(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append(2)
        world.store.cut_next_write = True
        iker.synchronise()
        stopped = iker.service.get_exchange_status(PERSON).outcome
        world.advance()
        world.store.unreachable = True
        iker.synchronise()
        unreachable = iker.service.get_exchange_status(PERSON).outcome

    assert (stopped, unreachable) == (ShownOutcome.STOPPED_HALFWAY, ShownOutcome.NOT_CONNECTED)


def test_the_clock_exchange_after_a_send_that_stopped_halfway_sends_what_waits_at_once(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append()
        iker.synchronise()
        world.advance(1)
        iker.append()
        world.store.cut_next_write = True
        iker.synchronise()
        world.advance(1)
        answers = iker.append(3)
        world.advance(3)

        # The timer names the trigger from the last outcome, as AutomaticExchanges does.
        iker.synchronise(clock_trigger(iker.store.last_outcome(iker.key)))

        waiting = iker.outbox.records_for(SHARED)
    # Five minutes after the last send, a plain clock exchange would keep the 3 answers until
    # the fifteenth minute; this one is the first to find the connection back (UC-10 V1, E2.1).
    assert not {answer.identifier for answer in answers} & {r.identifier for r in waiting}


def test_the_last_synchronisation_needs_an_exchange_that_completed(tmp_path: Path) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.UNREACHABLE)

        with pytest.raises(UnknownIdentifierError):
            world.service.get_last_synchronisation(founder_id(world))


def test_the_first_plan_needs_a_key_of_the_person_on_this_computer(tmp_path: Path) -> None:
    with open_founding(tmp_path) as world:
        _founded(world)

        with pytest.raises(UnknownIdentifierError):
            world.service.get_first_synchronisation_plan(IKER)


def test_the_outbox_counts_each_waiting_record_until_its_file_reaches_the_store(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append(3)
        before = iker.outbox.size()
        iker.synchronise(SynchronisationTrigger.REQUEST)

        assert (before, iker.outbox.size()) == (3, 0)


@dataclass
class _ChangesOf(FieldsOfAnExchange):
    """Annotation's view, which gives one changed field and keeps what each call asked."""

    change: FieldStateChange
    asked: list[tuple[list[dt.datetime], PersonId, AbstractSet[Role]]] = field(default_factory=list)

    def changed_by(
        self, exchanges: Collection[ExchangeLog], reader: PersonId, roles: AbstractSet[Role]
    ) -> list[FieldStateChange]:
        """Keep the call and give the change."""
        self.asked.append(([each.started_at for each in exchanges], reader, roles))
        return [self.change]


def test_the_report_asks_for_the_fields_of_each_exchange_since_the_last_that_completed(
    tmp_path: Path,
) -> None:
    change = FieldStateChange(
        sequence=SequenceId(uuid.uuid4()),
        observation_field=ObservationFieldId(uuid.uuid4()),
        state=FieldState.FINAL,
        final_value="Venado",
        still_needed=None,
    )
    fields = _ChangesOf(change)
    with open_founding(tmp_path, fields=fields) as world:
        _founded(world)
        log(world, (at(8, 30), at(8, 31)), ExchangeOutcome.STOPPED)
        log(world, (at(8, 40), at(8, 41)), ExchangeOutcome.COMPLETED)
        world.service.get_exchange_report(founder_id(world))
        log(world, (at(8, 50), at(8, 51)), ExchangeOutcome.STOPPED)
        log(world, (at(8, 55), at(8, 56)), ExchangeOutcome.UNREACHABLE)
        log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED)
        log(world, (at(9, 5), at(9, 6)), ExchangeOutcome.STOPPED)

        report = world.service.get_exchange_report(founder_id(world))

        # An exchange that did not complete leaves no report of its own. The next one that
        # completed covers it, and the one of 9:05 waits for that one (UC-10 E2).
        covered = [at(8, 30), at(8, 40)], [at(8, 50), at(8, 55), at(9, 0)]
        assert report.fields_changed == (change,)
        assert fields.asked == [
            (exchanges, founder_id(world), {Role.COORDINATOR}) for exchanges in covered
        ]
