"""The agreement of a scope, field by field, and where people disagree (UC-09 main, V2, V3).

This module reads Annotation's own file for the answers that the measure counts, builds the units
that ``pacha.annotation.agreement`` measures and maps each result to the catalog's figures. It
counts only the current answers of annotation batches that arrived and count, whoever gave them: an
expert or a coordinator who answers in one counts as an annotator (UC-09 rules, D-531). It leaves
out the discarded answers, the answers of review batches and the Superseded ones, and shows how
many it left out, because a discard can raise alpha (D-967). An unknown is no answer, and not
visible counts as a value (D-728). It writes nothing (D-1057).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections import Counter, defaultdict
from collections.abc import Collection, Hashable, Mapping
from dataclasses import dataclass, replace
from itertools import combinations
from typing import Final

from pacha.annotation.agreement import Figure, Unit, figure_of
from pacha.annotation.disagreement import (
    PersonAnswer,
    SpeciesTaxa,
    people_disagree,
    position_of,
)
from pacha.shared_kernel.dtos import (
    ConfusedPair,
    DisagreeingSequence,
    FieldAlphaFigure,
    PersonShare,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    AssignmentKind,
    LevelOfMeasurement,
    NoAlphaReason,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.views import identifier_list

_ANSWERS: Final = (
    "SELECT f.id, f.sequence, a.id, a.classified_by, a.answer_kind, o.number_value,"
    " o.classification_timestamp, a.counted, a.state, m.kind FROM field_of_a_sequence f"
    " JOIN observation o ON o.field_of_a_sequence = f.id JOIN answer a ON a.id = o.id"
    " LEFT JOIN assignment m ON m.id = a.assignment WHERE f.field = ?"
    " AND f.sequence IN (SELECT value FROM json_each(?))"
    " AND (f.track IS NULL OR f.track NOT IN (SELECT removed FROM removal_record))"
    " ORDER BY a.id"
)

_NOT_VISIBLE_LABEL: Final = AnswerKind.NOT_VISIBLE.value
"""What a disagreement lists for a person who said that the media do not show the value."""


@dataclass(frozen=True, slots=True)
class Given:
    """One counted answer of an annotation batch on one field row.

    Attributes:
        row: The field row the answer is on.
        sequence: The row's sequence.
        author: The person who answered.
        kind: Whether she gave a value, said not visible, or said she cannot tell.
        number: The number of a count field, or None.
        values: The values she chose.
        given_at: When she answered, which a value added later cannot precede (D-688).
    """

    row: FieldOfASequenceId
    sequence: SequenceId
    author: PersonId
    kind: AnswerKind
    number: float | None
    values: frozenset[FieldValueId]
    given_at: dt.datetime


@dataclass(frozen=True, slots=True)
class ListedValue:
    """A value of the field's list, in the field's order.

    Attributes:
        identifier: The value's identifier.
        name: Its name as its author wrote it.
        added_at: When the organisation added it.
    """

    identifier: FieldValueId
    name: str
    added_at: dt.datetime


@dataclass(frozen=True, slots=True)
class FieldReading:  # pylint: disable=too-many-instance-attributes  # One field's reading.
    """What Annotation's file holds about one field over a scope's sequences.

    Attributes:
        field: The observation field.
        level: Its level of measurement.
        several_values: Whether an answer may choose several values, as the behaviour does.
        values: The values of its list, in order.
        answers: The answers that count.
        discarded: How many answers a discard left out.
        left_out: How many answers of review batches or Superseded ones were left out.
        labels: What each taxon text that the answers name is called, by that text.
    """

    field: ObservationFieldId
    level: LevelOfMeasurement
    several_values: bool
    values: tuple[ListedValue, ...]
    answers: tuple[Given, ...]
    discarded: int
    left_out: int
    labels: Mapping[str, str]


def read_field(  # pylint: disable=too-many-locals  # One read that sorts each answer.
    connection: sqlite3.Connection, field: ObservationFieldId, sequences: Collection[SequenceId]
) -> FieldReading:
    """Read the answers of one field on the scope's sequences, sorted into those that count.

    Args:
        connection: The connection to Annotation's own file.
        field: The observation field.
        sequences: The sequences of the scope.

    Returns:
        The field's facts and its answers.
    """
    facts = connection.execute(
        "SELECT level_of_measurement, several_values FROM observation_field WHERE id = ?",
        (str(field),),
    ).fetchone()
    listed = tuple(
        ListedValue(
            FieldValueId(uuid.UUID(str(identifier))),
            _text_of(name),
            dt.datetime.fromisoformat(str(added)),
        )
        for identifier, name, added in connection.execute(
            "SELECT id, name, added_at FROM field_value WHERE field = ? ORDER BY position, id",
            (str(field),),
        )
    )
    rows = connection.execute(_ANSWERS, (str(field), identifier_list(sequences))).fetchall()
    discarded = {
        str(row[0])
        for row in connection.execute(
            "SELECT answer FROM discard_discarded_answers WHERE answer IN"
            " (SELECT value FROM json_each(?))",
            (identifier_list(str(row[2]) for row in rows),),
        )
    }
    chosen: dict[str, set[FieldValueId]] = defaultdict(set)
    for observation, value in connection.execute(
        "SELECT observation, field_value FROM observation_values WHERE observation IN"
        " (SELECT value FROM json_each(?))",
        (identifier_list(str(row[2]) for row in rows),),
    ):
        chosen[str(observation)].add(FieldValueId(uuid.UUID(str(value))))
    counted, left_out, gone = [], 0, 0
    for row, sequence, answer, author, kind, number, given, flag, state, assigned in rows:
        if str(answer) in discarded:
            gone += 1
        elif state != AnswerState.CURRENT.value or assigned != AssignmentKind.ANNOTATION.value:
            left_out += 1
        elif flag:
            counted.append(
                Given(
                    FieldOfASequenceId(uuid.UUID(str(row))),
                    SequenceId(uuid.UUID(str(sequence))),
                    PersonId(uuid.UUID(str(author))),
                    AnswerKind(str(kind)),
                    None if number is None else float(number),
                    frozenset(chosen.get(str(answer), ())),
                    dt.datetime.fromisoformat(str(given)),
                )
            )
    return FieldReading(
        field=field,
        level=LevelOfMeasurement(str(facts[0]))
        if facts and facts[0]
        else LevelOfMeasurement.NOMINAL,
        several_values=bool(facts and facts[1]),
        values=listed,
        answers=tuple(counted),
        discarded=gone,
        left_out=left_out,
        labels={
            **{str(value.identifier): value.name for value in listed},
            **{
                str(group): str(name)
                for group, name in connection.execute("SELECT id, name FROM taxonomic_group")
            },
        },
    )


def _text_of(column: object) -> str:
    """Read the original of a stored wording, or the text itself when the column is plain text."""
    try:
        wording = json.loads(str(column))
    except json.JSONDecodeError:
        return str(column)
    original = wording.get("original") if isinstance(wording, dict) else None
    return str(original) if original else str(column)


def _by_row(answers: Collection[Given]) -> dict[FieldOfASequenceId, dict[PersonId, Given]]:
    """Group the counted answers by field row, one answer for each person."""
    rows: dict[FieldOfASequenceId, dict[PersonId, Given]] = defaultdict(dict)
    for answer in answers:
        rows[answer.row].setdefault(answer.author, answer)
    return rows


def _answer_of(given: Given) -> PersonAnswer:
    return PersonAnswer(given.author, given.kind, given.values, given.number)


def _units_of_field(
    reading: FieldReading, rank: TaxonRank | None, taxa: Mapping[FieldValueId, SpeciesTaxa]
) -> list[Unit]:
    """Build one unit for each field row, with the value that each person gave at the level."""
    order = {value.identifier: place for place, value in enumerate(reading.values)}
    units = []
    for people in _by_row(reading.answers).values():
        values: list[Hashable] = []
        for given in people.values():
            if given.kind is AnswerKind.UNKNOWN:
                continue
            if reading.level is LevelOfMeasurement.NOMINAL:
                values.append(position_of(_answer_of(given), rank, taxa))
            elif reading.level is LevelOfMeasurement.RATIO:
                if given.number is not None:
                    values.append(given.number)
            elif given.kind is AnswerKind.VALUE and len(given.values) == 1:
                # The ordinal values sit in the order of the list, and «No se ve» has no place in it
                # (UC-09 rules, D-793).
                values.append(float(order[next(iter(given.values))]))
        units.append(Unit(next(iter(people.values())).sequence, tuple(values)))
    return units


def _units_of_value(reading: FieldReading, value: ListedValue) -> list[Unit]:
    """Build the units of one value: whether each person gave it or not (UC-09 rules, D-794).

    An answer given before the organisation added the value stays out, since it cast no vote on it
    (D-688, D-804).
    """
    units = []
    for people in _by_row(reading.answers).values():
        gave = [
            int(value.identifier in given.values)
            for given in people.values()
            if given.kind is not AnswerKind.UNKNOWN and given.given_at >= value.added_at
        ]
        units.append(Unit(next(iter(people.values())).sequence, tuple(gave)))
    return units


def _smallest_share(units: Collection[Unit]) -> float:
    counts = Counter(each for unit in units if len(unit.values) > 1 for each in unit.values)
    return min(counts.values()) / sum(counts.values()) if counts else 0.0


def _shares(reading: FieldReading) -> tuple[float, float | None, tuple[PersonShare, ...]]:
    """Give the share of unknown answers, of not visible ones and each person's unknowns."""
    every = [answer for people in _by_row(reading.answers).values() for answer in people.values()]
    unknown = sum(1 for each in every if each.kind is AnswerKind.UNKNOWN)
    hidden = sum(1 for each in every if each.kind is AnswerKind.NOT_VISIBLE)
    per_person: dict[PersonId, list[bool]] = defaultdict(list)
    for each in every:
        per_person[each.author].append(each.kind is AnswerKind.UNKNOWN)
    return (
        unknown / len(every) if every else 0.0,
        None
        if reading.level is not LevelOfMeasurement.ORDINAL
        else (hidden / len(every) if every else 0.0),
        tuple(
            PersonShare(person=person, share=sum(flags) / len(flags))
            for person, flags in sorted(per_person.items(), key=lambda each: str(each[0]))
        ),
    )


