"""The versions of the consensus rule against the real SQLite file, the bus and a record file.

A version leaves in a signed file that the Rust check accepts (D-581). It counts at its arrival,
and a later change over the same version stays in the history, not counted, with no row (UC-37
E3.1, D-698). Another computer derives the same rows from the same arrivals, and so does a replay
after an earlier change lands late or a version stops counting (C52 of D-1079). The settings of a
version survive a field's later record, and the species' marks follow the version in force. A
version takes in only the proposals that its coordinator accepted and leaves another
organisation's rows alone. A body that breaks the format changes nothing, and the version in force
reads back as its record gives it.
"""

import dataclasses
import json
import math
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.defaults import FieldRole
from pacha.annotation.errors import ParameterOutsideRange
from pacha.annotation.field_rules import wording_of
from pacha.annotation.rule_records import ConsensusRuleHandler, RuleReads, read_version
from pacha.shared_kernel.dtos import (
    AcceptedRank,
    NumberFieldLimits,
    RestrictedFieldAgreement,
    SpeciesThreat,
)
from pacha.shared_kernel.enumerations import Role, TaxonRank, ThreatCategory
from pacha.shared_kernel.identifiers import ObservationFieldId, OrganisationId, PersonId, SpeciesId
from pacha.shared_kernel.records import Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import write_and_check
from tests.support.bus import arrival
from tests.support.clock import START
from tests.support.fields import SPANISH, FieldScene
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.rule_contract import RuleScene, species_value_record
from tests.support.weights import grant, removal

# The rows that a version gives, and the rows it changes, which a replay must give alike.
_RULE_ROWS: Final = (
    "SELECT * FROM consensus_rule ORDER BY id",
    "SELECT * FROM number_field_setting ORDER BY id",
    "SELECT * FROM field_consensus_setting ORDER BY id",
    "SELECT * FROM group_consensus_setting ORDER BY id",
    "SELECT * FROM species_consensus_setting ORDER BY id",
    "SELECT * FROM threat_category_proposal ORDER BY id",
    "SELECT id, sensitive FROM species ORDER BY id",
)
# The rows that the scene writes by hand, since no merged task writes them from records.
_SEEDED: Final = ("species_group",)


def _rows(world: PartitionWorld) -> list[list[tuple[object, ...]]]:
    return [world.rows(statement) for statement in _RULE_ROWS]


def _copy_seeds(scene: RuleScene, target: PartitionWorld) -> None:
    # The species comes to the other computer as its value's record, which the test lands there.
    source = scene.world.own.connection
    with target.own.transaction() as connection:
        for table in _SEEDED:
            query = f"SELECT * FROM {table}"  # noqa: S608  # The names come from _SEEDED.
            for row in source.execute(query).fetchall():
                marks = ", ".join("?" * len(row))
                insert = f"INSERT INTO {table} VALUES ({marks})"  # noqa: S608  # The table is a constant.
                connection.execute(insert, row)


