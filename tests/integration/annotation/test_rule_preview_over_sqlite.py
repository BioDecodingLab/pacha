"""The preview and the warning of the rule page judge the real file's fields under new values.

Each test founds an organisation in Annotation's real SQLite file, seeds annotators' arrived
answers on its fields and judges them under version 1, then asks the queries of UC-37 about
values that the coordinator has not signed.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.consensus.calibrated import ProposedCalibration, Weights
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.judgement import RuleVersion
from pacha.annotation.consensus.proposed import ProposedVersion
from pacha.annotation.consensus.rule import Rule
from pacha.annotation.consensus.taxa import NO_PLACEMENT
from pacha.annotation.defaults import FieldRole
from pacha.annotation.errors import ParameterOutsideRange
from pacha.annotation.rule_reading import values_of
from pacha.shared_kernel.dtos import AssignmentEffect, BatchEffect, FeasibilityWarning, FieldEffect
from pacha.shared_kernel.enumerations import (
    AnswerState,
    AssignmentState,
    BatchState,
    FeasibilityKind,
    FieldState,
    MembershipEnd,
    PersonStatus,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    CalibrationId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
    SpeciesId,
)
from pacha.shared_kernel.records import new_record_id
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.annotation_records import field_record
from tests.support.assign_queries import seed_vote
from tests.support.calibration_contract import CalibrationScene, calibration_of
from tests.support.identification import left_and_right
from tests.support.identification_queries import IdentifyingScene
from tests.support.offer_scene import OfferScene
from tests.support.rule_contract import bare_parameters, field_of
from tests.support.rule_fields import AnsweredFields


@pytest.fixture
def organisation(tmp_path: Path) -> Iterator[AnsweredFields]:
    """Found an organisation with version 1 in force in a file of the test's own."""
    with PartitionWorld.open(tmp_path) as world:
        yield AnsweredFields.found(world)


def _other_species(organisation: AnsweredFields) -> FieldValueId:
    species = SpeciesId(uuid.uuid4())
    organisation.rule.add_species(species, "Dasyprocta inventa")
    return FieldValueId(species)


def _answer_in_another_organisation(
    organisation: AnsweredFields, voters: int, *, idle: int = 0
) -> tuple[SequenceId, ObservationFieldId, FieldValueId]:
    world = organisation.world
    other = founding_record(
        world.clock, organisation=OrganisationId(uuid.uuid4()), founder=PersonId(uuid.uuid4())
    )
    world.arrive(other)
    species = SpeciesId(uuid.uuid4())
    field = field_of(other, FieldRole.SPECIES)
    organisation.rule.add_species(species, "Tapirus alienus", field=field)
    # Its annotators answer through a batch that they hold beside the idle ones, which the
    # effect leaves out too.
    offer = organisation.people.annotation_batch(sequences=1, founded=(field,))
    (sequence,) = offer.sequences
    offers = OfferScene(organisation.people)
    for person in organisation.annotators(idle):
        offers.take(person, offer)
    for person in organisation.annotators(voters):
        assignment = AssignmentId(offers.take(person, offer).identifier)
        answer = seed_vote(
            organisation.people,
            person,
            sequence,
            field,
            FieldValueId(species),
            assignment=assignment,
        )
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET arrived_at = ? WHERE id = ?",
                (to_column(world.clock.now()), answer),
            )
    ((row,),) = world.rows(
        "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
        str(sequence),
        str(field),
    )
    with world.own.transaction() as connection:
        FieldStates(connection).derive(FieldOfASequenceId(uuid.UUID(str(row))))
    return sequence, field, FieldValueId(species)


def _review_in_another_organisation(organisation: AnsweredFields) -> None:
    # Two experts hold a review batch over the field that one annotator of another organisation
    # answered, which its own rule leaves short of Final.
    sequence, field, _ = _answer_in_another_organisation(organisation, 1)
    offer = organisation.people.review_batch_over(
        ((sequence, field),), ReviewReason.ANSWERS_DISAGREE
    )
    offers = OfferScene(organisation.people)
    for expert in organisation.experts(2):
        offers.take(expert, offer)


def test_a_raised_minimum_lists_a_field_of_three_agreeing_annotators_as_leaving_final(
    organisation: AnsweredFields,
) -> None:
    three = organisation.answered(3)
    two = organisation.answered(2)
    _answer_in_another_organisation(organisation, 3)
    _answer_in_another_organisation(organisation, 2, idle=1)
    before = database_digest(organisation.world.own.connection)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator, bare_parameters(minimum_agreeing_people=4)
    )

    assert (organisation.state(three), organisation.state(two)) == (
        FieldState.FINAL,
        FieldState.OPEN,
    )
    assert preview.effect.leaving_final == (
        FieldEffect(
            sequence=three,
            field=organisation.rule.field(FieldRole.SPECIES),
            sureness=0.9846,
            asked=0.95,
        ),
    )
    # Two other organisations' fields follow their own rule: three agreeing annotators stay
    # Final there, and the held batch of two agreeing annotators and an idle one is in no list.
    assert preview.effect.becoming_final == ()
    assert preview.effect.batches_needing_more == ()
    assert preview.effect.batches_holding_more == ()
    assert database_digest(organisation.world.own.connection) == before


