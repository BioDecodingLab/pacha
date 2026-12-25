"""A stateful test: random histories leave every subscriber as one replay in arrival order.

The data tests of the test strategy ask that every subscriber handle a record twice without
effect and catch up from its checkpoint (C52 of D-1079, D-1091). Hypothesis draws histories of
records made here and on other computers, files sent with or without their stamps (D-597),
files that land late, twice or out of order, a record sent in two files, power cuts inside a
handler, and restarts, some under a later version whose handlers differ (C13 of D-1066). After
each step, the rows of every subscriber equal one replay of the arrived records in arrival
order under the current handlers, followed by the records that still wait (D-694). The status
keeper leaves what a waiting record that arrives not counted gave, so its rows equal that replay
only when the subscriber took the record back (D-370). A row that no handler writes survives
every replay, and so does the typed name of a member whom a record that counts gives. A member
whom no record gives has no row. Each catch-up hands each arrived record at most once, and only the
records after its checkpoint, unless a record landed before that checkpoint, a record made here
arrived not counted or the handlers changed. A record made here that arrived not counted comes
twice, before the clearing and in the replay.

The subscribers write real module files in a folder of the test's own.
"""

import shutil
import tempfile
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from pacha.shared_kernel.bus import (
    SUBSCRIBER_STATEMENTS,
    RecordBus,
    RecordHandler,
    Subscriber,
)
from pacha.shared_kernel.files import Module, OwnFile, Tables, own_file_path
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.bus import (
    MEMBER,
    MEMBER_REBUILT,
    MEMBER_STATEMENT,
    REBUILT,
    CutSwitch,
    History,
    Ledger,
    PowerCutError,
    StatusKeeper,
    UnrankedLedger,
    Waiting,
    add_member,
    arrival,
    keep,
    kept,
    ledger_tables,
    member_rows,
    replay,
    replayed_members,
)
from tests.support.clock import START
from tests.support.records import uuid7

# Two modules that react to different types; «Visit» reaches neither and still moves both
# checkpoints. A later version may hand each module other types, or the unranked ledger.
SUBSCRIBED: Final = {
    Module.ANNOTATION: frozenset({"Answer", "Flag"}),
    Module.MEDIA: frozenset({"Note"}),
}
KINDS: Final = ("Answer", "Flag", "Note", "Visit")
# A third module keeps the status that each type gives its own member, in rows whose name no record
# gives. Every second record also carries a note.
_MEMBER_OF: Final = {"Answer": MEMBER, "Note": "nuno"}
_MEMBER_TABLES: Final = Tables(
    module=Module.SYNCHRONISATION, statements=(MEMBER_STATEMENT, *SUBSCRIBER_STATEMENTS)
)
_AUTHOR: Final = PersonId(uuid7(1, 0, 1))
_MINUTES: Final = st.integers(min_value=0, max_value=30)
_KEPT: Final = "an exchange that no record gives"


@dataclass(frozen=True)
class _Version:
    """One version's reaction of a module: the types its ledger handles, ranked or not."""

    kinds: frozenset[str]
    ranked: bool = True


@dataclass
class _SentFile:
    """A record file in the cloud store, as this computer will see it."""

    records: list[Record]
    verdicts: list[Verdict]
    minute: int | None
    landed: bool = False


