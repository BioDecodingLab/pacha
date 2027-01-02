"""The boxes and the behaviour spans in force, kept in Annotation's file (UC-37, D-366, D-689).

``pacha.annotation.consensus.box_vote`` decides the vote. This module reads what each person brings
to it, keeps the result in ``box_in_force`` and ``span_in_force``, and compares that result with
the vote under other values for the previews of UC-37 and UC-10. The arbiter decided under D-1114,
reopenable, who votes on a box, which boxes are one, and when a box is in force.

No record carries a box in force and no person's box changes (D-241). The rows derive from the
records that arrived, so every computer writes the same ones (D-694, C52 of D-1079).
"""

import dataclasses
import datetime as dt
import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from pacha.annotation.consensus.box_vote import (
    BehaviourSpan,
    BoxVoter,
    HeldBox,
    LearnedWeight,
    PresenceDemand,
    boxes_in_force,
    spans_in_force,
)
from pacha.annotation.consensus.cases import names_sensitive_species
from pacha.annotation.consensus.evidence import FieldEvidence
from pacha.annotation.consensus.matching import Frame, Rectangle
from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    PEOPLE_OF_ROLE,
    CountedAnswer,
    Rule,
    casts_vote,
    fixed_points,
)
from pacha.annotation.consensus.whole_answers import BLANKS_OF_SEQUENCE, IS_WITHDRAWN
from pacha.annotation.held_boxes import HeldBoxes, frame_of, rectangle_of
from pacha.annotation.ports import ModelReads
from pacha.shared_kernel.dtos import BoxChange
from pacha.shared_kernel.enumerations import AnswerKind, BoxChangeKind, FieldKind, Role, TrackOrigin
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationId,
    OrganisationId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.values import Interval

# The tracks of a sequence, each with the track of the animal on which it counts. A track that a
# person's removal ended is no animal any more, once that removal arrived (D-370).
_TRACKS: Final = (
    "SELECT t.id, COALESCE(r.counts_on, t.id), t.origin FROM track t"
    " LEFT JOIN removal_record r ON r.removed = t.id AND r.counts_on IS NOT NULL"
    " WHERE t.sequence = ? AND NOT EXISTS (SELECT 1 FROM removal_record e"
    "  WHERE e.removed = t.id AND e.counts_on IS NULL AND e.arrived_at IS NOT NULL) ORDER BY t.id"
)
# The counted answers on an animal that say something, in arrival order. An answer that her first
# box opened names no value yet (UC-02 V7.4), and she may still be drawing. Her boxes therefore
# wait for her first value, or the photos that she has not reached would count her as absent. An
# answer that her newer blank took the place of says nothing of the animal any more (D-241).
_ANSWERS_ON_ANIMAL: Final = (
    f"WITH {BLANKS_OF_SEQUENCE}"  # noqa: S608  # nosec B608  # Joins constants only.
    " SELECT a.id, a.classified_by, a.author_role, o.classification_timestamp"
    " FROM field_of_a_sequence f"
    " JOIN observation o ON o.field_of_a_sequence = f.id JOIN answer a ON a.id = o.id"
    " WHERE f.track = :track AND a.counted = 1 AND o.arrived_at IS NOT NULL"
    " AND (a.answer_kind <> :value OR o.number_value IS NOT NULL"
    "  OR EXISTS (SELECT 1 FROM observation_values v WHERE v.observation = o.id))"
    f" AND NOT {IS_WITHDRAWN} ORDER BY COALESCE(a.counted_later_at, o.arrived_at), a.id"
)
_FIELDS_ON_ANIMAL: Final = (
    "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " WHERE f.track = ? ORDER BY o.kind <> ?, f.id"
)
# A span counts with the answer that names its behaviour, so its own record brings no verdict. The
# answer may arrive before the record of its field, whose arrival then votes the span (D-1091).
#
# CROSS JOIN fixes the order from the answers of the sequence on, as in the read of people's boxes
# (``pacha.annotation.held_boxes``), so that no vote reads every span of the file (QA-8).
_SPANS: Final = (
    "SELECT f.track, f.id, s.observation, s.value, s.span FROM observation o"
    " CROSS JOIN answer a ON a.id = o.id CROSS JOIN behaviour_span s ON s.observation = o.id"
    " CROSS JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence AND f.track IS NOT NULL"
    " WHERE o.sequence = ? AND a.counted = 1 AND o.arrived_at IS NOT NULL"
    " AND s.arrived_at IS NOT NULL ORDER BY s.id"
)
# The calibration that the vote weighs answers by, the last to arrive (D-694, D-1091). The class
# CalibrationReads of ``pacha.annotation.calibration_records`` reads it and its weights too. That
# module imports the judge of the fields, which imports this one, so these three queries stand here.
_CALIBRATION_IN_FORCE: Final = (
    "SELECT c.id FROM calibration c JOIN consensus_rule r ON r.id = c.computed_under"
    " WHERE r.organisation = ? ORDER BY c.arrived_at DESC, c.arrived_record DESC LIMIT 1"
)
_DRAWING_OF_PEOPLE: Final = (
    "SELECT person, box_weight, span_weight FROM drawing_weight WHERE calibration = ?"
)
_DRAWING_OF_ROLES: Final = (
    "SELECT role, box_miss, span_weight FROM role_average WHERE calibration = ?"
)
_BOXES_IN_FORCE: Final = (
    "SELECT track, medium, instant, box FROM box_in_force WHERE sequence = ? ORDER BY id"
)
# The sequences of an organisation where a person or a model put a box on some track.
_BOXED_SEQUENCES: Final = (
    "SELECT DISTINCT f.sequence FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field WHERE o.organisation = ? AND EXISTS"
    " (SELECT 1 FROM track t JOIN bounding_box b ON b.track = t.id WHERE t.sequence = f.sequence)"
    " ORDER BY f.sequence"
)

