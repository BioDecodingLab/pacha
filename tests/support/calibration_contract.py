"""A founded organisation whose experts confirmed two fields, and the bindings of the calibration.

The scene founds the organisation and gives it an expert and an annotator who agree on two Final
fields: the species field, on an invented species of an invented species group, and the sex. No
merged task writes Final fields with their answers from records yet, so the scene writes their
rows, as the answers' handlers and the rule would. The annotator is the only annotator with
checked answers, so her figures reach 1 and the bound of her range holds them at 0.99 (D-708).
The preview is what the checked answers teach on this computer, as get_calibration_preview will
give it, with one drawing weight, one model precision and one audit finding beside.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.annotation import domain
from pacha.annotation.calibration_records import CalibrationReads
from pacha.annotation.checked_answers import CheckedAnswers
from pacha.annotation.defaults import FieldRole, RuleValues
from pacha.annotation.rule_records import RuleReads
from pacha.shared_kernel.dtos import (
    AuditFinding,
    CalibrationPreview,
    FieldReliability,
    GroupReliability,
    ModelPrecisionFigure,
    PersonWeights,
)
from pacha.shared_kernel.enumerations import AnswerKind, AuditModel, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldOfASequenceId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, make_record, new_record_id
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.by_hand import RowsByHand
from tests.support.rule_contract import RuleScene

_MODEL = ModelId(uuid.UUID("6f0b4a9e-31c7-4f55-9d0e-2b7a1c5e8d30"))
"""An invented model whose precision the preview carries."""


def answer_by_hand(
    rows: sqlite3.Connection | RowsByHand,
    place: tuple[SequenceId, FieldOfASequenceId],
    voter: tuple[PersonId, Role],
    at: str,
    value: FieldValueId | None,
) -> ObservationId:
    """Write a counted answer, as its handler and the judge would.

    Args:
        rows: Writes the rows, inside a transaction.
        place: The sequence and the field that it answers.
        voter: Who answers, and the role that the answer keeps.
        at: The instant at which she gave it and at which it arrived.
        value: The value that it names, or None for «No se ve».

    Returns:
        The answer.
    """
    answer = ObservationId(uuid.uuid4())
    rows.execute(
        "INSERT INTO observation (id, classification_method, classification_timestamp, arrived_at,"
        " number_value, sequence, field_of_a_sequence, named_individual)"
        " VALUES (?, 'human', ?, ?, NULL, ?, ?, NULL)",
        (str(answer), at, at, str(place[0]), str(place[1])),
    )
    kind = AnswerKind.NOT_VISIBLE if value is None else AnswerKind.VALUE
    rows.execute(
        "INSERT INTO answer (id, answer_kind, flagged, time_estimated, author_role, counted,"
        " accepted_proposal, locked, not_blind, blanked, state, classified_by, picked_views,"
        " accepted_from) VALUES (?, ?, 0, 0, ?, 1, 0, 0, 0, 0, 'Current', ?, '[]', '[]')",
        (str(answer), kind.value, voter[1].value, str(voter[0])),
    )
    if value is not None:
        rows.execute("INSERT INTO observation_values VALUES (?, ?)", (str(answer), str(value)))
    return answer


@dataclass
class CalibrationScene:
    """A founded organisation with two fields that an expert confirmed.

    Attributes:
        rules: The founded organisation, with its coordinator, species and species group.
        expert: The expert who confirmed both fields.
        annotator: The annotator whose answers the expert checked.
        sex_field: The Final sex field of the sequence, which the audit doubts.
        other_sex: The sex value that the audit prefers on it.
    """

    rules: RuleScene
    expert: PersonId
    annotator: PersonId
    sex_field: FieldOfASequenceId
    other_sex: FieldValueId

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.rules.world

    @classmethod
    def found(cls, world: PartitionWorld) -> Self:
        """Found the organisation and confirm one species field and one sex field.

        Args:
            world: A fresh world.

        Returns:
            The scene.
        """
        rules = RuleScene.found(world)
        expert, annotator = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
        world.people.give(expert, Role.EXPERT)
        world.people.give(annotator, Role.ANNOTATOR)
        if not world.rows("SELECT 1 FROM species WHERE id = ?", str(rules.species)):
            rules.add_species_row(rules.species, "Cuniculus inventus")
        rules.place(rules.species)
        sex = rules.field(FieldRole.SEX)
        values = [
            FieldValueId(uuid.UUID(str(value)))
            for (value,) in world.rows(
                "SELECT id FROM field_value WHERE field = ? ORDER BY id", str(sex)
            )
        ]
        sequence = SequenceId(uuid.uuid4())
        scene = cls(rules, expert, annotator, FieldOfASequenceId(uuid.uuid4()), values[1])
        scene.confirm(sequence, rules.field(FieldRole.SPECIES), FieldValueId(rules.species))
        scene.confirm(sequence, sex, values[0], field=scene.sex_field)
        return scene

    def confirm(
        self,
        sequence: SequenceId,
        observation_field: object,
        value: FieldValueId,
        *,
        field: FieldOfASequenceId | None = None,
        voters: tuple[tuple[PersonId, Role], ...] = (),
    ) -> FieldOfASequenceId:
        """Write a Final field on which the expert and the annotator both gave its value.

        Args:
            sequence: The sequence.
            observation_field: The observation field.
            value: The Final value, which both answers name.
            field: The field's identifier; a new one by default.
            voters: The people who answer it with their roles; the expert and the annotator
                by default.

        Returns:
            The field.
        """
        field = FieldOfASequenceId(uuid.uuid4()) if field is None else field
        arrived = to_column(self.world.clock.now() - dt.timedelta(days=1))
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_of_a_sequence (id, state, final_kind, lead,"
                " answers_still_needed, needs_another_expert, final_under_waiver,"
                " names_sensitive_species, disputed_blank, refused, arrived_at, sequence,"
                " shown_by, field)"
                " VALUES (?, 'Final', 'value', 5.0, 0, 0, 0, 0, 0, 0, ?, ?, '[]', ?)",
                (str(field), SEEDED_ARRIVAL, str(sequence), str(observation_field)),
            )
            connection.execute(
                "INSERT INTO field_of_a_sequence_final_values VALUES (?, ?)",
                (str(field), str(value)),
            )
            given = voters or ((self.expert, Role.EXPERT), (self.annotator, Role.ANNOTATOR))
            for voter in given:
                answer_by_hand(connection, (sequence, field), voter, str(arrived), value)
        return field

    def preview(self) -> CalibrationPreview:
        """Compute the preview as get_calibration_preview will: what the checked answers teach.

        Returns:
            The preview, with its identifier made at the clock's time now.
        """
        connection = self.world.own.connection
        organisation = self.world.people.organisation
        rule = RuleReads(connection).in_force(organisation)
        assert rule is not None
        learned = CheckedAnswers(connection).learn(organisation, rule.values)
        values = learned.values()
        counted = CalibrationReads(connection).counted(organisation)
        return CalibrationPreview(
            calibration=CalibrationId(new_record_id(self.world.clock.now())),
            replaces=None if counted is None else counted[0],
            rule_version=rule.number,
            group_reliabilities=tuple(
                GroupReliability(
                    person=row.person,
                    group=row.species_group,
                    record=row.value,
                    reliability=row.value,
                    in_use=0.8,
                    easy_score=row.easy_score or 0.0,
                    hard_score=row.hard_score or 0.0,
                    at_bound=row.at_bound,
                )
                for row in values.group_reliabilities
            ),
            field_reliabilities=tuple(
                FieldReliability(
                    person=row.person,
                    field=row.field,
                    record=row.value,
                    reliability=row.value,
                    in_use=0.8,
                    easy_score=row.easy_score or 0.0,
                    hard_score=row.hard_score or 0.0,
                    at_bound=row.at_bound,
                )
                for row in values.field_reliabilities
            ),
            drawing_weights=(
                PersonWeights(person=self.annotator, box_weight=11.0, span_weight=2.0),
            ),
            model_precisions=(
                ModelPrecisionFigure(model=_MODEL, category=str(self.other_sex), precision=0.9),
            ),
            flagged_annotators=frozenset({self.annotator}),
            become_final=(),
            stop_being_final=(),
            audit=(finding_on(self.sex_field, self.other_sex),),
            since_first_computed=None,
        )

    def land_written(self) -> list[Record]:
        """Land the records of the last act that the service wrote, as the cloud store would."""
        records = list(self.world.outbox.appended[-1])
        self.world.arrive(*records)
        return records

    def counted_calibration(self) -> None:
        """Land a first calibration, a return to the roles' starting values, which counts."""
        self.world.service.return_to_calibration(self.rules.coordinator, None)
        self.land_written()

    def answer_after(self, preview: CalibrationPreview, *, foreign: bool = False) -> None:
        """Write an answer that arrives after the preview was computed (UC-47 E5).

        Args:
            preview: The preview she reviews.
            foreign: Whether the answer goes to a field of another organisation.
        """
        later = to_column(self.world.clock.now() + dt.timedelta(hours=1))
        if foreign:
            asked = foreign_field(self.world, self.rules.field(FieldRole.SEX))
            self.world.give_field_of_a_sequence(SequenceId(uuid.uuid4()), asked)
            field = self.world.rows(
                "SELECT id, sequence FROM field_of_a_sequence WHERE field = ?", str(asked)
            )[0]
        else:
            field = self.world.rows("SELECT id, sequence FROM field_of_a_sequence ORDER BY id")[0]
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', ?, ?, NULL, ?, ?, NULL)",
                (str(uuid.uuid4()), later, later, str(field[1]), str(field[0])),
            )
        del preview  # The answer's arrival follows the preview's time, which the clock gives.

    def row(self, statement: str, *parameters: str) -> tuple[object, ...] | None:
        """Read one row, or None.

        Args:
            statement: The query.
            *parameters: Its parameters.

        Returns:
            The first row.
        """
        rows = self.world.rows(statement, *parameters)
        return rows[0] if rows else None


