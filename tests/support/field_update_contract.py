"""The contract binding of update_observation_field: it arranges each clause, reads it back.

A binding arranges each clause in a fresh world and reads the clause back from the rows that the
module's subscriber derived from the records (tests/contracts/operations/contract.py). The
organisation is founded, so it holds PACHA's six default fields and their values; the expert and
the coordinator are invented (D-1082). The exceptions arrange what the clause names: a name that
«Sexo» holds, a field that depends on «Sexo», and a version that another computer saved after the
expert read the field (UC-43 E1, E9, E11, E4).
"""

import dataclasses
import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.domain import ObservationField
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import wording_of
from pacha.shared_kernel.dtos import ObservationFieldChange, TextChange, ValueDraft
from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, PersonId, RecordId
from pacha.shared_kernel.records import Record
from tests.contracts.operations.contract import Call, Clause
from tests.support.clock import START
from tests.support.fields import (
    COORDINATOR,
    ENGLISH,
    EXPERT,
    SPANISH,
    FieldScene,
    draft,
    value_row,
)

_ROLES: Final = frozenset({Role.EXPERT, Role.COORDINATOR})
_BEHAVIOUR: Final = "Qué hace"
_CREATED: Final = "Altura de la vegetación"
_DEPENDENT: Final = "Lleva cría"
_ADDED: Final = "Se revuelca"
_SCIENTIFIC: Final = "Lycalopex culpaeus"


def change(
    *,
    added: tuple[ValueDraft, ...] = (),
    texts: tuple[TextChange, ...] = (),
    depends_on: frozenset[ObservationFieldId] | None = None,
    retired_values: frozenset[FieldValueId] = frozenset(),
    retired: bool = False,
) -> ObservationFieldChange:
    """Make a change of a field, which changes nothing unless a part is given.

    Args:
        added: The values she adds.
        texts: The names, descriptions and definitions she writes.
        depends_on: The fields it depends on now; None keeps them.
        retired_values: The values she retires.
        retired: Whether she retires the field.

    Returns:
        The change.
    """
    return ObservationFieldChange(
        added_values=added,
        text_changes=texts,
        depends_on=depends_on,
        retired_values=retired_values,
        field_retired=retired,
    )


def text(
    purpose: str, written: str, *, value: FieldValueId | None = None, english: bool = False
) -> TextChange:
    """Make one text that she writes for a field or for one of its values.

    Args:
        purpose: ``name``, ``description`` or ``definition``.
        written: The text.
        value: The value it is for; None for the field.
        english: Whether the text is in English; the default is Spanish.

    Returns:
        The text change.
    """
    return TextChange(
        value=value, purpose=purpose, language=ENGLISH if english else SPANISH, text=written
    )


@contextmanager
def two_computers(folder: Path, founding: Record) -> Iterator[tuple[FieldScene, FieldScene]]:
    """Open two computers of one organisation, which receive the same founding record.

    Args:
        folder: A folder of the test's own; each computer takes a folder inside it.
        founding: The founding record that both land.

    Yields:
        The first and the second computer.
    """
    with (
        FieldScene.open(folder / "first", founding=founding) as first,
        FieldScene.open(folder / "second", founding=founding) as second,
    ):
        yield first, second


def hold_one_file(first: FieldScene, second: FieldScene) -> bool:
    """Tell whether two computers keep the same rows, which every arrival order must give them.

    Args:
        first: One computer.
        second: The other.

    Returns:
        True when the digests of their files are equal.
    """
    return database_digest(first.world.own.connection) == database_digest(
        second.world.own.connection
    )


def arrives_changed(
    scene: FieldScene,
    field: ObservationFieldId,
    becoming: Callable[[ObservationField], ObservationField],
    *,
    at: dt.datetime = START,
) -> None:
    """Land the version that another computer saved, which changes the field as ``becoming`` says.

    Args:
        scene: The computer that receives the version.
        field: The field that the other computer changed.
        becoming: Gives the field as the new version holds it, from the version in force.
        at: The trusted time of that change.
    """
    scene.world.arrive(scene.later_version(field, at=at, becoming=becoming, author=COORDINATOR))


def read_field(scene: FieldScene, member: PersonId, field: ObservationFieldId) -> RecordId:
    """Note the version of a field that a person reads, as the task of get_observation_field will.

    Args:
        scene: The founded organisation.
        member: The person who reads the field.
        field: The field.

    Returns:
        The record of the version that she read.
    """
    # The private step stands in for the query that no task builds yet (UC-43 E4).
    return scene.world.service._note_field_read(member, field)  # noqa: SLF001  # pylint: disable=protected-access  # Stands in for UC-43 E4.