type BoxesOfAnimals = Mapping[TrackId, Mapping[Frame, Rectangle]]
"""The boxes in force of each animal of a sequence, by the track on which its answers count."""

type _SpansOfAnswers = dict[ObservationId, list[BehaviourSpan]]
"""The spans of one behaviour that each answer marks."""


class EvidenceReader(Protocol):
    """Reads what the vote on a field reads, under the rule in force or under proposed values."""

    def evidence(self, field: FieldOfASequenceId) -> FieldEvidence | None:
        """Read one field of a sequence.

        Args:
            field: The field.

        Returns:
            Its answers, its shape and the versions of the rule, or None when the file holds no such
            field or its organisation has no rule yet.
        """


@dataclass(frozen=True, slots=True)
class _Drawing:
    """What the calibration in force learned of somebody's boxes and of somebody's spans."""

    box: LearnedWeight | None = None
    span: LearnedWeight | None = None


_UNLEARNED: Final = _Drawing()


@dataclass(frozen=True, slots=True)
class _Drawings:
    """The learned drawing of each person and, for one without a confirmed box, of each role."""

    of_person: Mapping[PersonId, _Drawing]
    of_role: Mapping[Role, _Drawing]

    def of(self, person: PersonId, role: Role) -> _Drawing:
        """Give her own drawing, or else her role's average (D-722)."""
        # The calibration learns one average for experts and specialists together.
        pooled = Role.EXPERT if role in EXPERT_ROLES else role
        return self.of_person.get(person) or self.of_role.get(pooled, _UNLEARNED)

    def of_everyone(self, roles: Mapping[PersonId, Role]) -> dict[PersonId, _Drawing]:
        """Give the drawing of each person, who holds the role beside her name."""
        return {person: self.of(person, role) for person, role in roles.items()}


