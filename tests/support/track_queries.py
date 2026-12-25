"""The world of the queries about an animal's track, its guide and the individual pick (UC-02).

The scene is the annotator's taken batch of tests/support/answers.py. A contract binding arranges
the boxes, the species and the catalogue that one query reads, and reads each clause back
(tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Related bindings share the shape that the contracts call.

import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import PeopleInSequence, PersonOrVehicleAnswer
from pacha.shared_kernel.enumerations import BoxKind, BoxOrigin, GuidePartName, Role, TrackKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import IndividualId, MediaId, PersonId, SpeciesId, TrackId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.catalogue import Catalogue, both_flanks

CODE: Final = "T-07"
"""The code of the invented individual that the picks list."""

WORDING: Final = "torn ear edge"
"""The wording of the characteristic that the invented individual carries."""


def her_listed_answer(scene: AnswerScene) -> str:
    """Read her recorded answer to the scene's list field, the one that her boxes belong to.

    Args:
        scene: The annotator's scene, where she answered.

    Returns:
        The answer's identifier.
    """
    rows = scene.world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE a.classified_by = ? AND o.field_of_a_sequence = ?",
        str(scene.holder),
        scene.row_of(scene.listed),
    )
    return str(rows[0][0])


def seed_box(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A box has these parts.
    scene: AnswerScene,
    kind: BoxKind,
    *,
    observation: str | None = None,
    track: TrackId | None = None,
    medium: MediaId | None = None,
    instant: int | None = None,
    score: float = 0.9,
) -> str:
    """Seed one box on a track of the scene, as a detector or a person places it.

    Args:
        scene: The annotator's scene.
        kind: How the box was made.
        observation: The observation that owns the box; a new one when None.
        track: The track that the box labels; the scene's own when None.
        medium: The medium that holds the box; the scene's first when None.
        instant: Where the box lies in a clip, in microseconds; None for a photo's box.
        score: How sure the detector was.

    Returns:
        The box's identifier.
    """
    box = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
            " VALUES (?, '[0.1,0.2,0.3,0.4]', ?, ?, ?, ?, ?, ?)",
            (
                box,
                kind.value,
                score,
                instant,
                str(medium or scene.media[0]),
                observation or str(uuid.uuid4()),
                str(track or scene.track),
            ),
        )
    return box


@dataclass
class TrackQueryBinding:
    """The contract binding of the queries that the annotation screen asks about an animal.

    Attributes:
        operation: The query under test.
        scene: The annotator's taken batch of one sequence with one track.
        individual: The individual of the pick, once arranged.
    """

    operation: str
    scene: AnswerScene
    individual: IndividualId | None = None

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for one query.

        Args:
            operation: The query's name.

        Returns:
            The binding's open_world.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(operation, AnswerScene.take(world))

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the query reads, and give its call.

        Args:
            clause: The clause; every clause shares the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        scene = self.scene
        scene.world.media.orders[scene.sequence] = scene.media
        if self.operation == "get_animal_preview":
            seed_box(scene, BoxKind.DETECTED)
            seed_box(scene, BoxKind.PLACED)
        if self.operation in {"list_known_individuals", "list_individual_sightings"}:
            self._found_the_catalogue()
        return Call(scene.world.service, self._arguments())

    def _found_the_catalogue(self) -> None:
        # The species field takes the first value as a species that the organisation tells apart,
        # and the annotator answered it for the track (UC-02 V15.1).
        scene = self.scene
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = 'species' WHERE id = ?", (str(scene.listed),)
            )
        catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
        characteristic = catalogue.characteristic(WORDING)
        self.individual = catalogue.individual(
            catalogue.draft(CODE, characteristics=frozenset({characteristic}), photos=both_flanks())
        )
        # The sequence lists the photos in the order that the pick shows them (best first).
        photos = tuple(self._photos())
        sighting = scene.add_track()
        scene.world.media.orders[scene.offer.sequences[0]] = (*scene.media, *photos)
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE track SET individual = ? WHERE id = ?",
                (str(self.individual), str(sighting)),
            )
        scene.record()

    def _arguments(self) -> dict[str, object]:
        scene = self.scene
        by_sequence: dict[str, object] = {"annotator": scene.holder, "sequence": scene.sequence}
        arguments: dict[str, dict[str, object]] = {
            "list_tracks": by_sequence,
            "get_animal_preview": {**by_sequence, "track": scene.track},
            "get_people_in_sequence": by_sequence,
            "list_guide_parts": {
                "annotator": scene.holder,
                "assignment": scene.assignment,
                "from_help": False,
            },
            "list_known_individuals": {**by_sequence, "track": scene.track},
            "list_individual_sightings": {"member": scene.holder, "individual": self.individual},
        }
        return arguments[self.operation]

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        world, scene = self.scene.world, self.scene
        match precondition.param:
            case "annotator" | "member":
                return call.arguments[precondition.param] in world.people.readings
            case "sequence":
                return bool(
                    world.rows(
                        "SELECT 1 FROM field_of_a_sequence WHERE sequence = ?", str(scene.sequence)
                    )
                )
            case "track":
                return bool(
                    world.rows(
                        "SELECT 1 FROM track WHERE id = ? AND sequence = ?",
                        str(scene.track),
                        str(scene.sequence),
                    )
                )
            case "assignment":
                return bool(
                    world.rows("SELECT 1 FROM assignment WHERE id = ?", str(scene.assignment))
                )
            case "individual":
                return bool(
                    world.rows("SELECT 1 FROM individual WHERE id = ?", str(self.individual))
                )
            case _:
                # P4 of list_known_individuals: her current answer names a species that the
                # organisation tells apart.
                return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result says what the world holds.
        """
        del clause, call
        scene = self.scene
        checks: dict[str, Callable[[object], bool]] = {
            "list_tracks": lambda r: (
                isinstance(r, list)
                and [(t.track, t.observation_type, t.best_view) for t in r]
                == [(scene.track, TrackKind.PERSON, scene.media[0])]
            ),
            "get_animal_preview": lambda r: (
                getattr(r, "track", None) == scene.track
                and [f.origin for f in getattr(r, "frames", ())] == [BoxOrigin.PROPOSED_BY_DETECTOR]
            ),
            "get_people_in_sequence": lambda r: (
                r == PeopleInSequence(people_count=1, media_not_public=())
            ),
            "list_guide_parts": lambda r: (
                isinstance(r, list) and [p.part for p in r] == list(GuidePartName)
            ),
            "list_known_individuals": lambda r: (
                isinstance(r, list)
                and [(c.individual, c.code, len(c.reference_photos)) for c in r]
                == [(self.individual, CODE, 2)]
            ),
            "list_individual_sightings": lambda r: (
                isinstance(r, list) and [s.medium for s in r] == list(scene.media) + self._photos()
            ),
        }
        return checks[self.operation](result)

    def _photos(self) -> list[MediaId]:
        rows = self.scene.world.rows(
            "SELECT medium FROM reference_photo WHERE individual = ?"
            " ORDER BY best DESC, added_at, id",
            str(self.individual),
        )
        return [MediaId(uuid.UUID(str(row[0]))) for row in rows]

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        world = self.scene.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(str(len(world.outbox.appended)).encode())
        return digest.digest()


