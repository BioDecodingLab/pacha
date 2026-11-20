"""The contract bindings of the five commands that keep the catalogue of individuals (UC-49).

A binding arranges each clause in a fresh world and reads the clause back from the rows that
the module's subscriber derived from the records (tests/contracts/operations/contract.py). The
experts are invented, and the world knows them as experts, as P1 of each contract asks.
"""

import hashlib
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from pacha.annotation.domain import ReferencePhotoId, kept_photo
from pacha.shared_kernel.dtos import IndividualChange, IndividualDraft
from pacha.shared_kernel.enumerations import Flank
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import CharacteristicId, IndividualId, PersonId
from pacha.shared_kernel.records import Record
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import EXPERT, RIVAL_EXPERT, Catalogue, both_flanks


@dataclass
class CatalogueBinding:
    """What the five bindings share: the world, its catalogue and the reads of P1 and P2.

    Attributes:
        catalogue: The species and its catalogue, in a world of their own.
        experts: The people who hold the expert role.
        individual: The individual that the arranged call names, once one exists.
        characteristics: The characteristics that the arranged call names.
    """

    catalogue: Catalogue
    experts: set[PersonId] = field(default_factory=lambda: {EXPERT, RIVAL_EXPERT})
    individual: IndividualId | None = None
    characteristics: list[CharacteristicId] = field(default_factory=list)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with an invented species identified individually."""
        with PartitionWorld.open(folder) as world:
            yield cls(Catalogue(world))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.catalogue.world

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1, the expert role, and P2, the existence of what the call names."""
        if precondition.identifier == "P1":
            return call.arguments["expert"] in self.experts
        return self.meets_p2(call)

    def meets_p2(self, call: Call) -> bool:
        """Read P2 of the operation; each binding knows what its call names."""
        raise NotImplementedError

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts the outbox took."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()

    def species_listed(self) -> bool:
        """Tell whether the species is on the list of species identified individually."""
        return bool(
            self.world.rows(
                "SELECT 1 FROM species WHERE id = ? AND identified_individually = 1",
                str(self.catalogue.species),
            )
        )

    def in_catalogue(self, individual: IndividualId) -> bool:
        """Tell whether the individual is in the catalogue, neither merged nor deleted."""
        return bool(
            self.world.rows(
                "SELECT 1 FROM individual WHERE id = ? AND state NOT IN ('Merged', 'Deleted')",
                str(individual),
            )
        )

    def of_species(self, characteristics: frozenset[CharacteristicId]) -> bool:
        """Tell whether every characteristic is on the species' list."""
        return all(
            self.world.rows(
                "SELECT 1 FROM characteristic WHERE id = ? AND species = ?",
                str(c),
                str(self.catalogue.species),
            )
            for c in characteristics
        )

    def act(self) -> tuple[Record, ...]:
        """Give the records of the last act."""
        return self.world.outbox.appended[-1]


