"""Observation fields for Annotation's tests: drafts, a founded organisation and its acts.

The scene lives in the world of tests/support/annotation.py, whose service writes records through
the real outbox and whose subscriber derives the rows (D-1056). A founding record gives the
organisation its six default fields, so a test meets the names that PACHA gave (UC-43). The
fields, values and units here are invented (D-1082, C32 of D-1070).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol, Self

from pydantic import JsonValue

from pacha.annotation.domain import (
    FieldConsensusSetting,
    NumberField,
    NumberFieldSetting,
    ObservationField,
    SpeciesConsensusSetting,
    TaxonomicGroup,
    ThreatCategoryProposal,
)
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_records import (
    FIELD_VALUE,
    SPECIES,
    FieldValueHandler,
    ObservationFieldHandler,
    SettingHandler,
)
from pacha.annotation.field_rules import is_given, level_for
from pacha.annotation.value_records import TaxonomicGroupHandler, ThreatCategoryProposalHandler
from pacha.shared_kernel.dtos import LocalisedText, NumberRange, ObservationFieldDraft, ValueDraft
from pacha.shared_kernel.enumerations import AnswerGranularity, FieldKind, InterfaceLanguage, Role
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, PersonId, RecordId
from pacha.shared_kernel.records import Record, new_record_id
from pacha.shared_kernel.values import Interval
from tests.support.annotation import KEY, PartitionWorld
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.coordinators import FakeCoordinators

EXPERT: Final = PersonId(uuid.UUID(int=51))
COORDINATOR: Final = PersonId(uuid.UUID(int=52))
VOLUNTEER: Final = PersonId(uuid.UUID(int=53))
_NAMES: Final = "SELECT json_extract(name, '$.original') FROM {} ORDER BY id"
SPANISH: Final = InterfaceLanguage.SPANISH
ENGLISH: Final = InterfaceLanguage.ENGLISH


def value_row(
    name: str,
    *,
    english: str | None = None,
    definition: str | None = None,
    camtrap_term: str | None = None,
) -> ValueDraft:
    """Make one row of a list of values, with an optional English name and definition.

    Args:
        name: The value's name in Spanish.
        english: Its English name, or None for none.
        definition: Its one-line definition in Spanish, or None.
        camtrap_term: The Camtrap DP term it exports as, or None.

    Returns:
        The row.
    """
    return ValueDraft(
        name=name,
        original_language=SPANISH,
        name_translations=()
        if english is None
        else (LocalisedText(language=ENGLISH, text=english),),
        definitions=()
        if definition is None
        else (LocalisedText(language=SPANISH, text=definition),),
        camtrap_term=camtrap_term,
        scientific_name=None,
        taxon_class=None,
        taxon_order=None,
        taxon_family=None,
        iucn_category=None,
        national_category=None,
        feeding_guild=None,
    )


def draft(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A draft has many parts, and a test gives the few that it needs.
    name: str,
    *,
    english: str | None = None,
    kind: FieldKind = FieldKind.LIST_OF_VALUES,
    values: tuple[ValueDraft, ...] = (),
    description: str = "",
    several: bool | None = None,
    granularity: AnswerGranularity = AnswerGranularity.ONE_ANSWER_PER_ANIMAL,
    depends_on: frozenset[ObservationFieldId] = frozenset(),
) -> ObservationFieldDraft:
    """Make the draft of a list field, an individual field or a species field.

    Args:
        name: The field's name in Spanish.
        english: Its English name, or None.
        kind: The kind; a number field takes ``number_draft``.
        values: The rows of its list.
        description: What it records, or empty.
        several: Whether one answer takes several values; None for no choice.
        granularity: One answer per animal, or time ranges.
        depends_on: The fields it depends on.

    Returns:
        The draft.
    """
    return ObservationFieldDraft(
        name=name,
        original_language=SPANISH,
        name_translations=()
        if english is None
        else (LocalisedText(language=ENGLISH, text=english),),
        description=description,
        kind=kind,
        values=values,
        values_per_answer=several,
        answer_granularity=granularity,
        unit=None,
        range=None,
        tolerance=None,
        depends_on=depends_on,
    )


def number_draft(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A number field's draft has many parts, and a test gives the few that it needs.
    name: str,
    *,
    unit: str = "cm",
    lowest: float = 0.0,
    highest: float = 120.0,
    tolerance: float = 2.0,
    depends_on: frozenset[ObservationFieldId] = frozenset(),
) -> ObservationFieldDraft:
    """Make the draft of a number field with its unit, range and tolerance (D-803).

    Args:
        name: The field's name in Spanish.
        unit: The unit of its answers.
        lowest: The lowest answer.
        highest: The highest answer.
        tolerance: How far an answer may lie from the weighted median and still agree.
        depends_on: The fields it depends on.

    Returns:
        The draft.
    """
    return draft(name, kind=FieldKind.NUMBER, depends_on=depends_on).model_copy(
        update={
            "unit": unit,
            "range": NumberRange(lowest=lowest, highest=highest),
            "tolerance": tolerance,
        }
    )


class _Entity(Protocol):
    """What the service reads of an entity to write its record."""

    @property
    def record(self) -> RecordId:
        """The identifier of the version's record."""

    @property
    def record_type(self) -> str:
        """The type of the record."""

    def body(self) -> dict[str, JsonValue]:
        """Write the entity as its record's body."""