def test_a_higher_starting_reliability_lists_two_agreeing_annotators_as_becoming_final(
    organisation: AnsweredFields,
) -> None:
    two = organisation.answered(2)
    organisation.answered(3)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(minimum_agreeing_people=2, annotator_starting_reliability=0.85),
    )

    # Two answers at 0.85 lead by 3.469 points, above the 2.944 of the target 0.95. The field of
    # three answers is Final already, so it becomes nothing.
    assert preview.effect.becoming_final == (
        FieldEffect(
            sequence=two,
            field=organisation.rule.field(FieldRole.SPECIES),
            sureness=0.9697,
            asked=0.95,
        ),
    )
    assert preview.effect.leaving_final == ()


def test_a_field_that_names_a_sensitive_species_leaves_final_beside_the_sensitive_target(
    organisation: AnsweredFields,
) -> None:
    three = organisation.answered(3)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(sensitive_species=frozenset({organisation.rule.species})),
    )

    # The species field of a sensitive species asks experts, so three annotators no longer
    # make it Final, and it shows beside the 98.5% of a sensitive species.
    assert preview.effect.leaving_final == (
        FieldEffect(
            sequence=three,
            field=organisation.rule.field(FieldRole.SPECIES),
            sureness=0.9846,
            asked=0.985,
        ),
    )


def test_the_sex_of_a_newly_sensitive_species_leaves_final_beside_the_sensitive_target(
    organisation: AnsweredFields,
) -> None:
    three = organisation.answered(3)
    ((female,),) = organisation.world.rows(
        "SELECT id FROM field_value WHERE field = ? AND position = 0",
        str(organisation.rule.field(FieldRole.SEX)),
    )
    organisation.answered(
        3, sequence=three, role=FieldRole.SEX, value=FieldValueId(uuid.UUID(str(female)))
    )

    # The sex depends on the species (D-510), so a species that the proposed values mark
    # sensitive asks its 98.5% of the sex too (D-727).
    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(sensitive_species=frozenset({organisation.rule.species})),
    )

    assert (
        FieldEffect(
            sequence=three,
            field=organisation.rule.field(FieldRole.SEX),
            sureness=0.9846,
            asked=0.985,
        )
        in preview.effect.leaving_final
    )


def test_the_individual_of_a_newly_sensitive_species_shows_beside_the_sensitive_target(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = IdentifyingScene.take(world)
        # The scene founded this organisation, whose rule the coordinator previews.
        world.people.organisation = ORGANISATION
        bear = scene.scene.individual("Bear 1", flanks=left_and_right())
        scene.list_reference_photos()
        rival = scene.scene.individual("Bear 2", flanks=left_and_right())
        scene.vote(scene.person("Ana", Role.ANNOTATOR), bear, role=Role.ANNOTATOR)
        scene.vote(scene.person("Cleo", Role.ANNOTATOR), rival, role=Role.ANNOTATOR)
        scene.vote(scene.person("Dora", Role.EXPERT), bear, role=Role.EXPERT)
        ((field,),) = world.rows(
            "SELECT field FROM field_of_a_sequence WHERE id = ?", str(scene.scene.review.field)
        )

        # The proposed values mark the species, which the version in force does not. The sensitive
        # target asks 4.18 points, above the 3.48 by which the expert and Ana lead.
        preview = world.service.get_rule_preview(
            scene.person("Lia", Role.COORDINATOR),
            bare_parameters(sensitive_species=frozenset({scene.scene.catalogue.species})),
        )

        assert (
            FieldEffect(
                sequence=scene.scene.sequence,
                field=ObservationFieldId(uuid.UUID(str(field))),
                sureness=0.97,
                asked=0.985,
            )
            in preview.effect.leaving_final
        )


def test_a_proposed_version_judges_after_a_version_that_arrived_at_the_same_instant(
    organisation: AnsweredFields,
) -> None:
    organisation.rule.change(1, minimum_agreeing_people=4)
    ((span,),) = organisation.world.rows("SELECT in_force FROM consensus_rule WHERE number = 2")
    arrived = dt.datetime.fromisoformat(json.loads(str(span))["start"])
    organisation.world.clock.advance(arrived - organisation.world.clock.now())
    three = organisation.answered(3, value=_other_species(organisation))

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator, organisation.rule.parameters(minimum_agreeing_people=3)
    )

    # Version 2 arrived at the clock's instant, at which the preview judges, so only the order
    # of the two records makes the minimum of 3 rule over the minimum of 4. Version 2 marks the
    # scene's species sensitive, so the annotators name another one.
    assert organisation.state(three) is FieldState.OPEN
    assert [each.sequence for each in preview.effect.becoming_final] == [three]