@dataclass
class _Binding:
    """What the four bindings share: the scene and the digest of its state."""

    scene: CalibrationScene

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a founded organisation with two confirmed fields.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(CalibrationScene.found(world))

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return self.scene.rules.digest()

    def is_coordinator(self, person: object) -> bool:
        """Tell whether a person holds the coordinator role (P1).

        Args:
            person: The person.

        Returns:
            True for a coordinator.
        """
        reading = self.scene.world.people.get_person(PersonId(uuid.UUID(str(person))))
        return Role.COORDINATOR in reading.roles_in_force


def preview_parts_exist(scene: CalibrationScene, preview: CalibrationPreview) -> bool:
    """Tell whether the calibration it replaces and every group and field of a preview exist (P2).

    The people view knows every person who answered, and no view of the models reaches
    Annotation, so a model counts as known.

    Args:
        scene: The scene.
        preview: The preview.

    Returns:
        True when every part exists.
    """
    replaced = preview.replaces is None or scene.row(
        "SELECT 1 FROM calibration WHERE id = ?", str(preview.replaces)
    )
    groups = all(
        scene.row("SELECT 1 FROM species_group WHERE id = ?", str(row.group))
        for row in preview.group_reliabilities
    )
    fields = all(
        scene.row("SELECT 1 FROM observation_field WHERE id = ?", str(row.field))
        for row in preview.field_reliabilities
    )
    return bool(replaced) and groups and fields


