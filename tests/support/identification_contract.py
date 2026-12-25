"""The contract bindings of record_individual_answer, merge_individuals and undo_merge.

The world is an expert's review batch with a Final species and a catalogue of invented
individuals (tests/support/identification.py). Each exception clause breaks one condition of the
contract and leaves the others true, and each postcondition is read from the rows that the
subscriber derived from the act's records (tests/contracts/operations/contract.py).
"""

import hashlib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import IndividualAnswer, IndividualMerge
from pacha.shared_kernel.enumerations import IndividualAnswerKind, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import CharacteristicId, IndividualId, MergeId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import EXPERT, RIVAL_EXPERT
from tests.support.identification import IdentificationScene, left_and_right

_KEPT_NOTE: Final = "a pale band on its chest"
_ABSORBED_NOTE: Final = "a torn left ear"
_MERGED_NOTE: Final = "a pale band and a torn left ear"


@dataclass
class IdentificationBinding:
    """What the three bindings share: the scene, the reads of P1 and the digest of a state.

    Attributes:
        scene: The expert's batch and the catalogue.
    """

    scene: IdentificationScene

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with an expert who holds a review batch and a catalogue."""
        with PartitionWorld.open(folder) as world:
            yield cls(IdentificationScene.take(world))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts the outbox took."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()

    def expert_holds_role(self, role: Role) -> bool:
        """Tell whether the people view knows the expert with that role in force."""
        reading = self.world.people.readings.get(self.scene.expert)
        return reading is not None and role in reading.roles_in_force


@dataclass
class RecordIndividualAnswerBinding(IdentificationBinding):
    """The contract binding of record_individual_answer.

    Attributes:
        individual: The catalogue individual that the arranged call names, if it names one.
        kind: The kind of answer that the arranged call gives.
    """

    individual: IndividualId | None = None
    kind: IndividualAnswerKind = IndividualAnswerKind.CATALOGUE_INDIVIDUAL

    def arrange(self, clause: Clause) -> Call:
        """Arrange a call: a guard picks its kind of answer, and an exception breaks one rule."""
        scene = self.scene
        self.individual = scene.individual("Bear 1", flanks=left_and_right())
        track = scene.track
        if clause.identifier == "X1":
            # Her own earlier answer names the individual on the first animal's track, so the
            # same name on the second animal's track puts it on two tracks of the sequence.
            scene.answer(self.individual)
            track = scene.second_track
        if clause.identifier == "X2":
            self.world.service.delete_individual(RIVAL_EXPERT, self.individual)
        self.kind = {
            "Q6": IndividualAnswerKind.NOT_IDENTIFIABLE,
            "Q7": IndividualAnswerKind.NEW_INDIVIDUAL,
            "Q8": IndividualAnswerKind.NEW_INDIVIDUAL,
            "Q11": IndividualAnswerKind.NEW_INDIVIDUAL,
        }.get(clause.identifier, IndividualAnswerKind.CATALOGUE_INDIVIDUAL)
        named = self.individual if self.kind is IndividualAnswerKind.CATALOGUE_INDIVIDUAL else None
        views = scene.views if clause.identifier in {"Q10", "Q11", "Q7", "Q8"} else ()
        answer = scene.name(self.kind, named, views)
        return Call(self.world.service, {"member": scene.expert, "track": track, "answer": answer})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P7 from the arranged state and the answer."""
        scene = self.scene
        answer = call.arguments["answer"]
        assert isinstance(answer, IndividualAnswer)  # The binding arranged this argument.
        track = str(call.arguments["track"])
        reads = {
            "P1": self.expert_holds_role(Role.EXPERT),
            "P2": bool(self.world.rows("SELECT 1 FROM track WHERE id = ?", track)),
            "P3": self._names_what_exists(answer),
            "P4": bool(
                self.world.rows(
                    "SELECT 1 FROM field_of_a_sequence f"
                    " JOIN field_of_a_sequence_final_values v ON v.field_of_a_sequence = f.id"
                    " JOIN species s ON s.id = v.field_value"
                    " WHERE f.track = ? AND f.state = 'Final' AND s.identified_individually = 1",
                    str(scene.track),
                )
            ),
            "P5": bool(self.world.rows("SELECT 1 FROM held_field WHERE held = 1")),
            "P6": (answer.kind is IndividualAnswerKind.CATALOGUE_INDIVIDUAL)
            == (answer.individual is not None)
            and (answer.kind is not IndividualAnswerKind.NEW_INDIVIDUAL or bool(answer.views))
            and (
                answer.kind is not IndividualAnswerKind.NOT_IDENTIFIABLE
                or answer.individual is None
            ),
            "P7": answer.views <= {mark.medium for mark in answer.flanks}
            and len({mark.medium for mark in answer.flanks}) == len(answer.flanks),
        }
        return reads[precondition.identifier]

    def _names_what_exists(self, answer: IndividualAnswer) -> bool:
        exists = answer.individual is None or bool(
            self.world.rows("SELECT 1 FROM individual WHERE id = ?", str(answer.individual))
        )
        return exists and answer.views <= set(self.world.media.orders[self.scene.sequence])

    def holds(self, clause: Clause, call: Call, result: object) -> bool:  # noqa: PLR0911  # pylint: disable=too-many-return-statements  # One branch per clause.
        """Read a postcondition from the rows of the answer and of the proposed individual."""
        del call
        assert result is None
        scene = self.scene
        rows = self.world.rows(
            "SELECT o.id, o.classification_timestamp, a.classified_by, o.field_of_a_sequence,"
            " a.assignment, a.answer_kind, o.named_individual, a.picked_views FROM observation o"
            " JOIN answer a ON a.id = o.id"
        )
        if len(rows) != 1:
            return False
        _, stamp, author, field_row, assignment, kind, named, picked = rows[0]
        proposed = self.world.rows(
            "SELECT id, species, code, state FROM individual WHERE code IS NULL"
        )
        found = clause.identifier
        if found in {"Q1", "Q2", "Q3", "Q4", "Q5"}:
            return {
                "Q1": True,
                "Q2": stamp == self.world.clock.now().isoformat(timespec="microseconds"),
                "Q3": author == str(scene.expert),
                "Q4": field_row == str(scene.review.field),
                "Q5": assignment == str(scene.review.assignment),
            }[found]
        if found == "Q6":
            return kind == "unknown" and named is None
        if found == "Q7":
            return len(proposed) == 1 and proposed[0][3] == "Proposed"
        if found == "Q8":
            return len(proposed) == 1 and proposed[0][1] == str(scene.catalogue.species)
        if found == "Q9":
            return named == str(self.individual)
        if found == "Q11":
            return set(
                self.world.rows(
                    "SELECT medium, flank FROM answer_view_flank WHERE answer = ?", str(rows[0][0])
                )
            ) == {(str(scene.views[0]), "left"), (str(scene.views[1]), "right")}
        return (
            str(picked)
            == "[" + ",".join(f'"{view}"' for view in sorted(map(str, scene.views))) + "]"
        )


