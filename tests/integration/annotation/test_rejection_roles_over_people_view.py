"""Annotation's subscriber reads a rejecting coordinator's role in Synchronisation's real file.

The core's start makes Annotation's subscriber with ``AnnotationSubscriber.reading_people`` over the
people view (D-273, D-947). The handler of the threat category proposals asks that view who held
the coordinator role when a rejection arrived. A rejection therefore counts only when its author's
grant arrived before it, and every computer, which orders the arrivals alike, counts the same one
(UC-37 P1, D-370, D-1091).
"""

from pathlib import Path
from typing import Final

from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import OwnerFile, PeopleView
from tests.support.annotation import PartitionWorld
from tests.support.bus import History, Waiting, arrival, stamp_at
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

_HIS_REASON: Final = "The table repeats an old category"
_HER_REASON: Final = "The national list gives the species as Near Threatened"
_STATE: Final = "SELECT state, rejection_reason FROM threat_category_proposal"
_COUNTS: Final = "SELECT id, counts FROM field_version WHERE supersedes IS NOT NULL ORDER BY counts"


def test_a_rejection_counts_only_when_its_authors_coordinator_grant_arrived_before_it(
    tmp_path: Path,
) -> None:
    # One data folder holds Synchronisation's file and Annotation's file, as on the core's
    # computer (D-1057).
    with (
        founded_world(tmp_path) as (members, founder),
        open_own_file(tmp_path) as own,
        PartitionWorld.open(tmp_path / "authors") as authors,
    ):
        # The founding grants the founder the coordinator role, and its records arrive at minute
        # 1. Nuno, an annotator and expert, becomes a coordinator by a record of minute 20.
        nuno = add_person(members, founder, NUNO)
        land_waiting(members, stamp_at(1))
        promotion = {**no_changes(), "roles_to_grant": (grant_of(Role.COORDINATOR),)}
        members.service.update_person(founder, nuno, PersonChanges.model_validate(promotion))
        land_waiting(members, stamp_at(20))
        # A stand-in computer writes Annotation's records, and the file under test receives each
        # one only when the test lands it. The stand-in holds Nuno's rejection as another
        # computer's record, so its proposal stays Pending and the founder may reject it too.
        authors.people.organisation = organisation_of(members)
        scene = RuleScene.found(authors, coordinator=founder)
        with authors.outbox.held() as elsewhere:
            authors.service.reject_threat_category_proposal(nuno, scene.proposal, _HIS_REASON)
        authors.service.reject_threat_category_proposal(founder, scene.proposal, _HER_REASON)
        (his,), hers = elsewhere, scene.written()
        people = PeopleView(OwnerFile.of(members.folder, Module.SYNCHRONISATION), FakeClock())
        history = History()
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(AnnotationSubscriber.reading_people(people)(own).subscriber)
        history.land(
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2),
            arrival(his, 10),
        )
        bus.catch_up()
        after_his = own.connection.execute(_STATE).fetchall()

        # The founder's rejection lands after Nuno's, since a rejection that arrives after a
        # counted one never counts, whatever its author's role (UC-37 V3.2).
        history.land(arrival(hers, 30))
        bus.catch_up()

        assert after_his == [("Pending", None)]
        assert own.connection.execute(_STATE).fetchall() == [("Rejected", _HER_REASON)]
        assert own.connection.execute(_COUNTS).fetchall() == [
            (str(his.identifier), 0),
            (str(hers.identifier), 1),
        ]
