"""Random histories of texts, acts and files sent again never give a taken text to a backup.

Four computers write messages and answers, and a computer may send any record of its own again in
a later file, with the same text or another one. Greta, a coordinator, erases messages, and she
restricts a field to the coordinators or opens it again. After each exchange, the list of that
computer holds no text that a counted act took. When all computers have exchanged a few more times,
no file for every member holds such a text, every other record still counts, and every answer counts
for the coordinators (UC-10 E17, the arbiter's ruling of 25 December 2026 under D-1114).
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import tempfile
import uuid
from collections.abc import Iterable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, precondition, rule

from pacha.local_api.media_parts import record_files
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict, decode_record
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.file_parts import record_lines_of
from tests.support.blanked_records import FIELD, FieldModule, FieldWorld, erasure_of
from tests.support.exchange_world import Computer, World, world_in

MEMBERS = ("iker", "nadia")
COORDINATORS = ("greta", "lena")
NAMES = (*MEMBERS, *COORDINATORS)
KINDS = st.sampled_from(["Message", "Answer"])
# The act on an answer waits for its copy, and the act on that copy for a stamp of its own, so a
# field that was opened and restricted again needs the most rounds.
HEALING_ROUNDS = 8


@dataclass
class Person:
    """One computer, what it knows of the field's readers and the records that it wrote."""

    computer: Computer
    module: FieldModule
    written: list[Record] = field(default_factory=list)


def _records_in(content: bytes) -> Iterator[Record]:
    return map(decode_record, record_lines_of(content))