def test_a_proposed_version_weighs_the_calibration_in_force_at_its_own_weight(
    tmp_path: Path,
) -> None:
    """UC-47 E7 on the rule page: calibration cal-1 rates three agreeing annotators 0.70 each.

    Their 2.54 points fall short of the 2.94 that the target of 0.95 asks, so the field stays
    Open; their starting 0.80 would give 4.16 and make it Final. An animal weight of 1.5 turns
    cal-1's figures into 3.81 points, which pass, while the weight in force keeps 2.54. The
    scene's own species field leaves Final under both previews, because the scene's values mark
    its species sensitive, so the test reads only the fields that become Final.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        people = [PersonId(uuid.uuid4()) for _ in range(3)]
        for person in people:
            world.people.give(person, Role.ANNOTATOR)
        sequence = SequenceId(uuid.uuid4())
        field = scene.confirm(
            sequence,
            scene.rules.field(FieldRole.SEX),
            scene.other_sex,
            voters=tuple((person, Role.ANNOTATOR) for person in people),
        )
        world.arrive(calibration_of(scene, people, 0.7, None))
        coordinator = scene.rules.coordinator

        same_weight = world.service.get_rule_preview(coordinator, scene.rules.parameters())
        heavier = world.service.get_rule_preview(
            coordinator, scene.rules.parameters(animal_answer_weight=1.5)
        )

        assert scene.row("SELECT state FROM field_of_a_sequence WHERE id = ?", str(field)) == (
            FieldState.OPEN.value,
        )
        assert same_weight.effect.becoming_final == ()
        assert [each.sequence for each in heavier.effect.becoming_final] == [sequence]


def test_a_proposed_version_weighs_the_calibration_in_force_at_its_own_blank_weight(
    tmp_path: Path,
) -> None:
    """Four annotators answer «Vacía», and a calibration rates each 0.70 on the observation type.

    By default, a blank becomes Final only once four people answer it (D-277). At the blank weight
    in force of 0.5, their blanks give 1.69 points, short of the 2.94 that the target of 0.95
    asks, so the field stays Open. A blank weight of 1.0 turns the same figures into 3.39 points,
    which pass.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = CalibrationScene.found(world)
        people = [PersonId(uuid.uuid4()) for _ in range(4)]
        for person in people:
            world.people.give(person, Role.ANNOTATOR)
        observation_type = scene.rules.field(FieldRole.OBSERVATION_TYPE)
        ((blank,),) = world.rows(
            "SELECT id FROM field_value WHERE field = ? AND camtrap_term = 'blank'",
            str(observation_type),
        )
        sequence = SequenceId(uuid.uuid4())
        field = scene.confirm(
            sequence,
            observation_type,
            FieldValueId(uuid.UUID(str(blank))),
            voters=tuple((person, Role.ANNOTATOR) for person in people),
        )
        world.arrive(
            calibration_of(scene, people, 0.7, None, field_role=FieldRole.OBSERVATION_TYPE)
        )
        coordinator = scene.rules.coordinator

        same_weight = world.service.get_rule_preview(coordinator, scene.rules.parameters())
        heavier = world.service.get_rule_preview(
            coordinator, scene.rules.parameters(blank_answer_weight=1.0)
        )

        assert scene.row("SELECT state FROM field_of_a_sequence WHERE id = ?", str(field)) == (
            FieldState.OPEN.value,
        )
        assert same_weight.effect.becoming_final == ()
        assert [each.sequence for each in heavier.effect.becoming_final] == [sequence]


def test_a_held_batch_needs_the_further_annotators_of_its_neediest_field(
    organisation: AnsweredFields,
) -> None:
    holders = organisation.annotators(3)
    held = organisation.held_batch(3, holders)
    for sequence in held.offer.sequences[:2]:
        organisation.answered(holders, sequence=sequence, batch=held)
    nobody_holds = organisation.people.annotation_batch(
        sequences=1, founded=(organisation.rule.field(FieldRole.SPECIES),)
    )
    organisation.answered(3, sequence=nobody_holds.sequences[0])

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator, bare_parameters(minimum_agreeing_people=5)
    )

    # Three agreeing annotators of five asked leave each Final field two annotators short, and
    # the unanswered third sequence would take five, so the batch of three people needs two
    # more. The batch that nobody took needs nobody, though its field leaves Final too.
    assert len(preview.effect.leaving_final) == 3
    assert preview.effect.batches_needing_more == (
        BatchEffect(batch=BatchCode(held.code), people_difference=2),
    )
    assert preview.effect.batches_holding_more == ()
    assert preview.effect.assignments_becoming_complete == ()