@dataclass(frozen=True, slots=True)
class _AnimalVote:
    """What the people who answered one animal bring to the vote on its boxes and spans."""

    first_answer: ObservationId
    voters: Mapping[PersonId, BoxVoter]
    drawings: Mapping[PersonId, _Drawing]
    demand: PresenceDemand

    def drawing_by(
        self, kind: Callable[[_Drawing], LearnedWeight | None]
    ) -> dict[PersonId, BoxVoter]:
        """Give each voter with the weight of her boxes, or of her spans."""
        return {
            person: dataclasses.replace(voter, drawing=kind(self.drawings[person]))
            for person, voter in self.voters.items()
        }


class VotedBoxes:
    """Votes the boxes and the behaviour spans of sequences, and keeps what is in force.

    The judge of the fields runs it once the states of a record's fields are written
    (pacha.annotation.consensus.field_states). The previews compare what it keeps with the vote
    under other values (pacha.annotation.rule_effect).
    """

    def __init__(self, connection: sqlite3.Connection, models: ModelReads | None) -> None:
        """Keep the connection to the module's own file and the reader of the models.

        Args:
            connection: The connection to Annotation's own file, inside the transaction.
            models: Reads the thresholds that decided which of the detector's boxes a person saw.
                None where no reader is wired, and then nobody holds a box of the detector.
        """
        self._connection = connection
        self._held = HeldBoxes(connection, models)
        self._drawings: dict[OrganisationId, _Drawings] = {}

    def keep(self, sequences: Iterable[SequenceId], states: EvidenceReader) -> None:
        """Vote the boxes and the spans of some sequences again, and write the ones in force.

        Args:
            sequences: The sequences that a record which arrived may have changed.
            states: Reads the fields under the rule in force.
        """
        for sequence in sorted(sequences, key=str):
            self._connection.execute(
                "DELETE FROM box_in_force WHERE sequence = ?", (str(sequence),)
            )
            self._connection.executemany(
                "INSERT INTO box_in_force (id, sequence, track, medium, instant, box)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (
                        str(uuid.uuid5(track, f"annotation: box in force on {medium}, {instant}")),
                        str(sequence),
                        str(track),
                        str(medium),
                        instant,
                        json.dumps(box),
                    )
                    for track, (_, boxes) in self._vote_boxes(sequence, states).items()
                    for (medium, instant), box in boxes.items()
                ],
            )
            self.keep_spans(sequence, states)

    def keep_spans(self, sequence: SequenceId, states: EvidenceReader) -> None:
        """Vote the behaviour spans of a sequence again, and write the ones in force.

        Args:
            sequence: The sequence.
            states: Reads the fields under the rule in force.
        """
        self._connection.execute("DELETE FROM span_in_force WHERE sequence = ?", (str(sequence),))
        rows = [
            (track, value, str(to_column(Interval(span.start, span.end))))
            for track, value, span in self._vote_spans(sequence, states)
        ]
        self._connection.executemany(
            "INSERT INTO span_in_force (id, sequence, track, value, span) VALUES (?, ?, ?, ?, ?)",
            [
                (
                    str(uuid.uuid5(track, f"annotation: span in force of {value}, {span}")),
                    str(sequence),
                    str(track),
                    str(value),
                    span,
                )
                for track, value, span in rows
            ],
        )

    def boxed_sequences(self, organisation: OrganisationId) -> list[SequenceId]:
        """Give the sequences of an organisation that hold a box, whoever put it there.

        Args:
            organisation: The organisation.

        Returns:
            The sequences, in the order of their identifiers.
        """
        rows = self._connection.execute(_BOXED_SEQUENCES, (str(organisation),))
        return [SequenceId(uuid.UUID(str(sequence))) for (sequence,) in rows]

    def in_force(self, sequences: Iterable[SequenceId]) -> dict[SequenceId, BoxesOfAnimals]:
        """Read the boxes in force of some sequences, as the file keeps them.

        Args:
            sequences: The sequences.

        Returns:
            The boxes of each sequence, also of one that has none.
        """
        kept: dict[SequenceId, BoxesOfAnimals] = {}
        for sequence in sequences:
            animals: defaultdict[TrackId, dict[Frame, Rectangle]] = defaultdict(dict)
            for track, medium, instant, box in self._connection.execute(
                _BOXES_IN_FORCE, (str(sequence),)
            ):
                animals[_track(track)][frame_of(medium, instant)] = rectangle_of(box)
            kept[sequence] = animals
        return kept

    def changes(
        self,
        before: Mapping[SequenceId, BoxesOfAnimals],
        states: EvidenceReader,
        least_overlap: float | None = None,
    ) -> tuple[BoxChange, ...]:
        """Compare the boxes in force with the vote on the evidence that a preview gives.

        Args:
            before: The boxes in force of each sequence before the change, from ``in_force``.
            states: Reads the fields under the proposed values, or with the late answers counted.
            least_overlap: The proposed overlap from which two boxes are one; None reads the one
                in force.

        Returns:
            One row for each animal and each way in which its boxes change, with the frames.
        """
        found: list[BoxChange] = []
        for sequence, kept in sorted(before.items(), key=lambda each: str(each[0])):
            # A late answer may join two tracks of one animal, whose boxes then lie on one track.
            stays = {track: animal for track, animal, _ in self._tracks_of(sequence)}
            had: defaultdict[TrackId, dict[Frame, Rectangle]] = defaultdict(dict)
            for track, boxes in kept.items():
                had[stays.get(track, track)].update(boxes)
            for track, (answer, boxes) in self._vote_boxes(sequence, states, least_overlap).items():
                found += _changes_of(answer, had[track], boxes)
        return tuple(found)

    def _tracks_of(self, sequence: SequenceId) -> list[tuple[TrackId, TrackId, bool]]:
        """Give each track with the track of its animal, and whether the detector found it."""
        return [
            (_track(track), _track(animal), origin == TrackOrigin.DETECTED.value)
            for track, animal, origin in self._connection.execute(_TRACKS, (str(sequence),))
        ]

    def _vote_boxes(
        self, sequence: SequenceId, states: EvidenceReader, least_overlap: float | None = None
    ) -> dict[TrackId, tuple[ObservationId, dict[Frame, Rectangle]]]:
        """Vote each animal's boxes, and give them with the first counted answer on the animal."""
        overlap = least_overlap or self._held.least_overlap(sequence)
        found: dict[TrackId, tuple[ObservationId, dict[Frame, Rectangle]]] = {}
        for animal, held in self._boxes_held(sequence).items():
            vote = self._vote_on(animal, states, overlap)
            if vote is not None:
                voters = vote.drawing_by(lambda drawing: drawing.box)
                found[animal] = vote.first_answer, boxes_in_force(held, voters, vote.demand)
        return found

    def _boxes_held(
        self, sequence: SequenceId
    ) -> Mapping[TrackId, Mapping[PersonId, Mapping[Frame, HeldBox]]]:
        """Give the boxes that each person holds of each animal of a sequence."""
        answered = self._held.answered(sequence)
        if not answered:
            return {}
        placed = self._held.placed(sequence)
        animals: defaultdict[TrackId, dict[PersonId, dict[Frame, HeldBox]]] = defaultdict(dict)
        for track, animal, detected in self._tracks_of(sequence):
            hers = (
                self._held.on_detected(sequence, track, answered[track], placed[track])
                if detected
                else placed[track]
            )
            # Nobody worked on two tracks of one animal, since the match keeps those apart.
            for person, boxes in hers.items():
                animals[animal][person] = {
                    frame: HeldBox(box, detected) for frame, box in boxes.items()
                }
        return animals

    def _vote_spans(
        self, sequence: SequenceId, states: EvidenceReader
    ) -> list[tuple[TrackId, FieldValueId, BehaviourSpan]]:
        """Vote the spans of each behaviour of each animal."""
        standing = {animal for _, animal, _ in self._tracks_of(sequence)}
        found: list[tuple[TrackId, FieldValueId, BehaviourSpan]] = []
        for (animal, field), marked in self._marked_spans(sequence).items():
            evidence = states.evidence(field)
            vote = self._vote_on(animal, states, self._held.least_overlap(sequence))
            if animal not in standing or evidence is None or vote is None:
                continue
            # A later answer of hers takes the place of an earlier one with its spans (D-241).
            voting = {
                each.answer: each.author for each in evidence.current_answers() if casts_vote(each)
            }
            voters = vote.drawing_by(lambda drawing: drawing.span)
            voters = {person: voters[person] for person in voting.values()}
            for value, by_answer in marked.items():
                hers = {voting[each]: by_answer[each] for each in by_answer if each in voting}
                found += [
                    (animal, value, span) for span in spans_in_force(hers, voters, vote.demand)
                ]
        return found

    def _marked_spans(
        self, sequence: SequenceId
    ) -> Mapping[tuple[TrackId, FieldOfASequenceId], Mapping[FieldValueId, _SpansOfAnswers]]:
        """Give the spans that people marked, by the behaviour field and by the behaviour."""
        marked: defaultdict[
            tuple[TrackId, FieldOfASequenceId], defaultdict[FieldValueId, _SpansOfAnswers]
        ] = defaultdict(lambda: defaultdict(dict))
        for track, field, answer, value, stored in self._connection.execute(
            _SPANS, (str(sequence),)
        ):
            named = _track(track), FieldOfASequenceId(uuid.UUID(str(field)))
            marked[named][_value(value)].setdefault(_answer(answer), []).append(_span_of(stored))
        return marked

    def _vote_on(
        self, track: TrackId, states: EvidenceReader, least_overlap: float | None
    ) -> _AnimalVote | None:
        """Read what each person brings to the vote on one animal.

        One answer of hers gives her points and the people she counts as, because an answer keeps
        for both the role that its author held when it arrived (D-914).
        Two annotators who name a deer therefore stay two people after one of them, an expert
        since, answers its sex. An animal that a current answer calls a sensitive species asks the
        sensitive target (D-727).

        Returns:
            The vote, or None for an animal without a counted answer that says something.
        """
        evidence = self._ruling_evidence(track, states)
        if evidence is None or least_overlap is None:
            return None
        answers = self._connection.execute(
            _ANSWERS_ON_ANIMAL,
            {
                "track": str(track),
                "sequence": str(evidence.place.sequence),
                "value": AnswerKind.VALUE.value,
            },
        ).fetchall()
        if not answers:
            return None
        version = evidence.versions.newest()
        rule = version.rule
        kept = _species_answers(evidence)
        roles = _roles_of(answers, kept)
        return _AnimalVote(
            first_answer=_answer(answers[0][0]),
            voters=_voters_of(rule, kept, roles),
            drawings=self._drawings_in_force(evidence.place.organisation).of_everyone(roles),
            demand=PresenceDemand(
                rule.sensitive.target
                if names_sensitive_species(kept, version.read(evidence.shape))
                else rule.target,
                rule.minimum_people,
                least_overlap,
            ),
        )

    def _ruling_evidence(self, track: TrackId, states: EvidenceReader) -> FieldEvidence | None:
        """Read the animal's species field, or any other field when its batch asks no species.

        Every field tells the rule in force, and only the species field gives points.
        """
        fields = self._connection.execute(
            _FIELDS_ON_ANIMAL, (str(track), FieldKind.SPECIES.value)
        ).fetchall()
        read = (states.evidence(FieldOfASequenceId(uuid.UUID(str(field)))) for (field,) in fields)
        return next((evidence for evidence in read if evidence is not None), None)

    def _drawings_in_force(self, organisation: OrganisationId) -> _Drawings:
        """Read what the calibration in force learned, once for each organisation."""
        if organisation not in self._drawings:
            row = self._connection.execute(_CALIBRATION_IN_FORCE, (str(organisation),)).fetchone()
            self._drawings[organisation] = (
                _Drawings({}, {}) if row is None else self._learned_by(str(row[0]))
            )
        return self._drawings[organisation]

    def _learned_by(self, calibration: str) -> _Drawings:
        return _Drawings(
            of_person={
                PersonId(uuid.UUID(str(person))): _Drawing(
                    _learned_weight(float(box)), _learned_weight(float(span))
                )
                for person, box, span in self._connection.execute(
                    _DRAWING_OF_PEOPLE, (calibration,)
                )
            },
            of_role={
                # A role's average keeps the miss, whose inverse is the weight (D-709).
                Role(str(role)): _Drawing(
                    None if miss is None else _learned_weight(1 / float(miss)),
                    None if span is None else _learned_weight(float(span)),
                )
                for role, miss, span in self._connection.execute(_DRAWING_OF_ROLES, (calibration,))
            },
        )


