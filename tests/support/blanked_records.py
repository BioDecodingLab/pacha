"""The parts that let the computers of the exchange world blank a protected station's records.

Each computer runs the real Field register over its own file beside its exchange, so a sighting
protects the station there, and the blanking reads that protection through ``StationView`` (UC-10
V8, D-998). ``FieldWorld`` gives the computers one field, whose answers a coordinator restricts
and blanks, and ``FieldModule`` learns who reads the field from the records that arrive. The
computers of ``member_in`` send messages and erase them. ``texts_in`` and ``held_texts`` say where a
text still lies.
"""

import datetime as dt
import itertools
import shutil
import uuid
from collections.abc import Collection, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, TypedDict, Unpack

import pytest

from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.field_register.records import FOR_COORDINATORS, at_protected_position
from pacha.field_register.subscriber import FieldRegisterSubscriber
from pacha.field_register.tables import open_own_file
from pacha.local_api.media_parts import record_files
from pacha.shared_kernel.bus import ArrivedRecords, Subscriber
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind, RefusedActReason, Role
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    ObservationFieldId,
    PersonId,
    RecordId,
    StationId,
)
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import FieldView, OwnerFile, StationView
from pacha.synchronisation.act_check import ActRefusal, ArrivedAct
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.blanked_lines import blank_records
from pacha.synchronisation.blankings import StationTexts
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import UNJUDGED, FileState
from pacha.synchronisation.ports import CloudStoreUnreachableError, StoreChanges
from pacha.synchronisation.records import MISPLACED_COPY_REMOVAL, STATION
from pacha.synchronisation.witnesses import CoordinatorRoles
from tests.support.exchange_world import (
    PERSON,
    SHARED,
    Computer,
    EveryActCounts,
    RoomWatchParts,
    World,
    back_up,
)
from tests.support.field_register_reactions import Placed, Scene, medium, sighting
from tests.support.moved_answers import FOLDERS, FieldMoves, FieldRows, KindPlan
from tests.support.store_room import grant_role

_SEQUENCE: Final = 7
FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-0000-7000-8000-00000000000f"))
"""The one field of ``FieldWorld``."""
OPEN_FIELD: Final = ObservationFieldId(uuid.UUID(int=0x0FE1D))
"""Another field, which every member may read, so a message on it goes to the shared folder."""
SHARED_WITH_ALL: Final = FOLDERS[FolderKind.SHARED_FOLDER]
"""The folder that every member reads, in which the open field files its answers."""
GRETA: Final = PersonId(uuid.UUID(int=77))
"""The coordinator whose acts blank the records of the other computers."""
_ALWAYS: Final = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)


@dataclass(frozen=True)
class RolesHere(CoordinatorRoles):
    """Who is a coordinator, as one computer of the world knows it.

    Attributes:
        member: Whether this computer's person is one, at every instant of the test.
        began: When the role of each other coordinator began; the test may write a later instant.
        ended: When the role of a coordinator ended, for each whose role did.
    """

    member: bool = False
    began: dict[PersonId, dt.datetime] = field(default_factory=lambda: {GRETA: _ALWAYS})
    ended: dict[PersonId, dt.datetime] = field(default_factory=dict)

    def is_coordinator(self, person: PersonId, at: dt.datetime) -> bool:
        """Tell whether a person held the role at an instant."""
        if person == PERSON:
            return self.member
        began, ended = self.began.get(person), self.ended.get(person)
        return began is not None and began <= at and (ended is None or at < ended)

    def was_coordinator(self, person: PersonId, by: dt.datetime) -> bool:
        """Tell whether a person held the role at an instant or earlier."""
        if person == PERSON:
            return self.member
        began = self.began.get(person)
        return began is not None and began <= by