@dataclass
class FieldScene:
    """One computer of a founded organisation, with an expert and a coordinator who change fields.

    Attributes:
        world: The wired module, whose people view knows the expert and the coordinator.
    """

    world: PartitionWorld

    @classmethod
    @contextmanager
    def open(
        cls,
        folder: Path,
        *,
        founding: Record | None = None,
        key: ComputerKeyId = KEY,
        coordinated: bool = True,
    ) -> Iterator[Self]:
        """Open a world whose organisation PACHA founded, and close its files at the end.

        Args:
            folder: A folder of the test's own.
            founding: The founding record to land; None makes one. Two computers of one
                organisation land the same record, so both derive the same default rows.
            key: This computer's key, which signs the record files that the test writes.
            coordinated: Whether the people view tells who was a coordinator at an arrival;
                False wires no reader, as a module without that view would be.

        Yields:
            The scene.
        """
        # The coordinator signs the acts that only a coordinator may, and her grant holds at every
        # arrival (UC-43 V5, V7).
        with PartitionWorld.open(
            folder, key=key, coordinators=FakeCoordinators({COORDINATOR}) if coordinated else None
        ) as world:
            world.people.organisation = ORGANISATION
            world.people.give(EXPERT, Role.EXPERT)
            world.people.give(COORDINATOR, Role.COORDINATOR, Role.EXPERT)
            world.people.give(VOLUNTEER, Role.ANNOTATOR)
            world.arrive(founding_record(world.clock) if founding is None else founding)
            yield cls(world)

    def create(
        self, new_field: ObservationFieldDraft, *, member: PersonId = EXPERT
    ) -> ObservationFieldId:
        """Save a new field through the service.

        Args:
            new_field: Its draft.
            member: The person who saves it.

        Returns:
            Its identifier, read from the act's first record.
        """
        self.world.service.create_observation_field(member, new_field)
        return ObservationFieldId(uuid.UUID(str(self.last_act()[0].identifier)))

    def written_elsewhere(
        self, new_field: ObservationFieldDraft, *, member: PersonId = EXPERT
    ) -> list[Record]:
        """Make the records that another computer wrote for a draft, without this world's checks.

        The other computer did not see this world's names when its person saved, so its act may
        hold a name that this world holds already. The records land only when the test lands
        them, as the exchange lands another computer's file (D-370).

        Args:
            new_field: The draft that the other computer's person saved.
            member: The person who saved it there.

        Returns:
            The act's records, in the order of the service: the field, then its setting, then
            its values; none carries a verdict.
        """
        now = self.world.clock.now()
        created = ObservationField.create(
            ORGANISATION, new_field, level_for(new_field.kind), made_at=now
        )
        entities: list[_Entity] = [created]
        if isinstance(created, NumberField) and new_field.range is not None:
            entities.append(
                NumberFieldSetting.create(
                    RecordId(self.rule_in_force()),
                    created.id,
                    Interval(new_field.range.lowest, new_field.range.highest),
                    0.0 if new_field.tolerance is None else new_field.tolerance,
                    made_at=now,
                )
            )
        entities.extend(created.add_values(list(new_field.values), added_at=now))
        return [
            Record(
                identifier=entity.record,
                type=entity.record_type,
                version=1,
                author=member,
                key=KEY,
                time=now,
                superseded_record=getattr(entity, "supersedes", None),
                body=entity.body(),
            )
            for entity in entities
        ]

    def later_version(
        self,
        field: ObservationFieldId,
        *,
        at: dt.datetime,
        becoming: Callable[[ObservationField], ObservationField],
        author: PersonId = EXPERT,
    ) -> Record:
        """Make the record of the next version of a field, which no command writes yet.

        The version holds the whole field as ``becoming`` changes it, as the record of a change
        does (D-265). It replaces the field's version in force, except for the first change of a
        field that PACHA gave, which replaces nothing (D-580).

        Args:
            field: The field, which this world shows.
            at: The trusted time of the change.
            becoming: Gives the field as the new version holds it, from the version in force.
            author: The person who made it.

        Returns:
            The record, without a verdict, for a test to land or to save as waiting.
        """
        reading = FieldReads(self.world.own.connection).find(field)
        assert reading is not None, f"this world shows no field {field}"
        first_of_given = is_given(uuid.UUID(str(field))) and reading.version == 1
        later = dataclasses.replace(
            becoming(reading),
            version=reading.version + 1,
            record=RecordId(new_record_id(at)),
            supersedes=None if first_of_given else reading.record,
        )
        return Record(
            identifier=later.record,
            type=ObservationField.record_type,
            version=1,
            author=author,
            key=self.world.key,
            time=at,
            superseded_record=later.supersedes,
            body=later.body(),
        )

    def hand_again(self) -> None:
        """Hand every arrived record of a field, a value or a setting to its handler once more.

        A bus hands a record again after a crash between the handler and the checkpoint, so a
        handler must leave the rows as they are (C52 of D-1079).
        """
        handlers: dict[
            str,
            type[
                ObservationFieldHandler
                | FieldValueHandler
                | SettingHandler
                | TaxonomicGroupHandler
                | ThreatCategoryProposalHandler
            ],
        ] = {
            ObservationField.record_type: ObservationFieldHandler,
            FIELD_VALUE: FieldValueHandler,
            SPECIES: FieldValueHandler,
            NumberFieldSetting.record_type: SettingHandler,
            FieldConsensusSetting.record_type: SettingHandler,
            SpeciesConsensusSetting.record_type: SettingHandler,
            TaxonomicGroup.record_type: TaxonomicGroupHandler,
            ThreatCategoryProposal.record_type: ThreatCategoryProposalHandler,
        }
        with self.world.own.transaction():
            for arrived in self.world.history.arrivals.values():
                if arrived.record.type in handlers:
                    handlers[arrived.record.type](self.world.own).handle(
                        arrived.record, arrived.key
                    )

    def rule_in_force(self) -> uuid.UUID:
        """Give the identifier of the consensus rule version in force."""
        rows = self.world.rows(
            "SELECT id FROM consensus_rule WHERE organisation_ruled = ?", str(ORGANISATION)
        )
        return uuid.UUID(str(rows[0][0]))

    def last_act(self) -> tuple[Record, ...]:
        """Give the records of the last act, in the order the service wrote them."""
        return self.world.outbox.appended[-1]

    def acts_from(self, start: int = 0) -> list[Record]:
        """Give the records of every act from the one at ``start``, in order.

        Args:
            start: The number of the first act, counted from the world's first.

        Returns:
            The records.
        """
        return [record for act in self.world.outbox.appended[start:] for record in act]

    def names_of(self, table: str) -> list[str]:
        """Give the Spanish names that a table of names shows, in the order of its identifiers.

        Args:
            table: ``observation_field`` or ``field_value``, never input.

        Returns:
            The names.
        """
        statement = _NAMES.format(table)  # nosec B608 # The test names the table.
        return [str(row[0]) for row in self.world.rows(statement)]

    def field_named(self, name: str) -> ObservationFieldId:
        """Find a field by its Spanish name.

        Args:
            name: The name.

        Returns:
            The field's identifier.
        """
        rows = self.world.rows(
            "SELECT id FROM observation_field WHERE json_extract(name, '$.original') = ?", name
        )
        assert len(rows) == 1, f"{len(rows)} fields are named {name}"
        return ObservationFieldId(uuid.UUID(str(rows[0][0])))