def _learned_weight(weight: float) -> LearnedWeight:
    """Keep a weight that a calibration learned in whole millionths, as the points are (TC-12)."""
    return LearnedWeight(fixed_points(weight))


def _voters_of(
    rule: Rule, species: Iterable[CountedAnswer], roles: Mapping[PersonId, Role]
) -> dict[PersonId, BoxVoter]:
    """Give what each person brings in the role that ``_roles_of`` read from one answer of hers."""
    named = {each.author: rule.points_of(each) for each in species if each.role is not None}
    # Without an answer on the species she brings her role's starting points. Her figure on another
    # field measures how well she answers that field, so it gives a box no points (D-1114).
    return {
        person: BoxVoter(named.get(person, rule.points_for(role)), PEOPLE_OF_ROLE[role])
        for person, role in roles.items()
    }


def _roles_of(
    answers: Iterable[tuple[object, ...]], species: Iterable[CountedAnswer]
) -> dict[PersonId, Role]:
    """Give the role that each person held at the one answer by which she votes (D-914).

    Her current answer on the species comes first. Without one, her newest answer on the animal
    gives the role, by the time at which she gave it, because an answer written offline and sent
    last is the older one (D-371). An answer without a role gives no vote, so it gives none here.

    Args:
        answers: The rows of ``_ANSWERS_ON_ANIMAL``.
        species: The current answers on the animal's species.
    """
    newest = {
        PersonId(uuid.UUID(str(person))): Role(str(role))
        for _, person, role, _ in sorted(answers, key=lambda row: str(row[3]))
        if role is not None
    }
    return newest | {each.author: each.role for each in species if each.role is not None}