@dataclass
class CreateIndividualBinding(CatalogueBinding):
    """The contract binding of create_individual."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange a draft with two photos; for X1 another individual holds its code."""
        self.characteristics = [self.catalogue.characteristic("spectacle marks")]
        if clause.identifier == "X1":
            self.catalogue.individual(self.catalogue.draft("Bear 2"), expert=RIVAL_EXPERT)
        draft = self.catalogue.draft(
            "Bear 2", characteristics=frozenset(self.characteristics), photos=both_flanks()
        )
        return Call(self.world.service, {"expert": EXPERT, "draft": draft})

    def meets_p2(self, call: Call) -> bool:
        """Read P2: the species is listed and the characteristics are its own."""
        draft = _draft(call)
        return self.species_listed() and self.of_species(draft.characteristics)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the rows of the new individual and its photos."""
        assert result is None
        draft = _draft(call)
        rows = self.world.rows(
            "SELECT id, species, code, description FROM individual WHERE code = ?", "Bear 2"
        )
        if len(rows) != 1:
            return False
        individual = IndividualId(uuid.UUID(str(rows[0][0])))
        photos = self.world.rows(
            "SELECT id, flank, added_at, medium FROM reference_photo WHERE individual = ?",
            str(individual),
        )
        found = clause.identifier
        checks = {
            "Q1": True,
            "Q2": rows[0][1] == str(self.catalogue.species),
            "Q3": rows[0][2] == "Bear 2",
            "Q5": rows[0][3] == draft.description,
            "Q6": self.world.rows(
                "SELECT characteristic FROM individual_characteristics WHERE individual = ?",
                str(individual),
            )
            == [(str(self.characteristics[0]),)],
            "Q7": len(photos) == len(both_flanks()),
            "Q8": sorted(str(p[1]) for p in photos) == [Flank.LEFT.value, Flank.RIGHT.value],
            "Q9": all(
                p[2] == self.world.clock.now().isoformat(timespec="microseconds") for p in photos
            ),
            "Q10": len(photos) == len(draft.photos),
            "Q11": all(
                p[3] == str(kept_photo(ReferencePhotoId(uuid.UUID(str(p[0]))))) for p in photos
            )
            and _photo_files(self.act()) == ["left-flank.jpg", "right-flank.jpg"],
        }
        return checks[found]


def _draft(call: Call) -> IndividualDraft:
    draft = call.arguments["draft"]
    assert isinstance(draft, IndividualDraft)  # The binding arranged this argument.
    return draft


def _change(call: Call) -> IndividualChange:
    change = call.arguments["change"]
    assert isinstance(change, IndividualChange)  # The binding arranged this argument.
    return change


def _photo_files(records: tuple[Record, ...]) -> list[str]:
    return sorted(str(r.body["file"]) for r in records if r.type == "ReferencePhoto")


@dataclass
class UpdateIndividualBinding(CatalogueBinding):
    """The contract binding of update_individual."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange a change of every kind; for X1 another expert changed it after she read it."""
        first = self.catalogue.characteristic("spectacle marks")
        second = self.catalogue.characteristic("torn left ear")
        self.characteristics = [second]
        draft = self.catalogue.draft(
            "Bear 3", characteristics=frozenset({first}), photos=both_flanks()
        )
        self.individual = self.catalogue.individual(draft)
        left = self.catalogue.medium_of(self.individual, Flank.LEFT)
        right = self.catalogue.medium_of(self.individual, Flank.RIGHT)
        change = self.catalogue.change(
            self.individual,
            photos=(both_flanks()[0],),
            replaced=frozenset({left}),
            best=right,
            characteristics=frozenset({second}),
            description="a torn left ear and a pale band",
        )
        if clause.identifier == "X1":
            rival = self.catalogue.change(self.individual, description="a scar on its snout")
            self.world.service.update_individual(RIVAL_EXPERT, rival)
        return Call(self.world.service, {"expert": EXPERT, "change": change})

    def meets_p2(self, call: Call) -> bool:
        """Read P2: the individual is in the catalogue, and what the change names is its own."""
        change = _change(call)
        individual = change.individual
        media = {p[3] for p in self.catalogue.photos_of(individual)}
        named = {str(m) for m in change.replaced} | {str(change.best)}
        return (
            self.in_catalogue(individual)
            and named <= media
            and self.of_species(change.characteristics or frozenset())
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the rows of the individual and its photos."""
        assert result is None
        assert self.individual is not None
        change = _change(call)
        photos = self.catalogue.photos_of(self.individual)
        left = [p for p in photos if p[1] == Flank.LEFT.value]
        replaced = {str(m) for m in change.replaced}
        best = str(change.best)
        added = self.world.rows(
            "SELECT added_at FROM reference_photo WHERE individual = ? AND flank = ?",
            str(self.individual),
            Flank.LEFT.value,
        )
        rows = self.world.rows(
            "SELECT description FROM individual WHERE id = ?", str(self.individual)
        )
        checks = {
            "Q1": len(left) == 1,
            "Q2": len(left) == 1,
            "Q3": added == [(self.world.clock.now().isoformat(timespec="microseconds"),)],
            "Q4": len(photos) == len(both_flanks()),
            "Q5": all(p[3] == str(kept_photo(ReferencePhotoId(uuid.UUID(p[0])))) for p in left),
            "Q6": not replaced & {p[3] for p in photos},
            "Q7": [p[3] for p in photos if p[2]] == [best],
            "Q8": self.world.rows(
                "SELECT characteristic FROM individual_characteristics WHERE individual = ?",
                str(self.individual),
            )
            == [(str(self.characteristics[0]),)],
            "Q9": rows == [(change.description,)],
        }
        return checks[clause.identifier]


@dataclass
class DeleteIndividualBinding(CatalogueBinding):
    """The contract binding of delete_individual."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange an individual; X1 gives it a sighting, and X2 deletes it first."""
        self.individual = self.catalogue.individual(self.catalogue.draft("Bear 5"))
        if clause.identifier == "X1":
            self.catalogue.sighting(self.individual)
        if clause.identifier == "X2":
            self.world.service.delete_individual(RIVAL_EXPERT, self.individual)
        return Call(self.world.service, {"expert": EXPERT, "individual": self.individual})

    def meets_p2(self, call: Call) -> bool:
        """Read P2: an individual with this identifier exists."""
        return bool(
            self.world.rows(
                "SELECT 1 FROM individual WHERE id = ?", str(call.arguments["individual"])
            )
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: the row stays, marked deleted at the trusted time, with its code."""
        del clause, call  # The operation has the one postcondition Q1.
        assert result is None
        return self.world.rows(
            "SELECT code, deleted_at, state, version FROM individual WHERE id = ?",
            str(self.individual),
        ) == [("Bear 5", self.world.clock.now().isoformat(timespec="microseconds"), "Deleted", 2)]


@dataclass
class CreateCharacteristicBinding(CatalogueBinding):
    """The contract binding of create_characteristic."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the species; for X1 its list already holds the wording."""
        if clause.identifier == "X1":
            self.catalogue.characteristic("Spectacle marks", expert=RIVAL_EXPERT)
        return Call(
            self.world.service,
            {"expert": EXPERT, "species": self.catalogue.species, "wording": "spectacle marks"},
        )

    def meets_p2(self, call: Call) -> bool:
        """Read P2: the species is on the list of species identified individually."""
        del call  # The arranged state holds the one species.
        return self.species_listed()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the characteristic's row and its record."""
        del call
        assert result is None
        rows = self.world.rows("SELECT wording, species FROM characteristic")
        record = self.act()[0]
        checks = {
            "Q1": len(rows) == 1,
            "Q2": len(rows) == 1
            and json.loads(str(rows[0][0]))["original"] == "spectacle marks"
            and record.author == EXPERT,
            "Q3": len(rows) == 1 and rows[0][1] == str(self.catalogue.species),
        }
        return checks[clause.identifier]


@dataclass
class UpdateCharacteristicBinding(CatalogueBinding):
    """The contract binding of update_characteristic."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange two characteristics; for X1 she gives the other one's wording."""
        self.characteristics = [
            self.catalogue.characteristic("spectacle marks"),
            self.catalogue.characteristic("torn left ear"),
        ]
        wording = "Torn left ear" if clause.identifier == "X1" else "pale spectacle marks"
        return Call(
            self.world.service,
            {
                "expert": EXPERT,
                "characteristic": self.characteristics[0],
                "wording": wording,
            },
        )

    def meets_p2(self, call: Call) -> bool:
        """Read P2: a characteristic with this identifier exists."""
        return bool(
            self.world.rows(
                "SELECT 1 FROM characteristic WHERE id = ?",
                str(call.arguments["characteristic"]),
            )
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: the row shows the new wording, and the history keeps the earlier one."""
        del clause, call  # The operation has the one postcondition Q1.
        assert result is None
        characteristic = str(self.characteristics[0])
        shown = self.world.rows("SELECT wording FROM characteristic WHERE id = ?", characteristic)
        history = [
            json.loads(str(row[0]))["wording"]["original"]
            for row in self.world.rows(
                "SELECT body FROM catalogue_version WHERE entity = ? ORDER BY number",
                characteristic,
            )
        ]
        return json.loads(str(shown[0][0]))["original"] == "pale spectacle marks" and history == [
            "spectacle marks",
            "pale spectacle marks",
        ]