def confirmed_exists(scene: CalibrationScene) -> bool:
    """Tell whether an expert-confirmed field is in the local store (P3)."""
    learned = CheckedAnswers(scene.world.own.connection).learn(
        scene.world.people.organisation, _rule_values(scene)
    )
    return not learned.nothing_to_learn


def _rule_values(scene: CalibrationScene) -> RuleValues:
    rule = RuleReads(scene.world.own.connection).in_force(scene.world.people.organisation)
    assert rule is not None
    return rule.values


def call_of(scene: CalibrationScene, operation: str, **arguments: object) -> Call:
    """Give the call of one operation on the scene's service.

    Args:
        scene: The scene.
        operation: The operation, which names nothing here; the test calls it.
        **arguments: The arguments by name.

    Returns:
        The call.
    """
    del operation  # The contract names the operation; the call carries only the arguments.
    return Call(scene.world.service, arguments)


def foreign_field(world: PartitionWorld, field: ObservationFieldId) -> ObservationFieldId:
    """Copy an observation field into another organisation, which the calibration never reads.

    Args:
        world: The wired module.
        field: The field to copy.

    Returns:
        The copy.
    """
    copy = ObservationFieldId(uuid.uuid4())
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation_field (id, name, description, kind, several_values,"
            " answer_granularity, level_of_measurement, fixed, retired, readers, model_on,"
            " camtrap_column, has_standard_column, models, organisation) SELECT ?, name,"
            " description, kind, several_values, answer_granularity, level_of_measurement,"
            " fixed, retired, readers, model_on, camtrap_column, has_standard_column, models,"
            " ? FROM observation_field WHERE id = ?",
            (str(copy), str(uuid.uuid4()), str(field)),
        )
    return copy


