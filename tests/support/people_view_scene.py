"""A coordinator who is promoted after the founding, read through Synchronisation's real file.

The tests that show Annotation's subscriber reading a role over the people view share one set-up.
The founding grants the founder the coordinator role at minute 1, and a record of minute 20
promotes Nuno, an annotator and expert, to coordinator. A stand-in computer then writes
Annotation's records, and the file under test receives each one only when the test lands it
(UC-37 P1, UC-43 V5, D-1057, D-370).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import OwnerFile, PeopleView
from tests.support.annotation import PartitionWorld
from tests.support.bus import History, Waiting, stamp_at
from tests.support.clock import FakeClock
from tests.support.people import (
    NUNO,
    add_person,
    founded_world,
    grant_of,
    land_waiting,
    no_changes,
    organisation_of,
)
from tests.support.rule_contract import RuleScene


@dataclass(frozen=True)
class PromotedScene:  # pylint: disable=too-many-instance-attributes  # One scene of two files.
    """The computers of the scene and the bus that feeds the file under test.

    Attributes:
        founder: The founder, a coordinator since minute 1.
        nuno: The person who becomes a coordinator at minute 20.
        authors: The stand-in computer that writes Annotation's records.
        scene: The founded rule scene of the stand-in computer.
        own: Annotation's file under test.
        history: The arrivals that the test lands, in the order it chooses.
        bus: The bus whose subscriber reads the roles from Synchronisation's file.
        people: The view over Synchronisation's real file.
    """

    founder: PersonId
    nuno: PersonId
    authors: PartitionWorld
    scene: RuleScene
    own: OwnFile
    history: History
    bus: RecordBus
    people: PeopleView


@contextmanager
def promoted_scene(folder: Path) -> Iterator[PromotedScene]:
    """Open both files in one data folder, as the core's computer does, and promote Nuno.

    Args:
        folder: The test's folder for PACHA's data.

    Yields:
        The scene, whose subscriber of Annotation reads the people view.
    """
    with (
        founded_world(folder) as (members, founder),
        open_own_file(folder) as own,
        PartitionWorld.open(folder / "authors") as authors,
    ):
        nuno = add_person(members, founder, NUNO)
        land_waiting(members, stamp_at(1))
        promotion = {**no_changes(), "roles_to_grant": (grant_of(Role.COORDINATOR),)}
        members.service.update_person(founder, nuno, PersonChanges.model_validate(promotion))
        land_waiting(members, stamp_at(20))
        authors.people.organisation = organisation_of(members)
        scene = RuleScene.found(authors, coordinator=founder)
        people = PeopleView(OwnerFile.of(members.folder, Module.SYNCHRONISATION), FakeClock())
        history = History()
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(AnnotationSubscriber.reading_people(people)(own).subscriber)
        yield PromotedScene(founder, nuno, authors, scene, own, history, bus, people)
