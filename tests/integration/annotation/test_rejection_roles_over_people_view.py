"""Annotation's subscriber reads a rejecting coordinator's role in Synchronisation's real file.

The core's start makes Annotation's subscriber with ``AnnotationSubscriber.reading_people`` over the
people view (D-273, D-947). The handler of the threat category proposals asks that view who held
the coordinator role when a rejection arrived. A rejection therefore counts only when its author's
grant arrived before it, and every computer, which orders the arrivals alike, counts the same one
(UC-37 P1, D-370, D-1091).
"""

from pathlib import Path
from typing import Final

from tests.support.bus import arrival
from tests.support.people_view_scene import promoted_scene

_HIS_REASON: Final = "The table repeats an old category"
_HER_REASON: Final = "The national list gives the species as Near Threatened"
_STATE: Final = "SELECT state, rejection_reason FROM threat_category_proposal"
_COUNTS: Final = "SELECT id, counts FROM field_version WHERE supersedes IS NOT NULL ORDER BY counts"


def test_a_rejection_counts_only_when_its_authors_coordinator_grant_arrived_before_it(
    tmp_path: Path,
) -> None:
    with promoted_scene(tmp_path) as world:
        authors, scene, own = world.authors, world.scene, world.own
        # The stand-in holds Nuno's rejection as another computer's record, so its proposal stays
        # Pending and the founder may reject it too.
        with authors.outbox.held() as elsewhere:
            authors.service.reject_threat_category_proposal(world.nuno, scene.proposal, _HIS_REASON)
        authors.service.reject_threat_category_proposal(world.founder, scene.proposal, _HER_REASON)
        (his,), hers = elsewhere, scene.written()
        world.history.land(
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2),
            arrival(his, 10),
        )
        world.bus.catch_up()
        after_his = own.connection.execute(_STATE).fetchall()

        # The founder's rejection lands after Nuno's, since a rejection that arrives after a
        # counted one never counts, whatever its author's role (UC-37 V3.2).
        world.history.land(arrival(hers, 30))
        world.bus.catch_up()

        assert after_his == [("Pending", None)]
        assert own.connection.execute(_STATE).fetchall() == [("Rejected", _HER_REASON)]
        assert own.connection.execute(_COUNTS).fetchall() == [
            (str(his.identifier), 0),
            (str(hers.identifier), 1),
        ]