@pytest.mark.parametrize(
    ("freeing", "reason"),
    [
        ("UPDATE batch_membership SET held = 0 WHERE sequence = ?", ()),
        (
            "UPDATE batch_membership SET freed_because = ? WHERE sequence = ?",
            (MembershipEnd.MOVED_OUT_BY_A_COORDINATOR.value,),
        ),
        (
            "UPDATE batch_membership SET held = 0, freed_because = ? WHERE sequence = ?",
            (MembershipEnd.COMPLETE.value,),
        ),
    ],
    ids=["no longer held", "moved out", "complete"],
)
def test_a_sequence_that_the_batch_no_longer_holds_changes_no_batch(
    organisation: AnsweredFields, freeing: str, reason: tuple[str, ...]
) -> None:
    holders = organisation.annotators(3)
    held = organisation.held_batch(1, holders)
    freed = organisation.answered(holders, sequence=held.offer.sequences[0], batch=held)
    with organisation.world.own.transaction() as connection:
        connection.execute(freeing, (*reason, str(freed)))

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator, bare_parameters(minimum_agreeing_people=5)
    )

    # The batch holds no other sequence, so its need stays at nobody.
    assert [each.sequence for each in preview.effect.leaving_final] == [freed]
    assert preview.effect.batches_needing_more == ()
    assert preview.effect.batches_holding_more == ()


def _cover(
    organisation: AnsweredFields,
    assignment: AssignmentId,
    sequences: Iterable[SequenceId],
    *,
    arrived: bool = True,
) -> None:
    # A take covers the sequences that its batch held when it was made, and its arrival stays
    # empty while its record waits for the notary.
    ((column,),) = organisation.world.rows(
        "SELECT covered_sequences FROM batch_assignment WHERE id = ?", str(assignment)
    )
    kept = json.loads(str(column))
    kept["sequences"] = [str(each) for each in sequences]
    if not arrived:
        kept["arrival"] = None
    with organisation.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch_assignment SET covered_sequences = ? WHERE id = ?",
            (json.dumps(kept), str(assignment)),
        )


def _set_state(organisation: AnsweredFields, table: str, row: object, state: str) -> None:
    # The scene's commands issue every assignment and open every batch, so a test that needs
    # another state writes it, as the subscriber does when its record arrives.
    statement = {
        "assignment": "UPDATE assignment SET state = ? WHERE id = ?",
        "batch": "UPDATE batch SET state = ? WHERE id = ?",
    }[table]
    with organisation.world.own.transaction() as connection:
        connection.execute(statement, (state, str(row)))


def test_a_lower_minimum_lists_batches_holding_more_and_the_assignments_left_with_nothing(
    organisation: AnsweredFields,
) -> None:
    wanda, iker, odile, pia, erin, dora = organisation.annotators(6)
    organisation.world.people.names.update({odile: "Odile", pia: "Pia"})
    first = organisation.held_batch(3, (wanda, iker, odile, pia, erin))
    *answered, joined_later = first.offer.sequences
    for sequence in answered:
        organisation.answered((wanda, iker), sequence=sequence, batch=first)
    organisation.answered((pia,), sequence=joined_later, batch=first)
    _cover(organisation, first.assignments[odile], answered)
    _cover(organisation, first.assignments[erin], answered, arrived=False)
    second = organisation.held_batch(1, (wanda, dora))
    organisation.answered((wanda,), sequence=second.offer.sequences[0], batch=second)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(minimum_agreeing_people=2, annotator_starting_reliability=0.85),
    )

    # Two answers at 0.85 make the first batch's two fields of two answers Final, so nothing is
    # left for Odile, whose take covers only those. The third sequence joined after her take.
    # Pia answered it, and its one answer still needs one more, which Wanda and Iker may give,
    # so nothing is left for Pia either. Erin's take waits for its arrival, so it is no
    # assignment yet. The first batch then needs two people and holds four: Wanda, Iker, Odile
    # and Pia. The second batch's one answer needs one more, so Wanda and Dora are just enough.
    assert set(preview.effect.assignments_becoming_complete) == {
        AssignmentEffect(
            assignment=first.assignments[odile], batch=BatchCode(first.code), person="Odile"
        ),
        AssignmentEffect(
            assignment=first.assignments[pia], batch=BatchCode(first.code), person="Pia"
        ),
    }
    assert preview.effect.batches_holding_more == (
        BatchEffect(batch=BatchCode(first.code), people_difference=-2),
    )
    assert preview.effect.batches_needing_more == ()