def _species_answers(evidence: FieldEvidence) -> list[CountedAnswer]:
    """Give the current answers on the animal's species, none for a field that asks no species."""
    if evidence.shape.kind is not FieldKind.SPECIES:
        return []
    return evidence.current_answers()


def _changes_of(
    answer: ObservationId, had: Mapping[Frame, Rectangle], has: Mapping[Frame, Rectangle]
) -> list[BoxChange]:
    """Count the frames on which an animal's box appears, disappears or moves."""
    frames = {
        BoxChangeKind.APPEAR: len(has.keys() - had.keys()),
        BoxChangeKind.DISAPPEAR: len(had.keys() - has.keys()),
        BoxChangeKind.MOVE: sum(had[frame] != has[frame] for frame in had.keys() & has.keys()),
    }
    return [
        BoxChange(observation=answer, change=kind, frames=count)
        for kind, count in frames.items()
        if count
    ]


def _track(stored: object) -> TrackId:
    return TrackId(uuid.UUID(str(stored)))


def _answer(stored: object) -> ObservationId:
    return ObservationId(uuid.UUID(str(stored)))


def _value(stored: object) -> FieldValueId:
    return FieldValueId(uuid.UUID(str(stored)))


def _span_of(stored: object) -> BehaviourSpan:
    span = json.loads(str(stored))
    return BehaviourSpan(
        dt.datetime.fromisoformat(span["start"]), dt.datetime.fromisoformat(span["end"])
    )
