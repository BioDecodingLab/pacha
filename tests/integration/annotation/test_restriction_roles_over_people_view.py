"""Annotation's subscriber reads a restricting coordinator's role in Synchronisation's real file.

The core's start makes Annotation's subscriber with ``AnnotationSubscriber.reading_people`` over the
people view. The handler of the fields asks that view who held the coordinator role when a version
that gives other readers arrived, so a restriction counts only when its author's grant arrived
before it, and every computer, which orders the arrivals alike, counts the same one (UC-43 V5,
D-370, D-1091).
"""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.bus import arrival
from tests.support.fields import draft
from tests.support.people_view_scene import promoted_scene

_READERS: Final = (
    "SELECT json_extract(name, '$.original'), readers FROM observation_field"
    " WHERE json_extract(name, '$.original') IN ('Cuevas', 'Madriguera') ORDER BY 1"
)


def _written(authors: PartitionWorld, act: Callable[[], None]) -> list[Record]:
    before = len(authors.outbox.appended)
    act()
    return [record for each in authors.outbox.appended[before:] for record in each]


def _restricted_field(
    authors: PartitionWorld, creator: PersonId, restrictor: PersonId, name: str
) -> tuple[list[Record], list[Record]]:
    # The stand-in computer creates the field and restricts it, and the records of each act come
    # back apart, for the test to land at the arrival of its choice.
    service = authors.service
    made = _written(authors, lambda: service.create_observation_field(creator, draft(name)))
    field = ObservationFieldId(uuid.UUID(str(made[0].identifier)))
    restricted = _written(
        authors,
        lambda: service.restrict_observation_field(
            restrictor,
            field,
            FieldReaders.COORDINATORS_ONLY,
            1,
            blank_answers=False,
            warning_confirmed=False,
        ),
    )
    return made, restricted


def test_a_restriction_counts_only_when_its_authors_coordinator_grant_arrived_before_it(
    tmp_path: Path,
) -> None:
    with promoted_scene(tmp_path) as world:
        authors, scene, own = world.authors, world.scene, world.own
        # Nuno restricts one field before his grant arrives and another after it.
        authors.people.give(world.nuno, Role.ANNOTATOR, Role.EXPERT)
        made_early, early = _restricted_field(authors, world.founder, world.nuno, "Madriguera")
        made_late, late = _restricted_field(authors, world.founder, world.nuno, "Cuevas")

        world.history.land(
            arrival(scene.founding, 1),
            *(arrival(each, 2) for each in [*made_early, *made_late]),
            *(arrival(each, 10) for each in early),
            *(arrival(each, 30) for each in late),
        )
        world.bus.catch_up()

        assert [tuple(row) for row in own.connection.execute(_READERS).fetchall()] == [
            ("Cuevas", FieldReaders.COORDINATORS_ONLY.value),
            ("Madriguera", FieldReaders.EVERY_MEMBER.value),
        ]