@pytest.mark.parametrize(
    ("state", "arrived", "difference", "completing"),
    [
        (AssignmentState.ISSUED, True, -1, ["Cleo"]),
        (AssignmentState.BEING_WORKED, True, -1, ["Cleo"]),
        (AssignmentState.COMPLETE, True, -1, []),
        (AssignmentState.HANDED_BACK, True, None, []),
        (AssignmentState.ISSUED, False, None, []),
    ],
    ids=["issued", "being worked", "complete", "handed back", "waiting for its arrival"],
)
def test_a_held_batch_counts_each_person_who_works_or_finished_it(
    organisation: AnsweredFields,
    state: AssignmentState,
    arrived: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
    difference: int | None,
    completing: list[str],
) -> None:
    ada, bea, cleo = organisation.annotators(3)
    organisation.world.people.names[cleo] = "Cleo"
    held = organisation.held_batch(1, (ada, bea, cleo))
    organisation.answered((ada, bea), sequence=held.offer.sequences[0], batch=held)
    _set_state(organisation, "assignment", held.assignments[cleo], state.value)
    if not arrived:
        _cover(organisation, held.assignments[cleo], held.offer.sequences, arrived=False)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(minimum_agreeing_people=2, annotator_starting_reliability=0.85),
    )

    # Ada's and Bea's answers make the field Final, so the batch needs the two of them. Cleo
    # fills a third place while she works the batch or once she finished it; one who handed it
    # back, or whose take waits for its arrival, fills none. Only an assignment she still holds
    # can become Complete.
    assert preview.effect.batches_holding_more == (
        ()
        if difference is None
        else (BatchEffect(batch=BatchCode(held.code), people_difference=difference),)
    )
    assert preview.effect.batches_needing_more == ()
    assert [each.person for each in preview.effect.assignments_becoming_complete] == completing


@pytest.mark.parametrize(
    ("table", "state"),
    [
        ("batch", BatchState.CANCELLED.value),
        ("batch", BatchState.COMPLETE.value),
        ("assignment", AssignmentState.HANDED_BACK.value),
        ("assignment", AssignmentState.COMPLETE.value),
    ],
    ids=["batch cancelled", "batch complete", "handed back", "assignment complete"],
)
def test_a_batch_that_nobody_still_works_is_in_neither_list(
    organisation: AnsweredFields, table: str, state: str
) -> None:
    (ada,) = organisation.annotators(1)
    held = organisation.held_batch(1, (ada,))
    organisation.answered(1)
    parameters = bare_parameters(minimum_agreeing_people=5)
    while_held = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator, parameters
    )
    _set_state(
        organisation, table, held.offer.batch if table == "batch" else held.assignments[ada], state
    )

    preview = organisation.world.service.get_rule_preview(organisation.rule.coordinator, parameters)

    # Nobody answered the batch's one sequence, though a sequence outside it has the field's
    # row, so the batch's sequence would take five annotators instead of three. While Ada works
    # the open batch, it needs four more people; once it is no longer open, or she no longer
    # works it, nobody holds it.
    assert while_held.effect.batches_needing_more == (
        BatchEffect(batch=BatchCode(held.code), people_difference=4),
    )
    assert preview.effect.batches_needing_more == ()
    assert preview.effect.batches_holding_more == ()


def test_a_batch_need_counts_each_person_once_and_no_discarded_answer(
    organisation: AnsweredFields,
) -> None:
    ada, bea, cleo = organisation.annotators(3)
    held = organisation.held_batch(1, (ada, bea, cleo))
    (sequence,) = held.offer.sequences
    organisation.answered((ada,), sequence=sequence, batch=held)
    organisation.answered((ada, bea, cleo), sequence=sequence, batch=held)
    row = organisation.row(sequence)
    ada_first, *_ = (
        answer
        for (answer,) in organisation.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence = ? AND a.classified_by = ? ORDER BY a.rowid",
            str(row),
            str(ada),
        )
    )
    ((cleos,),) = organisation.world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE o.field_of_a_sequence = ? AND a.classified_by = ?",
        str(row),
        str(cleo),
    )
    # Ada's second answer supersedes her first, and a coordinator's discard stops Cleo's answer
    # from counting and names it, as their records do.
    with organisation.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET state = ? WHERE id = ?", (AnswerState.SUPERSEDED.value, ada_first)
        )
        connection.execute("UPDATE answer SET counted = 0 WHERE id = ?", (cleos,))
        connection.execute(
            "INSERT INTO discard_discarded_answers (discard, answer) VALUES (?, ?)",
            (str(uuid.uuid4()), cleos),
        )
        FieldStates(connection).derive(row)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(minimum_agreeing_people=2, annotator_starting_reliability=0.85),
    )

    # Ada's and Bea's answers make the field Final, so the batch needs the two of them, Ada
    # once. Cleo's discarded answer counts as none, so she fills a place beyond the need.
    assert preview.effect.batches_holding_more == (
        BatchEffect(batch=BatchCode(held.code), people_difference=-1),
    )