@dataclass(frozen=True)
class StationWorld:
    """One station whose position went up at about 1 km, and the computers that read it.

    Attributes:
        world: The computers and their store.
        scene: The Field register that placed the station's deployment.
        station: The station.
    """

    world: World
    scene: Scene
    station: StationId

    @classmethod
    @contextmanager
    def open(cls, world: World) -> Iterator["StationWorld"]:
        """Place a deployment at one station, in a register beside the world's computers."""
        with Scene.open(world.root / "register") as scene:
            made = scene.world.outbox.waiting.made
            (first,) = [
                record.body["station"]
                for record in made
                if record.type == "Deployment" and record.body["id"] == str(scene.first)
            ]
            yield cls(world, scene, StationId(uuid.UUID(str(first))))

    def computer(
        self, name: str, *, coordinator: bool = False, room: RoomWatchParts | None = None
    ) -> Computer:
        """Add a computer with a Field register of its own, which may watch the store's room."""
        computer = self.world.computer(
            name,
            kinds={SHARED.folder: FolderKind.SHARED_FOLDER},
            coordinators=RolesHere(coordinator),
            blanks=True,
            room=room,
            stations=StationTexts(
                StationView(OwnerFile.of(self.world.root / name, Module.FIELD_REGISTER)),
                at_protected_position,
            ),
        )
        rows = self.world.stack.enter_context(open_own_file(computer.folder))
        computer.bus.subscribe(FieldRegisterSubscriber(rows).subscriber)
        return computer

    def placed(self) -> list[Record]:
        """Give the shared records of the station's deployment, a photo in a sequence and the rule.

        The version of the rule marks the species that ``sighting`` names, and each computer counts
        it from its arrival, so the records travel before the sighting (D-698, D-949).
        """
        made = self.scene.world.outbox.waiting.made
        shared = [record for record in made if not record.type.endswith(FOR_COORDINATORS)]
        where = Placed(self.scene.first, sequence=_SEQUENCE)
        photo = medium(self.scene.world, 1, where, 1)
        return [*shared, *self.scene.marks, photo]

    def fine_position(self) -> str:
        """Give the station's position at about 1 km, as its first record holds it."""
        (body,) = [
            record.body
            for record in self.placed()
            if record.type == STATION and record.body["id"] == str(self.station)
        ]
        return str(body["generalised_position"])

    def sighting(self, minute: int = 2) -> Record:
        """Make the answer that names a sensitive species on the station's sequence."""
        return sighting(self.scene.world, _SEQUENCE, minute)

    def position_on(self, computer: Computer) -> tuple[str, bool]:
        """Read the station's shared position and whether it is protected, on one computer."""
        rows = OwnerFile.of(computer.folder, Module.FIELD_REGISTER).rows(
            "SELECT generalised_position, protected_since IS NOT NULL FROM station WHERE id = ?",
            (str(self.station),),
        )
        ((position, protected),) = rows
        return str(position), bool(protected)


class FieldWorld:
    """Computers over one field that every member reads until a coordinator restricts it."""

    def __init__(self, world: World) -> None:
        """Open the field to every member.

        Args:
            world: The computers and their store.
        """
        self.world = world
        self.rows = FieldRows(
            {FIELD: FieldReaders.EVERY_MEMBER, OPEN_FIELD: FieldReaders.EVERY_MEMBER}
        )
        self.roles = RolesHere()
        # The field began with version 1, and each change takes the next number (UC-43).
        self._numbers = itertools.count(2)

    def computer(
        self,
        name: str,
        *,
        coordinator: bool = False,
        rows: FieldRows | None = None,
        room: RoomWatchParts | None = None,
        reads: tuple[FolderKind, ...] | None = None,
    ) -> Computer:
        """Add a computer that files, copies and blanks the field's answers by its readers.

        Args:
            name: The computer's name.
            coordinator: Whether its person is a coordinator.
            rows: The computer's own view of the field; None gives it the view that ``restrict``
                changes on every computer at once.
            room: The room reading that its exchange watches; None sends every record.
            reads: The folders that it reads and writes, the shared one first. None gives it the
                shared folder, and the coordinators' folder when its person is a coordinator.
        """
        kinds = reads or (
            FolderKind.SHARED_FOLDER,
            *([FolderKind.COORDINATORS_FOLDER] if coordinator else []),
        )
        return self.world.computer(
            name,
            reacts=True,
            plan=KindPlan(kinds),
            kinds={FOLDERS[kind].folder: kind for kind in kinds},
            moves=FieldMoves(self.rows if rows is None else rows),
            coordinators=RolesHere(coordinator, self.roles.began, self.roles.ended),
            blanks=True,
            room=room,
            author=GRETA if coordinator else PERSON,
        )

    def answer(self, computer: Computer, value: str, earlier: Record | None = None) -> Record:
        """Save an answer to the field, or a later version of one, and give its record."""
        made = computer.record("Answer", field=str(FIELD), value=value)
        if earlier is not None:
            made = made.model_copy(update={"superseded_record": earlier.identifier})
        save(computer, made)
        return made

    def blanking(self, computer: Computer, answer: Record) -> Record:
        """Make the record that blanks an answer, as ``restrict_observation_field`` writes it.

        The record supersedes the answer's first record, so its own act names it.
        """
        named = {"field": str(FIELD), "answer": str(answer.identifier)}
        made = computer.record("Answer", **named, blanked=True)
        return made.model_copy(update={"superseded_record": answer.identifier})

    def restrict(self, computer: Computer, *acts: Record) -> None:
        """Save a restriction to the coordinators with the blankings of the earlier answers."""
        self._change(computer, FieldReaders.COORDINATORS_ONLY, *acts)

    def lift(self, computer: Computer) -> None:
        """Open the field to every member again."""
        self._change(computer, FieldReaders.EVERY_MEMBER)

    def version(
        self, computer: Computer, readers: FieldReaders, of: ObservationFieldId = FIELD
    ) -> Record:
        """Make the next version of a field, which gives it these readers."""
        return computer.record(
            "ObservationField", field=str(of), version=next(self._numbers), readers=readers.value
        )

    def _change(self, computer: Computer, readers: FieldReaders, *acts: Record) -> None:
        change = self.version(computer, readers)
        computer.outbox.append(change, *acts)
        self.rows.readers[FIELD] = readers
        computer.bus.hand_on_waiting([change, *acts])