@dataclass
class MergeBinding(IdentificationBinding):
    """What the bindings of merge_individuals and undo_merge share: two individuals to merge.

    Attributes:
        kept: The individual whose code stays.
        absorbed: The individual that joins it.
        characteristics: The characteristics each individual carries, kept's first.
    """

    kept: IndividualId = field(default_factory=lambda: IndividualId(uuid.UUID(int=0)))
    absorbed: IndividualId = field(default_factory=lambda: IndividualId(uuid.UUID(int=0)))
    characteristics: tuple[CharacteristicId, CharacteristicId] = field(
        default_factory=lambda: (CharacteristicId(uuid.UUID(int=0)),) * 2
    )

    def arrange_pair(self) -> None:
        """Save two individuals of one species, each with its characteristic and description."""
        scene = self.scene
        catalogue = scene.catalogue
        first = catalogue.characteristic("pale chest band")
        second = catalogue.characteristic("torn left ear")
        self.characteristics = (first, second)
        self.kept = catalogue.individual(
            catalogue.draft(
                "Bear 1",
                characteristics=frozenset({first}),
                description=_KEPT_NOTE,
                photos=left_and_right()[:1],
            )
        )
        self.absorbed = catalogue.individual(
            catalogue.draft(
                "Bear 2",
                characteristics=frozenset({second}),
                description=_ABSORBED_NOTE,
                photos=left_and_right()[1:],
            )
        )

    def merging(self) -> IndividualMerge:
        """Give the merge she asks for: both characteristics and a description of her own."""
        return IndividualMerge(
            kept=self.kept,
            absorbed=self.absorbed,
            characteristics=frozenset(self.characteristics),
            description=_MERGED_NOTE,
        )

    def characteristics_of(self, individual: IndividualId) -> frozenset[str]:
        """Read the characteristics that an individual carries."""
        return frozenset(
            str(row[0])
            for row in self.world.rows(
                "SELECT characteristic FROM individual_characteristics WHERE individual = ?",
                str(individual),
            )
        )

    def description_of(self, individual: IndividualId) -> object:
        """Read the description of an individual."""
        rows = self.world.rows("SELECT description FROM individual WHERE id = ?", str(individual))
        return rows[0][0]

    def media_of(self, individual: IndividualId) -> set[str]:
        """Read the media of the photos that an individual shows."""
        return {
            str(row[0])
            for row in self.world.rows(
                "SELECT medium FROM reference_photo WHERE individual = ?", str(individual)
            )
        }


