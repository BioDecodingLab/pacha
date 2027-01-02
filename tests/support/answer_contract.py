"""The contract bindings of an annotator's commands on one sequence of her batch.

The commands are record_sequence_answers, set_aside_sequence, keep_partial_answer and end_batch.

The world is a batch of one sequence that an annotator took (tests/support/answers.py). Each
exception clause breaks one condition of the contract and leaves the others true, and each
postcondition is read from the rows that the subscriber derived from the act's records
(tests/contracts/operations/contract.py).
"""

import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import (
    BehaviourSpanView,
    IndividualAnswer,
    SequenceAnswer,
    TrackAnswer,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldReaders,
    IndividualAnswerKind,
    IndividualState,
)
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.values import Interval
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.answers import START, AnswerScene, given_value, unseen
from tests.support.named_tapirs import UNSURE, TapirScene, known

_DOUBT: Final = "quizá un tapir joven"
_CATALOGUED: Final = IndividualAnswerKind.CATALOGUE_INDIVIDUAL
_COMMENT: Final = "la cola parece larga"
_SPAN: Final = BehaviourSpanView(
    behaviour="", start=dt.timedelta(seconds=1), end=dt.timedelta(seconds=3)
)
_ON_THE_INDIVIDUAL: Final = frozenset({"X6", "X7"} | {f"Q{n}" for n in range(26, 33)})
"""The clauses of record_sequence_answers that speak only of the individual that she names.

X3 and X5 speak of the individual too. Their tests here run on her field answers, and
``test_individuals_in_a_batch.py`` runs both on the individual.
"""