def _figure(reading: FieldReading, value: ListedValue | None, figure: Figure) -> FieldAlphaFigure:
    unknown, hidden, by_person = _shares(reading)
    return FieldAlphaFigure(
        field=reading.field,
        value=None if value is None else value.name,
        level_of_measurement=LevelOfMeasurement.NOMINAL if value else reading.level,
        alpha=figure.alpha,
        interval_low=figure.low,
        interval_high=figure.high,
        chance_below_lines=figure.chance_below,
        raw_agreement=figure.raw_agreement,
        mark=figure.mark,
        sequences_with_several_answers=figure.several,
        sequences_with_one_answer=figure.single,
        discarded_answers=reading.discarded,
        review_or_superseded_answers=reading.left_out,
        unknown_share=unknown,
        not_visible_share=hidden,
        unknown_share_by_person=by_person,
        no_alpha_reason=figure.reason,
        latest_version_figure=None,
    )


def alpha_figures(
    reading: FieldReading, rank: TaxonRank | None, taxa: Mapping[FieldValueId, SpeciesTaxa]
) -> tuple[FieldAlphaFigure, ...]:
    """Measure one field: one alpha at its level, or one for each value when it takes several.

    Args:
        reading: The field's answers over the scope.
        rank: The rank at which two species answers agree; None means the species.
        taxa: What the species list says about each value.

    Returns:
        One figure for the field, or one for each value of a field that takes several values.
    """
    name = str(reading.field)
    if not reading.several_values:
        units = _units_of_field(reading, rank, taxa)
        figure = figure_of(
            units, reading.level, seed_name=name, smallest_share=_smallest_share(units)
        )
        return (_figure(reading, None, figure),)
    figures = []
    for value in reading.values:
        units = _units_of_value(reading, value)
        figure = figure_of(
            units,
            LevelOfMeasurement.NOMINAL,
            seed_name=f"{name}/{value.identifier}",
            smallest_share=min(_smallest_share(units), 1.0 - _smallest_share(units)),
        )
        gave = any(each == 1 for unit in units for each in unit.values)
        if figure.reason is not None and not gave and figure.several:
            figure = replace_reason(figure)
        figures.append(_figure(reading, value, figure))
    return tuple(figures)