@dataclass
class UpdateObservationFieldBinding:
    """The contract binding of update_observation_field.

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
        """Arrange the field and the change that the clause needs, with every precondition holding.

        The expert has read the field, as the window shows it before she changes it.
        """
        field, changing = self._plan(clause.identifier)
        read_field(self.scene, EXPERT, field)
        if clause.identifier == "X4":
            self._someone_else_changes(field)
        return Call(
            self.scene.world.service, {"member": EXPERT, "field": field, "changes": changing}
        )

    def _plan(self, found: str) -> tuple[ObservationFieldId, ObservationFieldChange]:
        scene = self.scene
        behaviour = scene.field_named(_BEHAVIOUR)
        first = self._values_of(behaviour)[0]
        # Each clause names the change that it needs; every other clause adds one value.
        plans: dict[str, Callable[[], tuple[ObservationFieldId, ObservationFieldChange]]] = {
            "X1": lambda: (behaviour, change(texts=(text("name", "sexo"),))),
            "X2": lambda: self._depending_on_sex(retire=False),
            "X3": lambda: self._depending_on_sex(retire=True),
            "Q2": lambda: (scene.field_named("Especie"), change(added=(self._species_row(),))),
            "Q10": lambda: (behaviour, change(texts=(text("name", "Come algo", value=first),))),
            "Q11": lambda: (
                behaviour,
                change(texts=(text("definition", "Se alimenta", value=first),)),
            ),
            "Q12": lambda: (behaviour, change(retired_values=frozenset({first}))),
        }
        for same in ("Q6", "Q7"):
            plans[same] = plans["Q2"]
        if found in {"Q8", "Q9", "Q13", "Q14"}:
            return self._created_field_change(found)
        return plans.get(found, lambda: (behaviour, change(added=(self._added_row(),))))()

    def _depending_on_sex(
        self, *, retire: bool
    ) -> tuple[ObservationFieldId, ObservationFieldChange]:
        # «Lleva cría» depends on «Sexo», which makes «Sexo» depend on it a circle (E9) and makes
        # its retirement refuse (E11).
        scene = self.scene
        sex = scene.field_named("Sexo")
        scene.create(draft(_DEPENDENT, depends_on=frozenset({sex})))
        if retire:
            return sex, change(retired=True)
        return sex, change(depends_on=frozenset({scene.field_named(_DEPENDENT)}))

    def _created_field_change(
        self, found: str
    ) -> tuple[ObservationFieldId, ObservationFieldChange]:
        # A created field keeps its first version, so the history of its name can be read back.
        scene = self.scene
        field = scene.create(draft(_CREATED, english="Height of the vegetation"))
        match found:
            case "Q8":
                return field, change(texts=(text("name", "Altura del pasto"),))
            case "Q9":
                return field, change(texts=(text("description", "Junto a la cámara"),))
            case "Q13":
                return field, change(retired=True)
            case _:
                return field, change(depends_on=frozenset({scene.field_named("Especie")}))

    def _someone_else_changes(self, field: ObservationFieldId) -> None:
        # Another computer saved a new version after the expert read the field, and it reached
        # the cloud first (UC-43 E4).
        arrives_changed(
            self.scene,
            field,
            lambda each: dataclasses.replace(
                each, description=wording_of("Lo que hace el animal", SPANISH, ())
            ),
            at=self.scene.world.clock.now(),
        )

    def _values_of(self, field: ObservationFieldId) -> list[FieldValueId]:
        found = FieldReads(self.scene.world.own.connection).find(field)
        assert found is not None
        return [each.id for each in found.values]

    def _added_row(self) -> ValueDraft:
        return value_row(_ADDED, english="Wallows", definition="Se tumba en el barro")

    def _species_row(self) -> ValueDraft:
        return value_row("Zorro andino", english="Andean fox").model_copy(
            update={"scientific_name": _SCIENTIFIC, "feeding_guild": "carnivore"}
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P5 of the arranged call before it is made; P6 has no model in use here."""
        member = self.scene.world.people.get_person(EXPERT)
        found = FieldReads(self.scene.world.own.connection).find(_field_of(call))
        assert found is not None
        changing = _change(call)
        values = {each.id for each in found.values}
        match precondition.identifier:
            case "P1":
                return not _ROLES.isdisjoint(member.roles_in_force)
            case "P2":
                return True
            case "P3":
                return (
                    all(self._exists(each) for each in changing.depends_on or ())
                    and changing.retired_values <= values
                    and {each.value for each in changing.text_changes if each.value} <= values
                )
            case "P4":
                return not found.fixed or (
                    all(each.value is not None for each in changing.text_changes)
                    and not changing.field_retired
                )
            case "P5":
                return found.readers is FieldReaders.EVERY_MEMBER
            case _:
                return True

    def _exists(self, field: ObservationFieldId) -> bool:
        return FieldReads(self.scene.world.own.connection).find(field) is not None

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts that the outbox took."""
        world = self.scene.world
        taken = len(world.outbox.appended)
        return hashlib.sha256(
            repr((database_digest(world.own.connection), taken)).encode()
        ).digest()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the rows of the field and its values."""
        assert result is None
        field = str(_field_of(call))
        changing = _change(call)
        world = self.scene.world
        row = world.rows(
            "SELECT name, description, retired FROM observation_field WHERE id = ?", field
        )[0]
        values = world.rows(
            "SELECT id, name, definition, added_at, retired, field FROM field_value"
            " WHERE field = ? ORDER BY position",
            field,
        )
        name_of = {str(each[0]): json.loads(str(each[1]))["original"] for each in values}
        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: _ADDED in name_of.values(),
            "Q2": lambda: self._species(field) == [("Zorro andino", _SCIENTIFIC)],
            "Q3": lambda: _ADDED in name_of.values() or "Zorro andino" in name_of.values(),
            "Q4": lambda: self._added_at(values, str(to_column(world.clock.current))),
            "Q5": lambda: all(each[5] == field for each in values),
            "Q6": lambda: self._species(field) == [("Zorro andino", _SCIENTIFIC)],
            "Q7": lambda: bool(world.rows("SELECT 1 FROM species WHERE rank = 'species'")),
            "Q8": lambda: (
                json.loads(str(row[0]))["original"] == "Altura del pasto"
                and self._versions_named(field) == ["Altura de la vegetación", "Altura del pasto"]
            ),
            "Q9": lambda: json.loads(str(row[1]))["original"] == "Junto a la cámara",
            "Q10": lambda: "Come algo" in name_of.values(),
            "Q11": lambda: any(
                each[2] is not None and json.loads(str(each[2]))["original"] == "Se alimenta"
                for each in values
            ),
            "Q12": lambda: all(
                (each[4] == 1) is (FieldValueId(uuid.UUID(str(each[0]))) in changing.retired_values)
                for each in values
            ),
            # The arrangement opens no batch, so «not asked» holds for any result. The integration
            # test of the retirement that leaves an open batch checks that rule (D-904, UC-43
            # Update step 4).
            "Q13": lambda: row[2] == 1 and not self._asked(field),
            "Q14": lambda: (
                {
                    each[0]
                    for each in world.rows(
                        "SELECT depends_on FROM observation_field_dependents WHERE dependents = ?",
                        field,
                    )
                }
                == {str(each) for each in changing.depends_on or ()}
            ),
        }
        return checks[clause.identifier]()

    def _species(self, field: str) -> list[tuple[object, ...]]:
        return self.scene.world.rows(
            "SELECT json_extract(v.name, '$.original'), s.scientific_name FROM species s"
            " JOIN field_value v ON v.id = s.id WHERE v.field = ?",
            field,
        )

    def _added_at(self, values: list[tuple[object, ...]], now: str) -> bool:
        added = [each for each in values if json.loads(str(each[1]))["original"] == _ADDED]
        return bool(added) and all(each[3] == now for each in added)

    def _versions_named(self, field: str) -> list[str]:
        # The name that each version of the field holds, oldest first.
        rows = self.scene.world.rows(
            "SELECT body FROM field_version WHERE entity = ? ORDER BY number", field
        )
        return [json.loads(str(each[0]))["name"]["original"] for each in rows]

    def _asked(self, field: str) -> list[tuple[object, ...]]:
        return self.scene.world.rows(
            "SELECT 1 FROM annotation_batch_asked_fields WHERE observation_field = ?", field
        )


def _field_of(call: Call) -> ObservationFieldId:
    found = call.arguments["field"]
    assert isinstance(found, uuid.UUID)  # A NewType is no class, so the check reads the base type.
    return ObservationFieldId(found)


def _change(call: Call) -> ObservationFieldChange:
    found = call.arguments["changes"]
    assert isinstance(found, ObservationFieldChange)
    return found