def test_the_first_change_counts_at_arrival_and_another_computer_derives_its_rows(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with (
        PartitionWorld.open(tmp_path / "live", key=signer.key) as world,
        PartitionWorld.open(tmp_path / "replay") as fresh,
    ):
        scene = RuleScene.found(world)
        _copy_seeds(scene, fresh)
        first = scene.sign(minimum_agreeing_people=4)
        rival = scene.sign(minimum_agreeing_people=2)
        waiting = world.rows("SELECT number, organisation_ruled IS NOT NULL FROM consensus_rule")
        (tmp_path / "files").mkdir()
        checked = write_and_check(world, signer, tmp_path / "files" / "rule.jsonl")

        world.arrive(first, rival)
        fresh.arrive(scene.founding)
        fresh.arrive_in_one_file(scene.species_record, scene.proposal_record)
        fresh.arrive(first, rival)

        assert waiting == [(1, 1)]
        assert checked.verdict is FileVerdict.ACCEPTED
        assert checked.lines == checked.waiting == [first, rival]
        assert world.rows(
            "SELECT number, id, minimum_agreeing_people, organisation_ruled IS NOT NULL"
            " FROM consensus_rule ORDER BY number"
        ) == [
            (1, scene.version(1)["id"], 3, 0),
            (2, str(first.identifier), 4, 1),
        ]
        # The first change lists the species as sensitive and marks it when it comes into force.
        assert world.rows("SELECT sensitive FROM species WHERE id = ?", str(scene.species)) == [
            (1,)
        ]
        assert _rows(fresh) == _rows(world)


def test_a_replay_after_an_earlier_change_lands_late_gives_another_computer_s_rows(
    tmp_path: Path,
) -> None:
    with (
        PartitionWorld.open(tmp_path / "live") as world,
        PartitionWorld.open(tmp_path / "fresh") as fresh,
    ):
        scene = RuleScene.found(world)
        _copy_seeds(scene, fresh)
        taking = scene.sign(minimum_agreeing_people=4)
        earlier = scene.sign(minimum_agreeing_people=2, accepted_proposals=frozenset())
        world.history.land(arrival(taking, 10))
        world.bus.catch_up()
        accepted = world.rows("SELECT state, accepted_in FROM threat_category_proposal")

        world.history.land(arrival(earlier, 5))
        world.bus.catch_up()
        fresh.history.land(
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2),
            arrival(earlier, 5),
            arrival(taking, 10),
        )
        fresh.bus.catch_up()

        assert accepted == [("Accepted", str(taking.identifier))]
        assert world.rows("SELECT state, accepted_in FROM threat_category_proposal") == [
            ("Pending", None)
        ]
        assert scene.version(2)["id"] == str(earlier.identifier)
        assert _rows(world) == _rows(fresh)


def test_a_replay_gives_the_proposal_to_an_earlier_change_that_takes_it_in_too(
    tmp_path: Path,
) -> None:
    with (
        PartitionWorld.open(tmp_path / "live") as world,
        PartitionWorld.open(tmp_path / "fresh") as fresh,
    ):
        scene = RuleScene.found(world)
        _copy_seeds(scene, fresh)
        taking = scene.sign(minimum_agreeing_people=4)
        earlier = scene.sign(minimum_agreeing_people=2)
        world.history.land(arrival(taking, 10))
        world.bus.catch_up()

        world.history.land(arrival(earlier, 5))
        world.bus.catch_up()
        fresh.history.land(
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2),
            arrival(earlier, 5),
            arrival(taking, 10),
        )
        fresh.bus.catch_up()

        for computer in (world, fresh):
            assert computer.rows("SELECT state, accepted_in FROM threat_category_proposal") == [
                ("Accepted", str(earlier.identifier))
            ]
        assert _rows(world) == _rows(fresh)


def test_a_replay_that_stops_counting_a_version_returns_its_proposal_and_its_species_mark(
    tmp_path: Path,
) -> None:
    with (
        PartitionWorld.open(tmp_path / "live") as world,
        PartitionWorld.open(tmp_path / "fresh") as fresh,
    ):
        scene = RuleScene.found(world)
        agouti, value = scene.species_value("Dasyprocta inventa")
        _copy_seeds(scene, fresh)
        listed = SpeciesThreat(
            species=agouti, iucn=ThreatCategory.VULNERABLE, national=None, sensitive=True
        )
        taking = scene.sign(threat_categories=(listed,), sensitive_species=frozenset({agouti}))
        world.history.land(arrival(value, 3), arrival(taking, 10))
        world.bus.catch_up()
        marked = world.rows("SELECT sensitive FROM species WHERE id = ?", str(agouti))
        # The removal of the coordinator who signed version 2 lands stamped before it, and the
        # exchange judges version 2 again as not counted (UC-10 E18, D-370). The fake history
        # takes that second verdict by hand.
        late = removal(grant(scene.coordinator, Role.COORDINATOR), START)
        not_counted = arrival(taking, 10, Verdict.NOT_COUNTED)

        world.history.land(arrival(late, 5))
        world.history.arrivals[not_counted.key] = not_counted
        world.bus.catch_up()
        fresh.history.land(
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2),
            arrival(value, 3),
            arrival(late, 5),
            not_counted,
        )
        fresh.bus.catch_up()

        assert marked == [(1,)]
        assert world.rows("SELECT state, accepted_in FROM threat_category_proposal") == [
            ("Pending", None)
        ]
        assert world.rows("SELECT sensitive FROM species WHERE id = ?", str(agouti)) == [(0,)]
        assert _rows(world) == _rows(fresh)