@dataclass
class MergeIndividualsBinding(MergeBinding):
    """The contract binding of merge_individuals."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange two individuals; X1 gives them two species, and X2 deletes one first."""
        self.arrange_pair()
        if clause.identifier == "X1":
            # Each of the two appears on a track of one sequence, as Final answers would leave it.
            self.scene.appear(self.kept, self.scene.track)
            self.scene.appear(self.absorbed, self.scene.second_track)
        if clause.identifier == "X2":
            self.world.service.delete_individual(RIVAL_EXPERT, self.absorbed)
        return Call(self.world.service, {"expert": EXPERT, "merge": self.merging()})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3: the expert, both individuals, and the two kinds of difference."""
        merge = call.arguments["merge"]
        assert isinstance(merge, IndividualMerge)  # The binding arranged this argument.
        carried = self.characteristics_of(merge.kept) | self.characteristics_of(merge.absorbed)
        reads = {
            "P1": self.expert_holds_role(Role.EXPERT) and call.arguments["expert"] == EXPERT,
            "P2": all(
                self.world.rows("SELECT 1 FROM individual WHERE id = ?", str(each))
                for each in (merge.kept, merge.absorbed)
            ),
            "P3": merge.kept != merge.absorbed
            and {str(each) for each in merge.characteristics} <= carried,
        }
        return reads[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the merge's row and the two individuals' rows."""
        del call
        assert result is None
        merges = self.world.rows("SELECT id, merged_at, undone_at, kept, absorbed FROM merge")
        if len(merges) != 1:
            return False
        _, merged_at, undone_at, kept, absorbed = merges[0]
        return {
            "Q1": undone_at is None,
            "Q2": merged_at == self.world.clock.now().isoformat(timespec="microseconds"),
            "Q3": kept == str(self.kept),
            "Q4": absorbed == str(self.absorbed),
            "Q5": len(self.media_of(self.kept)) == len(left_and_right())
            and not self.media_of(self.absorbed),
            "Q6": self.characteristics_of(self.kept) == {str(c) for c in self.characteristics},
            "Q7": self.description_of(self.kept) == _MERGED_NOTE,
        }[clause.identifier]


@dataclass
class UndoMergeBinding(MergeBinding):
    """The contract binding of undo_merge.

    Attributes:
        merge: The merge that the arranged call undoes.
    """

    merge: MergeId = field(default_factory=lambda: MergeId(uuid.UUID(int=0)))

    def arrange(self, clause: Clause) -> Call:
        """Merge two individuals as the expert did by mistake, and ask to undo the merge."""
        del clause  # The operation has no exception, and every postcondition reads this state.
        self.arrange_pair()
        self.world.service.merge_individuals(EXPERT, self.merging())
        (row,) = self.world.rows("SELECT id FROM merge")
        self.merge = MergeId(uuid.UUID(str(row[0])))
        return Call(self.world.service, {"expert": EXPERT, "merge": self.merge})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3: the expert, the merge, and that it is not undone yet."""
        reads = {
            "P1": self.expert_holds_role(Role.EXPERT) and call.arguments["expert"] == EXPERT,
            "P2": bool(self.world.rows("SELECT 1 FROM merge WHERE id = ?", str(self.merge))),
            "P3": bool(
                self.world.rows(
                    "SELECT 1 FROM merge WHERE id = ? AND undone_at IS NULL", str(self.merge)
                )
            ),
        }
        return reads[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition: the merge stays, and both individuals are as they were."""
        del call
        assert result is None
        merges = self.world.rows("SELECT undone_at FROM merge WHERE id = ?", str(self.merge))
        first, second = self.characteristics
        return {
            "Q1": merges == [(self.world.clock.now().isoformat(timespec="microseconds"),)],
            "Q2": len(self.media_of(self.absorbed)) == 1 and len(self.media_of(self.kept)) == 1,
            "Q3": self.characteristics_of(self.kept) == {str(first)},
            "Q4": self.characteristics_of(self.absorbed) == {str(second)},
            "Q5": self.description_of(self.kept) == _KEPT_NOTE,
            "Q6": self.description_of(self.absorbed) == _ABSORBED_NOTE,
        }[clause.identifier]