@dataclass
class HeardFieldRows(FieldRows):
    """The rows of a module that judges a field's version only once the bus hands it over.

    Attributes:
        judged: The arrived versions that the module heard.
        view: How far the module's file says that it got, or None before ``FieldModule.join``.
    """

    judged: set[RecordId] = field(default_factory=set)
    view: FieldView | None = None

    def version_counts(self, version: RecordId) -> bool:
        """Tell whether the module heard a version and the test did not refuse it."""
        return version in self.judged and super().version_counts(version)

    def has_reached(self, arrival: ArrivalKey, history: ArrivedRecords) -> bool:
        """Tell whether the module handled the records up to an arrival, by its own checkpoint."""
        return self.view is not None and self.view.has_reached(arrival, history)


@dataclass(frozen=True)
class FieldModule:
    """A module that learns who reads the field from the records that the bus hands to it.

    Attributes:
        rows: The computer's own view of the field, which the module writes.
        heard: The types of the records that the bus handed over, in order.
        versions: The field and the readers of each version that the module keeps, the last one
            handed over at the end.
    """

    rows: HeardFieldRows = field(
        default_factory=lambda: HeardFieldRows(
            {FIELD: FieldReaders.EVERY_MEMBER, OPEN_FIELD: FieldReaders.EVERY_MEMBER}
        ),
    )
    heard: list[str] = field(default_factory=list)
    versions: dict[RecordId, tuple[ObservationFieldId, FieldReaders]] = field(default_factory=dict)

    def join(self, world: World, computer: Computer) -> None:
        """Subscribe the module to a computer's bus, over a file of its own."""
        file = world.stack.enter_context(open_annotation_file(computer.folder))
        self.rows.view = FieldView(OwnerFile.of(computer.folder, Module.ANNOTATION))
        handlers = {"ObservationField": self, "Answer": self}
        computer.bus.subscribe(Subscriber(Module.ANNOTATION, file, handlers, rebuilt={}))

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the record's type, and give a field the readers of the last version kept."""
        self.heard.append(record.type)
        if record.type != "ObservationField":
            return
        if arrival is not None:
            self.rows.judged.add(record.identifier)
        named = ObservationFieldId(uuid.UUID(str(record.body["field"])))
        # A deletion names no readers.
        readers = record.body.get("readers")
        self.versions.pop(record.identifier, None)
        lost = record.verdict is Verdict.NOT_COUNTED or record.identifier in self.rows.refused
        # Annotation keeps no row of a version whose readers it does not know.
        if readers in FieldReaders and not lost:
            self.versions[record.identifier] = (named, FieldReaders(str(readers)))
        given = [gives for changed, gives in self.versions.values() if changed == named]
        # A field that no version changes is open to every member.
        self.rows.readers[named] = given[-1] if given else FieldReaders.EVERY_MEMBER