def test_a_species_whose_value_arrives_after_the_version_takes_the_version_s_mark(
    tmp_path: Path,
) -> None:
    with (
        PartitionWorld.open(tmp_path / "live") as world,
        PartitionWorld.open(tmp_path / "fresh") as fresh,
    ):
        scene = RuleScene.found(world)
        agouti, value = scene.species_value("Dasyprocta inventa")
        listed = SpeciesThreat(
            species=agouti, iucn=ThreatCategory.VULNERABLE, national=None, sensitive=True
        )
        taking = scene.sign(threat_categories=(listed,), sensitive_species=frozenset({agouti}))

        # Her version's file is stamped before the file that carries the species' value.
        fresh.history.land(
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2),
            arrival(taking, 10),
            arrival(value, 12),
        )
        fresh.bus.catch_up()

        assert fresh.rows("SELECT sensitive FROM species WHERE id = ?", str(agouti)) == [(1,)]


def test_a_species_of_another_organisation_takes_the_mark_of_that_organisation_s_version(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        RuleScene.found(world)
        other = OrganisationId(uuid.uuid4())
        founder = PersonId(uuid.uuid4())
        founding = founding_record(world.clock, organisation=other, founder=founder)
        world.arrive(founding)
        tapir, value = species_value_record(world, founding, founder, "Tapirus inventus")
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO species_consensus_setting (id, iucn_category, national_category,"
                " sensitive, consensus_rule, species)"
                " SELECT ?, NULL, NULL, 1, id, ? FROM consensus_rule WHERE organisation_ruled = ?",
                (str(uuid.uuid4()), str(tapir), str(other)),
            )

        world.arrive(value)

        assert world.rows("SELECT sensitive FROM species WHERE id = ?", str(tapir)) == [(1,)]


def test_a_version_leaves_a_rejected_proposal_rejected(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        reason = "The national list was revised"
        world.service.reject_threat_category_proposal(scene.coordinator, scene.proposal, reason)
        world.arrive(scene.written())

        scene.change()

        assert world.rows(
            "SELECT state, rejection_reason, accepted_in FROM threat_category_proposal"
        ) == [("Rejected", reason, None)]


def test_a_proposal_stays_with_the_first_version_that_takes_it_in(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        first = scene.change()

        scene.change(2)
        scene.change(3)

        assert world.rows("SELECT state, accepted_in FROM threat_category_proposal") == [
            ("Accepted", str(first.identifier))
        ]


def test_a_version_takes_in_only_the_proposals_she_accepted(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        other = str(uuid.uuid4())
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO threat_category_proposal (id, threat_list, category, state,"
                " rejection_reason, proposed_by, accepted_in, species)"
                " SELECT ?, threat_list, category, state, rejection_reason, proposed_by,"
                " accepted_in, species FROM threat_category_proposal WHERE id = ?",
                (other, str(scene.proposal)),
            )

        scene.change()

        assert world.rows(
            "SELECT state, accepted_in FROM threat_category_proposal WHERE id = ?", other
        ) == [("Pending", None)]


def test_a_version_refused_at_arrival_leaves_version_1_in_force(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        record = scene.sign(minimum_agreeing_people=4)

        world.arrive(record, verdict=Verdict.NOT_COUNTED)

        assert world.rows("SELECT number, organisation_ruled IS NOT NULL FROM consensus_rule") == [
            (1, 1)
        ]
        assert world.rows("SELECT state FROM threat_category_proposal") == [("Pending",)]


def test_a_version_handed_again_at_a_later_arrival_changes_no_row(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        record = scene.change(minimum_agreeing_people=4)
        before = _rows(world)
        again = arrival(record, 30)

        with world.own.transaction():
            ConsensusRuleHandler(world.own).handle(again.record, again.key)

        assert _rows(world) == before


def test_the_species_marks_follow_the_version_in_force(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        by_hand = SpeciesId(uuid.uuid4())
        scene.add_species(by_hand, "Dasyprocta inventa")
        unnamed = SpeciesId(uuid.uuid4())
        scene.add_species(unnamed, "Mazama inventa", sensitive=True)

        listed_low = SpeciesThreat(
            species=unnamed, iucn=ThreatCategory.LEAST_CONCERN, national=None, sensitive=False
        )
        scene.change(
            sensitive_species=frozenset({scene.species, by_hand}),
            threat_categories=(*scene.parameters().threat_categories, listed_low),
        )
        marked = world.rows("SELECT id, sensitive FROM species ORDER BY scientific_name")
        scene.change(2, sensitive_species=frozenset({scene.species}))

        assert marked == [(str(scene.species), 1), (str(by_hand), 1), (str(unnamed), 0)]
        assert world.rows("SELECT id, sensitive FROM species ORDER BY scientific_name") == [
            (str(scene.species), 1),
            (str(by_hand), 0),
            (str(unnamed), 0),
        ]


def test_a_setting_that_the_new_version_leaves_out_passes_on(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        second = scene.change()

        third = scene.change(
            2, number_field_limits=(), restricted_field_agreements=(), accepted_ranks=()
        )

        for record in (second, third):
            assert world.rows(
                "SELECT n.range, n.tolerance, f.agreeing_answers, g.accepted_rank"
                " FROM number_field_setting n, field_consensus_setting f, group_consensus_setting g"
                " WHERE n.consensus_rule = ?1 AND f.consensus_rule = ?1 AND g.consensus_rule = ?1",
                str(record.identifier),
            ) == [('{"end":20.0,"start":0.0}', 2.0, 2, "genus")]


def test_a_field_s_later_record_keeps_the_version_s_setting_of_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        record = scene.change()
        renamed = FieldScene(world).later_version(
            scene.field(FieldRole.COUNT),
            at=START,
            becoming=lambda each: dataclasses.replace(
                each, name=wording_of("Cuántos animales", SPANISH, ())
            ),
        )

        world.arrive(renamed)

        (span,) = world.rows(
            "SELECT range FROM number_field_setting WHERE consensus_rule = ?",
            str(record.identifier),
        )
        assert json.loads(str(span[0])) == {"start": 0.0, "end": 20.0}


def test_a_body_that_breaks_the_format_changes_no_row_and_holds_no_later_version_back(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        signed = scene.sign(minimum_agreeing_people=4)
        broken = signed.model_copy(update={"body": {**signed.body, "values": {}}})
        before = _rows(world)

        world.arrive(broken)
        after = _rows(world)
        scene.change(minimum_agreeing_people=5)

        assert after == before
        assert scene.version(2)["minimum_agreeing_people"] == 5


def _foreign_species_field(world: PartitionWorld, scene: RuleScene) -> ObservationFieldId:
    # Another organisation's species field: a copy of this one's row under a new identifier.
    field = ObservationFieldId(uuid.uuid4())
    with world.own.transaction() as connection:
        connection.execute(
            "CREATE TEMP TABLE copied AS SELECT * FROM observation_field WHERE id = ?",
            (str(scene.field(FieldRole.SPECIES)),),
        )
        connection.execute(
            "UPDATE copied SET id = ?, organisation = ?", (str(field), str(uuid.uuid4()))
        )
        connection.execute("INSERT INTO observation_field SELECT * FROM copied")
        connection.execute("DROP TABLE copied")
    return field


def test_a_version_leaves_the_mark_of_another_organisation_s_species(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        foreign = SpeciesId(uuid.uuid4())
        field = _foreign_species_field(world, scene)
        scene.add_species(foreign, "Tapirus inventus", sensitive=True, field=field)

        scene.change()

        assert world.rows("SELECT sensitive FROM species WHERE id = ?", str(foreign)) == [(1,)]


def _foreign_version_in_force(world: PartitionWorld) -> str:
    # Another organisation's version in force: a copy of this one's ruling row under a new
    # identifier.
    version, other = str(uuid.uuid4()), str(uuid.uuid4())
    with world.own.transaction() as connection:
        connection.execute(
            "CREATE TEMP TABLE copied AS SELECT * FROM consensus_rule WHERE organisation_ruled = ?",
            (str(world.people.organisation),),
        )
        connection.execute(
            "UPDATE copied SET id = ?, organisation = ?, organisation_ruled = ?",
            (version, other, other),
        )
        connection.execute("INSERT INTO consensus_rule SELECT * FROM copied")
        connection.execute("DROP TABLE copied")
    return version


def test_another_organisation_s_version_in_force_marks_no_species_of_this_organisation(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        unlisted = SpeciesId(uuid.uuid4())
        scene.add_species(unlisted, "Dasyprocta inventa")
        foreign = _foreign_version_in_force(world)
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO species_consensus_setting (id, iucn_category, national_category,"
                " sensitive, consensus_rule, species) VALUES (?, NULL, NULL, 1, ?, ?)",
                (str(uuid.uuid4()), foreign, str(unlisted)),
            )

        scene.change()

        assert world.rows("SELECT sensitive FROM species WHERE id = ?", str(unlisted)) == [(0,)]


# One setting of each kind that passes on, for another organisation's version: the setting's
# identifier, the version and an item of that organisation.
_FOREIGN_SETTINGS: Final = (
    (
        "INSERT INTO number_field_setting (id, range, tolerance, consensus_rule, number_field)"
        """ VALUES (?, '{"end":5.0,"start":0.0}', 1.0, ?, ?)"""
    ),
    (
        "INSERT INTO field_consensus_setting (id, agreeing_answers, consensus_rule,"
        " observation_field) VALUES (?, 2, ?, ?)"
    ),
    (
        "INSERT INTO group_consensus_setting (id, accepted_rank, consensus_rule, species_group)"
        " VALUES (?, 'genus', ?, ?)"
    ),
)


def test_a_change_leaves_another_organisation_s_version_and_its_settings_alone(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        foreign = _foreign_version_in_force(world)
        with world.own.transaction() as connection:
            for statement in _FOREIGN_SETTINGS:
                connection.execute(statement, (str(uuid.uuid4()), foreign, str(uuid.uuid4())))
        foreign_row = world.rows("SELECT * FROM consensus_rule WHERE id = ?", foreign)
        first = scene.sign(minimum_agreeing_people=4)
        rival = scene.sign(minimum_agreeing_people=2)

        world.arrive(first, rival)

        assert world.rows("SELECT * FROM consensus_rule WHERE id = ?", foreign) == foreign_row
        assert world.rows("SELECT id FROM consensus_rule WHERE id = ?", str(rival.identifier)) == []
        signed = read_version(first)
        assert signed is not None
        assert RuleReads(world.own.connection).in_force(world.people.organisation) == signed[1]


def test_the_version_in_force_reads_back_as_its_record_gives_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        scene.change()
        open_ended = NumberFieldLimits(
            field=scene.field(FieldRole.COUNT), range_low=0.0, range_high=math.inf, tolerance=2.0
        )

        # Each setting differs from version 2's. The reader must leave version 2's settings out,
        # and they must not pass on over hers.
        record = scene.change(
            2,
            number_field_limits=(open_ended,),
            restricted_field_agreements=(
                RestrictedFieldAgreement(field=scene.field(FieldRole.SEX), agreeing_answers=3),
            ),
            accepted_ranks=(AcceptedRank(species_group=scene.group, rank=TaxonRank.SPECIES),),
            threat_categories=(
                SpeciesThreat(
                    species=scene.species,
                    iucn=ThreatCategory.ENDANGERED,
                    national=None,
                    sensitive=True,
                ),
            ),
            accepted_proposals=frozenset(),
        )

        signed = read_version(record)
        assert signed is not None
        assert RuleReads(world.own.connection).in_force(world.people.organisation) == signed[1]
        # The field's own record stores an open end as null, and the range in force reads that
        # form (D-803).
        assert world.rows(
            "SELECT range FROM number_field_setting WHERE consensus_rule = ?",
            str(record.identifier),
        ) == [('{"end":null,"start":0.0}',)]


def test_a_dependent_range_reads_the_version_in_force_while_its_value_lies_outside(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        scene.change(ordinary_target=0.9, detector_blank_weight=1.0)

        with pytest.raises(ParameterOutsideRange) as refused:
            scene.sign(2, ordinary_target=1.2, detector_blank_weight=1.2)

        assert str(refused.value) == (
            "ordinary_target must lie from 0.51 to 0.995; detector_blank_weight must lie from"
            " 0 to 1.098612, a range that ordinary_target sets"
        )
