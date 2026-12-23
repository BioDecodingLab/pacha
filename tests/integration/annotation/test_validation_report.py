"""The validation report over the module's real SQLite file (UC-47 V2).

The scenario of UC-47 V2 checks the figures of a whole season. These tests check the rules that
shape a figure and that the season does not separate: which fields the report counts, what each
method knew, and which answers each share compares.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation import domain, validation_report
from pacha.annotation.consensus.audit import AuditMethod
from pacha.annotation.consensus.calibrated import LAST_RECORD
from pacha.annotation.consensus.replay import Decision, FieldAsKnown, Teacher, by_model
from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import (
    IntervalMeasure,
    MethodFigures,
    ValidationReport,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentKind,
    BoxKind,
    FileState,
    ReviewReason,
    Role,
    TaxonRank,
    ValidationMethod,
)
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
    SpeciesId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION
from tests.support.answers import give_facts
from tests.support.bus import stamp_at
from tests.support.calibration_contract import foreign_field, signed_calibration
from tests.support.calibration_fields import (
    Reply,
    add_replies,
    detect_animal,
    draw_at_random,
    start_experts_check,
    write_field,
)
from tests.support.calibration_page import COUNTERS, DRAWN, CalibrationPage, add_cat
from tests.support.clock import START
from tests.support.consensus import FakeExperts, VoteScene
from tests.support.experts_check_scene import CheckRecords

BETWEEN: Final = stamp_at(5)
"""A moment after a field became Final and before the random check took it."""


@pytest.fixture(name="page")
def _page(tmp_path: Path) -> Iterator[CalibrationPage]:
    with CalibrationPage.open(tmp_path) as page:
        page.stop_the_draws()
        yield page


def experts_of(page: CalibrationPage, number: int) -> list[PersonId]:
    return [page.person(f"Expert {each}", Role.EXPERT) for each in range(number)]


def by(report: ValidationReport, method: ValidationMethod) -> MethodFigures:
    return next(each for each in report.methods if each.method is method)


def rows_of(page: CalibrationPage, field: ObservationFieldId) -> list[FieldValueId]:
    rows = page.world.rows("SELECT id FROM field_value WHERE field = ? ORDER BY id", str(field))
    return [FieldValueId(uuid.UUID(str(value))) for (value,) in rows]


# Which fields the report counts.


def _draw_with_share(world: PartitionWorld, share: float) -> None:
    with world.own.transaction() as connection:
        connection.execute("UPDATE consensus_rule SET random_check_share = ?", (share,))


@pytest.mark.parametrize("share", [0.0, 1.0], ids=["passes-by", "takes-it-again"])
def test_a_second_draw_leaves_the_error_that_the_first_one_found(
    tmp_path: Path, share: float
) -> None:
    # Real records make a field Final, and the draw takes its sequence. Three experts give another
    # value, so the field leaves Final and comes back, and the sequence is drawn a second time.
    hands = FakeExperts()
    hands.grant(Role.EXPERT, START)
    with PartitionWorld.open(tmp_path, experts=hands) as world:
        scene = VoteScene.found(world)
        world.people.organisation = ORGANISATION
        taken, confirmed = scene.answers.values[:2]
        voters = [scene.first, scene.annotator(), scene.annotator()]
        experts = [scene.annotator(AssignmentKind.REVIEW) for _ in range(4)]
        _draw_with_share(world, 1.0)
        for voter in voters:
            scene.answer(voter, taken)
        scene.arrive_written()
        assert world.service.get_validation_report(scene.first.person).sequences == 0

        # A fourth expert, who agrees, leaves the figures as they are.
        _draw_with_share(world, share)
        for checking in (experts[:3], experts[3:]):
            for expert in checking:
                scene.answer(expert, confirmed)
            scene.arrive_written()
            report = world.service.get_validation_report(scene.first.person)
            accuracy = by(report, ValidationMethod.RULE_IN_USE).accuracy.value
            assert (report.sequences, accuracy) == (1, 0)


def test_an_experts_answer_that_brings_the_draw_checks_nothing(tmp_path: Path) -> None:
    # Two annotators and an expert make both fields Final, and her value of the list arrives last,
    # so the draw takes the sequence at that arrival. She had answered before the draw asked
    # anybody (D-731).
    hands = FakeExperts()
    hands.grant(Role.EXPERT, START)
    with PartitionWorld.open(tmp_path, experts=hands) as world:
        scene = VoteScene.found(world)
        world.people.organisation = ORGANISATION
        _draw_with_share(world, 1.0)
        for voter in (scene.first, scene.annotator(), scene.annotator(AssignmentKind.REVIEW)):
            scene.answer(voter)
        *earlier, listed, counted, assignment = scene.unarrived()
        scene.arrive([*earlier, counted, assignment, listed])

        drawn = world.rows("SELECT DISTINCT reason FROM review_queue_entry")
        assert drawn == [(ReviewReason.RANDOM_CHECK.value,)]
        assert world.service.get_validation_report(scene.first.person).sequences == 0


@pytest.mark.parametrize(
    "draws", [("experts", "experts"), ("experts", "random"), ("random", "experts")], ids="-".join
)
def test_the_first_of_two_draws_dates_the_field(
    page: CalibrationPage, draws: tuple[str, str]
) -> None:
    # The second draw takes the field the next month, and the expert answers after both. The file
    # holds the second draw first, so only the arrivals tell which one came before.
    first, second = DRAWN, DRAWN + dt.timedelta(days=31)
    species = FieldValueId(page.scene.rules.species)
    answered = second + dt.timedelta(days=1)
    reply = Reply(page.scene.expert, species, answered, Role.EXPERT)
    sequence = SequenceId(uuid.uuid4())
    field = page.check_species(reply, drawn=None, sequence=sequence)
    with page.world.own.transaction() as connection:
        for kind, at in reversed([*zip(draws, (first, second), strict=True)]):
            if kind == "random":
                draw_at_random(connection, field, at)
            else:
                organisation = page.world.people.organisation
                start_experts_check(
                    connection, organisation, {field: sequence}, [page.scene.expert], at
                )

    assert {each.month for each in page.report().months} == {first.date().replace(day=1)}


def test_a_field_that_a_checked_sequence_gained_later_stays_out(page: CalibrationPage) -> None:
    # The check drew the first animal's species. People name a second animal later, and an expert
    # confirms it in a review batch, which no check made, so it says nothing of the rule (D-721).
    experts, species = experts_of(page, 3), FieldValueId(page.scene.rules.species)
    sequence, other = SequenceId(uuid.uuid4()), page.add_species("Mazama inventa")
    drawn = page.check_species(drawn=None, sequence=sequence)
    with page.world.own.transaction() as connection:
        start_experts_check(
            connection, page.world.people.organisation, {drawn: sequence}, experts, DRAWN
        )
        blind = [Reply(each, species, stamp_at(20), Role.EXPERT) for each in experts]
        add_replies(connection, drawn, blind)
        later = [Reply(page.person(name), species, stamp_at(30)) for name in COUNTERS]
        dissent = Reply(experts[1], other, stamp_at(31), Role.EXPERT)
        checked = Reply(experts[0], species, stamp_at(32), Role.EXPERT)
        kind = page.scene.rules.field(FieldRole.SPECIES)
        gained = write_field(connection, sequence, kind, [*later, dissent, checked])
        connection.execute(
            "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
            " VALUES (?, '{}', 1, ?, ?)",
            (str(uuid.uuid4()), str(uuid.uuid4()), str(gained)),
        )

    report = page.report()

    assert {each.accuracy.value for each in report.methods} == {1.0}
    assert {(each.agreed, each.compared) for each in report.expert_agreement} == {(1, 1)}


def test_a_checked_sequence_withdrawn_later_stays_in_the_report(page: CalibrationPage) -> None:
    # A coordinator withdraws the sequence once an expert has checked it, which stops the check of
    # its field. The draw took that field, so the error that it measures stays (D-537).
    world, sequence = page.world, SequenceId(uuid.uuid4())
    drawn = page.check_species(drawn=None, sequence=sequence)
    with world.own.transaction() as connection:
        start_experts_check(
            connection, world.people.organisation, {drawn: sequence}, [page.scene.expert], DRAWN
        )
        add_replies(connection, drawn, [page.expert_reply()])

    records = CheckRecords(clock=world.clock, organisation=world.people.organisation)
    world.arrive(records.withdrawal(sequence))

    assert world.rows("SELECT held FROM held_field") == [(0,)]
    assert page.report().sequences == 1


def test_the_report_counts_random_checks_and_no_other_review(page: CalibrationPage) -> None:
    page.check_species(page.expert_reply())
    with page.world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_queue_entry SET reason = ?", (ReviewReason.SENSITIVE_SPECIES.value,)
        )

    assert page.report().sequences == 0


def test_the_checks_of_another_organisation_stay_out(page: CalibrationPage) -> None:
    experts, species = experts_of(page, 2), FieldValueId(page.scene.rules.species)
    page.check_species(page.expert_reply())
    drawn, sequence = page.check_species(drawn=None), SequenceId(uuid.uuid4())
    with page.world.own.transaction() as connection:
        start_experts_check(
            connection, page.world.people.organisation, {drawn: sequence}, experts, DRAWN
        )
        blind = [Reply(each, species, stamp_at(20), Role.EXPERT) for each in experts]
        add_replies(connection, drawn, blind)
    own = page.report()

    page.world.people.organisation = OrganisationId(uuid.uuid4())
    elsewhere = page.report()

    assert (own.sequences, len(own.expert_agreement)) == (2, 2)
    assert (elsewhere.sequences, elsewhere.expert_agreement) == (0, ())


@pytest.mark.parametrize("annotators", [0, 3], ids=["disputed", "final-against-the-expert"])
def test_a_field_counts_only_when_final_with_an_experts_value(
    page: CalibrationPage, annotators: int
) -> None:
    # While two experts dispute the field, its leading value is only ahead. Six annotators outweigh
    # one expert, and the field stays Final against her answer.
    species, other = FieldValueId(page.scene.rules.species), page.add_species("Mazama inventa")
    experts = experts_of(page, 3)
    given = [Reply(page.person(f"A{n}"), species, stamp_at(2)) for n in range(annotators)]
    if annotators:
        given += [Reply(experts[0], other, stamp_at(20), Role.EXPERT)]
    else:
        given += [Reply(experts[0], species, stamp_at(20), Role.EXPERT)]
        given += [Reply(each, other, stamp_at(21), Role.EXPERT) for each in experts[1:]]
    page.check_species(*given)

    assert page.report().sequences == 0


def test_the_report_counts_an_experts_blind_answer_after_the_draw(page: CalibrationPage) -> None:
    page.scene.rules.change()  # Version 2 lists the scene's species as sensitive.
    irene = page.person("Irene Vásquez", Role.EXPERT)
    species = FieldValueId(page.scene.rules.species)
    page.check_species(page.expert_reply(), Reply(irene, species, stamp_at(21), Role.EXPERT))

    report = page.report()

    assert report.sequences == 1
    # The confirmed species is sensitive, so its field needs no stricter rule.
    assert report.strict_rule_fields == 0
    assert {each.method: each.accuracy.value for each in report.methods} == dict.fromkeys(
        ValidationMethod, 1.0
    )


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(lambda page: page.expert_reply(minute=5), id="before-the-draw"),
        pytest.param(lambda page: page.expert_reply(read_others=True), id="after-reading"),
        pytest.param(
            lambda page: Reply(
                page.person("Felipe Guzmán"),
                FieldValueId(page.scene.rules.species),
                stamp_at(20),
            ),
            id="by-an-annotator",
        ),
        pytest.param(
            lambda page: Reply(
                page.scene.expert, page.add_species("Mazama inventa"), stamp_at(20), Role.EXPERT
            ),
            id="while-the-field-is-open",
        ),
    ],
)
def test_the_report_leaves_out_an_answer_that_checks_nothing(
    page: CalibrationPage, reply: Callable[[CalibrationPage], Reply]
) -> None:
    page.check_species(reply(page))

    report = page.report()

    # Without a checked sequence no method has a figure, and the report still says so.
    assert (report.sequences, report.methods, report.months) == (0, (), ())
    assert report.below_validation_size


def test_the_report_gives_the_recall_of_each_species_by_method(page: CalibrationPage) -> None:
    seen, missed = page.add_species("Mazama inventa"), page.add_species("Cuniculus visus")
    experts = [page.person(f"Expert {number}", Role.EXPERT) for number in range(4)]
    page.check_species(Reply(experts[0], seen, stamp_at(20), role=Role.EXPERT), value=seen)
    # Three annotators miss this one, and the four experts who correct them make it Final.
    corrections = [Reply(person, missed, stamp_at(20), role=Role.EXPERT) for person in experts]
    page.check_species(*corrections, value=seen)

    by_rule = next(
        each for each in page.report().methods if each.method is ValidationMethod.RULE_IN_USE
    )

    # The table lists the species by name, whichever the experts checked first.
    recalls = [(each.species, each.recall.value) for each in by_rule.recall_per_species]
    assert recalls == [("Cuniculus visus", 0.0), ("Mazama inventa", 1.0)]
    assert by_rule.accuracy.value == 0.5
    # Three annotators made each field Final before the draw, so three answers sufficed.
    assert by_rule.answers_per_final_field == 3


def test_the_report_tells_accepted_proposals_from_chosen_species(page: CalibrationPage) -> None:
    other = page.add_species("Mazama inventa")
    species = FieldValueId(page.scene.rules.species)
    accepting = Reply(page.person("Lorena Castillo"), other, stamp_at(2), accepted=True)
    agreeing = Reply(page.person("Bruno S."), species, stamp_at(2), accepted=True)
    # An expert's answer checks the others', so her own dissent counts in neither share.
    dissenting = Reply(page.person("Irene Vásquez", Role.EXPERT), other, stamp_at(21), Role.EXPERT)
    more = [
        Reply(page.person(f"Expert {n}", Role.EXPERT), species, stamp_at(22), Role.EXPERT)
        for n in range(2)
    ]
    page.check_species(accepting, agreeing, page.expert_reply(), dissenting, *more)
    # A sex is no species, so the annotators who missed a checked one, one of whom accepted a
    # proposal, count in neither share.
    sex = page.scene.rules.field(FieldRole.SEX)
    right, wrong = rows_of(page, sex)[:2]
    given = [Reply(page.person(name), right, stamp_at(1)) for name in COUNTERS]
    given.append(Reply(page.person("Bruno S."), wrong, stamp_at(2)))
    given.append(Reply(page.person("Lorena Castillo"), wrong, stamp_at(2), accepted=True))
    given.append(Reply(page.scene.expert, right, stamp_at(20), Role.EXPERT))
    with page.world.own.transaction() as connection:
        field = write_field(connection, SequenceId(uuid.uuid4()), sex, given)
        draw_at_random(connection, field, DRAWN)

    kinds = page.report().confirmation_by_kind

    assert kinds.accepted_proposal is not None
    assert kinds.accepted_proposal.value == 0.5
    assert kinds.chosen_by_people == IntervalMeasure(value=1.0, low=1.0, high=1.0)


# What a rank of the taxonomy changes (D-293).


def check_two_cats(page: CalibrationPage, named: str | None, experts: int) -> None:
    # Two annotators name Leopardus inventus and a third Leopardus fictus. Their genus alone is
    # Final, which version 2 of the rule accepts for a cat, and the list holds no value of it. The
    # experts whom the draw asks then all name one cat, or all answer not visible for None.
    page.scene.rules.change()
    page.stop_the_draws()
    names = ("Leopardus inventus", "Leopardus fictus", "Puma inventa")
    cats = {name: add_cat(page, name) for name in names}
    given = [
        Reply(page.person(person), cats[name], stamp_at(5))
        for person, name in zip(COUNTERS, (names[0], names[0], names[1]), strict=True)
    ]
    said = AnswerKind.NOT_VISIBLE if named is None else AnswerKind.VALUE
    checks = [
        Reply(expert, cats[named or names[0]], stamp_at(20), Role.EXPERT, kind=said)
        for expert in experts_of(page, experts)
    ]
    kind = page.scene.rules.field(FieldRole.SPECIES)
    with page.world.own.transaction() as connection:
        field = write_field(connection, SequenceId(uuid.uuid4()), kind, given)
        draw_at_random(connection, field, DRAWN)
        add_replies(connection, field, checks)
    assert page.state(field)[0] == "Final"


def test_the_report_leaves_out_a_genus_that_the_list_holds_no_value_of(
    page: CalibrationPage,
) -> None:
    # The expert names the cat of the third annotator, so the genus stays the only Final taxon, and
    # the recall of each species has no name to show it under.
    check_two_cats(page, "Leopardus fictus", experts=1)
    assert page.report().sequences == 0


@pytest.mark.parametrize(
    ("named", "experts", "right"),
    [("Leopardus inventus", 1, 1.0), ("Puma inventa", 4, 0.0), (None, 4, 0.0)],
    ids=["a-cat-of-the-genus", "a-cat-of-another-genus", "not-visible"],
)
def test_the_rule_that_made_only_the_genus_final_is_right_on_each_of_its_species(
    page: CalibrationPage, named: str | None, experts: int, right: float
) -> None:
    check_two_cats(page, named, experts)
    assert by(page.report(), ValidationMethod.RULE_IN_USE).accuracy.value == right


@pytest.mark.parametrize("listed", [True, False], ids=["listed", "unlisted"])
def test_a_genus_stays_the_decision_of_the_rule_once_a_version_asks_the_species(
    page: CalibrationPage, *, listed: bool
) -> None:
    # Three annotators name three species of Leopardus, so their genus is Final under version 2.
    # Three experts name one of the three. Version 3 then asks the species, which leaves the field
    # Open as the annotators answered it, and its genus is still Final (D-293).
    page.scene.rules.change()
    page.stop_the_draws()
    if listed:
        add_cat(page, "Leopardus", TaxonRank.GENUS)
    cats = [add_cat(page, f"Leopardus {name}") for name in ("inventus", "fictus", "visus")]
    given = [
        Reply(page.person(person), cat, stamp_at(5))
        for person, cat in zip(COUNTERS, cats, strict=True)
    ]
    checks = [Reply(each, cats[0], stamp_at(20), Role.EXPERT) for each in experts_of(page, 3)]
    kind = page.scene.rules.field(FieldRole.SPECIES)
    with page.world.own.transaction() as connection:
        field = write_field(connection, SequenceId(uuid.uuid4()), kind, given)
        draw_at_random(connection, field, DRAWN)
        add_replies(connection, field, checks)
    page.reach(9)
    page.scene.rules.change(2, accepted_ranks=(page.scene.rules.accepted(TaxonRank.SPECIES),))

    assert by(page.report(), ValidationMethod.RULE_IN_USE).accuracy.value == 1.0


def genus_and_species(page: CalibrationPage) -> tuple[FieldValueId, FieldValueId]:
    # Version 2 of the rule accepts the genus of a cat, so an answer of the genus sends no field
    # to the experts (D-294).
    page.scene.rules.change()
    page.stop_the_draws()
    return add_cat(page, "Leopardus", TaxonRank.GENUS), add_cat(page, "Leopardus inventus")


def test_an_expert_who_names_only_the_genus_checks_no_species(page: CalibrationPage) -> None:
    genus, species = genus_and_species(page)
    field = page.check_species(replace(page.expert_reply(), gives=genus), value=species)

    assert page.state(field)[0] == "Final"
    assert page.report().sequences == 0


def test_an_expert_who_names_a_species_checks_its_final_genus(page: CalibrationPage) -> None:
    genus, species = genus_and_species(page)
    page.check_species(replace(page.expert_reply(), gives=species), value=genus)

    report = page.report()

    assert report.sequences == 1
    # One expert makes no species Final, so the genus stays the value that the recall names.
    recalls = by(report, ValidationMethod.RULE_IN_USE).recall_per_species
    assert [(each.species, each.recall.value) for each in recalls] == [("Leopardus", 1.0)]


def test_a_genus_counts_as_right_against_a_species_of_it(page: CalibrationPage) -> None:
    # The three annotators name the genus and the experts one species of it, so every method
    # decided the genus.
    genus, species = genus_and_species(page)
    checks = [Reply(each, species, stamp_at(20), Role.EXPERT) for each in experts_of(page, 3)]
    page.check_species(*checks, value=genus)

    report = page.report()

    assert {each.method: each.accuracy.value for each in report.methods} == dict.fromkeys(
        ValidationMethod, 1.0
    )
    # All three votes name the genus, so majority is sure of it, and right.
    assert by(report, ValidationMethod.PLAIN_MAJORITY).confidence_fit == 1.0
    recalls = by(report, ValidationMethod.RULE_IN_USE).recall_per_species
    assert [each.species for each in recalls] == ["Leopardus inventus"]
    assert report.confirmation_by_kind.chosen_by_people == IntervalMeasure(
        value=1.0, low=1.0, high=1.0
    )


def test_a_method_whose_votes_tie_is_wrong(page: CalibrationPage) -> None:
    # Two annotators name one species. Two experts name the other one before the draw, and their
    # answers weigh more, so the rule decides where plain majority finds two against two.
    taken, other = page.add_species("Cuniculus visus"), page.add_species("Mazama inventa")
    given = [Reply(page.person(name), other, stamp_at(1)) for name in COUNTERS[:2]]
    given += [Reply(each, taken, stamp_at(2), Role.EXPERT) for each in experts_of(page, 2)]
    given.append(Reply(page.scene.expert, taken, stamp_at(20), Role.EXPERT))
    kind = page.scene.rules.field(FieldRole.SPECIES)
    with page.world.own.transaction() as connection:
        field = write_field(connection, SequenceId(uuid.uuid4()), kind, given)
        draw_at_random(connection, field, DRAWN)

    report = page.report()

    assert by(report, ValidationMethod.RULE_IN_USE).accuracy.value == 1.0
    assert by(report, ValidationMethod.PLAIN_MAJORITY).accuracy.value == 0.0


@pytest.mark.parametrize(
    ("said", "right"),
    [(AnswerKind.NOT_VISIBLE, 1.0), (AnswerKind.VALUE, 0.0)],
    ids=["not-visible", "one-sex"],
)
def test_a_not_visible_that_leads_an_open_field_is_the_decision_of_the_rule(
    page: CalibrationPage, said: AnswerKind, right: float
) -> None:
    # Three annotators find the sex not visible, which makes the field Final. The version now in
    # force asks four people, so the rule leaves their answers Open, with not visible ahead (D-530).
    sex = page.scene.rules.field(FieldRole.SEX)
    value = rows_of(page, sex)[0]
    unseen = [
        Reply(page.person(name), value, stamp_at(1), kind=AnswerKind.NOT_VISIBLE)
        for name in COUNTERS
    ]
    checks = [
        Reply(each, value, stamp_at(20), Role.EXPERT, kind=said) for each in experts_of(page, 3)
    ]
    with page.world.own.transaction() as connection:
        field = write_field(connection, SequenceId(uuid.uuid4()), sex, unseen)
        draw_at_random(connection, field, DRAWN)
        add_replies(connection, field, checks)
    page.reach(9)
    page.scene.rules.change(minimum_agreeing_people=4)

    assert by(page.report(), ValidationMethod.RULE_IN_USE).accuracy.value == right


def test_the_report_leaves_out_a_field_whose_answer_may_take_several_values(
    page: CalibrationPage,
) -> None:
    kind = page.scene.rules.field(FieldRole.BEHAVIOUR)
    behaviour = rows_of(page, kind)[0]
    given = [Reply(page.person(name), behaviour, stamp_at(1)) for name in COUNTERS]
    checked = Reply(page.scene.expert, behaviour, stamp_at(20), Role.EXPERT)
    with page.world.own.transaction() as connection:
        field = write_field(connection, SequenceId(uuid.uuid4()), kind, [*given, checked])
        draw_at_random(connection, field, DRAWN)

    assert page.report().sequences == 0


def test_the_report_leaves_out_numbers_and_unknown_values(page: CalibrationPage) -> None:
    page.check(dict.fromkeys(COUNTERS, 1.0), 1.0)
    taken = FieldValueId(page.scene.rules.species)
    experts = [page.person(f"Expert {number}", Role.EXPERT) for number in range(4)]
    page.check_species(*(Reply(each, taken, stamp_at(20), Role.EXPERT) for each in experts))
    species = str(page.scene.rules.field(FieldRole.SPECIES))
    with page.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET answer_kind = ? WHERE id IN (SELECT o.id FROM observation o"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?)",
            (AnswerKind.UNKNOWN.value, species),
        )
        connection.execute("DELETE FROM observation_values")

    assert page.report().sequences == 0


def test_a_sequence_is_right_only_when_each_of_its_fields_is(page: CalibrationPage) -> None:
    taken, other = page.add_species("Cuniculus visus"), page.add_species("Mazama inventa")
    experts = [page.person(f"Expert {number}", Role.EXPERT) for number in range(4)]
    sequence, kind = SequenceId(uuid.uuid4()), page.scene.rules.field(FieldRole.SPECIES)
    with page.world.own.transaction() as connection:
        for reference in (other, taken):
            replies = [Reply(page.person(name), taken, stamp_at(1)) for name in COUNTERS]
            replies += [Reply(each, reference, stamp_at(20), Role.EXPERT) for each in experts]
            field = write_field(connection, sequence, kind, replies)
            draw_at_random(connection, field, DRAWN)

    report = page.report()

    assert report.sequences == 1
    assert report.methods[0].accuracy.value == 0.0


def test_a_model_never_learns_from_what_arrived_after_the_field_was_final(
    page: CalibrationPage,
) -> None:
    # The three annotators miss the checked species. The experts' answers on 24 more sequences show
    # that they always miss it, and arrive after the field became Final and before its draw.
    taken, other = page.add_species("Cuniculus visus"), page.add_species("Mazama inventa")
    experts = [page.person(f"Expert {number}", Role.EXPERT) for number in range(4)]
    corrections = [Reply(each, other, stamp_at(20), Role.EXPERT) for each in experts]
    page.check_species(*corrections, value=taken)
    lessons = [replace(each, at=BETWEEN) for each in corrections]
    for _ in range(24):
        page.check_species(*lessons, value=taken, drawn=None)

    learned = {each.method: each.accuracy.value for each in page.report().methods}

    assert learned[ValidationMethod.HIERARCHICAL_DAWID_SKENE] == 0.0
    assert learned[ValidationMethod.MACE] == 0.0


def test_the_report_rests_on_enough_sequences_from_the_validation_size_on(
    page: CalibrationPage, monkeypatch: pytest.MonkeyPatch
) -> None:
    page.check_species(page.expert_reply())
    monkeypatch.setattr(validation_report, "VALIDATION_SIZE", 1)
    assert not page.report().below_validation_size


def test_the_confidence_fit_reads_a_field_exactly_as_sure_as_it_asks(
    page: CalibrationPage, monkeypatch: pytest.MonkeyPatch
) -> None:
    page.check_species(page.expert_reply())
    monkeypatch.setattr(validation_report, "SURE", 1.0)  # Three of three votes give this share.
    assert by(page.report(), ValidationMethod.PLAIN_MAJORITY).confidence_fit == 1.0


def checked_animals(page: CalibrationPage, count: int) -> list[SequenceId]:
    # In each sequence, three annotators saw an animal, and so did the expert whom the draw asked.
    kind = page.scene.rules.field(FieldRole.OBSERVATION_TYPE)
    ((term,),) = page.world.rows(
        "SELECT id FROM field_value WHERE field = ? AND camtrap_term = 'animal'", str(kind)
    )
    animal = FieldValueId(uuid.UUID(str(term)))
    given = [Reply(page.person(name), animal, stamp_at(1)) for name in COUNTERS]
    given.append(Reply(page.scene.expert, animal, stamp_at(20), Role.EXPERT))
    sequences = [SequenceId(uuid.uuid4()) for _ in range(count)]
    with page.world.own.transaction() as connection:
        for sequence in sequences:
            draw_at_random(connection, write_field(connection, sequence, kind, given), DRAWN)
    return sequences


def test_a_detector_is_judged_only_on_the_sequences_it_ran_on(page: CalibrationPage) -> None:
    # The first animal's surer box scores exactly the threshold. The second animal scores under it,
    # and the box that a person drew there says nothing of the detector. No detector ran on the
    # third. The fourth scores under the threshold too, but nobody knows whether it was taken by
    # day (D-981). By night, the detector found the fifth animal and nothing of the last two.
    threshold = 0.35  # The coordinator raised it from 0.2 (D-965).
    page.world.models.detector_threshold = threshold
    sequences = checked_animals(page, 7)
    with page.world.own.transaction() as connection:
        detect_animal(connection, sequences[0], threshold)
        detect_animal(connection, sequences[0], 0.1)
        detect_animal(connection, sequences[1], 0.3)
        detect_animal(connection, sequences[1], 0.9, BoxKind.PLACED)
        detect_animal(connection, sequences[3], 0.3)
        detect_animal(connection, sequences[4], 0.9)
    give_facts(page.world, sequences)
    nights = (False, False, False, None, True, True, True)
    for sequence, is_night in zip(sequences, nights, strict=True):
        facts = page.world.reads.facts[sequence]
        photo = domain.MediumFacts(state=FileState.AVAILABLE, is_night=is_night)
        # Where the detector found nothing, only its confidence in the blank tells that it ran.
        blank = 0.97 if sequence in sequences[5:] else None
        page.world.reads.facts[sequence] = replace(facts, confidence=blank, media=(photo,))

    misses = page.report().detector_misses

    assert (misses.by_day.missed, misses.by_day.animal_sequences) == (1, 2)
    assert (misses.at_night.missed, misses.at_night.animal_sequences) == (2, 3)


# What each method knew.


def test_a_field_is_decided_with_the_answers_known_when_it_became_final(
    page: CalibrationPage,
) -> None:
    # Two more people answer before the draw, and two of the three had corrected themselves first.
    # The decision needed the newest answer of three people (D-740, D-241).
    species, other = FieldValueId(page.scene.rules.species), page.add_species("Mazama inventa")
    corrected = [Reply(page.person(name), other, stamp_at(0)) for name in COUNTERS[:2]]
    more = [Reply(page.person(f"A{number}"), species, BETWEEN) for number in range(2)]
    page.check_species(*corrected, *more, page.expert_reply())

    report = page.report()

    assert {each.answers_per_final_field for each in report.methods} == {3}


def test_the_rule_counts_the_answers_up_to_its_own_final_moment(page: CalibrationPage) -> None:
    # The version of that day asks 99%, which takes a fourth annotator. The version in force now
    # asks 95%, which three reach, so the rule needs one answer less than the other methods read.
    page.scene.rules.change(1, ordinary_target=0.99, sensitive_target=0.995)
    page.stop_the_draws()
    species = page.add_species("Mazama inventa")
    now = page.world.minutes + 1
    people = [*COUNTERS, "Lorena Castillo"]
    given = [Reply(page.person(each), species, stamp_at(now + n)) for n, each in enumerate(people)]
    kind = page.scene.rules.field(FieldRole.SPECIES)
    with page.world.own.transaction() as connection:
        field = write_field(connection, SequenceId(uuid.uuid4()), kind, given)
        draw_at_random(connection, field, stamp_at(now + 10))
        checked = Reply(page.scene.expert, species, stamp_at(now + 20), Role.EXPERT)
        add_replies(connection, field, [checked])
    page.reach(9)
    page.scene.rules.change(2, ordinary_target=0.95)

    report = page.report()

    needed = {each.method: each.answers_per_final_field for each in report.methods}
    assert needed == dict.fromkeys(ValidationMethod, 4) | {ValidationMethod.RULE_IN_USE: 3}


@pytest.mark.parametrize(("figure", "fit"), [(0.72, None), (0.73, 1.0)])
def test_a_field_is_decided_with_the_calibration_known_when_it_became_final(
    page: CalibrationPage, figure: float, fit: float | None
) -> None:
    # Three equal answers leave a field 94.4% sure at 0.72 and 95.2% sure at 0.73, on each side of
    # the 95% that the confidence fit reads. The calibration that sets the figure makes the field
    # Final under a target of 90%, so the field became Final at that very arrival (D-740).
    page.scene.rules.change(1, ordinary_target=0.90, detector_blank_weight=1.0)
    page.stop_the_draws()
    sex = page.scene.rules.field(FieldRole.SEX)
    value = rows_of(page, sex)[0]
    page.world.arrive(page.sign(COUNTERS, 0.6, on=FieldRole.SEX))
    answered = page.world.minutes
    with page.world.own.transaction() as connection:
        given = [Reply(page.person(name), value, stamp_at(answered)) for name in COUNTERS]
        field = write_field(connection, SequenceId(uuid.uuid4()), sex, given)
    counted = [str(page.world.service.get_counted_calibration(page.valeria).calibration)]
    page.world.arrive(page.sign(COUNTERS, figure, replaces=counted[-1], on=FieldRole.SEX))
    with page.world.own.transaction() as connection:
        draw_at_random(connection, field, stamp_at(answered + 5))
        checked = Reply(page.scene.expert, value, stamp_at(answered + 6), Role.EXPERT)
        add_replies(connection, field, [checked])
    # A later calibration, which nobody knew then, changes nothing.
    counted.append(str(page.world.service.get_counted_calibration(page.valeria).calibration))
    page.world.minutes = answered + 10
    page.world.arrive(
        page.sign(COUNTERS, 0.99 - figure / 2, replaces=counted[-1], on=FieldRole.SEX)
    )

    report = page.report()

    assert report.sequences == 1
    assert by(report, ValidationMethod.RULE_IN_USE).confidence_fit == fit


def _calibrate_the_group(
    page: CalibrationPage, figure: float, replaced: CalibrationId | None = None
) -> CalibrationId:
    # A calibration that keeps one figure of each annotator on the scene's species group (D-715).
    figures = tuple(
        domain.GroupReliability(
            species_group=page.scene.rules.group,
            person=page.person(name),
            at_bound=False,
            value=figure,
            easy_score=figure,
            hard_score=figure,
        )
        for name in COUNTERS
    )
    values = domain.CalibrationValues(group_reliabilities=figures)
    page.world.arrive(signed_calibration(page.scene.rules, values, replaced))
    return page.world.service.get_counted_calibration(page.valeria).calibration


@pytest.mark.parametrize(
    ("in_group", "fit"), [(True, None), (False, 1.0)], ids=["keeps-the-cat", "leaves-the-cat-out"]
)
def test_a_species_counts_at_the_figures_of_its_group_in_the_version_in_force(
    page: CalibrationPage, fit: float | None, *, in_group: bool
) -> None:
    # Three annotators at 0.72 on the group leave the cat 94.4% sure, under the 95% that the
    # confidence fit reads. Once the version in force leaves the cat out of the group, they count
    # at their starting value of 0.80, which gives 98.5% (A67, D-715).
    rules = page.scene.rules
    rules.change(1, ordinary_target=0.90, detector_blank_weight=1.0)
    page.stop_the_draws()
    cat = add_cat(page, "Leopardus inventus")
    known = _calibrate_the_group(page, 0.72)
    answered = page.world.minutes
    with page.world.own.transaction() as connection:
        given = [Reply(page.person(name), cat, stamp_at(answered)) for name in COUNTERS]
        kind = rules.field(FieldRole.SPECIES)
        field = write_field(connection, SequenceId(uuid.uuid4()), kind, given)
        draw_at_random(connection, field, stamp_at(answered + 5))
        checked = Reply(page.scene.expert, cat, stamp_at(answered + 6), Role.EXPERT)
        add_replies(connection, field, [checked])
    # Nobody knew this calibration when the field became Final, so it changes nothing (D-740).
    page.world.minutes = answered + 10
    _calibrate_the_group(page, 0.9, known)
    group = rules.accepted(TaxonRank.GENUS)
    held = group.species if in_group else group.species - {SpeciesId(cat)}
    rules.change(2, accepted_ranks=(group.model_copy(update={"species": held}),))

    report = page.report()

    assert report.sequences == 1
    assert by(report, ValidationMethod.RULE_IN_USE).confidence_fit == fit


def test_a_model_learns_each_observation_field_apart(
    page: CalibrationPage, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A person may know the species well and the sex badly, so no fit reads two fields (D-739).
    # A field that no check drew has no reference, yet its votes teach the model of its own field.
    sex = page.scene.rules.field(FieldRole.SEX)
    value = rows_of(page, sex)[0]
    named, unchecked = page.check_species(page.expert_reply()), page.check_species(drawn=None)
    given = [Reply(page.person(name), value, stamp_at(1)) for name in COUNTERS]
    given.append(Reply(page.scene.expert, value, stamp_at(20), Role.EXPERT))
    with page.world.own.transaction() as connection:
        told = write_field(connection, SequenceId(uuid.uuid4()), sex, given)
        draw_at_random(connection, told, DRAWN)
    lessons: dict[frozenset[FieldOfASequenceId], set[FieldOfASequenceId]] = {}

    def watched(
        method: AuditMethod,
        fields: Collection[FieldAsKnown],
        arrivals: Iterable[ArrivalKey],
        taught: Teacher,
    ) -> dict[FieldOfASequenceId, Decision]:
        decided = frozenset(each.field for each in fields)
        lessons[decided] = {each.field for each in taught(ArrivalKey(DRAWN, LAST_RECORD))}
        return by_model(method, fields, arrivals, taught)

    monkeypatch.setattr(validation_report, "by_model", watched)
    page.report()

    of_species, of_sex = lessons.pop(frozenset({named})), lessons.pop(frozenset({told}))
    assert not lessons
    assert {named, unchecked} <= of_species
    assert told in of_sex
    assert of_species.isdisjoint(of_sex)


# What each figure compares.


def test_a_sequence_belongs_to_the_month_of_its_draw(page: CalibrationPage) -> None:
    drawn = START + dt.timedelta(days=40)
    species = FieldValueId(page.scene.rules.species)
    checked = Reply(page.scene.expert, species, drawn + dt.timedelta(hours=1), Role.EXPERT)
    page.check_species(checked, drawn=drawn)

    months = {each.month for each in page.report().months}

    assert months == {drawn.date().replace(day=1)}


def test_a_share_of_people_leaves_out_an_answer_that_names_no_species(
    page: CalibrationPage,
) -> None:
    # Three annotators named the confirmed species and the fourth answered unknown (D-783).
    species = FieldValueId(page.scene.rules.species)
    lorena = page.person("Lorena Castillo")
    unknown = Reply(lorena, species, stamp_at(0), kind=AnswerKind.UNKNOWN)
    page.check_species(
        unknown, *(Reply(each, species, stamp_at(20), Role.EXPERT) for each in experts_of(page, 3))
    )

    chosen = page.report().confirmation_by_kind.chosen_by_people

    assert chosen is not None
    assert chosen.value == 1.0


def test_a_species_field_final_as_not_visible_names_no_species(page: CalibrationPage) -> None:
    kind, nothing = page.scene.rules.field(FieldRole.SPECIES), FieldValueId(uuid.uuid4())
    people = [(page.person(name), Role.ANNOTATOR, 1) for name in (*COUNTERS, "Lorena Castillo")]
    people += [(each, Role.EXPERT, 20) for each in experts_of(page, 2)]
    given = [
        Reply(person, nothing, stamp_at(minute), role, kind=AnswerKind.NOT_VISIBLE)
        for person, role, minute in people
    ]
    with page.world.own.transaction() as connection:
        field = write_field(connection, SequenceId(uuid.uuid4()), kind, given)
        draw_at_random(connection, field, DRAWN)

    report = page.report()

    assert report.sequences == 1
    assert {each.recall_per_species for each in report.methods} == {()}


@pytest.mark.parametrize(
    ("named_at", "strict"),
    [
        pytest.param(stamp_at(0), 1, id="before-the-field-was-final"),
        pytest.param(BETWEEN, 0, id="after-it-was-final"),
        pytest.param(None, 0, id="by-nobody"),
    ],
)
def test_the_strict_rule_reads_the_species_named_before_the_field_was_final(
    page: CalibrationPage, named_at: dt.datetime | None, strict: int
) -> None:
    # Lorena names the scene's species, which version 2 lists as sensitive, and everybody else an
    # ordinary one (D-948).
    sensitive, ordinary = FieldValueId(page.scene.rules.species), page.add_species("Mazama inventa")
    given = [Reply(page.person("Bruno S."), ordinary, stamp_at(2))]
    if named_at is not None:
        given.append(Reply(page.person("Lorena Castillo"), sensitive, named_at))
    given += [Reply(each, ordinary, stamp_at(20), Role.EXPERT) for each in experts_of(page, 2)]
    page.check_species(*given, value=ordinary)
    page.reach(9)
    page.scene.rules.change()

    report = page.report()

    assert (report.sequences, report.strict_rule_fields) == (1, strict)


def test_the_experts_agreement_reads_their_blind_answers_on_one_value(
    page: CalibrationPage,
) -> None:
    # The third expert had read the others' answers (D-744), and the count takes no value of a
    # list, so only the first two are compared, on the species. One names it and the other its
    # genus, so they agree as far as both go (D-293). They answer in the reverse of the order in
    # which the report lists them.
    experts = sorted(experts_of(page, 3), key=str, reverse=True)
    species = add_cat(page, "Leopardus inventus")
    genus = add_cat(page, "Leopardus", TaxonRank.GENUS)
    other, sequence = page.add_species("Mazama inventa"), SequenceId(uuid.uuid4())
    named = page.check_species(value=species, drawn=None, sequence=sequence)
    count = page.scene.rules.field(FieldRole.COUNT)
    with page.world.own.transaction() as connection:
        agreed = [Reply(page.person(name), 1.0, stamp_at(1)) for name in COUNTERS]
        counted = write_field(connection, sequence, count, agreed)
        start_experts_check(
            connection,
            page.world.people.organisation,
            {named: sequence, counted: sequence},
            experts,
            DRAWN,
        )
        blind = [
            Reply(experts[0], species, stamp_at(20), Role.EXPERT),
            Reply(experts[1], genus, stamp_at(21), Role.EXPERT),
        ]
        read = Reply(experts[2], other, stamp_at(22), Role.EXPERT, read_others=True)
        add_replies(connection, named, [*blind, read])
        numbers = zip(experts, (1.0, 2.0, 3.0), strict=True)
        add_replies(
            connection, counted, [Reply(e, n, stamp_at(23), Role.EXPERT) for e, n in numbers]
        )

    agreement = [
        (each.expert, each.agreed, each.compared, each.agreement.value)
        for each in page.report().expert_agreement
    ]

    assert agreement == [(experts[1], 1, 1, 1.0), (experts[0], 1, 1, 1.0)]


def test_the_experts_agreement_reads_the_species_of_every_species_field(
    page: CalibrationPage,
) -> None:
    # The organisation has two species fields, each with a list of its own. On each field, one
    # expert names a species and the other its genus, so they agree on both (D-293).
    page.scene.rules.change()
    page.stop_the_draws()
    first = page.scene.rules.field(FieldRole.SPECIES)
    second = foreign_field(page.world, first)
    organisation, experts = page.world.people.organisation, experts_of(page, 2)
    with page.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET organisation = ? WHERE id = ?",
            (str(organisation), str(second)),
        )
    drawn: dict[FieldOfASequenceId, SequenceId] = {}
    for kind in (first, second):
        genus = add_cat(page, "Leopardus", TaxonRank.GENUS, listed_in=kind)
        said = (add_cat(page, "Leopardus inventus", listed_in=kind), genus)
        given = [Reply(page.person(name), genus, stamp_at(5)) for name in COUNTERS]
        given += [
            Reply(expert, value, stamp_at(20), Role.EXPERT)
            for expert, value in zip(experts, said, strict=True)
        ]
        sequence = SequenceId(uuid.uuid4())
        with page.world.own.transaction() as connection:
            drawn[write_field(connection, sequence, kind, given)] = sequence
    with page.world.own.transaction() as connection:
        start_experts_check(connection, organisation, drawn, experts, DRAWN)

    agreement = {(each.agreed, each.compared) for each in page.report().expert_agreement}

    assert agreement == {(2, 2)}
