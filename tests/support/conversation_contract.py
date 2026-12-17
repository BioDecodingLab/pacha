"""The contract bindings of the four operations of a conversation (UC-45).

The world is one sequence with one field, a coordinator, an expert and an annotator
(tests/support/conversation.py). Each exception clause breaks one condition of the contract and
leaves the others true, and each postcondition is read from the rows that the subscriber derived
from the act's records (tests/contracts/operations/contract.py).
"""

import datetime as dt
import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import MessageDraft
from pacha.shared_kernel.files import database_digest, to_column
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.conversation import ConversationScene

_MOMENT: Final = dt.timedelta(seconds=7)
_MICROSECONDS_A_SECOND: Final = 1_000_000
_REASON: Final = "a landowner's phone number"
_PRIVATE_TEXT: Final = "ask the landowner, ana@example.org knows"


@dataclass
class ConversationBinding:
    """Arranges and reads the clauses of write_message and the three other acts of a conversation.

    Attributes:
        scene: The sequence, its field and its people.
        operation: The operation that the binding serves.
        earlier: The messages that the arrangement wrote, which no postcondition is about.
    """

    scene: ConversationScene
    operation: str
    earlier: set[str] = field(default_factory=set)

    @classmethod
    def opener(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the open_world of one operation's binding."""

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(ConversationScene.open(world), operation)

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: an exception breaks one condition, a guard gives its answer.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        arranged = {
            "write_message": self._write,
            "erase_message_text": self._erase,
            "open_reply": self._reply,
            "open_field_messages": self._show,
        }[self.operation]
        return arranged(clause.identifier)

    def _write(self, found: str) -> Call:
        scene = self.scene
        reply_to = None
        if found == "Q8":
            reply_to = scene.write(scene.expert)
            self.earlier = {str(reply_to)}
        drafts: dict[str, Callable[[], MessageDraft]] = {
            "X1": lambda: scene.draft(addressed_to=scene.annotator),
            "X2": lambda: scene.draft(_PRIVATE_TEXT),
            "Q7": lambda: scene.draft(addressed_to=scene.expert),
            "Q8": lambda: scene.draft(reply_to=reply_to),
            "Q9": lambda: scene.draft(cites_medium=True),
            "Q10": lambda: scene.draft(moment=_MOMENT),
        }
        draft = drafts.get(found, scene.draft)()
        return Call(self.world.service, {"author": scene.coordinator, "draft": draft})

    def _erase(self, found: str) -> Call:
        del found  # No exception clause exists, and every postcondition reads the same erasure.
        scene = self.scene
        message = scene.write(scene.expert)
        return Call(
            self.world.service,
            {"coordinator": scene.coordinator, "message": message, "reason": _REASON},
        )

    def _reply(self, found: str) -> Call:
        del found  # No exception clause exists, and the one postcondition reads the opening.
        scene = self.scene
        scene.flag()
        scene.write(scene.coordinator)
        scene.become_final()
        return Call(self.world.service, {"annotator": scene.annotator, "sequence": scene.sequence})

    def _show(self, found: str) -> Call:
        del found  # No exception clause exists, and every postcondition reads the same choice.
        scene = self.scene
        return Call(
            self.world.service,
            {"coordinator": scene.coordinator, "sequence": scene.sequence, "field": scene.field},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:  # noqa: PLR0911  # pylint: disable=too-many-return-statements  # One branch per precondition.
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call, not yet made.

        Returns:
            True when it holds in the arranged state.
        """
        found = precondition.identifier
        people = self.world.people.readings
        arguments = call.arguments
        if found == "P1":
            return all(person in people for person in _people_of(arguments))
        if self.operation == "write_message":
            draft = arguments["draft"]
            assert isinstance(draft, MessageDraft)
            return self._draft_meets(found, draft)
        if self.operation == "erase_message_text":
            message = str(arguments["message"])
            if found == "P2":
                return bool(self.world.rows("SELECT 1 FROM message WHERE id = ?", message))
            if found == "P3":
                return "coordinator" in {
                    role.value for role in people[self.scene.coordinator].roles_in_force
                }
            return not self.world.rows("SELECT 1 FROM message_erasure WHERE message = ?", message)
        if self.operation == "open_reply":
            return (found == "P2" and self._sequence_exists()) or (
                found == "P3" and self._has_reply()
            )
        if found == "P2":
            return self._sequence_exists()
        if found == "P3":
            return bool(
                self.world.rows(
                    "SELECT 1 FROM field_of_a_sequence WHERE id = ?", str(self.scene.row)
                )
            )
        if found == "P4":
            shown = self.world.rows("SELECT state, shown_by FROM field_of_a_sequence")[0]
            return shown[0] != "Final" and str(self.scene.coordinator) not in json.loads(
                str(shown[1])
            )
        # P5: the screen warns her and asks her to confirm before it calls the command, and the
        # service keeps no trace of the warning.
        return found == "P5"

    def _draft_meets(self, found: str, draft: MessageDraft) -> bool:
        scene = self.scene
        if found == "P2":
            return (
                self._sequence_exists()
                and (draft.addressed_to is None or draft.addressed_to in self.world.people.readings)
                and (draft.reply_to is None or self._message_exists(str(draft.reply_to)))
            )
        if found == "P3":
            return draft.reply_to is None or bool(
                self.world.rows(
                    "SELECT 1 FROM message WHERE id = ? AND field_of_a_sequence = ?",
                    str(draft.reply_to),
                    str(scene.row),
                )
            )
        return (
            draft.reference is None
            or draft.reference.medium in self.world.media.orders[scene.sequence]
        )

    def _sequence_exists(self) -> bool:
        return bool(
            self.world.rows(
                "SELECT 1 FROM field_of_a_sequence WHERE sequence = ?", str(self.scene.sequence)
            )
        )

    def _message_exists(self, message: str) -> bool:
        return bool(self.world.rows("SELECT 1 FROM message WHERE id = ?", message))

    def _has_reply(self) -> bool:
        return bool(
            self.world.rows(
                "SELECT 1 FROM answer a JOIN observation o ON o.id = a.id"
                " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
                " WHERE a.flagged = 1 AND f.state = 'Final' AND EXISTS (SELECT 1 FROM message m"
                " WHERE m.field_of_a_sequence = f.id AND m.flagged_answer IS NULL)"
            )
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows after the call.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows show it.
        """
        assert result is None
        reads = {
            "write_message": self._message_holds,
            "erase_message_text": self._erasure_holds,
            "open_reply": self._opening_holds,
            "open_field_messages": self._shown_holds,
        }
        return reads[self.operation](clause.identifier, call)

    def _now(self) -> object:
        return to_column(self.world.clock.now())

    def _message_holds(self, found: str, call: Call) -> bool:
        scene = self.scene
        rows = self.world.rows(
            "SELECT id, field_of_a_sequence, author, written_at, author_role, text, addressed_to,"
            " replies_to, points_to, instant FROM message"
        )
        new = [row for row in rows if str(row[0]) not in self.earlier]
        if found == "Q1":
            return len(new) == 1
        if len(new) != 1:
            return False
        row = new[0]
        draft = call.arguments["draft"]
        assert isinstance(draft, MessageDraft)
        checks: dict[str, Callable[[], bool]] = {
            "Q2": lambda: row[1] == str(scene.row),
            "Q3": lambda: row[2] == str(scene.coordinator),
            "Q4": lambda: row[3] == self._now(),
            "Q5": lambda: row[4] == "coordinator",
            "Q6": lambda: row[5] == draft.text,
            "Q7": lambda: row[6] == str(scene.expert),
            "Q8": lambda: row[7] == str(draft.reply_to),
            "Q9": lambda: row[8] == str(scene.medium),
            "Q10": lambda: row[9] == _MOMENT // dt.timedelta(microseconds=1),
        }
        return checks[found]()

    def _erasure_holds(self, found: str, call: Call) -> bool:
        rows = self.world.rows("SELECT message, erased_by, erased_at, reason FROM message_erasure")
        if found == "Q1":
            return len(rows) == 1
        if len(rows) != 1:
            return False
        checks: dict[str, Callable[[], bool]] = {
            "Q2": lambda: rows[0][0] == str(call.arguments["message"]),
            "Q3": lambda: rows[0][1] == str(self.scene.coordinator),
            "Q4": lambda: rows[0][2] == self._now(),
            "Q5": lambda: rows[0][3] == _REASON,
        }
        return checks[found]()

    def _opening_holds(self, found: str, call: Call) -> bool:
        del call
        assert found == "Q1"
        rows = self.world.rows("SELECT reply_opened_at FROM answer WHERE flagged = 1")
        return bool(rows) and all(row[0] == self._now() for row in rows)

    def _shown_holds(self, found: str, call: Call) -> bool:
        del call
        shown = self.world.rows("SELECT shown_at, person FROM shown_field")
        if found == "Q1":
            return len(shown) == 1
        if len(shown) != 1:
            return False
        listed = self.world.rows("SELECT shown_by FROM field_of_a_sequence")[0][0]
        checks: dict[str, Callable[[], bool]] = {
            "Q2": lambda: json.loads(str(listed)) == [str(self.scene.coordinator)],
            "Q3": lambda: shown[0][0] == self._now(),
        }
        return checks[found]()

    def snapshot(self) -> bytes:
        """Digest the module's file, the outbox's records and what the fakes kept."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        digest.update(str(self.world.store.dropped).encode())
        digest.update(str(self.world.backups.noted).encode())
        return digest.digest()


def _people_of(arguments: object) -> list[object]:
    assert isinstance(arguments, dict)
    return [arguments[key] for key in ("author", "coordinator", "annotator") if key in arguments]
