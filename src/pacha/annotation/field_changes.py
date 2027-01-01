"""One change of an observation field: its refusals and the versions it makes.

An expert or a coordinator saves the new values, the new wording, the other dependencies, the
retirements and the species that join or leave the list of species identified individually, all of
one field in one act (UC-43 Update, D-284). This module holds the part of that act that
reads the field and its neighbours and decides, so a test checks it without the outbox: the
service only signs the versions that ``versions`` gives and hands them over. The refusals follow
the order of the sequence diagram: a held name, a circle, current dependents (UC-43 E1, E9, E11).
"""

import datetime as dt
from dataclasses import dataclass
from typing import Self

from pacha.annotation.domain import FieldValue, ObservationField
from pacha.annotation.errors import DependencyCircle, FieldHasCurrentDependents, NameAlreadyHeld
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import (
    SpeciesName,
    TextPurpose,
    clashing_name,
    clashing_scientific_name,
    dependency_circle,
    level_for,
    name_dependents,
    refuse_unfit_change,
    reworded,
    texts_for,
    wording_of,
)
from pacha.shared_kernel.dtos import LocalisedText, ObservationFieldChange, ObservationFieldDraft
from pacha.shared_kernel.enumerations import AnswerGranularity, FieldKind, InterfaceLanguage
from pacha.shared_kernel.identifiers import ObservationFieldId, RecordId
from pacha.shared_kernel.values import MultilingualText


@dataclass(frozen=True, slots=True)
class SpeciesStanding:
    """What a person last saw of a species, which someone else may change meanwhile (UC-43 E4).

    Attributes:
        listed: True when it is on the list of species identified individually (D-284).
        retired: True once it is retired.
    """

    listed: bool
    retired: bool

    @classmethod
    def of(cls, species: FieldValue) -> Self:
        """Read the standing of a species, or of any value, from one of its versions.

        Args:
            species: The version.

        Returns:
            Its mark and whether it is retired.
        """
        return cls(listed=species.identified_individually, retired=species.retired)


@dataclass(frozen=True, slots=True)
class ChangedVersions:
    """The versions that one change makes, in the order of their records.

    Attributes:
        values: The values she added, then the values she changed, retired or moved onto or off
            the list of species identified individually.
        field: The next version of the field itself, or None when the change leaves the field as
            it is and only moves its values.
    """

    values: tuple[FieldValue, ...]
    field: ObservationField | None

    def in_record_order(self) -> tuple[FieldValue | ObservationField, ...]:
        """Give the versions in the order that the sequence diagram appends them.

        Returns:
            The added values, the changed values and then the field.
        """
        return (*self.values, *(() if self.field is None else (self.field,)))

    def field_record(self, unchanged: RecordId) -> RecordId:
        """Give the record of the field's version in force after the change is saved.

        Args:
            unchanged: The record of the version in force before.

        Returns:
            The new version's record, or ``unchanged`` when no version of the field was made.
        """
        return unchanged if self.field is None else self.field.record