@dataclass
class PeopleAnswerBinding:
    """The contract binding of the query for the answer that holds a person or a vehicle.

    Attributes:
        scene: The annotator's taken batch, whose answer names the value «person».
        coordinator: The coordinator who asks.
    """

    scene: AnswerScene
    coordinator: PersonId

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for the query.

        Args:
            operation: The query's name, which this binding serves alone.

        Returns:
            The binding's open_world.
        """
        assert operation == "get_answer_holding_person_or_vehicle"

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                scene = AnswerScene.take(world)
                coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
                yield cls(scene, coordinator)

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Let the annotator answer «person» on the sequence, and give the call.

        Args:
            clause: The clause; every clause shares the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        scene = self.scene
        scene.world.media.orders[scene.sequence] = scene.media
        scene.record(scene.answer(scene.chose(scene.person)))
        return Call(
            scene.world.service, {"coordinator": self.coordinator, "medium": scene.media[0]}
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        del call
        if precondition.param == "coordinator":
            return self.coordinator in self.scene.world.people.readings
        orders = self.scene.world.media.orders.values()
        return any(self.scene.media[0] in media for media in orders)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result names the annotator's answer.
        """
        del clause, call
        scene = self.scene
        return (
            isinstance(result, PersonOrVehicleAnswer)
            and result.author == scene.holder
            and result.sequence == scene.sequence
            and result.value == "an invented value"
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        world = self.scene.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(str(len(world.outbox.appended)).encode())
        return digest.digest()