@dataclass
class AnswerBinding:
    """Arranges and reads the clauses of the four commands of an annotator's sequence.

    Attributes:
        scene: The taken batch.
        operation: The operation that the binding serves.
        answer: The answer of the last arranged call.
        tapirs: The batch that asks the individual, once a clause on the individual arranges it.
    """

    scene: AnswerScene
    operation: str
    answer: SequenceAnswer | None = field(default=None)
    tapirs: TapirScene | None = field(default=None)

    @classmethod
    def opener(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the open_world of one operation's binding."""

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(AnswerScene.take(world), operation)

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
        scene = self.scene
        breaks = {
            "X1": self._hand_back,
            "X2": self._free_the_sequence,
        }.get(clause.identifier)
        if breaks is not None:
            breaks()
        if self.operation == "end_batch":
            scene.record()
            return Call(
                self.world.service, {"holder": scene.holder, "assignment": scene.assignment}
            )
        self.answer = self._answer_for(clause.identifier)
        arguments: dict[str, object] = {
            "annotator": scene.holder,
            "assignment": scene.assignment,
            "sequence": scene.sequence,
        }
        if self.operation in {"set_aside_sequence", "keep_partial_answer"}:
            arguments["partial_answer"] = self.answer
        else:
            arguments["answer"] = self.answer
        return Call(self.world.service, arguments)

    def _answer_for(self, identifier: str) -> SequenceAnswer:
        if identifier in _ON_THE_INDIVIDUAL:
            return self._answer_on_individuals(identifier)
        scene = self.scene
        not_visible = unseen(scene.listed)
        both = (scene.chose(scene.values[0]), scene.chose(scene.values[1]))
        span = _SPAN.model_copy(update={"behaviour": str(scene.values[1])})
        answers: dict[str, Callable[[], SequenceAnswer]] = {
            "Q6": lambda: scene.answer(not_visible),
            "Q7": lambda: scene.answer(*both),
            "Q9": lambda: scene.answer(comment=_COMMENT),
            "X3": lambda: scene.answer(given_value(self._unasked_field(), "1"), *both),
            "X5": lambda: scene.answer(number=None),
            "Q22": lambda: scene.answer(scene.chose(scene.person)),
        }
        if identifier in {f"Q{n}" for n in range(11, 18)}:
            return scene.answer(scene.flag(_DOUBT))
        if identifier in {"Q18", "Q19", "Q20", "Q21"}:
            return scene.answer(*both, spans=(span,))
        if identifier in {"Q23", "Q24"}:
            identifier = "Q22"
        return answers.get(identifier, scene.answer)()

    def _answer_on_individuals(self, identifier: str) -> SequenceAnswer:
        """Answer the individual of two tracks: a known tapir, and a new or an unsure one."""
        self.tapirs = tapirs = TapirScene.over(self.scene)
        tapir = tapirs.tapir("T-07")
        if identifier == "X7":
            with self.world.by_hand() as rows:
                rows.execute(
                    "UPDATE individual SET state = ? WHERE id = ?",
                    (IndividualState.DELETED.value, str(tapir)),
                )
        on_second = {"X6": known(tapir), "Q28": UNSURE}.get(identifier) or tapirs.proposal()
        return tapirs.naming({self.scene.track: known(tapir), tapirs.second_track: on_second})

    def _hand_back(self) -> None:
        # A closing task writes the state; until it exists the test writes it (UC-05).
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = 'Handed back' WHERE id = ?",
                (str(self.scene.assignment),),
            )

    def _free_the_sequence(self) -> None:
        if self.operation != "record_sequence_answers":
            return
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch_membership SET freed_because = 'freed by a coordinator'"
                " WHERE sequence = ?",
                (str(self.scene.sequence),),
            )

    def _unasked_field(self) -> ObservationFieldId:
        unasked = ObservationFieldId(uuid.uuid4())
        self.world.give_field(unasked, FieldReaders.EVERY_MEMBER)
        return unasked

    def meets(self, precondition: Clause, call: Call) -> bool:  # noqa: PLR0911  # pylint: disable=too-many-return-statements  # One branch per precondition.
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        del call  # The binding keeps the call's arguments.
        scene = self.scene
        found = precondition.identifier
        if found == "P1":
            return scene.holder in self.world.people.readings
        if found == "P2":
            return bool(
                self.world.rows("SELECT 1 FROM assignment WHERE id = ?", str(scene.assignment))
            )
        if found == "P3" and self.operation == "end_batch":
            answered = self.world.rows(
                "SELECT 1 FROM observation WHERE sequence = ?", str(scene.sequence)
            )
            return bool(answered) and self._holds()
        if found == "P3":
            return scene.sequence in scene.offer.sequences
        if found == "P4":
            return self._names_what_exists()
        if found == "P5":
            return self._holds()
        if found == "P6":
            # No consistency rule exists before the task of list_rule_violations, so none breaks.
            return True
        if found == "P7":
            return self._fits_its_parts()
        if found == "P8":
            return self._names_her_species()
        message = f"no binding reads the precondition {found}"
        raise AssertionError(message)

    def _holds(self) -> bool:
        rows = self.world.rows(
            "SELECT holder FROM assignment WHERE id = ?", str(self.scene.assignment)
        )
        return rows == [(str(self.scene.holder),)]

    def _answers_on_individuals(self) -> list[tuple[TrackAnswer, IndividualAnswer]]:
        assert self.answer is not None  # The binding arranged an answer for this operation.
        return [(t, t.individual) for t in self.answer.track_answers if t.individual is not None]

    def _fits_its_parts(self) -> bool:
        return all(
            (given.individual is not None) == (given.kind is _CATALOGUED)
            and bool(given.views) == (given.kind is IndividualAnswerKind.NEW_INDIVIDUAL)
            and sorted(str(each.medium) for each in given.flanks) == sorted(map(str, given.views))
            for _, given in self._answers_on_individuals()
        )

    def _names_her_species(self) -> bool:
        return all(
            self.world.rows(
                "SELECT 1 FROM individual WHERE id = ? AND species = ?",
                str(given.individual),
                str(track.field_answers[0].value),
            )
            for track, given in self._answers_on_individuals()
            if given.individual is not None
        )

    def _names_what_exists(self) -> bool:
        assert self.answer is not None  # The binding arranged an answer for this operation.
        return self.answer.sequence == self.scene.sequence and all(
            self.world.rows(
                "SELECT 1 FROM track WHERE id = ? AND sequence = ?",
                str(t.track),
                str(self.scene.sequence),
            )
            and all(
                self.world.rows("SELECT 1 FROM observation_field WHERE id = ?", str(f.field))
                for f in t.field_answers
            )
            for t in self.answer.track_answers
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:  # noqa: PLR0911  # pylint: disable=too-many-return-statements  # One branch per clause.
        """Tell whether a postcondition holds in the rows after the call.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows show it.
        """
        del call
        assert result is None
        scene = self.scene
        now = str(to_column(self.world.clock.now()))
        found = clause.identifier
        if found in _ON_THE_INDIVIDUAL:
            return self._individual_holds(found)
        assignment = self.world.rows(
            "SELECT opened_at, completed_at, state FROM assignment WHERE id = ?",
            str(scene.assignment),
        )[0]
        if self.operation == "end_batch":
            return assignment[1] == now and assignment[2] == "Complete"
        if found == "Q25" or self.operation == "set_aside_sequence":
            kept = self.operation != "set_aside_sequence" or len(self.world.work.kept) == 1
            return kept and assignment[0] == now and assignment[2] == "Being worked"
        answers = self.world.rows(
            "SELECT a.id, a.classified_by, o.field_of_a_sequence, a.assignment,"
            " o.classification_timestamp, a.answer_kind, o.number_value, a.comment, a.time_taken,"
            " a.flagged FROM answer a JOIN observation o ON o.id = a.id"
        )
        listed = [row for row in answers if row[2] == scene.row_of(scene.listed)]
        if found == "Q1":
            return len(answers) == 2 and len(listed) == 1
        if len(listed) != 1:
            return False
        answer = listed[0]
        checks: dict[str, Callable[[], bool]] = {
            "Q2": lambda: all(row[1] == str(scene.holder) for row in answers),
            "Q3": lambda: (
                {row[2] for row in answers}
                == {scene.row_of(scene.listed), scene.row_of(scene.number)}
            ),
            "Q4": lambda: all(row[3] == str(scene.assignment) for row in answers),
            "Q5": lambda: all(row[4] == now for row in answers),
            "Q6": lambda: answer[5] == AnswerKind.NOT_VISIBLE.value,
            "Q7": lambda: self._values_of(str(answer[0])) == {str(v) for v in scene.values},
            "Q8": lambda: [row[6] for row in answers if row[0] != answer[0]] == [2.0],
            "Q9": lambda: all(row[7] == _COMMENT for row in answers),
            "Q10": lambda: all(row[8] == 7_000_000 for row in answers),
            "Q18": lambda: len(self._spans()) == 1,
            "Q19": lambda: [s[1] for s in self._spans()] == [answer[0]],
            "Q20": lambda: [s[2] for s in self._spans()] == [str(scene.values[1])],
            "Q21": lambda: (
                [s[0] for s in self._spans()]
                == [
                    to_column(
                        Interval(START + dt.timedelta(seconds=1), START + dt.timedelta(seconds=3))
                    )
                ]
            ),
            "Q22": lambda: len(self._marks()) == len(scene.media),
            "Q23": lambda: {m[0] for m in self._marks()} == {str(m) for m in scene.media},
            "Q24": lambda: {m[1] for m in self._marks()} == {answer[0]},
        }
        if found in checks:
            return checks[found]()
        return self._doubt_holds(found, answer, now)

    def _individual_holds(self, found: str) -> bool:
        """Read her two answers on the individual: on the scene's track and on the second one."""
        assert self.tapirs is not None  # The clause arranged the batch that asks the individual.
        written = self.world.rows(
            "SELECT f.track, a.id, a.assignment, a.answer_kind, a.picked_views,"
            " o.named_individual FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?",
            str(self.scene.number),
        )
        by_track = {str(track): rest for track, *rest in written}
        tracks = (str(self.scene.track), str(self.tapirs.second_track))
        if len(written) != len(tracks) or set(by_track) != set(tracks):
            return False
        (_, _, _, _, named), (second, _, kind, views, other) = (by_track[t] for t in tracks)
        given = dict(self._answers_by_track())
        created = self.world.rows(
            "SELECT id, species, code FROM individual WHERE state = ?",
            IndividualState.PROPOSED.value,
        )
        flanks = self.world.rows(
            "SELECT medium, flank FROM answer_view_flank WHERE answer = ?", str(second)
        )
        checks: dict[str, Callable[[], bool]] = {
            "Q26": lambda: True,  # The rows above are her answers on the individual field.
            "Q27": lambda: {row[2] for row in written} == {str(self.scene.assignment)},
            "Q28": lambda: kind == AnswerKind.UNKNOWN.value and other is None,
            "Q29": lambda: [row[2] for row in created] == [None],
            "Q30": lambda: [row[1] for row in created] == [str(self.scene.values[0])],
            "Q31": lambda: (
                named == str(given[tracks[0]].individual) and [other] == [row[0] for row in created]
            ),
            "Q32": lambda: (
                sorted(json.loads(str(views))) == sorted(map(str, given[tracks[1]].views))
                and set(flanks) == {(str(f.medium), f.flank.value) for f in given[tracks[1]].flanks}
            ),
        }
        return checks[found]()

    def _answers_by_track(self) -> Iterator[tuple[str, IndividualAnswer]]:
        return ((str(track.track), given) for track, given in self._answers_on_individuals())

    def _doubt_holds(self, found: str, answer: tuple[object, ...], now: str) -> bool:
        scene = self.scene
        messages = self.world.rows(
            "SELECT flagged_answer, field_of_a_sequence, author, written_at, author_role, text"
            " FROM message"
        )
        if len(messages) != 1:
            return False
        flagged, row, author, written_at, role, text = messages[0]
        checks = {
            "Q11": True,
            "Q12": flagged == answer[0] and answer[9] == 1 and answer[5] == "unknown",
            "Q13": row == scene.row_of(scene.listed),
            "Q14": author == str(scene.holder),
            "Q15": written_at == now,
            "Q16": role == "annotator",
            "Q17": text == _DOUBT,
        }
        if found not in checks:
            message = f"no binding reads the postcondition {found}"
            raise AssertionError(message)
        return checks[found]

    def _values_of(self, answer: str) -> set[object]:
        rows = self.world.rows(
            "SELECT field_value FROM observation_values WHERE observation = ?", answer
        )
        return {row[0] for row in rows}

    def _spans(self) -> list[tuple[object, ...]]:
        return self.world.rows("SELECT span, observation, value FROM behaviour_span")

    def _marks(self) -> list[tuple[object, ...]]:
        return self.world.rows("SELECT medium, set_by FROM not_public_mark")

    def snapshot(self) -> bytes:
        """Digest the module's file, the records that the outbox received and the kept work."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        digest.update(str(len(self.world.work.kept)).encode())
        return digest.digest()
