"""Integration tests of calibrations and audits against the module's real file and records.

A calibration judges every field again with its numbers, in both directions (D-731). Of two
calibrations that replace the same one the first to arrive counts (D-710), and one computed under
a version that a newer one replaced before it arrived counts no more (UC-47 E7). A version that
arrives after a calibration rules with the calibration's figures.
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation import domain
from pacha.annotation.calibration_records import CalibrationReads, calibrated_fields
from pacha.annotation.checked_answers import CheckedAnswers
from pacha.annotation.consensus.audit_models import PeerGroup
from pacha.annotation.consensus.calibrated import Calibrations, VersionArrival, Weights
from pacha.annotation.consensus.judgement import RuleVersion
from pacha.annotation.consensus.learning import RANGES
from pacha.annotation.consensus.rule import FigurePoints, LearnedPoints, Rule, points_of
from pacha.annotation.defaults import DEFAULT_RULE, FieldRole
from pacha.annotation.errors import AnswersChangedSincePreview
from pacha.annotation.rule_records import RuleReads
from pacha.local_api.core import folder_rule_of
from pacha.shared_kernel.dtos import AcceptedRank, SharedFolder
from pacha.shared_kernel.enumerations import FieldKind, FolderKind, Role, TaxonRank
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
    SpeciesId,
)
from pacha.shared_kernel.records import Verdict, make_record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.bus import stamp_at
from tests.support.calibration_contract import CalibrationScene, calibration_of

_SHARED: Final = SharedFolder(folder="shared", shared_by="Valle Alto Trust")
_COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="Valle Alto Trust")
_LAST_COORDINATOR: Final = PersonId(uuid.UUID("ffffffff-ffff-4fff-bfff-ffffffffffff"))
"""A coordinator whose identifier comes after every other, so no rule by identifier names her."""


def _three_annotators_agree(scene: CalibrationScene) -> tuple[str, list[PersonId]]:
    # Three annotators at the starting 0.80 lead by 4.16 points, over the target's 2.94, so the
    # sex field becomes Final without an expert (D-691).
    people = [PersonId(uuid.uuid4()) for _ in range(3)]
    for person in people:
        scene.world.people.give(person, Role.ANNOTATOR)
    field = scene.confirm(
        SequenceId(uuid.uuid4()),
        scene.rules.field(FieldRole.SEX),
        scene.other_sex,
        voters=tuple((person, Role.ANNOTATOR) for person in people),
    )
    return str(field), people


def _state(scene: CalibrationScene, field: str) -> object:
    return scene.row("SELECT state FROM field_of_a_sequence WHERE id = ?", field)


def _counted(scene: CalibrationScene) -> CalibrationId | None:
    counted = CalibrationReads(scene.world.own.connection).counted(scene.world.people.organisation)
    return None if counted is None else counted[0]


def test_a_calibration_judges_every_field_again_in_both_directions(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        field, people = _three_annotators_agree(scene)
        scene.counted_calibration()
        final_before = _state(scene, field)
        lowered = calibration_of(scene, people, RANGES[PeerGroup.ANNOTATORS].low, _counted(scene))

        world.arrive(lowered)
        reopened = _state(scene, field)
        world.service.return_to_calibration(scene.rules.coordinator, None)
        scene.land_written()

        assert (final_before, reopened, _state(scene, field)) == (("Final",), ("Open",), ("Final",))


def test_of_two_calibrations_over_the_same_one_only_the_first_to_arrive_counts(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        _, people = _three_annotators_agree(scene)
        first = calibration_of(scene, people, 0.7, None)
        second = calibration_of(scene, people, 0.6, None)

        world.arrive(first, second)

        kept = world.rows("SELECT id, number, replaced FROM calibration")
        assert kept == [(first.body["calibration"], 1, None)]
        assert calibrated_fields(world.own.connection, second, None) == []


def test_a_calibration_that_the_arrival_check_does_not_count_keeps_no_row(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        _, people = _three_annotators_agree(scene)

        world.arrive(calibration_of(scene, people, 0.7, None), verdict=Verdict.NOT_COUNTED)

        assert world.rows("SELECT id FROM calibration") == []


def test_a_calibration_under_a_replaced_rule_version_counts_no_more(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        _, people = _three_annotators_agree(scene)
        late = calibration_of(scene, people, 0.7, None)
        scene.rules.change(1)

        world.arrive(late)

        assert world.rows("SELECT id FROM calibration") == []


def test_an_audit_and_its_flags_give_one_row_in_either_order_of_arrival(tmp_path: Path) -> None:
    for order in ((0, 1), (1, 0)):
        with PartitionWorld.open(tmp_path / str(order[0])) as world:
            scene = CalibrationScene.found(world)
            world.service.decline_calibration(scene.rules.coordinator, scene.preview())
            audit, flags = world.outbox.appended[-1]
            audit_arrives_at = to_column(stamp_at(world.minutes + 1))

            world.receive([audit, flags], order)

            assert world.rows("SELECT id, flagged_annotators FROM audit") == [
                (str(audit.identifier), f'["{scene.annotator}"]')
            ]
            # The entry waits from the audit's arrival, which every computer shares (D-371).
            assert world.rows(
                "SELECT field_of_a_sequence, reason, entered_queue_at FROM review_queue_entry"
            ) == [(str(scene.sex_field), "disagreement of the audit", audit_arrives_at)]


def test_an_answer_that_changed_without_a_new_arrival_refuses_the_acceptance(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        preview = scene.preview()
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_values SET field_value = ? WHERE observation IN (SELECT o.id"
                " FROM observation o JOIN answer a ON a.id = o.id WHERE a.classified_by = ?"
                " AND o.field_of_a_sequence = ?)",
                (str(scene.other_sex), str(scene.annotator), str(scene.sex_field)),
            )

        with pytest.raises(AnswersChangedSincePreview):
            world.service.accept_calibration(scene.rules.coordinator, preview)


def test_an_answer_of_another_organisation_after_the_preview_leaves_the_acceptance_free(
    tmp_path: Path,
) -> None:
    """UC-47 E5: only the organisation's own answers that arrive after the preview refuse it."""
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        preview = scene.preview()
        scene.answer_after(preview, foreign=True)

        world.service.accept_calibration(scene.rules.coordinator, preview)
        scene.land_written()

        assert _counted(scene) == preview.calibration