def test_a_held_batch_whose_need_stays_is_in_neither_list(organisation: AnsweredFields) -> None:
    (ada,) = organisation.annotators(1)
    organisation.held_batch(1, (ada,))

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator, bare_parameters(sensitive_target=0.99)
    )

    # The batch needs three people and Ada alone holds it, yet a new sensitive target leaves
    # its unanswered species field at three annotators, so the values change nothing for it.
    assert preview.effect.batches_needing_more == ()
    assert preview.effect.batches_holding_more == ()


@pytest.mark.parametrize(
    ("answerer", "freed", "needing"),
    [(Role.SPECIALIST, False, 1), (Role.SPECIALIST, True, None), (Role.EXPERT, False, 1)],
    ids=["held", "freed", "an expert of the batch answered"],
)
def test_a_held_review_batch_needs_the_further_experts_of_its_neediest_doubtful_field(
    organisation: AnsweredFields,
    answerer: Role,
    freed: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
    needing: int | None,
) -> None:
    (ana,) = organisation.annotators(1)
    iris, eva = organisation.experts(2)
    sol = organisation.people.person("specialist", Role.SPECIALIST)
    other = _other_species(organisation)
    sensitive = organisation.answered((ana,))
    ordinary = organisation.answered((ana,), value=other)
    held = organisation.held_review((sensitive, ordinary), (iris, eva))
    if answerer is Role.SPECIALIST:
        organisation.answered((sol,), sequence=sensitive, author=Role.SPECIALIST)
    else:
        organisation.answered((iris,), sequence=sensitive, batch=held, author=Role.EXPERT)
    organisation.answered((iris,), sequence=ordinary, value=other, batch=held, author=Role.EXPERT)
    if freed:
        with organisation.world.own.transaction() as connection:
            connection.execute(
                "UPDATE held_field SET held = 0 WHERE field_of_a_sequence = ?",
                (str(organisation.row(sensitive)),),
            )
    _review_in_another_organisation(organisation)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(
            sensitive_species=frozenset({organisation.rule.species}), sensitive_species_experts=3
        ),
    )

    # Ana's answers, with Sol's or Iris's on the first field and Iris's on the second, make both
    # doubtful fields Final under version 1, so the batch needs one expert. Once the first field
    # names a sensitive species that asks three experts, it takes two more experts beside the
    # one who answered it, Sol as a specialist or Iris as an expert of the batch. One more
    # annotator would do in an annotation batch, but Ana fills no place of a review batch, so the
    # batch needs three experts while Iris and Eva hold it. Once the batch no longer holds that
    # field, it needs one expert still. The other organisation's review batch follows its own
    # rule, and no rule completes a review batch's assignment.
    assert [each.sequence for each in preview.effect.leaving_final] == [sensitive]
    assert preview.effect.batches_needing_more == (
        ()
        if needing is None
        else (BatchEffect(batch=BatchCode(held.code), people_difference=needing),)
    )
    assert preview.effect.batches_holding_more == ()
    assert preview.effect.assignments_becoming_complete == ()


def test_a_review_batch_needs_only_the_doubtful_fields_that_it_holds(
    organisation: AnsweredFields,
) -> None:
    (ana,) = organisation.annotators(1)
    iris, eva, kai = organisation.experts(3)
    other = _other_species(organisation)
    ordinary = organisation.answered((ana,), value=other)
    sensitive = organisation.answered((ana,))
    pair = organisation.held_review((ordinary,), (iris, eva))
    alone = organisation.held_review((sensitive,), (kai,))
    organisation.answered((iris,), sequence=ordinary, value=other, batch=pair, author=Role.EXPERT)
    organisation.answered((kai,), sequence=sensitive, batch=alone, author=Role.EXPERT)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(
            sensitive_species=frozenset({organisation.rule.species}), sensitive_species_experts=3
        ),
    )

    # Ana's answers, with Iris's on the ordinary field and Kai's on the sensitive species' field,
    # make both doubtful fields Final under version 1, so each batch needs one expert. The
    # sensitive species asks three experts, so Kai's batch takes two more experts beside Kai.
    # Iris and Eva's batch holds only the ordinary field, whose need stays at one expert, so their
    # batch is in neither list.
    assert preview.effect.batches_needing_more == (
        BatchEffect(batch=BatchCode(alone.code), people_difference=2),
    )
    assert preview.effect.batches_holding_more == ()


