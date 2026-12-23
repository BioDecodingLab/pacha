"""The contract bindings of the queries that read a conversation (UC-45).

The world is the scene of tests/support/conversation.py: one sequence, one field, a
coordinator, an expert and an annotator. A binding writes what a clause needs through the real
operations, so the rows come from records, and reads each result against what it wrote
(tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import hashlib
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from pacha.shared_kernel.dtos import (
    AddresseeNotice,
    ConversationView,
    FlaggedDoubt,
    MessageView,
    ReadingBarrier,
    ReadyReply,
)
from pacha.shared_kernel.enumerations import NotReadableBecause, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.conversation import STATION_CODE, ConversationScene

_FIRST_TEXT = "the trunk in photo 2 is a tapir's"
_SECOND_TEXT = "I see two guans in photo 2"
_FIELD_NAME = "an invented field"
_ADDRESSEE_NAME = "Iris"
_BARRED_NAME = "Ivan"


@dataclass
class ConversationQueryBinding:
    """Arranges and reads the clauses of the queries of a conversation.

    Attributes:
        scene: The sequence, its field and its people.
        operation: The operation that the binding serves.
        written: The texts that the arrangement wrote, which the result must show.
    """

    scene: ConversationScene
    operation: str
    written: list[str] = field(default_factory=list)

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
        """Arrange the clause: the exception breaks one condition, the others succeed.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        arranged: dict[str, Callable[[str], dict[str, object]]] = {
            "get_conversation": self._conversation,
            "get_message": self._message,
            "get_last_message": self._last_message,
            "get_reading_barrier": self._barrier,
            "get_addressee_notice": self._notice,
            "list_answered_doubts": self._answered,
            "list_unreplied_final_doubts": self._unreplied,
            "list_ready_replies": self._replies,
            "list_people_who_may_read": self._readers,
        }
        return Call(self.world.service, arranged[self.operation](clause.identifier))

    def _write(self, author: PersonId, text: str) -> None:
        # Messages of one instant would sort by their random identifiers, so time moves first.
        self.scene.world.clock.advance(dt.timedelta(minutes=1))
        self.scene.write(author, self.scene.draft(text))
        self.written.append(text)

    def _conversation(self, found: str) -> dict[str, object]:
        scene = self.scene
        if found != "X1":
            scene.answer(scene.expert)
        self._write(scene.coordinator, _FIRST_TEXT)
        count = scene.add_field()
        hidden = scene.draft(_SECOND_TEXT).model_copy(update={"field": count})
        scene.world.clock.advance(dt.timedelta(minutes=1))
        scene.write(scene.coordinator, hidden)
        return {"member": scene.expert, "sequence": scene.sequence}

    def _message(self, found: str) -> dict[str, object]:
        del found  # No exception clause exists, and the result reads the same message.
        scene = self.scene
        self._write(scene.coordinator, _FIRST_TEXT)
        return {"member": scene.coordinator, "message": scene.last_message()}

    def _last_message(self, found: str) -> dict[str, object]:
        del found  # No exception clause exists, and the result reads the later message.
        scene = self.scene
        self._write(scene.coordinator, _FIRST_TEXT)
        self._write(scene.coordinator, _SECOND_TEXT)
        return {"author": scene.coordinator, "sequence": scene.sequence}

    def _barrier(self, found: str) -> dict[str, object]:
        del found  # P5 holds in every state: an annotator who flagged nothing reads nothing.
        scene = self.scene
        scene.world.people.names[scene.annotator] = _BARRED_NAME
        return {
            "author": scene.coordinator,
            "person": scene.annotator,
            "sequence": scene.sequence,
            "field": scene.field,
        }

    def _notice(self, found: str) -> dict[str, object]:
        del found  # No exception clause exists; the expert has not answered the field.
        scene = self.scene
        scene.world.people.names[scene.expert] = _ADDRESSEE_NAME
        return {
            "author": scene.coordinator,
            "sequence": scene.sequence,
            "field": scene.field,
            "person": scene.expert,
        }

    def _answered(self, found: str) -> dict[str, object]:
        del found  # No exception clause exists, and the result reads the replied doubt.
        scene = self.scene
        scene.flag()
        self._write(scene.coordinator, _FIRST_TEXT)
        scene.become_final()
        return {"annotator": scene.annotator}

    def _unreplied(self, found: str) -> dict[str, object]:
        del found  # No exception clause exists, and the result reads the unreplied doubt.
        scene = self.scene
        scene.flag()
        scene.become_final()
        return {"annotator": scene.annotator}

    def _replies(self, found: str) -> dict[str, object]:
        del found  # The replies are a constant of the service.
        return {"author": self.scene.coordinator}

    def _readers(self, found: str) -> dict[str, object]:
        del found  # No exception clause exists, and the result reads who may read.
        scene = self.scene
        return {"author": scene.coordinator, "sequence": scene.sequence, "field": scene.field}

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call, not yet made.

        Returns:
            True when it holds in the arranged state.
        """
        identifier = precondition.identifier
        arguments = dict(call.arguments)
        if precondition.param in ("member", "author", "annotator", "person"):
            return arguments[str(precondition.param)] in self.world.people.readings
        if precondition.param == "sequence":
            return arguments["sequence"] in self.world.consult.descriptions
        if precondition.param == "message":
            return self._has_rows("SELECT 1 FROM message WHERE id = ?", arguments["message"])
        if precondition.param == "field":
            return self._has_rows(
                "SELECT 1 FROM field_of_a_sequence WHERE field = ?", arguments["field"]
            )
        return self._meets_state(identifier, arguments)

    def _meets_state(self, identifier: str, arguments: dict[str, object]) -> bool:
        # The preconditions on the state: she may read the message, she wrote one, the person
        # cannot read, and the annotator flagged an answer.
        if self.operation == "get_message":
            return self.world.people.readings[PersonId(self.scene.coordinator)].roles_in_force >= {
                Role.COORDINATOR
            }
        if self.operation == "get_last_message":
            return self._has_rows("SELECT 1 FROM message WHERE author = ?", arguments["author"])
        if self.operation == "get_reading_barrier":
            return arguments["person"] == self.scene.annotator and identifier == "P5"
        return self._has_rows(
            "SELECT 1 FROM answer WHERE classified_by = ? AND flagged = 1", arguments["annotator"]
        )

    def _has_rows(self, statement: str, value: object) -> bool:
        return bool(self.world.rows(statement, str(value)))

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the result follows the contract's definition.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result shows what the arrangement wrote.
        """
        assert clause.identifier == "R"
        reads: dict[str, Callable[[object], bool]] = {
            "get_conversation": self._conversation_shows,
            "get_message": self._message_shows,
            "get_last_message": self._last_message_shows,
            "get_reading_barrier": self._barrier_shows,
            "get_addressee_notice": self._notice_shows,
            "list_answered_doubts": self._doubt_shows,
            "list_unreplied_final_doubts": self._doubt_shows,
            "list_ready_replies": self._replies_show,
            "list_people_who_may_read": self._readers_show,
        }
        del call  # The arrangement knows what each result must show.
        return reads[self.operation](result)

    def _conversation_shows(self, result: object) -> bool:
        assert isinstance(result, ConversationView)
        return (
            result.sequence.station_code == STATION_CODE
            and result.sequence.locality_name is None
            and [each.text for each in result.messages] == self.written
            and [each.messages for each in result.hidden_message_counts] == [1]
        )

    def _view_of(self, view: MessageView, text: str) -> bool:
        return (
            view.text == text
            and view.field == _FIELD_NAME
            and view.author == str(self.scene.coordinator)
            and view.author_role is Role.COORDINATOR
            and view.waiting_to_be_sent
            and not view.addressed_to_me
            and not view.text_erased
        )

    def _message_shows(self, result: object) -> bool:
        assert isinstance(result, MessageView)
        return self._view_of(result, _FIRST_TEXT)

    def _last_message_shows(self, result: object) -> bool:
        assert isinstance(result, MessageView)
        return self._view_of(result, _SECOND_TEXT)

    def _barrier_shows(self, result: object) -> bool:
        assert isinstance(result, ReadingBarrier)
        return (
            result.person == _BARRED_NAME
            and result.reason is NotReadableBecause.ANNOTATOR_READS_ONLY_FLAGGED_FINAL_FIELD
        )

    def _notice_shows(self, result: object) -> bool:
        assert isinstance(result, AddresseeNotice)
        return result.person == _ADDRESSEE_NAME and result.reads_after_answering

    def _doubt_shows(self, result: object) -> bool:
        assert isinstance(result, list)
        return result == [
            FlaggedDoubt(sequence=self.scene.sequence, field=_FIELD_NAME, station_code=STATION_CODE)
        ]

    def _replies_show(self, result: object) -> bool:
        assert isinstance(result, list)
        texts = [each.text for each in result if isinstance(each, ReadyReply)]
        return texts[0] == "Necesito ver el video" and len(texts) == len(result) > 1

    def _readers_show(self, result: object) -> bool:
        assert isinstance(result, list)
        return result == sorted([str(self.scene.coordinator), str(self.scene.expert)])

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that it received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()
