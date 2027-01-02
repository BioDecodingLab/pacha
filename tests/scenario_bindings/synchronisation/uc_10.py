"""The scenario binding of UC-10, Synchronise: the steps of flows V1 and V3.

Each time-ordered episode of a scenario gets a world of its own, placed at the time its step
names: the scenario of V1 narrates a tick at 10:10 and then an act at 10:03, so one clock could
not serve both. A Then step only reads. The step texts below are those of the feature file, and
a flow whose steps wait for another task reports pending at its first step (D-1114).

A step whose effect another task builds reports pending where the scenario reaches it, since
tests decide when a task is done (D-1114). Each step waits for the following tasks:

- V3, the list of the media still waiting: Media's view MediaView.waiting, still a skeleton.
- V3, the check that no photo is missing before the card's media record: task M10.
- V3, the videos of the card and the record that its media are in the store: task S7.

The steps of E20 and E24 that tell the coordinators about what the check of the store found run in
uc_10_store, and the steps of E10, the access check, run in uc_10_access; both read the alerts
through the shell's ``list_notices``. The steps of V4 and E25, which pack and receive the weekly
bundles, run in uc_10_bundles, and those of V2, a new laptop's first exchange, in uc_10_first. The
steps of E19, a laptop's clock set back, run in uc_10_clock. The steps of V8 and the last ones of
E17 run in uc_10_blanking, and those of V6 and E15, which answer new computer keys, in
uc_10_new_keys.

V7 reports pending before its first step. Its step «Greta instead sends 3 other photos to
«Papelera» as old media that nobody needs» names get_file_state_warning, which task P-FILES-R
writes. Once that query has a body, uc_10_erasure performs the steps up to the one that blanks the
120 answers, and V7 reports pending there.
"""

import datetime as dt
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn

import pytest

