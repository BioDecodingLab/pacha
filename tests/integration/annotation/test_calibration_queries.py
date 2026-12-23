"""The calibration page's queries over the module's real SQLite file (UC-47).

The scenarios of UC-47 check the flows, and each contract test checks the fields of one result.
These tests check the rules that shape a result and that no scenario reaches: which figures judge
a field, what the audit lists, whom the calibration flags, what arrived since the first computation,
which calibrations the history lists, and what a query says when it finds nothing.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import domain
from pacha.annotation.calibration_effect import (
    ArrivalsSince,
    CalibrationEffects,
    StateChanges,
    proposed_calibration,
)
from pacha.annotation.calibration_records import CalibrationHandler, CalibrationReads
from pacha.annotation.consensus.audit import AuditSentence
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.defaults import DEFAULT_RULE, FieldRole
from pacha.annotation.domain import FieldReliability, GroupReliability
from pacha.shared_kernel.dtos import (
    ArrivalSummary,
    PersonWeights,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AuditModel,
    CalibratedValue,
    FinalKind,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldOfASequenceId,
    FieldValueId,
    OrganisationId,
    PersonId,
    SequenceId,
    TaxonomicGroupId,
)
from tests.support.bus import arrival, stamp_at
from tests.support.calibration_contract import finding_on, signed_calibration
from tests.support.calibration_fields import (
    Reply,
    add_replies,
    draw_at_random,
    write_field,
)
from tests.support.calibration_page import COUNTERS, TERESA, VALERIA, CalibrationPage, add_cat


@pytest.fixture(name="page")
def _page(tmp_path: Path) -> Iterator[CalibrationPage]:
    with CalibrationPage.open(tmp_path) as page:
        yield page


def _on_the_group(page: CalibrationPage, person: PersonId, figure: float) -> GroupReliability:
    return domain.GroupReliability(
        person=person,
        value=figure,
        easy_score=figure,
        hard_score=figure,
        at_bound=False,
        species_group=page.scene.rules.group,
    )


def _on_a_field(
    page: CalibrationPage, person: PersonId, figure: float, asked: FieldRole = FieldRole.COUNT
) -> FieldReliability:
    return domain.FieldReliability(
        person=person,
        value=figure,
        easy_score=figure,
        hard_score=figure,
        at_bound=False,
        field=page.scene.rules.field(asked),
    )


def _answer_as_experts(
    page: CalibrationPage,
    asked: FieldOfASequenceId,
    value: float | FieldValueId,
    people: int,
    *,
    kind: AnswerKind = AnswerKind.VALUE,
) -> None:
    experts = [page.person(f"Expert {number}", Role.EXPERT) for number in range(people)]
    given = [Reply(each, value, stamp_at(20), Role.EXPERT, kind=kind) for each in experts]
    with page.world.own.transaction() as connection:
        add_replies(connection, asked, given)


def test_the_audit_lists_a_final_field_that_its_models_doubt(page: CalibrationPage) -> None:
    # On 24 sequences the three annotators named one species, where Felipe and four experts named
    # the other one. On six more sequences everybody agreed.
    taken = page.add_species("Mazama inventa")
    other = FieldValueId(page.scene.rules.species)
    felipe = page.person("Felipe Guzmán")
    experts = [page.person(f"Expert {number}", Role.EXPERT) for number in range(4)]
    for lesson in range(30):
        reference = other if lesson % 5 else taken
        page.check_species(
            Reply(felipe, reference, stamp_at(1)),
            *(Reply(each, reference, stamp_at(20), role=Role.EXPERT) for each in experts),
            value=taken,
        )
    page.reach(9)
    mistaken = [Reply(page.person(name), taken, stamp_at(30)) for name in (*COUNTERS, "Nadia")]
    kind = page.scene.rules.field(FieldRole.SPECIES)
    with page.world.own.transaction() as connection:
        silent, disputed = (
            write_field(connection, SequenceId(uuid.uuid4()), kind, given)
            for given in (mistaken[:3], [*mistaken, Reply(felipe, other, stamp_at(30))])
        )

    found = {each.field: each for each in page.preview().audit}

    # MACE prefers only a species that somebody named, so both models doubt the second field alone.
    assert {found[field].preferred_value for field in (silent, disputed)} == {other}
    assert found[silent].sentence == AuditSentence.ONE_MODEL
    assert found[silent].found_by is AuditModel.HIERARCHICAL_DAWID_SKENE
    assert found[disputed].sentence == AuditSentence.MODELS_FIND_ONE_VALUE
    assert DEFAULT_RULE.audit_line < found[silent].confidence < 0.99

    # A version of the rule that asks the models for more than this sureness leaves the field out.
    page.scene.rules.change(audit_line=0.99)
    page.reach(10)
    assert silent not in {each.field for each in page.preview().audit}


def _teach_that_felipe_is_always_right(page: CalibrationPage) -> None:
    for lesson in range(30):
        wrong = {name: 9.0 for place, name in enumerate(COUNTERS) if lesson % 5 == place}
        page.check({**dict.fromkeys(COUNTERS, 1.0), **wrong, "Felipe Guzmán": 1.0}, 1.0)


def test_the_preview_flags_whoever_agrees_with_the_experts_too_often(
    page: CalibrationPage,
) -> None:
    _teach_that_felipe_is_always_right(page)
    page.reach(9)
    assert page.preview().flagged_annotators == {page.person("Felipe Guzmán")}


def test_the_preview_names_the_field_that_a_learned_figure_makes_final(
    page: CalibrationPage,
) -> None:
    # Three against one leave a count open at the starting values, and what the lessons teach of
    # Felipe makes it Final.
    _teach_that_felipe_is_always_right(page)
    given = {**dict.fromkeys(COUNTERS, 1.0), "Martín": 9.0, "Felipe Guzmán": 1.0}
    ahead = page.count(given, stamp_at(3))
    page.reach(9)

    preview = page.preview()

    assert [each.field for each in preview.become_final] == [ahead]
    assert preview.stop_being_final == ()


def test_a_group_keeps_its_figure_apart_from_the_fields(page: CalibrationPage) -> None:
    # Every figure in use is the one of the calibration in use, else the role's starting value.
    page.check(dict.fromkeys(COUNTERS, 1.0), 1.0)
    page.check_species(page.expert_reply())
    samuel, alicia = page.person("Samuel"), page.person("Alicia")
    count, group = page.scene.rules.field(FieldRole.COUNT), page.scene.rules.group
    figures = domain.CalibrationValues(
        group_reliabilities=(_on_the_group(page, samuel, 0.7),),
        field_reliabilities=(_on_a_field(page, samuel, 0.9),),
    )
    page.world.arrive(signed_calibration(page.scene.rules, figures, None, author=page.valeria))
    page.reach(9)

    preview = page.preview()

    fields = {(each.person, each.field): each.in_use for each in preview.field_reliabilities}
    groups = {(each.person, each.group): each.in_use for each in preview.group_reliabilities}
    assert (fields[samuel, count], fields[alicia, count]) == (0.9, 0.8)
    assert (groups[samuel, group], groups[alicia, group]) == (0.7, 0.8)


@pytest.mark.parametrize("on_species", [True, False], ids=["species", "count"])
def test_a_return_judges_each_field_by_the_figures_of_its_own_kind(
    page: CalibrationPage, *, on_species: bool
) -> None:
    # Three annotators agree on a species, on a count and on a sex. The first calibration weighs
    # the species or the count too low for a Final field, and the second raises it. Both give the
    # sex the same high figure, which no other field reads (D-715).
    page.check_species(drawn=None)
    page.count(dict.fromkeys(COUNTERS, 1.0), stamp_at(1))
    people = [page.person(name) for name in COUNTERS]
    sex = page.scene.rules.field(FieldRole.SEX)
    with page.world.own.transaction() as connection:
        named = [Reply(each, page.scene.other_sex, stamp_at(1)) for each in people]
        write_field(connection, SequenceId(uuid.uuid4()), sex, named)
    replaced = None
    for figure in (0.6, 0.9):
        values = domain.CalibrationValues(
            group_reliabilities=tuple(
                _on_the_group(page, each, figure) for each in people if on_species
            ),
            field_reliabilities=(
                *(_on_a_field(page, each, figure) for each in people if not on_species),
                *(_on_a_field(page, each, 0.9, FieldRole.SEX) for each in people),
            ),
        )
        page.world.arrive(
            signed_calibration(page.scene.rules, values, replaced, author=page.valeria)
        )
        replaced = page.world.service.get_counted_calibration(page.valeria).calibration
    first = page.world.service.list_calibrations(page.valeria)[-1].calibration

    warning = page.world.service.get_return_warning(page.valeria, first)

    assert (warning.fields_becoming_final, warning.fields_stopping_being_final) == (0, 1)
    group = page.scene.rules.group if on_species else None
    count = None if on_species else page.scene.rules.field(FieldRole.COUNT)
    assert {(each.group, each.field, each.now, each.after) for each in warning.changes} == {
        (group, count, 0.9, 0.6)
    }


def test_a_return_to_the_starting_values_warns_of_each_figure_it_drops(
    page: CalibrationPage,
) -> None:
    # An expert and a specialist have no answer yet, so only the role that each holds tells which
    # starting value she returns to. Alicia's figure equals hers, so she loses nothing.
    samuel, alicia = page.person("Samuel"), page.person("Alicia")
    irene = page.person("Irene Vásquez", Role.EXPERT)
    greta = page.person("Greta Inventada", Role.SPECIALIST)
    figures = domain.CalibrationValues(
        field_reliabilities=tuple(
            _on_a_field(page, person, figure)
            for person, figure in ((samuel, 0.9), (alicia, 0.8), (irene, 0.99), (greta, 0.99))
        )
    )
    page.world.arrive(signed_calibration(page.scene.rules, figures, None, author=page.valeria))

    changes = page.world.service.get_return_warning(page.valeria, None).changes

    assert {(each.person, each.now, each.after) for each in changes} == {
        (samuel, 0.9, 0.8),
        (irene, 0.99, 0.97),
        (greta, 0.99, 0.97),
    }
    # Every computer lists the changes in one order, that of the people's identifiers.
    people = [each.person for each in changes]
    assert people == sorted(people, key=str)


def test_a_return_gives_back_a_figure_that_the_calibration_in_use_left_out(
    page: CalibrationPage,
) -> None:
    # The first calibration names Samuel alone, and the second one names Alicia alone.
    page.world.arrive(page.sign(["Samuel"], 0.9, by=VALERIA))
    first = page.world.service.get_counted_calibration(page.valeria).calibration
    page.world.arrive(page.sign(["Alicia"], 0.7, by=VALERIA, replaces=str(first)))

    changes = page.world.service.get_return_warning(page.valeria, first).changes

    assert {(each.person, each.now, each.after) for each in changes} == {
        (page.person("Samuel"), 0.8, 0.9),
        (page.person("Alicia"), 0.7, 0.8),
    }


def test_a_return_leaves_a_blank_that_was_final_before_its_dispute(page: CalibrationPage) -> None:
    # Five people made the blank Final at the figures in use, and then Nadia saw an animal, so the
    # blank stays Final until an expert answers (D-247). A return brings the low figures of the
    # first calibration after all these answers, so they find the blank already Final.
    kind, replaced = page.scene.rules.field(FieldRole.OBSERVATION_TYPE), ""
    people = (*COUNTERS, "Felipe Guzmán", "Hugo Inventado")
    for figure in (0.6, 0.9):
        signed = page.sign(people, figure, replaces=replaced, on=FieldRole.OBSERVATION_TYPE)
        page.world.arrive(signed)
        replaced = str(page.world.service.get_counted_calibration(page.valeria).calibration)
    first = page.world.service.list_calibrations(page.valeria)[-1].calibration
    now = page.world.minutes
    blank, animal = (
        FieldValueId(uuid.UUID(str(value)))
        for (value,) in page.world.rows(
            "SELECT id FROM field_value WHERE field = ? AND camtrap_term IN ('blank', 'animal')"
            " ORDER BY camtrap_term DESC",
            str(kind),
        )
    )
    given = [Reply(page.person(name), blank, stamp_at(now + 1)) for name in people]
    dispute = Reply(page.person("Nadia Inventada"), animal, stamp_at(now + 2))
    with page.world.own.transaction() as connection:
        disputed = write_field(connection, SequenceId(uuid.uuid4()), kind, [*given, dispute])
    page.reach(9)
    assert page.state(disputed)[0] == "Final"

    warning = page.world.service.get_return_warning(page.valeria, first)

    assert warning.fields_stopping_being_final == 0


@pytest.mark.parametrize(
    ("answered_as", "holds", "after"),
    [
        (
            (Role.ANNOTATOR, Role.ANNOTATOR, Role.EXPERT),
            Role.EXPERT,
            DEFAULT_RULE.annotator_starting_reliability,
        ),
        ((Role.EXPERT,), Role.ANNOTATOR, DEFAULT_RULE.expert_starting_reliability),
    ],
    ids=["became-an-expert", "is-an-expert-no-more"],
)
def test_a_return_reads_the_role_of_the_answers_before_the_role_held_now(
    page: CalibrationPage, answered_as: tuple[Role, ...], holds: Role, after: float
) -> None:
    # Alicia's role changed after most of her answers. No expert has checked them, and each one
    # still weighs what the role that it kept gives it (D-711, D-914).
    alicia = page.person("Alicia", holds)
    for role in answered_as:
        counted = page.count({}, stamp_at(0))
        with page.world.own.transaction() as connection:
            add_replies(connection, counted, [Reply(alicia, 1.0, stamp_at(0), role)])
    page.world.arrive(page.sign(["Alicia"], 0.9, by=VALERIA))

    (change,) = page.world.service.get_return_warning(page.valeria, None).changes

    assert (change.person, change.after) == (alicia, after)


def test_the_history_dates_a_calibration_that_did_not_count_by_its_arrival(
    page: CalibrationPage,
) -> None:
    page.reach(9)
    records = [page.sign(["Samuel"], 0.9, by=name) for name in (VALERIA, TERESA)]
    page.reach(10)
    page.world.arrive(*records)
    late = arrival(records[1], page.world.minutes)
    with page.world.own.transaction():
        CalibrationHandler(page.world.own).handle(late.record, late.key)

    # The second handing of the calibration changed nothing.
    history = page.world.service.list_calibrations(page.valeria)
    assert [(each.saved_by, each.saved_at, each.counted) for each in history] == [
        (TERESA, stamp_at(page.world.minutes), False),
        (VALERIA, stamp_at(page.world.minutes - 1), True),
    ]
    assert CalibrationReads(page.world.own.connection).history(OrganisationId(uuid.uuid4())) == []


def test_a_calibration_that_counts_once_an_earlier_record_lands_leaves_the_uncounted_ones(
    page: CalibrationPage,
) -> None:
    # Teresa replaced a calibration that this computer had not received, so hers did not count.
    # The late record arrived first of all, and with it hers counts and Valeria's does not.
    late, valerias = (page.sign(["Samuel"], figure) for figure in (0.7, 0.9))
    teresas = page.sign(["Samuel"], 0.8, by=TERESA, replaces=str(late.body["calibration"]))
    page.world.receive([late, valerias, teresas], (1, 2))
    before = page.world.service.list_calibrations(page.valeria)
    page.world.history.land(arrival(late, page.world.minutes - 2))
    page.world.bus.catch_up()

    after = page.world.service.list_calibrations(page.valeria)
    assert [(each.saved_by, each.counted) for each in before] == [(TERESA, False), (VALERIA, True)]
    assert [(each.saved_by, each.counted) for each in after] == [
        (TERESA, True),
        (VALERIA, False),
        (VALERIA, True),
    ]


def test_a_query_of_the_counted_calibration_refuses_when_none_counts(
    page: CalibrationPage,
) -> None:
    service, unknown = page.world.service, CalibrationId(uuid.uuid4())

    for ask in (service.get_counted_calibration, service.get_calibration_result):
        with pytest.raises(UnknownIdentifierError, match="calibration"):
            ask(page.valeria)
    with pytest.raises(UnknownIdentifierError, match=str(unknown)):
        service.get_return_warning(page.valeria, unknown)
    assert service.list_calibrations(page.valeria) == []


def test_the_precision_of_a_check_starts_at_one_sequence(page: CalibrationPage) -> None:
    assert page.world.service.get_check_precision(page.valeria, 1).sequences == 1
    with pytest.raises(InvalidInputError):
        page.world.service.get_check_precision(page.valeria, 0)


def test_another_organisations_calibrations_and_answers_stay_out(page: CalibrationPage) -> None:
    # A counted calibration of the page's organisation says nothing to another one's coordinator,
    # and a calibration that she reviews moves none of its fields.
    page.world.arrive(page.sign(["Samuel"], 0.9, by=VALERIA))
    connection = page.world.own.connection
    elsewhere = OrganisationId(uuid.uuid4())

    page.count(dict.fromkeys(COUNTERS, 1.0), stamp_at(30))
    since = ArrivalsSince(connection).summary(elsewhere, stamp_at(0) - dt.timedelta(days=9))
    low = domain.CalibrationValues(
        field_reliabilities=tuple(_on_a_field(page, page.person(name), 0.6) for name in COUNTERS)
    )
    reviewed = proposed_calibration(CalibrationId(uuid.uuid4()), low, stamp_at(40))
    moved = CalibrationEffects(connection).of_proposed(elsewhere, reviewed, DEFAULT_RULE)
    assert moved == StateChanges(becoming_final=(), leaving_final=())
    assert CalibrationReads(connection).counted_in_full(elsewhere) is None
    assert CalibrationReads(connection).history(elsewhere) == []
    assert (since.other_answers, since.expert_confirmed_fields) == (0, 0)


def test_a_change_names_how_many_earlier_calibrations_moved_its_field(
    page: CalibrationPage,
) -> None:
    counted = page.count(dict.fromkeys(COUNTERS, 1.0), stamp_at(0))
    page.world.arrive(page.sign(COUNTERS, 0.6, by=VALERIA))
    first = str(page.world.service.get_counted_calibration(page.valeria).calibration)
    page.world.arrive(page.sign(COUNTERS, 0.9, by=VALERIA, replaces=first))
    result = page.world.service.get_calibration_result(page.valeria)
    for mistaken in COUNTERS * 4:
        page.check({**dict.fromkeys(COUNTERS, 1.0), mistaken: 9.0}, 1.0)
    page.reach(9)

    # The count left Final at 0.6 and came back at 0.9, so the second calibration follows one
    # change, and what she reviews now follows two.
    (back,) = result.became_final
    (leaving,) = [each for each in page.preview().stop_being_final if each.field == counted]
    assert (back.field, back.earlier_changes) == (counted, 1)
    assert (leaving.earlier_changes, leaving.asked) == (2, DEFAULT_RULE.ordinary_target)


def test_a_result_stays_as_the_calibration_left_it(page: CalibrationPage) -> None:
    left = page.count(dict.fromkeys(COUNTERS, 1.0), stamp_at(0))
    page.world.arrive(page.sign(COUNTERS, 0.6, by=VALERIA))

    # Version 2 asks a lower sureness, and an expert's answer makes the field Final again.
    page.scene.rules.change(ordinary_target=0.90, detector_blank_weight=1.0)
    page.answer(left, 1.0, stamp_at(page.world.minutes + 1))
    result = page.world.service.get_calibration_result(page.valeria)

    (change,) = result.stopped_being_final
    assert (change.field, change.asked) == (left, DEFAULT_RULE.ordinary_target)
    assert result.rule_version == 1
    # Three people of reliability 0.6 agree, so the odds are 1.5 to the third power to one.
    assert change.sureness == pytest.approx(3.375 / 4.375, abs=0.001)


def test_a_field_that_names_a_sensitive_species_asks_the_sensitive_target(
    page: CalibrationPage,
) -> None:
    page.scene.rules.change()  # Version 2 lists the scene's species as sensitive.
    species, irene = page.scene.rules.species, page.person("Irene Vásquez", Role.EXPERT)
    given = [Reply(page.person("Samuel"), FieldValueId(species), stamp_at(1)), page.expert_reply()]
    given.append(Reply(irene, FieldValueId(species), stamp_at(21), Role.EXPERT))
    kind = page.scene.rules.field(FieldRole.SPECIES)
    with page.world.own.transaction() as connection:
        write_field(connection, SequenceId(uuid.uuid4()), kind, given)
    page.reach(9)
    figures = domain.CalibrationValues(
        group_reliabilities=tuple(
            _on_the_group(page, person, 0.51) for person in (page.scene.expert, irene)
        )
    )
    page.world.arrive(signed_calibration(page.scene.rules, figures, None, author=page.valeria))

    changed = page.world.service.get_calibration_result(page.valeria).stopped_being_final

    # The scene's own species field names the species too, and the same expert confirmed it.
    assert {each.asked for each in changed} == {DEFAULT_RULE.sensitive_target}


def test_an_expert_starts_from_the_experts_figure(page: CalibrationPage) -> None:
    counted = page.count(dict.fromkeys(COUNTERS, 1.0), stamp_at(0))
    irene = page.person("Irene Vásquez", Role.EXPERT)
    with page.world.own.transaction() as connection:
        draw_at_random(connection, counted, stamp_at(1))
        add_replies(connection, counted, [Reply(irene, 1.0, stamp_at(2), Role.EXPERT)])
    page.answer(counted, 1.0, stamp_at(2))
    page.reach(9)

    in_use = {each.person: each.in_use for each in page.preview().field_reliabilities}

    assert in_use[irene] == DEFAULT_RULE.expert_starting_reliability


def test_the_arrivals_since_name_only_what_the_calibration_would_learn(
    page: CalibrationPage,
) -> None:
    before, first, later = stamp_at(5), stamp_at(10), stamp_at(20)
    disputed = page.count({"Samuel": 1.0, "Alicia": 9.0}, before)
    known = page.count(dict.fromkeys(COUNTERS, 1.0), before)
    page.answer(known, 1.0, before)
    still_open = page.count({"Samuel": 1.0, "Alicia": 1.0}, before)
    page.count({"Samuel": 1.0}, first)  # What arrived at the instant itself was already read.

    page.answer(disputed, 1.0, later)
    irene = page.person("Irene Vásquez", Role.EXPERT)
    with page.world.own.transaction() as connection:
        add_replies(connection, known, [Reply(irene, 1.0, later, Role.EXPERT)])
        add_replies(connection, still_open, [Reply(irene, 9.0, later, Role.EXPERT)])

    # The disputed field became Final by the expert, so nothing she changed was Final before. Her
    # second check of a confirmed field and her answer on an open one count with the others.
    assert page.preview(first).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=1, changed_fields=0, other_answers=2
    )


def test_an_expert_who_disagrees_with_a_final_field_confirms_nothing(
    page: CalibrationPage,
) -> None:
    # She agreed first, and her newer answer replaces that one (D-241).
    names = (*COUNTERS, "Felipe Guzmán", "Nadia Inventada", "Hugo Inventado")
    counted = page.count(dict.fromkeys(names, 1.0), stamp_at(5))
    for number, at in ((1.0, 15), (9.0, 20)):
        page.answer(counted, number, stamp_at(at))

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=0, changed_fields=0, other_answers=2
    )


@pytest.mark.parametrize("role", [Role.EXPERT, Role.SPECIALIST])
@pytest.mark.parametrize("kind", [AnswerKind.VALUE, AnswerKind.NOT_VISIBLE])
def test_an_expert_or_a_specialist_who_agrees_with_a_final_field_confirms_it(
    page: CalibrationPage, kind: AnswerKind, role: Role
) -> None:
    # The three annotators made the count Final, whether they gave a number or found it not visible.
    asked, checking = page.scene.rules.field(FieldRole.COUNT), page.person("Irene Vásquez", role)
    given = [Reply(page.person(name), 1.0, stamp_at(5), kind=kind) for name in COUNTERS]
    with page.world.own.transaction() as connection:
        counted = write_field(connection, SequenceId(uuid.uuid4()), asked, given)
        add_replies(connection, counted, [Reply(checking, 1.0, stamp_at(20), role, kind=kind)])

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=1, changed_fields=0, other_answers=0
    )


def test_annotators_who_change_a_final_field_count_with_the_other_answers(
    page: CalibrationPage,
) -> None:
    counted = page.count(dict.fromkeys(COUNTERS, 1.0), stamp_at(5))
    others = [page.person(name) for name in ("Felipe Guzmán", "Nadia Inventada")]
    with page.world.own.transaction() as connection:
        add_replies(connection, counted, [Reply(each, 9.0, stamp_at(20)) for each in others])

    # Five people disagree, so the field left Final, and no expert changed it.
    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=0, changed_fields=0, other_answers=2
    )


def test_a_field_that_experts_close_as_unknown_confirms_nothing(page: CalibrationPage) -> None:
    species, kind = (
        FieldValueId(page.scene.rules.species),
        page.scene.rules.field(FieldRole.SPECIES),
    )
    unknown = [
        Reply(
            page.person(f"Expert {number}", Role.EXPERT),
            species,
            stamp_at(20),
            Role.EXPERT,
            kind=AnswerKind.UNKNOWN,
        )
        for number in range(3)
    ]
    with page.world.own.transaction() as connection:
        closed = write_field(connection, SequenceId(uuid.uuid4()), kind, unknown)

    judged = FieldStates(page.world.own.connection).judgement(closed)
    assert judged is not None
    assert judged.final_kind is FinalKind.UNKNOWN
    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=0, changed_fields=0, other_answers=3
    )


def test_an_expert_who_had_read_the_others_answers_confirms_nothing(
    page: CalibrationPage,
) -> None:
    counted = page.count(dict.fromkeys(COUNTERS, 1.0), stamp_at(5))
    read = Reply(page.scene.expert, 1.0, stamp_at(20), Role.EXPERT, read_others=True)
    with page.world.own.transaction() as connection:
        add_replies(connection, counted, [read])

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=0, changed_fields=0, other_answers=1
    )


def test_a_field_that_an_earlier_expert_left_open_is_confirmed_when_others_close_it(
    page: CalibrationPage,
) -> None:
    counted = page.count({}, stamp_at(5))
    page.answer(counted, 1.0, stamp_at(5))
    _answer_as_experts(page, counted, 1.0, 2)

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=1, changed_fields=0, other_answers=0
    )


def test_a_final_field_that_experts_gave_another_value_counts_as_changed(
    page: CalibrationPage,
) -> None:
    # Three experts outweigh the three annotators, so each field stays Final with another value.
    counted = page.count(dict.fromkeys(COUNTERS, 1.0), stamp_at(5))
    _answer_as_experts(page, counted, 9.0, 3)
    named = page.check_species(drawn=None)
    _answer_as_experts(page, named, page.add_species("Mazama inventa"), 3)
    sex, taken = page.scene.rules.field(FieldRole.SEX), page.scene.other_sex
    ((corrected,), *_) = page.world.rows(
        "SELECT id FROM field_value WHERE field = ? AND id <> ? ORDER BY id", str(sex), str(taken)
    )
    given = [Reply(page.person(name), taken, stamp_at(5)) for name in COUNTERS]
    with page.world.own.transaction() as connection:
        told = write_field(connection, SequenceId(uuid.uuid4()), sex, given)
    _answer_as_experts(page, told, FieldValueId(uuid.UUID(str(corrected))), 3)

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=0, changed_fields=3, other_answers=0
    )


@pytest.mark.parametrize(
    ("experts", "said"),
    [(2, AnswerKind.VALUE), (4, AnswerKind.UNKNOWN)],
    ids=["left-open", "final-as-unknown"],
)
def test_a_field_final_as_not_visible_that_experts_change_counts_as_changed(
    page: CalibrationPage, experts: int, said: AnswerKind
) -> None:
    # Neither the Final field nor what the experts leave holds a value. The state tells an open
    # field apart, and the Final kind a field that is now Final as unknown.
    species = page.add_species("Mazama inventa")
    kind = page.scene.rules.field(FieldRole.SPECIES)
    unseen = [
        Reply(page.person(name), species, stamp_at(5), kind=AnswerKind.NOT_VISIBLE)
        for name in COUNTERS
    ]
    with page.world.own.transaction() as connection:
        named = write_field(connection, SequenceId(uuid.uuid4()), kind, unseen)
    _answer_as_experts(page, named, species, experts, kind=said)

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=0, changed_fields=1, other_answers=0
    )


@pytest.mark.parametrize(
    ("answered", "checked", "confirmed"),
    [("Leopardus", "Leopardus inventus", 1), ("Leopardus inventus", "Leopardus", 0)],
    ids=["a-species-of-the-final-genus", "the-genus-of-the-final-species"],
)
def test_an_expert_confirms_a_species_only_at_its_final_rank_or_a_finer_one(
    page: CalibrationPage, answered: str, checked: str, confirmed: int
) -> None:
    page.scene.rules.change()  # Version 2 accepts the genus of a cat (D-294).
    cats = {
        "Leopardus": add_cat(page, "Leopardus", TaxonRank.GENUS),
        "Leopardus inventus": add_cat(page, "Leopardus inventus"),
    }
    named = page.check_species(value=cats[answered], drawn=None)
    _answer_as_experts(page, named, cats[checked], 1)

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=confirmed, changed_fields=0, other_answers=1 - confirmed
    )


def test_a_field_that_experts_move_to_another_unlisted_genus_counts_as_changed(
    page: CalibrationPage,
) -> None:
    # In each genus the answers name two species, so the genus and the family of all four are
    # Final. The list holds no value of either genus, and only the settled rank tells the two
    # apart (D-293).
    page.scene.rules.change()  # Version 2 accepts the genus of a cat (D-294).
    felidae = TaxonomicGroupId(uuid.uuid4())
    cats, others = (
        [add_cat(page, name, family=felidae) for name in names]
        for names in (
            ("Leopardus inventus", "Leopardus fictus"),
            ("Puma inventa", "Puma ficta"),
        )
    )
    given = [
        Reply(page.person(name), cat, stamp_at(5))
        for name, cat in zip(COUNTERS, (cats[0], cats[0], cats[1]), strict=True)
    ]
    checks = [
        Reply(page.person(f"Expert {number}", Role.EXPERT), cat, stamp_at(20), Role.EXPERT)
        for number, cat in enumerate((*others, *others))
    ]
    with page.world.own.transaction() as connection:
        kind = page.scene.rules.field(FieldRole.SPECIES)
        named = write_field(connection, SequenceId(uuid.uuid4()), kind, given)
        add_replies(connection, named, checks)

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=0, changed_fields=1, other_answers=0
    )


def test_an_expert_who_names_a_species_of_known_family_confirms_its_final_genus(
    page: CalibrationPage,
) -> None:
    # The list leaves out the family of the annotators' two species, so only their genus is Final.
    # The expert's species gives the genus its family, and the settled rank stays as it was.
    page.scene.rules.change()  # Version 2 accepts the genus of a cat (D-294).
    cats = [add_cat(page, f"Leopardus {name}") for name in ("inventus", "fictus")]
    placed = add_cat(page, "Leopardus visus", family=TaxonomicGroupId(uuid.uuid4()))
    given = [
        Reply(page.person(name), cat, stamp_at(5))
        for name, cat in zip(COUNTERS, (cats[0], cats[0], cats[1]), strict=True)
    ]
    with page.world.own.transaction() as connection:
        kind = page.scene.rules.field(FieldRole.SPECIES)
        named = write_field(connection, SequenceId(uuid.uuid4()), kind, given)
    _answer_as_experts(page, named, placed, 1)

    assert page.preview(stamp_at(10)).since_first_computed == ArrivalSummary(
        expert_confirmed_fields=1, changed_fields=0, other_answers=0
    )


def test_a_return_names_only_the_weights_that_differ_on_both_sides(page: CalibrationPage) -> None:
    samuel = page.person("Samuel")
    replaced = None
    for box in (11.0, 14.0):
        weights = domain.CalibrationValues(
            drawing_weights=(PersonWeights(person=samuel, box_weight=box, span_weight=2.0),)
        )
        page.world.arrive(
            signed_calibration(page.scene.rules, weights, replaced, author=page.valeria)
        )
        replaced = page.world.service.get_counted_calibration(page.valeria).calibration
    first = page.world.service.list_calibrations(page.valeria)[-1].calibration

    (change,) = page.world.service.get_return_warning(page.valeria, first).changes

    assert (change.value, change.now, change.after) == (CalibratedValue.BOX_WEIGHT, 14.0, 11.0)
    # No starting weight exists, so a return to the starting values names none.
    assert page.world.service.get_return_warning(page.valeria, None).changes == ()


def test_the_result_gives_the_disagreements_of_its_audit(page: CalibrationPage) -> None:
    # The audit of an earlier calibration found another field, which stays out of this result.
    finding = finding_on(page.scene.sex_field, page.scene.other_sex).model_copy(
        update={"found_by": AuditModel.HIERARCHICAL_DAWID_SKENE}
    )
    earlier = finding.model_copy(update={"field": page.count({"Samuel": 1.0}, stamp_at(1))})
    page.reach(9)
    for found_then in (earlier, finding):
        accepted = page.preview().model_copy(update={"audit": (found_then,)})
        page.world.service.accept_calibration(page.valeria, accepted)
        page.scene.land_written()

    (found,) = page.world.service.get_calibration_result(page.valeria).disagreements

    assert found.model_copy(update={"sentence": finding.sentence}) == finding