def copy_record_of(computer: Computer, answer: Record) -> Record:
    """Make an answer copy on a computer, as ``AnswerMover`` makes it."""
    line = encode_record(answer)
    return computer.record(
        ANSWER_COPY,
        answer=str(answer.identifier),
        fingerprint=fingerprint_of(line),
        line=line.decode(),
        arrived_at=computer.clock.now().isoformat(),
    )


def save(computer: Computer, *records: Record) -> None:
    """Save records on a computer, as one act of its person."""
    computer.outbox.append(*records)
    computer.bus.hand_on_waiting(list(records))


def quoted(text: str) -> bytes:
    """Write a text as it stands inside a record line, its quotes escaped."""
    return text.replace('"', '\\"').encode()


def texts_in(world: World, text: str) -> list[str]:
    """List the paths of the store whose file still holds a text."""
    return sorted(path for path, data in world.store.files.items() if quoted(text) in data)


def held_texts(computer: Computer, text: str) -> int:
    """Count the kept files and the rows of arrived records that still hold a text."""
    held = computer.store.held
    files = [held.content_of(file.fingerprint) or b"" for file in computer.store.held_files()]
    rows = computer.own.connection.execute(
        "SELECT body FROM record UNION ALL SELECT body FROM reused_record"
    ).fetchall()
    bodies = [str(body).encode() for (body,) in rows]
    return sum(quoted(text) in data for data in [*files, *bodies])


def places_with(world: World, text: str, *computers: Computer) -> list[str]:
    """Name each place that still holds a text in a file or a list of the shared folder.

    A coordinator's computer may hold an answer in the coordinators' folder, which only the store's
    paths tell apart, so the kept files and rows of a computer are a question of their own.
    """
    left = [path for path in texts_in(world, text) if path.startswith("shared/")]
    for computer in computers:
        held_copies, held_copy_bytes = record_files(computer.folder)
        left += [
            f"the list of {computer.name}: {entry.name}"
            for entry in held_copies.held_copies(FolderKind.SHARED_FOLDER)
            if quoted(text) in held_copy_bytes.bytes_of(entry)
        ]
    return left


def counts_on(computer: Computer, record: Record) -> bool:
    """Tell whether a record counts on a computer with its whole body."""
    return any(
        item.record.identifier == record.identifier
        and item.record.verdict is Verdict.COUNTS
        and item.record.body == record.body
        for item in computer.arrived()
    )


def removals_on(computer: Computer) -> list[tuple[object, ...]]:
    """List the key, the number and the folder of each removal record that arrived."""
    return [
        tuple(item.record.body[name] for name in ("computer_key", "number", "found_in"))
        for item in computer.arrived()
        if item.record.type == MISPLACED_COPY_REMOVAL
    ]


@contextmanager
def silent_beyond(
    world: World, monkeypatch: pytest.MonkeyPatch, paths: Collection[str]
) -> Iterator[None]:
    """Let the store give only these files, and go silent when a computer reads another one."""
    read = world.store.read_file

    def read_some(path: str) -> bytes:
        if path not in paths:
            reason = "the store went silent"
            raise CloudStoreUnreachableError(reason)
        return read(path)

    with monkeypatch.context() as patch:
        patch.setattr(world.store, "read_file", read_some)
        yield


def blanked_lines(computer: Computer) -> int:
    """Count the record lines whose body left a computer."""
    (count,) = computer.own.connection.execute("SELECT COUNT(*) FROM blanked_record").fetchone()
    return int(count)


# Computers that send messages ---------------------------------------------------------------


class MemberParts(TypedDict, total=False):
    """The parts of a member's computer that a test may set, as ``World.computer`` names them."""

    register: bool
    signer: Ed25519Signer
    backup: Path
    plan: FolderPlan
    kinds: Mapping[str, FolderKind]
    coordinators: CoordinatorRoles
    named_holders: Mapping[ComputerKeyId, PersonId]
    changes: StoreChanges