def clause_number(clause: Clause) -> str:
    """Give a clause's identifier, such as Q7."""
    return clause.identifier


def finding_on(doubted: FieldOfASequenceId, preferred: FieldValueId) -> AuditFinding:
    """Give the finding by which MACE, 81% sure, prefers another value on a field.

    Args:
        doubted: The Final field.
        preferred: The value that the model prefers.

    Returns:
        The finding.
    """
    return AuditFinding(
        field=doubted,
        sentence="disagreement of the audit",
        found_by=AuditModel.MACE,
        confidence=0.81,
        preferred_value=preferred,
    )


def calibration_of(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test names each part of the record it lands.
    scene: CalibrationScene,
    people: list[PersonId],
    value: float,
    replaced: CalibrationId | None,
    *,
    field_role: FieldRole = FieldRole.SEX,
    author: PersonId | None = None,
) -> Record:
    """Sign a calibration that sets one figure on one field for each person, outside the service.

    Args:
        scene: The scene.
        people: The people it weighs.
        value: The figure of each.
        replaced: The calibration it replaces.
        field_role: The default field that the figures weigh; the sex by default.
        author: The coordinator who signs it; the scene's own by default.

    Returns:
        Its record, which waits for its arrival.
    """
    weighed = scene.rules.field(field_role)
    values = domain.CalibrationValues(
        field_reliabilities=tuple(one_figure(person, value, weighed) for person in people)
    )
    return signed_calibration(scene.rules, values, replaced, author=author)


def one_figure(
    person: PersonId, value: float, field: ObservationFieldId
) -> domain.FieldReliability:
    """Give a person the same figure on a field for its easy and its hard answers.

    Args:
        person: The person.
        value: Her figure.
        field: The observation field that it weighs.

    Returns:
        The figure, which no bound of her role's range holds.
    """
    return domain.FieldReliability(
        person=person,
        value=value,
        easy_score=value,
        hard_score=value,
        at_bound=False,
        field=field,
    )


def signed_calibration(
    rules: RuleScene,
    values: domain.CalibrationValues,
    replaced: CalibrationId | None = None,
    *,
    author: PersonId | None = None,
) -> Record:
    """Sign a calibration with the given values under the version in force, outside the service.

    Args:
        rules: The founded organisation.
        values: The figures of the calibration.
        replaced: The calibration it replaces.
        author: The coordinator who signs it; the organisation's own by default.

    Returns:
        Its record, which waits for its arrival.
    """
    world = rules.world
    signer = author or rules.coordinator
    rule = RuleReads(world.own.connection).in_force(world.people.organisation)
    assert rule is not None
    calibration = domain.Calibration.create(rule, signer, world.clock.now(), replaced, None, values)
    return make_record(
        world.clock,
        record_type="Calibration",
        version=1,
        author=signer,
        key=world.key,
        body=calibration.body(),
    )
