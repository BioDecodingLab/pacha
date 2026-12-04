"""The contract binding of create_observation_field, which arranges each clause and reads it back.

A binding arranges each clause in a fresh world and reads the clause back from the rows that the
module's subscriber derived from the records (tests/contracts/operations/contract.py). The
organisation is founded, so it holds PACHA's six default fields and the rule in force that a new
number field joins; its expert and its coordinator are invented (D-1082).
"""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import ObservationFieldDraft
from pacha.shared_kernel.enumerations import AnswerGranularity, FieldKind, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation_founding import ORGANISATION
from tests.support.fields import (
    EXPERT,
    FieldScene,
    draft,
    number_draft,
    value_row,
)

_NEW_NAME: Final = "Altura de la vegetación"
_NUMBER_NAME: Final = "Largo de la cola"
_NUMBER_CLAUSES: Final = frozenset({"Q2", "Q9", "Q12"})
_ROLES: Final = frozenset({Role.EXPERT, Role.COORDINATOR})


@dataclass
class CreateObservationFieldBinding:
    """The contract binding of create_observation_field.

    Attributes:
        scene: A founded organisation with its expert and its coordinator.
    """

    scene: FieldScene

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a founded organisation in a folder of the test's own."""
        with FieldScene.open(folder) as scene:
            yield cls(scene)

    def arrange(self, clause: Clause) -> Call:
        """Arrange the draft that the clause needs, with every precondition holding.

        A number field for the clauses that its guard names, an individual field already held
        for X2, a held name for X1, and for every other clause a list field that carries a
        description, several values per answer, a dependency, time ranges and two values.
        """
        found = clause.identifier
        service = self.scene.world.service
        if found == "X1":
            # «Especie» is PACHA's own field, whose name «Species» the draft takes in English.
            new_field = draft(_NEW_NAME, english="Species")
        elif found == "X2":
            self.scene.create(draft("Individuo", kind=FieldKind.INDIVIDUAL))
            new_field = draft(_NEW_NAME, kind=FieldKind.INDIVIDUAL)
        elif found in _NUMBER_CLAUSES:
            new_field = number_draft(
                _NUMBER_NAME, depends_on=frozenset({self.scene.field_named("Especie")})
            )
        else:
            new_field = self._list_field()
        return Call(service, {"member": EXPERT, "field": new_field})

    def _list_field(self) -> ObservationFieldDraft:
        values = (
            value_row("Baja", english="Low", definition="Hasta la rodilla", camtrap_term="low"),
            value_row("Alta", english=None),
        )
        return draft(
            _NEW_NAME,
            english="Height of the vegetation",
            values=values,
            description="La altura de la vegetación junto a la cámara",
            several=True,
            granularity=AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK,
            depends_on=frozenset({self.scene.field_named("Especie")}),
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4 of the arranged call before it is made."""
        new_field = _draft(call)
        reading = self.scene.world.people.get_person(
            EXPERT
        )  # The binding arranges every call for her.
        match precondition.identifier:
            case "P1":
                return not _ROLES.isdisjoint(reading.roles_in_force)
            case "P2":
                return all(self._exists(each) for each in new_field.depends_on)
            case "P3":
                return new_field.kind is not FieldKind.NUMBER or _number_is_whole(new_field)
            case _:
                return new_field.kind is not FieldKind.SPECIES

    def _exists(self, field: ObservationFieldId) -> bool:
        return bool(
            self.scene.world.rows("SELECT 1 FROM observation_field WHERE id = ?", str(field))
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts that the outbox took."""
        world = self.scene.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(str(len(world.outbox.appended)).encode())
        return digest.digest()

    # pylint: disable-next=too-many-locals  # One read of the rows serves every clause.
    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the rows of the new field, its values and its setting."""
        assert result is None
        new_field = _draft(call)
        world = self.scene.world
        rows = world.rows(
            "SELECT id, name, description, kind, several_values, answer_granularity,"
            " level_of_measurement, organisation FROM observation_field"
            " WHERE json_extract(name, '$.original') = ?",
            new_field.name,
        )
        if len(rows) != 1:
            return False
        (identifier, name, description, kind, several, granularity, level, organisation) = rows[0]
        field = str(identifier)
        values = world.rows(
            "SELECT name, definition, added_at, field, camtrap_term FROM field_value"
            " WHERE field = ? ORDER BY position",
            field,
        )
        number = world.rows("SELECT unit FROM number_field WHERE id = ?", field)
        setting = world.rows(
            "SELECT range, tolerance, consensus_rule FROM number_field_setting"
            " WHERE number_field = ?",
            field,
        )
        checks = {
            "Q1": not number,
            "Q2": number == [(new_field.unit,)],
            "Q3": json.loads(str(name))["original"] == new_field.name
            and json.loads(str(name))["translations"]
            == {each.language.value: each.text for each in new_field.name_translations},
            "Q4": description is not None
            and json.loads(str(description))["original"] == new_field.description,
            "Q5": kind == new_field.kind.value,
            "Q6": granularity == new_field.answer_granularity.value,
            "Q7": several == 1,
            "Q8": level == ("ratio" if new_field.kind is FieldKind.NUMBER else "nominal"),
            "Q9": number == [(new_field.unit,)],
            "Q10": organisation == str(ORGANISATION),
            "Q11": {
                row[0]
                for row in world.rows(
                    "SELECT depends_on FROM observation_field_dependents WHERE dependents = ?",
                    field,
                )
            }
            == {str(each) for each in new_field.depends_on},
            "Q12": self._setting_is_first(setting, new_field),
            "Q13": len(values) == len(new_field.values),
            "Q14": [json.loads(str(row[0]))["original"] for row in values]
            == [each.name for each in new_field.values],
            "Q15": [
                None if row[1] is None else json.loads(str(row[1]))["original"] for row in values
            ]
            == [
                each.definitions[0].text if each.definitions else None for each in new_field.values
            ],
            "Q16": all(row[2] == to_column(world.clock.current) for row in values),
            "Q17": all(row[3] == field for row in values),
            "Q18": [row[4] for row in values] == [each.camtrap_term for each in new_field.values],
        }
        return bool(checks[clause.identifier])

    def _setting_is_first(
        self, setting: list[tuple[object, ...]], new_field: ObservationFieldDraft
    ) -> bool:
        rule = self.scene.world.rows(
            "SELECT id FROM consensus_rule WHERE organisation_ruled = ?", str(ORGANISATION)
        )
        if len(setting) != 1 or new_field.range is None:
            return False
        (range_text, tolerance, consensus_rule) = setting[0]
        return (
            json.loads(str(range_text))
            == {"start": new_field.range.lowest, "end": new_field.range.highest}
            and tolerance == new_field.tolerance
            and [(consensus_rule,)] == rule
        )


def _draft(call: Call) -> ObservationFieldDraft:
    new_field = call.arguments["field"]
    assert isinstance(new_field, ObservationFieldDraft)
    return new_field


def _number_is_whole(new_field: ObservationFieldDraft) -> bool:
    return (
        bool(new_field.unit)
        and new_field.range is not None
        and new_field.tolerance is not None
        and not new_field.values
        and new_field.answer_granularity is AnswerGranularity.ONE_ANSWER_PER_ANIMAL
    )