class TakenTexts(RuleBasedStateMachine):
    """Writes, repeats, acts and exchanges in any order, then looks for the taken texts."""

    def __init__(self) -> None:
        """Open a world of two members and two coordinators in a folder of its own."""
        super().__init__()
        self._stack = ExitStack()
        folder = self._stack.enter_context(tempfile.TemporaryDirectory())
        self._world: World = self._stack.enter_context(world_in(Path(folder)))
        fields = FieldWorld(self._world)
        self._fields = fields
        self._people: dict[str, Person] = {}
        for name in NAMES:
            module = FieldModule()
            computer = fields.computer(name, coordinator=name in COORDINATORS, rows=module.rows)
            module.join(self._world, computer)
            self._people[name] = Person(computer, module)
        self._others: set[RecordId] = set()
        self._texts = 0

    def _text(self) -> str:
        self._texts += 1
        return f"text {self._texts}"

    @rule(name=st.sampled_from(NAMES), kind=KINDS)
    def write(self, name: str, kind: str) -> None:
        """A person writes a message or an answer, and the computer sends it at once."""
        person = self._people[name]
        body = (
            {"text": self._text()}
            if kind == "Message"
            else {"field": str(FIELD), "value": self._text()}
        )
        made = person.computer.record(kind, **body)
        person.written.append(made)
        person.computer.outbox.append(made)
        self.exchange(name)

    def _sent_by(self, name: str) -> list[Record]:
        """List the records that left a computer, since the outbox takes no record twice."""
        person = self._people[name]
        lines = person.computer.outbox.every_line()
        waiting = {decode_record(line).identifier for line in lines}
        return [record for record in person.written if record.identifier not in waiting]

    @precondition(lambda self: any(self._sent_by(name) for name in NAMES))
    @rule(data=st.data(), changed=st.booleans())
    def send_again(self, data: st.DataObject, *, changed: bool) -> None:
        """A computer sends one of its records again beside a new one (UC-10 E17.1, E17.2)."""
        name = data.draw(st.sampled_from([name for name in NAMES if self._sent_by(name)]))
        person = self._people[name]
        record = data.draw(st.sampled_from(self._sent_by(name)))
        if changed:
            text = "text" if record.type == "Message" else "value"
            record = record.model_copy(update={"body": {**record.body, text: self._text()}})
        other = person.computer.record("Message", text=self._text())
        self._others.add(other.identifier)
        person.computer.outbox.append(record, other)

    @rule(data=st.data())
    def erase(self, data: st.DataObject) -> None:
        """Greta's computer exchanges, and she erases the text of a message that it holds."""
        self.exchange("greta")
        greta = self._people["greta"].computer
        held = [
            item.record
            for item in greta.arrived()
            if item.record.type == "Message" and item.record.identifier not in self._others
        ]
        if held:
            greta.outbox.append(erasure_of(greta, data.draw(st.sampled_from(held))))

    @rule()
    def restrict_or_lift(self) -> None:
        """Greta opens the field, or restricts it with one act on each answer not yet named."""
        # Nobody signs two versions in one millisecond. The random bits of their identifiers would
        # then decide which one is the last.
        self._world.advance()
        greta = self._people["greta"]
        if greta.module.rows.readers[FIELD] is FieldReaders.COORDINATORS_ONLY:
            self._fields.lift(greta.computer)
            return
        made = [item.record for item in greta.computer.arrived() if item.record.type == "Answer"]
        named = {record.body.get("answer") for record in made if "blanked" in record.body}
        acts = [
            self._fields.blanking(greta.computer, record)
            for record in made
            if "blanked" not in record.body
            and record.verdict is Verdict.COUNTS
            and str(record.identifier) not in named
        ]
        self._fields.restrict(greta.computer, *acts)

    @rule(name=st.sampled_from(NAMES))
    def exchange(self, name: str) -> None:
        """A computer exchanges, and its list then holds no text that an act took."""
        self._world.advance()
        person = self._people[name]
        person.computer.synchronise()
        outcome = person.computer.store.last_outcome(person.computer.key)
        assert outcome is ExchangeOutcome.COMPLETED
        held_copies, held_copy_bytes = record_files(person.computer.folder)
        listed = (
            held_copy_bytes.bytes_of(entry)
            for entry in held_copies.held_copies(FolderKind.SHARED_FOLDER)
        )
        assert _whole(listed) & self._taken(person) == set(), f"{name}'s list holds a taken text"

    @staticmethod
    def _taken(person: Person) -> set[RecordId]:
        """Name the records whose text must not lie in a file for every member, on one computer."""
        counted = [
            item.record
            for item in person.computer.arrived()
            if item.record.verdict is Verdict.COUNTS
        ]
        taken = {
            str(record.body["message"]) for record in counted if record.type == "MessageErasure"
        }
        if person.module.rows.readers[FIELD] is FieldReaders.COORDINATORS_ONLY:
            taken |= {str(record.body["answer"]) for record in counted if "blanked" in record.body}
        return {RecordId(uuid.UUID(text)) for text in taken}

    def teardown(self) -> None:
        """Exchange until every act and copy arrived, then look at the store and at the votes."""
        try:
            for _ in range(HEALING_ROUNDS):
                for name in NAMES:
                    self.exchange(name)
            self._compare()
        finally:
            self._stack.close()

    def _compare(self) -> None:
        taken = self._taken(self._people["greta"])
        shared = [
            content
            for path, content in self._world.store.files.items()
            if path.startswith("shared/") and path.endswith(".jsonl")
        ]
        assert _whole(shared) & taken == set(), "the store holds a taken text"
        for name, person in self._people.items():
            counted = {
                item.record.identifier: item.record
                for item in person.computer.arrived()
                if item.record.verdict is Verdict.COUNTS
            }
            assert self._others <= counted.keys(), f"{name} lost a record beside a taken text"
            assert person.computer.store.missing_files() == []
            if name in COORDINATORS:
                answers = {
                    record.identifier
                    for writer in NAMES
                    for record in self._sent_by(writer)
                    if record.type == "Answer"
                }
                lost = {answer for answer in answers if not counted[answer].body}
                assert lost == set(), f"{name} lost the vote of an answer"


def _whole(contents: Iterable[bytes]) -> set[RecordId]:
    """Name the messages and answers whose text some files hold."""
    return {
        record.identifier
        for content in contents
        for record in _records_in(content)
        if record.type in {"Message", "Answer"} and record.body.keys() & {"text", "value"}
    }


TakenTexts.TestCase.settings = settings(max_examples=12, stateful_step_count=20, deadline=None)
TestTakenTexts = TakenTexts.TestCase
