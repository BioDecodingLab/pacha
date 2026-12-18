"""A job's field with its values, as the tests of list_job_values arrange it (UC-28).

An ML practitioner maps a model's categories to the values of the job's field. The scene gives
Annotation's own file one field, kept to the readers that a test names, and one ML practitioner,
then adds values to the field as the founding or UC-43 would write their rows. The contract
binding of list_job_values reads its result against the same scene.
"""

import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.job_values import Taxon
from pacha.shared_kernel.dtos import JobValue, LocalisedText
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    InterfaceLanguage,
    Role,
    TaxonRank,
    ValueStatus,
)
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, PersonId
from pacha.shared_kernel.values import MultilingualText
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.clock import START


@dataclass
class JobField:
    """One field that a model's job proposes the values of, and the ML practitioner who reads it.

    Attributes:
        world: The wired Annotation module.
        practitioner: The ML practitioner, known to the world's fake people view.
        field: The job's field.
        values: The values added so far, in the order of their position in the field.
    """

    world: PartitionWorld
    practitioner: PersonId
    field: ObservationFieldId
    values: list[FieldValueId]

    @classmethod
    def open(
        cls,
        world: PartitionWorld,
        readers: FieldReaders = FieldReaders.EVERY_MEMBER,
        beside: tuple[Role, ...] = (),
    ) -> Self:
        """Give the world a field kept to the readers, and a practitioner who holds her roles.

        Args:
            world: The wired module.
            readers: Who the coordinators allowed to read and answer the field (D-955).
            beside: Roles that the practitioner holds beside the ML practitioner role.

        Returns:
            The scene, with a field that holds no value yet.
        """
        practitioner = world.people.give(PersonId(uuid.uuid4()), Role.ML_PRACTITIONER, *beside)
        field = ObservationFieldId(uuid.uuid4())
        world.give_field(field, readers)
        return cls(world, practitioner, field, [])

    def add(
        self,
        name: MultilingualText | str,
        *,
        retired: bool = False,
        taxon: Taxon | None = None,
        identifier: FieldValueId | None = None,
        field: ObservationFieldId | None = None,
    ) -> FieldValueId:
        """Add a value as its rows are stored, at the end of the field's list.

        Args:
            name: The name with its translations, or a Spanish text with none.
            retired: Whether the value is retired.
            taxon: The scientific name and rank when the value is a species.
            identifier: The value's identifier, or None for a new one.
            field: The field that holds it, or None for the job's field.

        Returns:
            The value's identifier.
        """
        wording = wording_of(name) if isinstance(name, str) else name
        value = identifier or FieldValueId(uuid.uuid4())
        holder = field or self.field
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, ?, ?, ?)",
                (
                    str(value),
                    to_column(wording),
                    START.isoformat(),
                    int(retired),
                    str(holder),
                    len(self.values),
                ),
            )
            if taxon is not None:
                connection.execute(
                    "INSERT INTO species (id, scientific_name, rank, sensitive,"
                    " identified_individually) VALUES (?, ?, ?, 0, 0)",
                    (str(value), taxon.scientific_name, taxon.rank.value),
                )
        if holder == self.field:
            self.values.append(value)
        return value

    def listed(self) -> list[JobValue]:
        """Ask the service for the values of the job's field, as the practitioner."""
        return self.world.service.list_job_values(self.practitioner, self.field)


MOUNTAIN_TAPIR: Final = MultilingualText(
    "Tapir de montaña",
    InterfaceLanguage.SPANISH,
    {InterfaceLanguage.ENGLISH: "Mountain tapir"},
)
"""The common name of the scene's species, with an English translation (D-806, D-807)."""

TAPIR_TAXON: Final = Taxon("Tapirus pinchaque", TaxonRank.SPECIES)
"""The scientific name and rank of the scene's species."""


@dataclass
class JobValuesBinding:
    """The contract binding of list_job_values: a field of a species, a retired value and a genus.

    Attributes:
        scene: The job's field with its practitioner.
    """

    scene: JobField

    @classmethod
    def opening(cls) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world.

        Returns:
            The binding's open_world.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(JobField.open(world))

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Add the three values that the result reads, and give the call.

        The field lists a species, a retired value and a genus. A restricted field has its tests
        in tests/unit/annotation/test_list_job_values.py.

        Args:
            clause: The clause; every clause shares the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        scene = self.scene
        scene.add(MOUNTAIN_TAPIR, taxon=TAPIR_TAXON)
        scene.add("Venado", retired=True)
        scene.add("Zorro", taxon=Taxon("Lycalopex", TaxonRank.GENUS))
        return Call(
            scene.world.service,
            {"ml_practitioner": scene.practitioner, "job": scene.field},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call, not yet made.

        Returns:
            True when the person holds the ML practitioner role, or the field exists.
        """
        world = self.scene.world
        if precondition.param == "ml_practitioner":
            reading = world.people.readings.get(self.scene.practitioner)
            return reading is not None and Role.ML_PRACTITIONER in reading.roles_in_force
        return bool(
            world.rows("SELECT 1 FROM observation_field WHERE id = ?", str(call.arguments["job"]))
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against the three values of the arrangement.

        Args:
            clause: The result clause R.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result lists the species, the retired value and the genus by name.
        """
        del clause, call
        tapir, deer, fox = self.scene.values
        return result == [
            JobValue(
                value=tapir,
                name="Tapir de montaña",
                name_translations=(
                    LocalisedText(language=InterfaceLanguage.ENGLISH, text="Mountain tapir"),
                ),
                scientific_name="Tapirus pinchaque",
                rank=TaxonRank.SPECIES,
                status=ValueStatus.CURRENT,
            ),
            JobValue(
                value=deer,
                name="Venado",
                name_translations=(),
                scientific_name=None,
                rank=None,
                status=ValueStatus.RETIRED,
            ),
            JobValue(
                value=fox,
                name="Zorro",
                name_translations=(),
                scientific_name="Lycalopex",
                rank=TaxonRank.GENUS,
                status=ValueStatus.CURRENT,
            ),
        ]

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        world = self.scene.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(f"{len(world.outbox.appended)}:{len(world.work.kept)}".encode())
        return digest.digest()