@dataclass(frozen=True, slots=True)
class FieldChange:
    """What she wants to save for one field, with the wording that the change gives its texts.

    Attributes:
        field: The field in the version in force.
        changes: The change as the window sends it.
        name: The name after the change.
        description: The description after the change.
    """

    field: ObservationField
    changes: ObservationFieldChange
    name: MultilingualText
    description: MultilingualText | None

    @classmethod
    def of(cls, field: ObservationField, changes: ObservationFieldChange) -> Self:
        """Check that the change fits the field and write the texts that it gives the field.

        Args:
            field: The field in the version in force.
            changes: The change she wants to save.

        Returns:
            The change.

        Raises:
            InvalidInputError: The change breaks what the screen assures (``refuse_unfit_change``),
                or a text in the original language is empty.
        """
        refuse_unfit_change(
            changes,
            fixed=field.fixed,
            kind=field.kind,
            values=[each.id for each in field.values],
            retired=[each.id for each in field.values if each.retired],
        )
        name = reworded(field.name, texts_for(changes.text_changes, TextPurpose.NAME, None))
        description = reworded(
            field.description, texts_for(changes.text_changes, TextPurpose.DESCRIPTION, None)
        )
        return cls(field, changes, name, description)

    def lists_a_species(self) -> bool:
        """Tell whether the change puts a species on the list that was off it (D-284).

        Returns:
            True when at least one species that joins is not on the list yet.
        """
        joining = self.changes.species_joining_list
        return any(
            each.id in joining and not each.identified_individually for each in self.field.values
        )

    def refuse_held_names(self, reads: FieldReads) -> None:
        """Refuse a name that another field or another value holds, or a repeated scientific name.

        The names count in every language and whatever the capitals, and retired fields and
        values hold theirs (UC-43 E1, I-72). The check reads the rows of this computer only, and
        the arrival of an update judges no name yet: another computer may have taken a name that
        this one has not received. Task A15-VALUES (#736) adds the arrival rule for value names
        (UC-43 E1.1, D-370).

        Args:
            reads: The reads of the module's fields.

        Raises:
            NameAlreadyHeld: A new name or scientific name is held already, and the message
                names the field, value or species that holds it (UC-43 E1, step 1).
        """
        if self.name != self.field.name:
            holder = reads.find_holder(self.name, self.field.id)
            if holder is not None:
                message = (
                    f"the field «{holder.name.original}» holds the name «{self.name.original}»"
                    " in one of its languages"
                )
                raise NameAlreadyHeld(message)
        self._refuse_value_names()
        self._refuse_scientific_names(reads)

    def _refuse_value_names(self) -> None:
        kept: list[MultilingualText] = []
        new: list[MultilingualText] = []
        for value in self.field.values:
            wording = reworded(
                value.name, texts_for(self.changes.text_changes, TextPurpose.NAME, value.id)
            )
            (kept if wording == value.name else new).append(wording)
        new.extend(self._added_names())
        clash = clashing_name(kept, new)
        if clash is not None:
            message = (
                f"the value «{clash.holder}» of the field holds the name «{clash.written}» already"
                " (I-72)"
            )
            raise NameAlreadyHeld(message)

    def _added_names(self) -> list[MultilingualText]:
        return [
            wording_of(row.name, row.original_language, row.name_translations)
            for row in self.changes.added_values
            if row.name.strip()
        ]

    def _refuse_scientific_names(self, reads: FieldReads) -> None:
        if self.field.kind is not FieldKind.SPECIES:
            return
        added = [
            SpeciesName(
                common=wording_of(row.name, row.original_language, row.name_translations).original,
                scientific=row.scientific_name or "",
            )
            for row in self.changes.added_values
            if row.name.strip()
        ]
        clash = clashing_scientific_name(reads.species_names(), added)
        if clash is not None:
            message = (
                f"the species «{clash.holder}» holds the scientific name «{clash.written}» already"
                " (UC-43 E1)"
            )
            raise NameAlreadyHeld(message)

    def refuse_circle(self, reads: FieldReads) -> None:
        """Refuse new dependencies that make the field depend on itself.

        Args:
            reads: The reads of the module's fields.

        Raises:
            DependencyCircle: The chosen fields lead back to this field (UC-43 E9, I-14, D-805).
        """
        if self.changes.depends_on is None:
            return
        circle = dependency_circle(self.field.id, self.changes.depends_on, reads.dependencies())
        if circle is not None:
            names = [_name_of(reads, each) for each in circle]
            message = f"«{names[0]}» would depend on " + ", which depends on ".join(
                f"«{each}»" for each in names[1:]
            )
            raise DependencyCircle(message)

    def refuse_current_dependents(self, reads: FieldReads) -> None:
        """Refuse to retire a field while another current field depends on it.

        Args:
            reads: The reads of the module's fields.

        Raises:
            FieldHasCurrentDependents: The change retires the field, and a field that is not
                retired depends on it (UC-43 E11).
        """
        if not self.changes.field_retired:
            return
        dependents = reads.current_dependents(self.field.id)
        if dependents:
            names = [each.name.original for each in dependents]
            message = (
                f"{name_dependents(names, self.field.name.original)};"
                " retire each dependent field first"
            )
            raise FieldHasCurrentDependents(message)

    def versions(self, made_at: dt.datetime) -> ChangedVersions:
        """Make the versions of the values and of the field that the change writes.

        The field's own version is made only when its name, description, dependencies or
        retirement change, since a value's version never moves the field's (UC-43 E4).

        Args:
            made_at: The trusted time of the act, which starts each new identifier (D-580).

        Returns:
            The versions to sign and hand to the outbox.
        """
        added = self.field.add_values(
            list(self.changes.added_values),
            added_at=made_at,
            first_position=len(self.field.values),
        )
        revised = self.field.revise_values(
            list(self.changes.text_changes),
            set(self.changes.retired_values),
            made_at=made_at,
            joining_list=self.changes.species_joining_list,
            leaving_list=self.changes.species_leaving_list,
        )
        return ChangedVersions((*added, *revised), self._revised_field(made_at))

    def _revised_field(self, made_at: dt.datetime) -> ObservationField | None:
        depends_on = self.changes.depends_on
        field = self.field
        unchanged = (
            self.name == field.name
            and self.description == field.description
            and (not self.changes.field_retired or field.retired)
            and (depends_on is None or frozenset(depends_on) == field.depends_on)
        )
        if unchanged:
            return None
        return field.revise(
            self.name,
            self.description,
            retired=self.changes.field_retired,
            depends_on=None if depends_on is None else set(depends_on),
            made_at=made_at,
        )


def individual_field_for(
    species_field: ObservationField, *, made_at: dt.datetime
) -> ObservationField:
    """Make version 1 of the individual field, whose answer names the animal (D-284).

    The field depends on the species field, takes one answer for each animal and holds no values,
    since an expert names the animal from the catalogue (UC-48).

    Args:
        species_field: The species field.
        made_at: The trusted time of the act, which starts the new identifier (D-580).

    Returns:
        The field's first version.
    """
    draft = ObservationFieldDraft(
        name="Individuo",
        original_language=InterfaceLanguage.SPANISH,
        name_translations=(LocalisedText(language=InterfaceLanguage.ENGLISH, text="Individual"),),
        description="",
        kind=FieldKind.INDIVIDUAL,
        values=(),
        values_per_answer=None,
        answer_granularity=AnswerGranularity.ONE_ANSWER_PER_ANIMAL,
        unit=None,
        range=None,
        tolerance=None,
        depends_on=frozenset({species_field.id}),
    )
    return ObservationField.create(
        species_field.organisation, draft, level_for(FieldKind.INDIVIDUAL), made_at=made_at
    )


def _name_of(reads: FieldReads, field: ObservationFieldId) -> str:
    found = reads.find(field)
    return str(field) if found is None else found.name.original