from pacha.shared_kernel.enumerations import (
    NoticeKind,
    StorageKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.synchronisation.adapters.clock import StoreClock, TimeSources
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import last_line_of
from pacha.synchronisation.schedule import ExchangeTimer
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation import (
    uc_10_access,
    uc_10_blanking,
    uc_10_bundles,
    uc_10_clock,
    uc_10_coordinators,
    uc_10_erasure,
    uc_10_failures,
    uc_10_first,
    uc_10_new_keys,
    uc_10_refusals,
    uc_10_status,
    uc_10_store,
    uc_10_tamper,
    uc_10_update,
    uc_10_witness,
)
from tests.scenario_bindings.synchronisation.uc_10_access import ACCESS_FLOWS, AccessEpisode
from tests.scenario_bindings.synchronisation.uc_10_blanking import (
    BLANKING_FLOWS,
    BlankingEpisode,
)
from tests.scenario_bindings.synchronisation.uc_10_bundles import BUNDLE_FLOWS, BundleEpisode
from tests.scenario_bindings.synchronisation.uc_10_clock import CLOCK_FLOWS, ClockEpisode
from tests.scenario_bindings.synchronisation.uc_10_coordinators import COORDINATOR_FLOWS
from tests.scenario_bindings.synchronisation.uc_10_erasure import ERASURE_FLOWS, ErasureEpisode
from tests.scenario_bindings.synchronisation.uc_10_failures import FAILURE_FLOWS
from tests.scenario_bindings.synchronisation.uc_10_first import FIRST_FLOWS, FirstEpisode
from tests.scenario_bindings.synchronisation.uc_10_new_keys import NEW_KEY_FLOWS
from tests.scenario_bindings.synchronisation.uc_10_refusals import REFUSAL_FLOWS
from tests.scenario_bindings.synchronisation.uc_10_status import STATUS_FLOWS
from tests.scenario_bindings.synchronisation.uc_10_store import STORE_FLOWS, StoreEpisode
from tests.scenario_bindings.synchronisation.uc_10_tamper import TAMPER_FLOWS
from tests.scenario_bindings.synchronisation.uc_10_update import UPDATE_FLOWS, UpdateEpisode
from tests.scenario_bindings.synchronisation.uc_10_witness import WITNESS_FLOWS
from tests.support.bundles import ReadingStore
from tests.support.clock import START
from tests.support.exchange_world import (
    PERSON,
    SHARED,
    Computer,
    HalfWritingStore,
    World,
    world_in,
)
from tests.support.named_writers import KeyOffice, key_office
from tests.support.store_room import KeptNotices, make_coordinator
from tests.support.synchronisation import (
    FakeClockErrors,
    FakeComputerClock,
    FakeServerTime,
    FakeStopwatch,
)

if TYPE_CHECKING:
    from pacha.shared_kernel.files import OwnFile
    from pacha.shared_kernel.records import Record
    from tests.support.catalog_calls import Api, SpyingCalls
    from tests.support.desktop_shell import ShellSetup
    from tests.support.named_writers import NamedWriters
    from tests.support.storage_console import ConsoleScript
    from tests.support.store_room import FakeRoom

_FLOWS: Final = (
    frozenset({"V1", "V3"})
    | UPDATE_FLOWS
    | STORE_FLOWS
    | ERASURE_FLOWS
    | STATUS_FLOWS
    | REFUSAL_FLOWS
    | TAMPER_FLOWS
    | ACCESS_FLOWS
    | WITNESS_FLOWS
    | BUNDLE_FLOWS
    | BLANKING_FLOWS
    | CLOCK_FLOWS
    | COORDINATOR_FLOWS
    | NEW_KEY_FLOWS
    | FAILURE_FLOWS
    | FIRST_FLOWS
)
_DAY: Final = START.replace(hour=0, minute=0)
# Seven seconds after the world's clock, so a time read from the servers differs from it.
_RIDGE_TIME: Final = dt.datetime(2030, 1, 7, 10, 20, 7, tzinfo=dt.UTC)
# The flows whose own commands exist and whose scenarios wait for other parts. Tasks S4 and S9
# built the key commands, and each scenario still has a step that needs another part, so it
# reports pending with that part's name (D-1114).
_FLOWS_WAITING: Final = {
    "E4": (
        "the notice that tells the authors and the coordinators of an expert's correction, which "
        "no handler of the Desktop shell raises; FieldReopened is listed only for an exclusion "
        "and a calibration"
    ),
    "E5": (
        "a way to keep an answer waiting until the record it depends on arrives, and the notice "
        "RecordMissing after a day, which no module writes"
    ),
    "E30": (
        "the steps of a coordinator's new laptop, which no binding holds yet; its commands "
        "register_computer_key and revoke_computer_key exist"
    ),
    "E7": (
        "the record by which Media tells that the photos of a batch did not fit on a computer, "
        "whose writer the design leaves open (QR8 of docs/design/media.md)"
    ),
    "E26": (
        "an operation that corrects a person's full name, which the catalog does not hold, and a "
        "record of the current number of her person file"
    ),
    "main": (
        "a binding of its steps, whose step 25 reads the changed fields on a computer that runs "
        "Annotation beside the exchange"
    ),
}
_WAITING_MEDIA_TASKS: Final = "Media's view MediaView.waiting, still a skeleton"
_MISSING_MEDIA_TASK: Final = "task M10, which checks the media in the store"
_MEDIA_RECORD_TASK: Final = "task S7, which uploads media and records a card's media in the store"


@dataclass(frozen=True)
class _LogRow:
    """One row of a computer's exchange log, as the scenarios read it."""

    started: dt.datetime
    trigger: str
    files: int
    records: int
    received: int
    outcome: str


def _at(hour: int, minute: int) -> dt.datetime:
    return _DAY.replace(hour=hour, minute=minute)


class Uc10World:  # pylint: disable=too-many-instance-attributes  # One scenario holds its episodes.
    """The episodes of one scenario of UC-10, read and arranged by its steps."""

    def __init__(self, folder: Path) -> None:
        """Start with no episode; the first Given opens one.

        Args:
            folder: The scenario's own folder.
        """
        self._folder = folder
        self._stack = ExitStack()
        self._episodes = 0
        self.world: World
        self.computers: dict[str, Computer] = {}
        self.timers: dict[str, ExchangeTimer] = {}
        self.sent_at: dt.datetime | None = None
        self.sent_ids: set[object] = set()
        self.ridge: tuple[Computer, list[FakeServerTime]] | None = None
        self.forged_path = ""
        self.greta_hears = KeptNotices()
        self.update: UpdateEpisode | None = None
        self.store: StoreEpisode | None = None
        self.erasure: ErasureEpisode | None = None
        self.bundles: BundleEpisode | None = None
        self.first: FirstEpisode | None = None
        self.storage: ConsoleScript
        self.blanking: BlankingEpisode | None = None
        self.access: AccessEpisode | None = None
        self.sent: dict[str, list[Record]] = {}
        self.sent_paths: tuple[str, ...] = ()
        self.originals: dict[str, bytes] = {}
        self.shell: ShellSetup
        self.key_writers: NamedWriters
        self.key_office: KeyOffice
        self.clock: ClockEpisode
        self.room: FakeRoom
        self.backup: Path
        self.annotation: OwnFile
        self.fields: list[tuple[object, ...]] = []
        self.api: tuple[Api, SpyingCalls]
        self.answers: list[tuple[int, str]] = []

    def close(self) -> None:
        """Close every episode's files."""
        self._stack.close()

    def open_episode(self, start: dt.datetime, *names: str) -> None:
        """Open an episode for the steps of another module of the binding.

        The episode's store notes every read, which the steps of the bundles count.

        Args:
            start: The first instant of the episode's clock.
            *names: The names of its computers.
        """
        self._episode(start, *names, store=ReadingStore())

    def open_key_office(self, storage: StorageKind) -> KeyOffice:
        """Open an episode in which a coordinator's computer answers new keys.

        Args:
            storage: The storage that holds the organisation's folder.

        Returns:
            The office of Greta, who coordinates, and Mía, who annotates.
        """
        self._episodes += 1
        folder = self._folder / f"episode-{self._episodes}"
        self.key_office = self.keep_open(key_office(folder, storage))
        self.world = self.key_office.world
        self.computers = {"greta": self.key_office.greta, "mia": self.key_office.mia}
        return self.key_office

    def folder_for(self, name: str) -> Path:
        """Make a folder of the scenario for a computer that a step sets up before its episode.

        Args:
            name: The folder's name, which no episode uses.

        Returns:
            The folder.
        """
        folder = self._folder / name
        folder.mkdir(parents=True)
        return folder

    def keep_open[T](self, context: AbstractContextManager[T]) -> T:
        """Enter a context that stays open until the scenario ends.

        Args:
            context: The context to enter.

        Returns:
            What the context gives.
        """
        return self._stack.enter_context(context)

    # The three kinds of step -------------------------------------------------------------

    def given(self, step: Step) -> None:
        """Arrange the state of a Given step.

        Args:
            step: The step.
        """
        self._only_built_flows(step)
        self._dispatch(self._GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out a When step through the service layer.

        Args:
            step: The step.
        """
        self._only_built_flows(step)
        self._dispatch(self._WHEN, step)

    def then(self, step: Step) -> bool:
        """Tell whether a Then step holds, reading only.

        Args:
            step: The step.

        Returns:
            Whether it holds.
        """
        self._only_built_flows(step)
        return self._dispatch(self._THEN, step)

    def snapshot(self) -> bytes:
        """Digest the current episode's files, outboxes and store."""
        return self.world.digest() if self._episodes else b""

    # Episodes ----------------------------------------------------------------------------

    def _episode(
        self, start: dt.datetime, *names: str, store: HalfWritingStore | None = None
    ) -> None:
        self._episodes += 1
        self.world = self._stack.enter_context(
            world_in(self._folder / f"episode-{self._episodes}", store, start=start)
        )
        self.computers = {name: self.world.computer(name) for name in names}
        self.timers = {name: ExchangeTimer(self.world.clock) for name in names}

    def _tick(self, name: str) -> None:
        # The core's clock asks the timer about once a minute and runs the exchange that is due.
        if self.timers[name].take():
            self.computers[name].synchronise(SynchronisationTrigger.CLOCK)

    def _advance_to(self, instant: dt.datetime) -> None:
        # The clock and the notaries' counter move together, as time does.
        self.world.advance((instant - self.world.clock.current).total_seconds() / 60)

    def _only_built_flows(self, step: Step) -> None:
        if step.flow not in _FLOWS:
            waits = _FLOWS_WAITING.get(step.flow, "a binding of its steps")
            pytest.skip(f"pending: UC-10 flow {step.flow} waits for {waits}")

    def _dispatch(
        self, table: Mapping[str, Callable[["Uc10World", Step], bool]], step: Step
    ) -> bool:
        handler = table.get(step.text)
        if handler is None:
            pytest.fail(f"the binding of UC-10 has no handler for the step «{step.text}»")
        return handler(self, step)

    # V1: PACHA synchronises by itself ------------------------------------------------------

    def _iker_labels_all_morning(self, _step: Step) -> bool:
        self._episode(_at(9, 30), "iker")
        return True

    def _iker_last_sent_at_955(self, _step: Step) -> bool:
        iker = self.computers["iker"]
        self._advance_to(_at(9, 55))
        iker.append()
        iker.synchronise(SynchronisationTrigger.REQUEST)
        return True

    def _the_clock_reaches_ten_oclock_to_ten_ten(self, _step: Step) -> bool:
        iker = self.computers["iker"]
        for tick in (_at(10, 0), _at(10, 5), _at(10, 10)):
            self._advance_to(tick - dt.timedelta(minutes=2))
            iker.append()
            self._advance_to(tick)
            self._tick("iker")
        return True

    def _iker_receives_at_each_tick(self, _step: Step) -> bool:
        rows = [row for row in self._log(self.computers["iker"]) if row.trigger == "Clock"]
        return [row.started for row in rows] == [_at(10, 0), _at(10, 5), _at(10, 10)] and all(
            row.outcome == "completed" for row in rows
        )

    def _iker_sends_at_ten_ten_in_one_file(self, _step: Step) -> bool:
        log = self._log(self.computers["iker"])
        ticks = [row for row in log if row.trigger == "Clock"]
        sends = [row for row in ticks if row.files > 0]
        first_send = next(row for row in log if row.trigger == "Request")
        return (
            [row.files for row in ticks] == [0, 0, 1]
            and len(sends) == 1
            and sends[0].started == _at(10, 10)
            and sends[0].started - first_send.started == dt.timedelta(minutes=15)
            and sends[0].records == 3
        )

    def _greta_cancels_a_batch_at_ten_three(self, _step: Step) -> bool:
        self._episode(_at(10, 0), "greta", "iker")
        greta = self.computers["greta"]
        self._tick("iker")
        self.world.advance(3)
        greta.append(record_type="BatchCancellation")
        greta.synchronise(SynchronisationTrigger.URGENT_ACT)
        self.world.advance(2)
        self._tick("iker")
        self.sent_ids = {arrival.record.identifier for arrival in greta.arrived()}
        return True

    def _the_cancellation_goes_up_at_once(self, _step: Step) -> bool:
        greta = self.computers["greta"]
        row = next(row for row in self._log(greta) if row.trigger == "UrgentAct")
        files = self._store_files()
        return (
            row.started == _at(10, 3)
            and row.files == 1
            and len(files) == 1
            and {arrival.key.stamp for arrival in greta.arrived()} == {_at(10, 3)}
        )

    def _every_other_computer_receives_it_within_five_minutes(self, _step: Step) -> bool:
        iker = self.computers["iker"]
        arrived = {arrival.record.identifier for arrival in iker.arrived()}
        received = [row for row in self._log(iker) if row.received > 0]
        return arrived == self.sent_ids and received[0].started == _at(10, 5)

    def _nadias_forged_file_reaches_iker_at_ten_five(self, _step: Step) -> bool:
        self._episode(_at(10, 0), "nadia", "iker")
        nadia, iker = self.computers["nadia"], self.computers["iker"]
        greta = self.world.computer("greta", notices=self.greta_hears)
        make_coordinator(greta.own, PERSON)
        nadia.append(2)
        nadia.synchronise(SynchronisationTrigger.REQUEST)
        store = self._store()
        ((path, content),) = store.files.items()
        signature = last_line_of(content).signature.encode()
        store.files[path] = content.replace(signature, b"0" * len(signature))
        self.world.advance(5)
        for computer in (iker, greta):
            computer.synchronise(SynchronisationTrigger.CLOCK)
        self.forged_path = path
        return True

    def _iker_applies_nothing_and_marks_the_file_rejected(self, _step: Step) -> bool:
        iker = self.computers["iker"]
        rejected = iker.store.files_in(FileState.REJECTED)
        return (
            len(rejected) == 1
            and bool(rejected[0].reason)
            and iker.arrived() == []
            and self.forged_path in self._store().files
        )

    def _the_coordinators_are_told_which_computer_the_file_names(self, _step: Step) -> bool:
        ((kind, text),) = self.greta_hears.listed()
        return kind is NoticeKind.RECORD_FILE_REJECTED and self.computers["nadia"].key in str(text)

    def _the_ridge_trust_store_gives_no_time(self, _step: Step) -> bool:
        self._episode(_at(10, 20))
        servers = [FakeServerTime(_RIDGE_TIME) for _ in range(3)]
        stopwatch = FakeStopwatch()
        # A network drive's replies carry no time, so the three servers are the only outside
        # sources, and the computer's clock enters only to measure its error (D-371).
        sources = TimeSources(tuple(servers))
        clock = StoreClock(sources, stopwatch, FakeComputerClock(_RIDGE_TIME), FakeClockErrors())
        petra = self.world.computer("ridge-petra", clock=clock)
        self.ridge = (petra, servers)
        return True

    def _petras_computer_synchronises_by_itself(self, _step: Step) -> bool:
        assert self.ridge is not None  # nosec B101 # The Given above sets it.
        petra, _ = self.ridge
        assert ExchangeTimer(self.world.clock).take()  # nosec B101 # A new timer owes one.
        petra.synchronise(SynchronisationTrigger.CLOCK)
        return True

    def _the_time_comes_from_three_time_servers(self, _step: Step) -> bool:
        assert self.ridge is not None  # nosec B101 # The Given above sets it.
        petra, servers = self.ridge
        row = next(row for row in self._log(petra) if row.trigger == "Clock")
        return len(servers) == 3 and row.started == _RIDGE_TIME

    # V3: the records now, the media later ------------------------------------------------

    def _greta_works_on_a_slow_connection(self, _step: Step) -> bool:
        self._episode(_at(9, 30), "greta", "iker")
        return True

    def _the_outbox_holds_answers_and_imports(self, _step: Step) -> bool:
        greta = self.computers["greta"]
        greta.append(2)
        greta.append(1, record_type="CardImport")
        return True

    def _greta_asks_for_the_records_only(self, _step: Step) -> bool:
        self.computers["greta"].synchronise(
            SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )
        self.world.advance()
        self.computers["iker"].synchronise(SynchronisationTrigger.REQUEST)
        return True

    def _the_answers_and_the_import_records_go_up(self, _step: Step) -> bool:
        greta, iker = self.computers["greta"], self.computers["iker"]
        types = sorted(arrival.record.type for arrival in iker.arrived())
        return (
            types == ["Answer", "Answer", "CardImport"]
            and greta.outbox.records_for(SHARED) == []
            and len(self._store_files()) == 1
        )

    def _the_photos_wait_and_are_listed(self, step: Step) -> bool:
        return _pending(step, _WAITING_MEDIA_TASKS)

    def _no_computer_reports_the_photos_missing(self, step: Step) -> bool:
        return _pending(step, _MISSING_MEDIA_TASK)

    def _the_card_also_holds_videos(self, step: Step) -> bool:
        return _pending(step, _MEDIA_RECORD_TASK)

    def _the_media_record_waits_for_the_last_video(self, step: Step) -> bool:
        return _pending(step, _MEDIA_RECORD_TASK)

    def _the_coordinators_are_told(self, step: Step) -> bool:
        # Flows of two bindings share the step's text, so the flow names the binding.
        if step.flow == "E17":
            shared = uc_10_blanking.E17_THEN
        else:
            shared = uc_10_refusals.SHARED_THEN if step.flow in REFUSAL_FLOWS else uc_10_store.THEN
        return shared[step.text](self, step)

    def _greta_removes_olgas_expert_role(self, step: Step) -> bool:
        # E19 sets Olga's clock back after the removal, and E16 tampers with her file.
        shared = uc_10_clock.GIVEN if step.flow in CLOCK_FLOWS else uc_10_tamper.GIVEN
        return shared[step.text](self, step)

    def _greta_is_told(self, step: Step) -> bool:
        # E25 tells Greta of a bundle, and the flows of tampering of a file.
        shared = uc_10_bundles.THEN if step.flow in BUNDLE_FLOWS else uc_10_tamper.THEN
        return shared[step.text](self, step)

    # Reading helpers -------------------------------------------------------------------

    def _store(self) -> HalfWritingStore:
        return self.world.store

    def _store_files(self) -> list[str]:
        return sorted(self._store().files)

    @staticmethod
    def _log(computer: Computer) -> list["_LogRow"]:
        rows = computer.own.connection.execute(
            "SELECT started_at, trigger, sent_files, sent_records, received_records, outcome"
            " FROM exchange_log ORDER BY started_at"
        ).fetchall()
        return [
            _LogRow(dt.datetime.fromisoformat(str(a)), str(b), int(c), int(d), int(e), str(f))
            for a, b, c, d, e, f in rows
        ]

    _GIVEN: Final[Mapping[str, Callable[["Uc10World", Step], bool]]] = {
        "Iker, an annotator, labels sequences all morning": _iker_labels_all_morning,
        "Iker's computer last sent at 9:55": _iker_last_sent_at_955,
        "the Ridge Trust's store is a network drive, whose replies carry no time": (
            _the_ridge_trust_store_gives_no_time
        ),
        "Greta, a coordinator, works at a field station on a slow connection": (
            _greta_works_on_a_slow_connection
        ),
        "Greta's outbox holds her answers and the import records of card CAM03_R2, whose "
        "2,412 photos are not yet in the store": _the_outbox_holds_answers_and_imports,
        **uc_10_update.GIVEN,
        **uc_10_store.GIVEN,
        **uc_10_erasure.GIVEN,
        **uc_10_bundles.GIVEN,
        **uc_10_blanking.GIVEN,
        **uc_10_access.GIVEN,
        **uc_10_status.GIVEN,
        **uc_10_refusals.GIVEN,
        **uc_10_coordinators.GIVEN,
        **uc_10_new_keys.GIVEN,
        **uc_10_failures.GIVEN,
        **uc_10_first.GIVEN,
        **uc_10_tamper.GIVEN,
        **uc_10_witness.GIVEN,
        "at 10:00 Greta, a coordinator, removes Olga's expert role": (
            _greta_removes_olgas_expert_role
        ),
    }
    _WHEN: Final[Mapping[str, Callable[["Uc10World", Step], bool]]] = {
        "the clock reaches 10:00, 10:05 and 10:10": _the_clock_reaches_ten_oclock_to_ten_ten,
        "at 10:03 Greta, a coordinator, cancels a batch": _greta_cancels_a_batch_at_ten_three,
        "at 10:05 Iker's computer receives a file of Nadia's that fails its signature": (
            _nadias_forged_file_reaches_iker_at_ten_five
        ),
        "Petra's computer, a member of the Ridge Trust, synchronises by itself": (
            _petras_computer_synchronises_by_itself
        ),
        "Greta asks to synchronise the records only": _greta_asks_for_the_records_only,
        "the card also holds videos": _the_card_also_holds_videos,
        **uc_10_update.WHEN,
        **uc_10_store.WHEN,
        **uc_10_erasure.WHEN,
        **uc_10_bundles.WHEN,
        **uc_10_blanking.WHEN,
        **uc_10_access.WHEN,
        **uc_10_status.WHEN,
        **uc_10_refusals.WHEN,
        **uc_10_coordinators.WHEN,
        **uc_10_new_keys.WHEN,
        **uc_10_failures.WHEN,
        **uc_10_first.WHEN,
        **uc_10_tamper.WHEN,
        **uc_10_witness.WHEN,
        **uc_10_clock.WHEN,
    }
    _THEN: Final[Mapping[str, Callable[["Uc10World", Step], bool]]] = {
        "Iker's computer receives at 10:00, at 10:05 and at 10:10": _iker_receives_at_each_tick,
        "Iker's computer sends his new answers at 10:10, fifteen minutes after its last send, "
        "in one file": _iker_sends_at_ten_ten_in_one_file,
        "the cancellation goes up at once": _the_cancellation_goes_up_at_once,
        "every other computer receives it at its next exchange, within five minutes": (
            _every_other_computer_receives_it_within_five_minutes
        ),
        "Iker's computer applies nothing from that file, which stays in the folder, marked "
        "rejected with the reason": _iker_applies_nothing_and_marks_the_file_rejected,
        "PACHA tells the coordinators which computer the file names": (
            _the_coordinators_are_told_which_computer_the_file_names
        ),
        "PACHA takes its time from the three time servers": _the_time_comes_from_three_time_servers,
        "her answers and the import records of CAM03_R2 go up at once": (
            _the_answers_and_the_import_records_go_up
        ),
        "the card's photos wait, and PACHA lists them as still waiting": (
            _the_photos_wait_and_are_listed
        ),
        "no computer reports the photos missing until Greta's computer records that all 2,412 "
        "photos are in the store": _no_computer_reports_the_photos_missing,
        "Greta's computer records that the card's media are in the store only once its last "
        "video has reached the store too": _the_media_record_waits_for_the_last_video,
        **uc_10_update.THEN,
        **uc_10_store.THEN,
        **uc_10_erasure.THEN,
        **uc_10_bundles.THEN,
        **uc_10_blanking.THEN,
        **uc_10_blanking.E17_THEN,
        **uc_10_access.THEN,
        **uc_10_status.THEN,
        **uc_10_refusals.THEN,
        **uc_10_coordinators.THEN,
        **uc_10_new_keys.THEN,
        **uc_10_failures.THEN,
        **uc_10_first.THEN,
        **uc_10_tamper.THEN,
        **uc_10_witness.THEN,
        **uc_10_clock.THEN,
        "PACHA tells the coordinators": _the_coordinators_are_told,
        "PACHA tells Greta": _greta_is_told,
    }


def _pending(step: Step, tasks: str) -> NoReturn:
    pytest.skip(f"pending: the step «{step.text}» of UC-10 {step.flow} waits for {tasks}")


@contextmanager
def open_world(folder: Path) -> Iterator[Uc10World]:
    """Open a world for the scenarios of UC-10 in the folder, and close its files at the end.

    Args:
        folder: The scenario's own folder.

    Yields:
        The world.
    """
    world = Uc10World(folder)
    try:
        yield world
    finally:
        world.close()