def replace_reason(figure: Figure) -> Figure:
    """Say that no answer gives a value, in place of saying that every answer gives the same one.

    Args:
        figure: A figure with no alpha whose pairs all hold the same value.

    Returns:
        The same figure with the reason «no answer gives the value» (UC-09 V2).
    """
    return replace(figure, reason=NoAlphaReason.NO_ANSWER_GIVES_VALUE)


def has_pairs(reading: FieldReading) -> bool:
    """Tell whether any sequence of the scope holds answers of more than one person on the field.

    A blind batch gives each person tracks of her own, so two people who both answered one
    sequence may share no field row (UC-02 V17). The rule counts the people of a sequence.

    Args:
        reading: The field's answers over the scope.

    Returns:
        True when two people or more answered one sequence; an unknown counts as an answer here,
        since the rule of UC-09 E1 counts people who answered, not values.
    """
    people: dict[SequenceId, set[PersonId]] = defaultdict(set)
    for given in reading.answers:
        people[given.sequence].add(given.author)
    return any(len(each) > 1 for each in people.values())


def left_out_of(reading: FieldReading) -> int:
    """Give the answers that the measure left out on the field, which UC-09 E1 reports.

    Args:
        reading: The field's answers over the scope.

    Returns:
        The discarded answers plus those of review batches and the Superseded ones.
    """
    return reading.discarded + reading.left_out