# pylint: disable-next=too-many-instance-attributes  # A history keeps each part of one computer.
class Histories(RuleBasedStateMachine):
    """Draws one history of records, files, cuts and restarts on one computer."""

    def __init__(self) -> None:
        """Open the module files in a new folder and catch up, as PACHA's start does."""
        super().__init__()
        self.folder = Path(tempfile.mkdtemp(prefix="pacha-bus-"))
        self.made = 0
        self.history = History()
        # This record gives the member whose name an act typed, in every history.
        self.history.land(arrival(self._record("Answer"), 0))
        self.waiting = Waiting(self.history)
        self.switch = CutSwitch()
        self.unsent: list[Record] = []
        self.files: list[_SentFile] = []
        self.lagging = False
        self.landed: set[ArrivalKey] = set()
        self.owns: dict[Module, OwnFile] = {}
        self.ledgers: dict[Module, Ledger] = {}
        self.subscribers: dict[Module, Subscriber] = {}
        self.versions = {module: _Version(kinds) for module, kinds in SUBSCRIBED.items()}
        self.bus = RecordBus(self.history, self.waiting)
        self._start(first=True)

    def _open(self, tables: Tables) -> OwnFile:
        connection = open_file(own_file_path(self.folder, tables.module))
        own = OwnFile.prepare(connection, tables)
        # The test checks the order of the handings, not their durability, so each commit
        # skips the wait for the disk, which keeps the many examples fast.
        connection.execute("PRAGMA synchronous = OFF")
        return own

    def _start(self, *, first: bool = False, changed: frozenset[Module] = frozenset()) -> None:
        self.bus = RecordBus(self.history, self.waiting)
        for module, version in self.versions.items():
            own = self._open(ledger_tables(module))
            if first:
                keep(own.connection, _KEPT)
            self.owns[module] = own
            ledger = Ledger(own.connection, self.switch)
            handler: RecordHandler = ledger if version.ranked else UnrankedLedger(ledger)
            self.ledgers[module] = ledger
            self.subscribers[module] = Subscriber(
                module, own, dict.fromkeys(version.kinds, handler), rebuilt=REBUILT
            )
            self.bus.subscribe(self.subscribers[module])
        self._keep_the_status(first=first)
        self._catch_up(frozenset(), changed)

    def _keep_the_status(self, *, first: bool) -> None:
        own = self._open(_MEMBER_TABLES)
        if first:
            add_member(own.connection)
        self.owns[_MEMBER_TABLES.module] = own
        keeper = StatusKeeper(own.connection, self.switch)
        self.bus.subscribe(
            Subscriber(
                _MEMBER_TABLES.module,
                own,
                dict.fromkeys(_MEMBER_OF, keeper),
                rebuilt=MEMBER_REBUILT,
            )
        )

    def _catch_up(
        self, landed: frozenset[ArrivalKey], changed: frozenset[Module] = frozenset()
    ) -> None:
        before = {
            module: (subscriber.checkpoint, len(self.ledgers[module].handings))
            for module, subscriber in self.subscribers.items()
        }
        # A cut undoes the clearing with the handing that failed, so the records that landed
        # since the last whole catch-up can still start the replay of this one.
        self.landed |= landed
        self._call(self.bus.catch_up, catches_up=True)
        for module, (checkpoint, done) in before.items():
            handings = Counter(key for _, key in self.ledgers[module].handings[done:] if key)
            refused = {key for key in self.landed if self._refused_here(key, module)}
            # The handler hears a record that it applied here in vain once before the clearing
            # and once in the replay, and every other record once (D-370).
            assert all(times <= (2 if key in refused else 1) for key, times in handings.items()), (
                module,
                handings,
            )
            # A record that landed before the checkpoint, a version whose handlers differ, or a
            # record that the module applied while it waited and that arrives not counted makes
            # the subscriber replay from the first record; otherwise it resumes after its
            # checkpoint (C52 of D-1079, D-370).
            replays = (
                module in changed
                or (checkpoint is not None and any(key <= checkpoint for key in self.landed))
                or bool(refused)
            )
            assert replays or checkpoint is None or all(key > checkpoint for key in handings), (
                module,
                handings,
            )
        if not self.lagging:
            self.landed.clear()

    def _refused_here(self, key: ArrivalKey, module: Module) -> bool:
        record = self.history.arrivals[key].record
        made_here = any(made.identifier == record.identifier for made in self.waiting.made)
        handled = record.type in self.versions[module].kinds
        return record.verdict is Verdict.NOT_COUNTED and made_here and handled

    def _call(self, act: Callable[[], None], *, catches_up: bool) -> None:
        try:
            act()
        except ExceptionGroup as group:
            _, others = group.split(PowerCutError)
            assert others is None, others
            self.lagging = True
        else:
            # Only a whole catch-up brings a subscriber back after a cut; a waiting record
            # handed on alone does not.
            self.lagging = self.lagging and not catches_up

    def _land(self, sent: _SentFile) -> None:
        known = set(self.history.arrivals)
        if sent.landed and sent.minute is not None:
            self.history.land(
                *(
                    arrival(record, sent.minute, verdict)
                    for record, verdict in zip(sent.records, sent.verdicts, strict=True)
                )
            )
        self._catch_up(frozenset(self.history.arrivals.keys() - known))

    def _record(self, kind: str) -> Record:
        self.made += 1
        return Record(
            identifier=uuid7(self.made, 0, self.made),
            type=kind,
            version=1,
            author=_AUTHOR,
            key=ComputerKeyId("cd" * 32),
            time=START,
            superseded_record=None,
            body={
                "number": self.made,
                "member": _MEMBER_OF.get(kind),
                "note": None if self.made % 2 else f"note {self.made}",
            },
        )

    @rule(kind=st.sampled_from(KINDS), here=st.booleans())
    def make_a_record(self, kind: str, here: bool) -> None:  # noqa: FBT001  # Hypothesis names it.
        """Make a record here, where it waits and goes to the bus, or on another computer."""
        record = self._record(kind)
        self.unsent.append(record)
        if here:
            self.waiting.made.append(record)
            self._call(lambda: self.bus.hand_on_waiting([record]), catches_up=False)

    @precondition(lambda self: self.unsent)
    @rule(data=st.data(), stamped=st.booleans(), minute=_MINUTES)
    def send_a_file(
        self,
        data: st.DataObject,
        stamped: bool,  # noqa: FBT001  # Hypothesis passes each drawn value by its name.
        minute: int,
    ) -> None:
        """Send some unsent records in one file, stamped or waiting for its stamp."""
        places = data.draw(
            st.lists(st.sampled_from(range(len(self.unsent))), min_size=1, unique=True)
        )
        records = [self.unsent[place] for place in sorted(places)]
        verdicts = data.draw(
            st.lists(st.sampled_from(Verdict), min_size=len(records), max_size=len(records))
        )
        self.unsent = [record for record in self.unsent if record not in records]
        self.files.append(_SentFile(records, verdicts, minute if stamped else None))

    @precondition(lambda self: self.files)
    @rule(data=st.data(), minute=_MINUTES)
    def send_a_record_again(self, data: st.DataObject, minute: int) -> None:
        """Send a record a second time, in a file with a stamp of its own (D-601)."""
        sent = data.draw(st.sampled_from(self.files))
        record = data.draw(st.sampled_from(sent.records))
        self.files.append(_SentFile([record], [Verdict.NOT_COUNTED], minute))

    @precondition(lambda self: self.files)
    @rule(data=st.data())
    def receive_a_file(self, data: st.DataObject) -> None:
        """Receive a file, once or again, in any order; its records arrive once it is stamped."""
        sent = data.draw(st.sampled_from(self.files))
        sent.landed = True
        self._land(sent)

    @precondition(lambda self: any(sent.minute is None for sent in self.files))
    @rule(data=st.data(), minute=_MINUTES)
    def stamp_a_waiting_file(self, data: st.DataObject, minute: int) -> None:
        """Give a waiting file its stamp, at any minute, as a notary that answers late does."""
        sent = data.draw(st.sampled_from([sent for sent in self.files if sent.minute is None]))
        sent.minute = minute
        self._land(sent)

    @rule(handings=st.integers(min_value=1, max_value=4))
    def cut_the_power_soon(self, handings: int) -> None:
        """Make a handler fail a few handings from now, as a power cut would."""
        self.switch.countdown = handings

    @rule()
    def restart(self) -> None:
        """Close every module file and start again, which catches up from each checkpoint."""
        for own in self.owns.values():
            own.connection.close()
        self._start()

    @rule(
        data=st.data(),
        kinds=st.none() | st.frozensets(st.sampled_from(KINDS)),
        ranked=st.booleans(),
    )
    def restart_under_other_handlers(
        self,
        data: st.DataObject,
        kinds: frozenset[str] | None,
        ranked: bool,  # noqa: FBT001  # Hypothesis passes each drawn value by its name.
    ) -> None:
        """Start a later version whose ledger in one module handles other types or keeps no rank.

        When Hypothesis draws None for the types, the module keeps them, so a version that only
        replaces the handler's class comes up as often as one that changes the types.
        """
        module = data.draw(st.sampled_from(sorted(self.versions)))
        later = _Version(self.versions[module].kinds if kinds is None else kinds, ranked)
        changed = frozenset({module}) if later != self.versions[module] else frozenset()
        self.versions[module] = later
        for own in self.owns.values():
            own.connection.close()
        self._start(changed=changed)

    @invariant()
    def every_subscriber_equals_one_replay(self) -> None:
        """Compare each ledger with one replay, unless a cut left a catch-up unfinished."""
        if self.lagging:
            return
        for module, version in self.versions.items():
            expected = replay(
                self.history.arrivals.values(),
                self.waiting.waiting(),
                version.kinds,
                ranked=version.ranked,
            )
            assert self.ledgers[module].rows() == expected
            assert self.subscribers[module].checkpoint == self.history.last()
        members = self.owns[_MEMBER_TABLES.module]
        assert member_rows(members.connection) == replayed_members(
            self.history.arrivals.values(), self.waiting.waiting(), frozenset(_MEMBER_OF)
        )

    @invariant()
    def no_replay_loses_a_row_that_no_handler_writes(self) -> None:
        """Find the kept row in each ledger's file, whatever replays and cuts came before."""
        for module in self.versions:
            assert kept(self.owns[module].connection) == {_KEPT}

    def teardown(self) -> None:
        """Close the module files and remove the folder."""
        for own in self.owns.values():
            own.connection.close()
        shutil.rmtree(self.folder, ignore_errors=True)


Histories.TestCase.settings = settings(stateful_step_count=30)
TestEverySubscriberEqualsOneReplay = Histories.TestCase