def test_a_review_batch_needs_the_experts_of_every_animal_of_a_field_that_it_holds(
    organisation: AnsweredFields,
) -> None:
    (ana,) = organisation.annotators(1)
    iris, eva = organisation.experts(2)
    other = _other_species(organisation)
    sensitive = organisation.answered((ana,))
    ordinary = organisation.answered((ana,), value=other)
    held = organisation.held_review((ordinary,), (iris, eva))
    for sequence, value in ((sensitive, None), (ordinary, other)):
        organisation.answered(
            (iris,), sequence=sequence, value=value, batch=held, author=Role.EXPERT
        )
    # The sensitive animal is a second animal of the sequence whose species the batch holds.
    with organisation.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET sequence = ?, track = ? WHERE id = ?",
            (str(ordinary), str(uuid.uuid4()), str(organisation.row(sensitive))),
        )

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(
            sensitive_species=frozenset({organisation.rule.species}), sensitive_species_experts=3
        ),
    )

    # The sensitive species asks three experts, while Iris and Eva hold the batch (UC-16 V4).
    assert preview.effect.batches_needing_more == (
        BatchEffect(batch=BatchCode(held.code), people_difference=1),
    )


def test_a_person_with_two_takes_of_a_batch_fills_one_place(organisation: AnsweredFields) -> None:
    ada, bea, cleo = organisation.annotators(3)
    held = organisation.held_batch(1, (ada, bea, cleo))
    _set_state(organisation, "assignment", held.assignments[ada], AssignmentState.COMPLETE.value)
    OfferScene(organisation.people).take(ada, held.offer)
    organisation.answered((bea, cleo), sequence=held.offer.sequences[0], batch=held)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator,
        bare_parameters(minimum_agreeing_people=2, annotator_starting_reliability=0.85),
    )

    # Bea's and Cleo's answers make the field Final, so the batch needs the two of them. Ada
    # holds a Complete and an Issued assignment of the batch, as when a coordinator names her
    # again, and fills one place, so Ada, Bea and Cleo hold one person more than it needs.
    assert preview.effect.batches_holding_more == (
        BatchEffect(batch=BatchCode(held.code), people_difference=-1),
    )


def test_an_asked_field_with_a_row_takes_its_own_need_only(organisation: AnsweredFields) -> None:
    ada, bea = organisation.annotators(2)
    (iris,) = organisation.experts(1)
    held = organisation.held_batch(1, (ada, bea))
    (sequence,) = held.offer.sequences
    organisation.answered((iris,), sequence=sequence, author=Role.EXPERT)
    organisation.answered((ada,), sequence=sequence, batch=held)

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator, bare_parameters(minimum_agreeing_people=4)
    )

    # Ada's and Iris's agreeing answers make the field Final under version 1. A minimum of 4
    # takes one more annotator beside them, so the batch needs three people, one more than Ada
    # and Bea. The field has its row, so it never takes the four people of an unanswered field.
    assert preview.effect.batches_needing_more == (
        BatchEffect(batch=BatchCode(held.code), people_difference=1),
    )


def test_an_asked_field_whose_record_waits_takes_the_need_of_an_unanswered_field(
    organisation: AnsweredFields,
) -> None:
    held = organisation.held_batch(1, organisation.annotators(3))
    (sequence,) = held.offer.sequences
    # Another annotator's first answer created the species field, and its record still waits.
    organisation.world.outbox.append(
        field_record(organisation.world, sequence, organisation.rule.field(FieldRole.SPECIES), None)
    )

    preview = organisation.world.service.get_rule_preview(
        organisation.rule.coordinator, bare_parameters(minimum_agreeing_people=5)
    )

    # The rule reads the field from its arrival on, so the field asks five people as an unanswered
    # one does, and the batch of three needs two more.
    assert preview.effect.batches_needing_more == (
        BatchEffect(batch=BatchCode(held.code), people_difference=2),
    )


def test_a_judge_under_values_that_nobody_signed_refuses_to_write_a_state(
    organisation: AnsweredFields,
) -> None:
    three = organisation.answered(3)
    values = values_of(bare_parameters())
    version = RuleVersion(Rule.of(values), frozenset())
    weights = Weights(values.animal_answer_weight, values.blank_answer_weight)
    now = organisation.world.clock.now()

    for proposed in (
        ProposedVersion(version, weights, ArrivalKey(now, new_record_id(now)), NO_PLACEMENT, {}),
        ProposedCalibration(CalibrationId(uuid.uuid4()), {}, {}, now),
    ):
        with (
            organisation.world.own.transaction() as connection,
            pytest.raises(ValueError, match="no coordinator signed"),
        ):
            FieldStates(connection, None, proposed).derive(organisation.row(three))