def disagreements(
    reading: FieldReading, rank: TaxonRank | None, taxa: Mapping[FieldValueId, SpeciesTaxa]
) -> tuple[tuple[DisagreeingSequence, ...], tuple[ConfusedPair, ...]]:
    """List the field rows where people disagree and the pairs of values most often confused.

    Args:
        reading: The field's answers over the scope.
        rank: The rank at which two species answers agree; None means the species.
        taxa: What the species list says about each value.

    Returns:
        The sequences with the values given, in the order of their identifiers, and the pairs
        with the number of sequences that each explains, the most frequent first.
    """
    found: list[DisagreeingSequence] = []
    pairs: Counter[tuple[str, str]] = Counter()
    for people in _by_row(reading.answers).values():
        answers = [_answer_of(each) for each in people.values()]
        if not people_disagree(answers, rank, taxa):
            continue
        said = sorted(
            {
                _label(reading, each, rank, taxa)
                for each in answers
                if each.kind is not AnswerKind.UNKNOWN
            }
        )
        found.append(
            DisagreeingSequence(
                sequence=next(iter(people.values())).sequence,
                field=reading.field,
                values=frozenset(said),
            )
        )
        pairs.update(combinations(said, 2))
    ordered = sorted(pairs.items(), key=lambda each: (-each[1], each[0]))
    return (
        tuple(sorted(found, key=lambda each: str(each.sequence))),
        tuple(
            ConfusedPair(field=reading.field, value_a=a, value_b=b, sequences_explained=n)
            for (a, b), n in ordered
        ),
    )


def _label(
    reading: FieldReading,
    answer: PersonAnswer,
    rank: TaxonRank | None,
    taxa: Mapping[FieldValueId, SpeciesTaxa],
) -> str:
    """Name what a person's answer says, as the screen lists a disagreement."""
    position = position_of(answer, rank, taxa)
    if answer.kind is AnswerKind.NOT_VISIBLE:
        return _NOT_VISIBLE_LABEL
    if position.number is not None:
        return f"{position.number:g}"
    return " + ".join(sorted(reading.labels.get(taxon, taxon) for taxon in position.taxa))


def hidden_value_lines(
    reading: FieldReading, rank: TaxonRank | None, taxa: Mapping[FieldValueId, SpeciesTaxa]
) -> tuple[FieldAlphaFigure, ...]:
    """Give the lines of the values that no alpha measures, which tell every sequence's answer.

    A value that every answer gives, or that none gives, gets no alpha, and its line shows what
    each person answered. A coordinator who is also an expert sees such a line only after a warning
    (UC-09 V2, V3).

    Args:
        reading: The field's answers over the scope.
        rank: The rank at which two species answers agree; None means the species.
        taxa: What the species list says about each value.

    Returns:
        The figures that have a reason for having no alpha; none for a field that takes one value.
    """
    if not reading.several_values:
        return ()
    return tuple(each for each in alpha_figures(reading, rank, taxa) if each.no_alpha_reason)