def member_in(
    world: World, name: str, *, coordinator: bool = False, **parts: Unpack[MemberParts]
) -> Computer:
    """Add a computer that blanks messages; the acts of a coordinator's computer are Greta's."""
    parts.setdefault("kinds", {SHARED.folder: FolderKind.SHARED_FOLDER})
    parts.setdefault("coordinators", RolesHere(coordinator))
    computer = world.computer(
        name, blanks=True, bundles=True, author=GRETA if coordinator else PERSON, **parts
    )
    if coordinator:
        grant_role(computer.own, PERSON, Role.COORDINATOR)
    return computer


def exchange(world: World, *computers: Computer) -> None:
    """Run one exchange of each computer in turn, five minutes apart."""
    for computer in computers:
        world.advance()
        computer.synchronise()


def after_an_update(world: World, computer: Computer) -> Computer:
    """Start a computer whose update replaced the module's tables (S2 of D-1061).

    The kept bytes of the record files and the outbox stay, and the rows come from the store again.
    """
    folder = back_up(computer, world.root / f"{computer.name}-kept")
    own_file_path(folder, Module.SYNCHRONISATION).unlink()
    return member_in(world, f"{computer.name}-updated", signer=computer.signer, backup=folder)


def sent(world: World, sender: Computer, *texts: str) -> list[Record]:
    """Send one file with two answers and one message for each text, and give the messages."""
    messages = [sender.record("Message", field=str(OPEN_FIELD), text=text) for text in texts]
    save(sender, sender.record("Answer", value="Bebe"), *messages, sender.record("Answer", value=2))
    exchange(world, sender)
    return messages


def answers_on(computer: Computer) -> int:
    """Count the answers that arrived on a computer and count."""
    return sum(
        item.record.type == "Answer" and item.record.verdict is Verdict.COUNTS
        for item in computer.arrived()
    )


def files_in(computer: Computer, state: FileState) -> list[str]:
    """List the paths of a computer's files in one state."""
    return [file.path for file in computer.store.files_in(state)]


def blank_in_store(world: World, path: str, *messages: Record) -> None:
    """Take the text of messages out of the store's copy, as another computer does it."""
    gone = {message.identifier for message in messages}
    world.store.files[path] = blank_records(
        world.store.files[path], lambda record: record.identifier in gone
    )


def take_out(world: World, text: str) -> dict[str, bytes]:
    """Take the files that hold a text out of the store, and give them, so a test brings them."""
    return {path: world.store.files.pop(path) for path in texts_in(world, text)}


def erasure_of(coordinator: Computer, message: Record) -> Record:
    """Make a coordinator's erasure of a message's text."""
    return coordinator.record("MessageErasure", message=str(message.identifier))


@dataclass(frozen=True)
class RefusesSome(EveryActCounts):
    """Refuses the acts that a test names, as the arrival check refuses one of an ended role.

    Attributes:
        refused: The identifiers of the refused acts, which the test may add at any moment.
        types: The record types of which the check refuses every act.
    """

    refused: set[RecordId] = field(default_factory=set)
    types: frozenset[str] = frozenset()

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Give each act with a refusal when the test names it, and with None otherwise."""
        ended = ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, "its author's role ended")
        for act, _ in super().judge(earlier, arriving, holders):
            record = act.arrival.record
            named = record.identifier in self.refused or record.type in self.types
            yield act, ended if named else None


@dataclass(frozen=True)
class CountsAfterGrant(RefusesSome):
    """Refuses each erasure too until a ``RoleGrant`` came before it, as D-190 asks."""

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Give an erasure with a refusal while no ``RoleGrant`` is among the acts."""
        before, now = list(earlier), list(arriving)
        granted = any(act.arrival.record.type == "RoleGrant" for act in [*before, *now])
        for act, refusal in super().judge(before, now, holders):
            early = act.arrival.record.type == "MessageErasure" and not granted
            reason = ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, "its author holds no role")
            yield act, reason if early else refusal


def refuse_later(check: RefusesSome, act: Record, *computers: Computer) -> None:
    """Refuse an act that counted, as the judgement after a late file may (D-694)."""
    check.refused.add(act.identifier)
    for computer in computers:
        with computer.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ?, reason = ? WHERE id = ?",
                (Verdict.NOT_COUNTED.value, UNJUDGED, str(act.identifier)),
            )


def copy_of(folder: Path, into: Path) -> Path:
    """Copy a computer's data folder, as a backup made now does, and name the copy."""
    shutil.copytree(folder, into)
    return into
