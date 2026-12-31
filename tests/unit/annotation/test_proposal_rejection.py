"""The rules of a coordinator's rejection of a threat category proposal (UC-37 V3, I-75).

The contract tests check the rejection that counts and another coordinator's that came first. These
tests check the following cases, which the contract tests leave out:

- a version that takes the proposal in before her rejection arrives;
- a rejection that the arrival check refuses;
- arrivals in an unusual order, such as a rejection before its proposal's species;
- an expert's record of the proposal's type;
- a second proposal, and a rejection whose body names another proposal;
- a file that holds a second organisation;
- a handler without a reader of the people.

Three tests hand one record to its handler, to read the row inside that record's own transaction,
before the bus hands the waiting records again.
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final, Literal

import pytest

from pacha.annotation.domain import REJECTION_REASON
from pacha.annotation.errors import ProposalNoLongerPending
from pacha.annotation.rule_records import ConsensusRuleHandler
from pacha.annotation.value_records import ThreatCategoryProposalHandler
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import (
    OrganisationId,
    PersonId,
    RecordId,
    ThreatCategoryProposalId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.bus import arrival, by_decision
from tests.support.records import sample_record
from tests.support.rule_contract import RuleScene, proposal_record_of

_REASON: Final = "The national list gives the species as Near Threatened"
_STATE: Final = "SELECT state, rejection_reason, accepted_in FROM threat_category_proposal"


def _reject(scene: RuleScene) -> Record:
    scene.world.service.reject_threat_category_proposal(scene.coordinator, scene.proposal, _REASON)
    return scene.written()


def test_a_rejection_that_arrives_after_a_version_took_the_proposal_in_does_not_count(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        rejection = _reject(scene)
        shown_while_waiting = world.rows(_STATE)

        version = scene.change()
        world.arrive(rejection)

        assert shown_while_waiting == [("Rejected", _REASON, None)]
        assert world.rows(_STATE) == [("Accepted", None, str(version.identifier))]
        assert world.rows(
            "SELECT counts FROM field_version WHERE id = ?", str(rejection.identifier)
        ) == [(0,)]


def test_she_cannot_reject_a_proposal_that_a_version_took_in(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        scene.change()

        with pytest.raises(ProposalNoLongerPending):
            _reject(scene)


def test_a_rejection_that_the_arrival_check_refuses_returns_the_proposal_to_pending(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        rejection = _reject(scene)

        world.arrive(rejection, verdict=Verdict.NOT_COUNTED)

        assert world.rows(_STATE) == [("Pending", None, None)]
        assert world.rows("SELECT id FROM field_version WHERE supersedes IS NOT NULL") == []


@pytest.mark.parametrize(
    "order",
    [("rejection", "species", "proposal"), ("proposal", "rejection", "species")],
    ids=["before its proposal", "before its proposal's species"],
)
def test_a_rejection_that_arrives_before_its_proposal_shows_rejects_nothing(
    tmp_path: Path, order: tuple[str, str, str]
) -> None:
    with (
        PartitionWorld.open(tmp_path / "hers") as world,
        PartitionWorld.open(tmp_path / "other") as other,
    ):
        scene = RuleScene.found(world)
        scene.known_in(other)
        rejection = _reject(scene)
        # A proposal shows only once its species does, and the species' field names the
        # organisation whose coordinators may reject it (UC-37 P1).
        records = {
            "rejection": rejection,
            "species": scene.species_record,
            "proposal": scene.proposal_record,
        }

        other.history.land(
            arrival(scene.founding, 1),
            *(arrival(records[name], minute) for minute, name in enumerate(order, start=2)),
        )
        other.bus.catch_up()

        assert other.rows(_STATE) == [("Pending", None, None)]
        assert other.rows(
            "SELECT counts FROM field_version WHERE id = ?", str(rejection.identifier)
        ) == [(0,)]


@pytest.mark.parametrize("other_founded", ["before", "after"])
def test_a_rejection_reads_the_coordinators_of_its_proposals_organisation(
    tmp_path: Path, other_founded: Literal["before", "after"]
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        # Another organisation's founding gives the file a second set of default fields, before or
        # after the scene's (D-1098). Only the coordinators of the proposal's own organisation may
        # reject it (UC-37 P1).
        other = founding_record(
            world.clock, organisation=OrganisationId(uuid.uuid4()), founder=PersonId(uuid.uuid4())
        )
        if other_founded == "before":
            world.arrive(other)
        scene = RuleScene.found(world)
        if other_founded == "after":
            world.arrive(other)

        world.arrive(_reject(scene))

        assert world.rows("SELECT COUNT(DISTINCT organisation) FROM observation_field") == [(2,)]
        assert world.rows(_STATE) == [("Rejected", _REASON, None)]


def test_a_rejection_never_shows_a_proposal_whose_own_record_does_not_count(
    tmp_path: Path,
) -> None:
    with (
        PartitionWorld.open(tmp_path / "hers") as world,
        PartitionWorld.open(tmp_path / "other") as other,
    ):
        scene = RuleScene.found(world)
        rejection = _reject(scene)
        _, later_species = scene.species_value("Dasyprocta inventa")

        other.history.land(
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2, Verdict.NOT_COUNTED),
            arrival(rejection, 3),
            # A later value of the species field shows every proposal of the field again.
            arrival(later_species, 4),
        )
        other.bus.catch_up()

        assert other.rows(_STATE) == []


def test_a_rejection_of_one_proposal_leaves_another_proposal_free(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        second = proposal_record_of(world, scene.species)
        world.arrive(second, _reject(scene))
        pending = world.rows(_STATE + " WHERE id = ?", str(second.identifier))

        world.service.reject_threat_category_proposal(
            scene.coordinator, ThreatCategoryProposalId(second.identifier), _REASON
        )
        world.arrive(scene.written())

        assert pending == [("Pending", None, None)]
        assert world.rows(_STATE) == [("Rejected", _REASON, None)] * 2


def test_a_version_takes_the_proposal_in_over_her_waiting_rejection_in_its_own_handling(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        _reject(scene)
        version = arrival(scene.sign(), 30)

        with world.own.transaction():
            ConsensusRuleHandler(world.own).handle(version.record, version.key)

        assert world.rows(_STATE) == [("Accepted", None, str(version.record.identifier))]


def test_the_rejection_that_arrived_shows_its_reason_over_one_that_waits(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        waiting = _reject(scene)
        world.clock.advance(dt.timedelta(minutes=1))
        # Another coordinator rejected on another computer after her, and that rejection arrives
        # first; her rejection's identifier is therefore the lower.
        made_at = world.clock.now()
        other = Record(
            identifier=RecordId(new_record_id(made_at)),
            type=scene.proposal_record.type,
            version=1,
            author=world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR),
            key=world.key,
            time=made_at,
            superseded_record=scene.proposal_record.identifier,
            body={**scene.proposal_record.body, REJECTION_REASON: "Listed already"},
        )
        arrived = arrival(other, 30)

        with world.own.transaction():
            ThreatCategoryProposalHandler(world.own, people=world.people).handle(
                arrived.record, arrived.key
            )

        assert waiting.identifier < other.identifier
        assert world.rows(_STATE) == [("Rejected", "Listed already", None)]


@pytest.mark.parametrize("was_coordinator", [True, False])
def test_a_rejection_that_a_decision_counts_needs_an_author_who_was_a_coordinator(
    tmp_path: Path, *, was_coordinator: bool
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        rejection = _experts_rejection(scene)
        if was_coordinator:
            removal = arrival(sample_record(), 1).key
            world.people.removals[rejection.author, Role.COORDINATOR] = removal

        world.arrive(by_decision(rejection))

        (state, _, _) = world.rows(_STATE)[0]

    assert state == ("Rejected" if was_coordinator else "Pending")


def _experts_rejection(scene: RuleScene) -> Record:
    # The arrival check refuses an expert's record that supersedes a proposal, since only a
    # coordinator rejects one. The world of this test runs no such check, so the record shows that
    # Annotation's own guard holds without it (UC-43 V2, UC-10 E23).
    world = scene.world
    made_at = world.clock.now()
    return Record(
        identifier=RecordId(new_record_id(made_at)),
        type=scene.proposal_record.type,
        version=1,
        author=world.people.give(PersonId(uuid.uuid4()), Role.EXPERT),
        key=world.key,
        time=made_at,
        superseded_record=scene.proposal_record.identifier,
        body={**scene.proposal_record.body, REJECTION_REASON: "Not on the national list"},
    )


def test_an_experts_record_that_supersedes_a_proposal_rejects_nothing(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)

        world.arrive(_experts_rejection(scene))
        pending = world.rows(_STATE)
        version = scene.change()

        assert pending == [("Pending", None, None)]
        assert world.rows(_STATE) == [("Accepted", None, str(version.identifier))]


def test_a_coordinators_rejection_counts_after_an_experts_record_that_did_not(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        world.arrive(_experts_rejection(scene))

        world.arrive(_reject(scene))

        assert world.rows(_STATE) == [("Rejected", _REASON, None)]


def test_a_rejection_rejects_the_proposal_whose_record_it_supersedes(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        second = proposal_record_of(world, scene.species)
        world.arrive(second)
        rejection = _reject(scene)
        # Her record supersedes the first proposal's record, while its body names the second.
        named_wrong = rejection.model_copy(
            update={"body": {**rejection.body, "proposal": str(second.identifier)}}
        )

        world.arrive(named_wrong)

        assert world.rows(_STATE + " WHERE id = ?", str(scene.proposal)) == [
            ("Rejected", _REASON, None)
        ]
        assert world.rows(_STATE + " WHERE id = ?", str(second.identifier)) == [
            ("Pending", None, None)
        ]


def test_a_handler_without_a_reader_of_the_people_counts_no_rejection(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        arrived = arrival(_reject(scene), 30)

        with world.own.transaction():
            ThreatCategoryProposalHandler(world.own).handle(arrived.record, arrived.key)

        assert world.rows(
            "SELECT counts FROM field_version WHERE id = ?", str(arrived.record.identifier)
        ) == [(0,)]