def test_an_expert_never_checks_herself_and_a_sensitive_field_is_hard(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET names_sensitive_species = 1 WHERE id = ?",
                (str(scene.sex_field),),
            )
        rule = RuleReads(world.own.connection).in_force(world.people.organisation)
        assert rule is not None

        learned = CheckedAnswers(world.own.connection).learn(world.people.organisation, rule.values)

        assert {person for person, _ in learned.records} == {scene.annotator}
        sex = learned.records[(scene.annotator, scene.rules.field(FieldRole.SEX))]
        assert (sex.easy.checked, sex.hard.checked) == (0, 1)


def test_each_calibration_replaces_the_one_counted_and_takes_the_next_number(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        _, people = _three_annotators_agree(scene)
        kept: list[tuple[CalibrationId | None, list[tuple[object, ...]]]] = []
        replaced: CalibrationId | None = None
        for value in (0.7, 0.6, 0.65):
            world.arrive(calibration_of(scene, people, value, replaced))
            replaced = _counted(scene)
            kept.append((replaced, world.rows("SELECT number FROM calibration ORDER BY number")))

        identifiers = [str(identifier) for identifier, _ in kept]
        assert [rows for _, rows in kept] == [[(1,)], [(1,), (2,)], [(1,), (2,), (3,)]]
        assert world.rows("SELECT id, number, replaced FROM calibration ORDER BY number") == [
            (identifiers[0], 1, None),
            (identifiers[1], 2, identifiers[0]),
            (identifiers[2], 3, identifiers[1]),
        ]


def test_an_accepted_calibration_keeps_both_role_averages_and_a_return_copies_them(
    tmp_path: Path,
) -> None:
    """The planner's ruling keeps one average per role (A123); a return copies them (D-711).

    The annotator was right on both fields an expert confirmed, and no other expert checked the
    expert, so the experts keep the starting 0.97.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        preview = scene.preview()
        world.service.accept_calibration(scene.rules.coordinator, preview)
        scene.land_written()
        world.service.return_to_calibration(scene.rules.coordinator, preview.calibration)
        scene.land_written()

        assert world.rows(
            "SELECT c.number, r.role, r.average FROM role_average r"
            " JOIN calibration c ON c.id = r.calibration ORDER BY c.number, r.role"
        ) == [
            (1, "annotator", 1.0),
            (1, "expert", 0.97),
            (2, "annotator", 1.0),
            (2, "expert", 0.97),
        ]


def test_the_clocks_record_names_the_coordinator_whose_key_signs_it_here(
    tmp_path: Path,
) -> None:
    """D-580: Synchronisation refuses a record whose author does not hold the key that signed it.

    The Clock runs on the computer of the coordinator who synchronises first (UC-47 V1.2), here
    the one whose identifier comes last.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        world.people.give(_LAST_COORDINATOR, Role.COORDINATOR)
        world.people.keys[world.key] = _LAST_COORDINATOR

        world.service.prepare_calibration(world.people.organisation)

        (prepared,) = world.outbox.appended[-1]
        assert prepared.author == _LAST_COORDINATOR
        told = prepared.body["coordinators"]
        assert isinstance(told, list)
        assert sorted(map(str, told)) == sorted(
            str(person) for person in (scene.rules.coordinator, _LAST_COORDINATOR)
        )


@pytest.mark.parametrize("holder", [None, Role.ANNOTATOR])
def test_the_clock_writes_nothing_on_a_computer_without_a_coordinators_key(
    tmp_path: Path, holder: Role | None
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        CalibrationScene.found(world)
        if holder is not None:
            world.people.give(_LAST_COORDINATOR, holder)
            world.people.keys[world.key] = _LAST_COORDINATOR
        written = len(world.outbox.appended)

        world.service.prepare_calibration(world.people.organisation)

        assert len(world.outbox.appended) == written


def test_the_flags_go_to_the_coordinators_folder_and_the_audit_to_the_shared_one(
    tmp_path: Path,
) -> None:
    """D-354, D-960: no annotator's computer receives the coordinators' folder."""
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        world.service.decline_calibration(scene.rules.coordinator, scene.preview())
        audit, flags = world.outbox.appended[-1]
        rule = folder_rule_of(
            {FolderKind.SHARED_FOLDER: _SHARED, FolderKind.COORDINATORS_FOLDER: _COORDINATORS}
        )

        assert (rule.folder_of(audit), rule.folder_of(flags)) == (_SHARED, _COORDINATORS)


def test_a_rule_version_that_arrives_after_a_calibration_rules_with_its_figures(
    tmp_path: Path,
) -> None:
    """UC-47 E7: version 1, then cal-1, then versions 2 and 3, as the judge's line reads them.

    Three annotators at cal-1's 0.70 lead by 2.54 points. Version 1's target of 0.95 asks 2.94,
    version 2's 0.92 asks 2.44 and version 3's 0.97 asks 3.48. At the starting 0.80 they would
    lead by 4.16 and pass all three. The detector's vote drops to 1.0, under half of version 2's
    target, as the rule's ranges ask.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        field, people = _three_annotators_agree(scene)
        world.arrive(calibration_of(scene, people, 0.7, None))
        states = [_state(scene, field)]

        scene.rules.change(1, ordinary_target=0.92, detector_blank_weight=1.0)
        states.append(_state(scene, field))
        scene.rules.change(2, ordinary_target=0.97, detector_blank_weight=1.0)
        states.append(_state(scene, field))

        assert states == [("Open",), ("Final",), ("Open",)]


def test_a_calibration_keeps_the_genus_that_the_version_accepts(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        rules = scene.rules
        genus = SpeciesId(uuid.uuid4())
        rules.add_species(genus, "Leopardus")
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE species SET rank = 'genus', \"group\" = ? WHERE id = ?",
                (str(rules.group), str(genus)),
            )
        people = [PersonId(uuid.uuid4()) for _ in range(3)]
        field = scene.confirm(
            SequenceId(uuid.uuid4()),
            rules.field(FieldRole.SPECIES),
            FieldValueId(genus),
            voters=tuple((person, Role.ANNOTATOR) for person in people),
        )
        states = []
        rules.change(1, accepted_ranks=())
        states.append(_state(scene, str(field)))
        rules.change(
            2, accepted_ranks=(AcceptedRank(species_group=rules.group, rank=TaxonRank.GENUS),)
        )
        states.append(_state(scene, str(field)))
        world.arrive(calibration_of(scene, people, 0.8, None))
        states.append(_state(scene, str(field)))

        assert states == [("Open",), ("Final",), ("Final",)]


def test_the_judge_weighs_a_field_figure_at_both_weights_and_a_group_figure_as_an_animal(
    tmp_path: Path,
) -> None:
    """D-715, D-731: a blank weighs half an animal answer under the default rule.

    The observation type holds the blank, and a species answer never votes blank.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        rule = RuleReads(world.own.connection).in_force(world.people.organisation)
        assert rule is not None
        observation_type = scene.rules.field(FieldRole.OBSERVATION_TYPE)
        figure: domain.ReliabilityParts = {
            "person": scene.annotator,
            "value": 0.9,
            "easy_score": 0.9,
            "hard_score": 0.9,
            "at_bound": False,
        }
        values = domain.CalibrationValues(
            group_reliabilities=(
                domain.GroupReliability(**figure, species_group=scene.rules.group),
            ),
            field_reliabilities=(domain.FieldReliability(**figure, field=observation_type),),
        )
        signed = domain.Calibration.create(
            rule, scene.rules.coordinator, world.clock.now(), None, None, values
        )
        world.arrive(
            make_record(
                world.clock,
                record_type="Calibration",
                version=1,
                author=scene.rules.coordinator,
                key=world.key,
                body=signed.body(),
            )
        )

        field_points = _learned(world, observation_type, FieldKind.LIST_OF_VALUES)
        species_points = _learned(world, scene.rules.field(FieldRole.SPECIES), FieldKind.SPECIES)

        assert field_points.fields[scene.annotator] == FigurePoints(
            points_of(0.9), points_of(0.9, 0.5)
        )
        assert species_points.groups[(scene.annotator, scene.rules.group)] == points_of(0.9)


def _learned(
    world: PartitionWorld, observation_field: ObservationFieldId, kind: FieldKind
) -> LearnedPoints:
    # One version of the default rule, which arrived before the calibration, then the
    # calibration's own arrival in the judge's line.
    version = VersionArrival(
        ArrivalKey(dt.datetime(2026, 1, 1, tzinfo=dt.UTC), RecordId(uuid.uuid4())),
        RuleVersion(Rule.of(DEFAULT_RULE)),
        Weights(DEFAULT_RULE.animal_answer_weight, DEFAULT_RULE.blank_answer_weight),
        RecordId(uuid.uuid4()),
    )
    line = Calibrations(world.own.connection).follow(
        world.people.organisation, observation_field, kind, [version]
    )
    ((_, calibrated),) = line.later
    assert calibrated.rule.learned is not None
    return calibrated.rule.learned