def test_the_warning_counts_only_the_fields_that_would_not_be_final(
    organisation: AnsweredFields,
) -> None:
    five = organisation.annotators(5)
    organisation.answered(five)
    organisation.answered(3)
    organisation.answered(1)
    for person in five:
        organisation.world.people.give(person, Role.ANNOTATOR, status=PersonStatus.INACTIVE)

    warning = organisation.world.service.get_rule_feasibility_warning(
        organisation.rule.coordinator, bare_parameters(minimum_agreeing_people=5)
    )

    # Four annotators are active, one fewer than the five agreeing people asked. The field that
    # five annotators answered stays Final, so it waits for nobody.
    assert warning == FeasibilityWarning(
        kind=FeasibilityKind.ANNOTATORS_CANNOT_FINISH_FIELDS,
        fields_waiting_for_expert=2,
        fields_waiting_on_coordinators_list=0,
    )


@pytest.mark.parametrize("experts", [0, 2])
def test_one_active_annotator_sends_every_waiting_field_to_an_expert(
    organisation: AnsweredFields, experts: int
) -> None:
    (only,) = organisation.annotators(1)
    organisation.answered((only,))
    organisation.answered((only,), value=_other_species(organisation))
    for number in range(experts):
        organisation.people.person(f"expert {number}", Role.EXPERT)

    warning = organisation.world.service.get_rule_feasibility_warning(
        organisation.rule.coordinator,
        bare_parameters(sensitive_species=frozenset({organisation.rule.species})),
    )

    # One annotator cannot finish an ordinary species, so both fields wait for an expert. The
    # sensitive species' field joins no coordinators' list: without an expert, the waiver's
    # annotators wait for one as well, and with two experts their mix fits.
    assert warning == FeasibilityWarning(
        kind=FeasibilityKind.ANNOTATORS_CANNOT_FINISH_FIELDS,
        fields_waiting_for_expert=2,
        fields_waiting_on_coordinators_list=0,
    )


def test_no_warning_while_the_active_annotators_can_meet_every_case(
    organisation: AnsweredFields,
) -> None:
    organisation.answered(4)

    warning = organisation.world.service.get_rule_feasibility_warning(
        organisation.rule.coordinator, bare_parameters(minimum_agreeing_people=3)
    )

    # Four annotators reach the 98.5% of a sensitive species' species while no expert is active.
    assert warning is None


def test_without_an_expert_the_warning_counts_the_sensitive_species_fields_annotators_miss(
    organisation: AnsweredFields,
) -> None:
    organisation.answered(2)
    organisation.answered(1, value=_other_species(organisation))

    warning = organisation.world.service.get_rule_feasibility_warning(
        organisation.rule.coordinator,
        bare_parameters(sensitive_species=frozenset({organisation.rule.species})),
    )

    # Three annotators reach only 98.46% of the 98.5% that the waiver asks of annotators alone,
    # so the field of the sensitive species waits for an expert; the other species' field does
    # not count, since three annotators can finish it.
    assert warning == FeasibilityWarning(
        kind=FeasibilityKind.SENSITIVE_SPECIES_CANNOT_FINISH,
        fields_waiting_for_expert=1,
        fields_waiting_on_coordinators_list=0,
    )


def test_the_warning_lists_the_sensitive_species_fields_that_one_expert_could_not_finish(
    organisation: AnsweredFields,
) -> None:
    first, second, third, fourth = organisation.annotators(4)
    organisation.answered((first, second, third))
    organisation.answered((fourth,))
    organisation.answered((first,), value=_other_species(organisation))
    organisation.answered((second,), role=FieldRole.SEX)
    organisation.people.person("the only expert", Role.EXPERT)

    warning = organisation.world.service.get_rule_feasibility_warning(
        organisation.rule.coordinator,
        bare_parameters(
            annotators_beside_one_expert=5, sensitive_species=frozenset({organisation.rule.species})
        ),
    )

    # One expert beside four annotators is one annotator short of five. Only the two species
    # fields that name the sensitive species join the list: the other species' field and the
    # sex field that names the species stay off it.
    assert warning == FeasibilityWarning(
        kind=FeasibilityKind.SENSITIVE_SPECIES_CANNOT_FINISH,
        fields_waiting_for_expert=0,
        fields_waiting_on_coordinators_list=2,
    )


def test_no_warning_when_the_active_experts_equal_those_a_mix_asks(
    organisation: AnsweredFields,
) -> None:
    organisation.answered(4)
    organisation.people.person("first expert", Role.EXPERT)
    organisation.people.person("second expert", Role.EXPERT)

    warning = organisation.world.service.get_rule_feasibility_warning(
        organisation.rule.coordinator,
        bare_parameters(
            annotators_beside_one_expert=5, sensitive_species=frozenset({organisation.rule.species})
        ),
    )

    # Two experts are the mix of two experts exactly.
    assert warning is None


def test_the_warning_refuses_a_value_outside_its_range_as_the_preview_does(
    organisation: AnsweredFields,
) -> None:
    with pytest.raises(ParameterOutsideRange):
        organisation.world.service.get_rule_feasibility_warning(
            organisation.rule.coordinator, bare_parameters(ordinary_target=1.2)
        )
