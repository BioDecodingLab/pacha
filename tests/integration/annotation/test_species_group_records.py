"""The species groups that a version of the rule forms, over the module's own file (UC-37, A67)."""

import datetime as dt
import itertools
import math
import uuid
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation import domain
from pacha.annotation.consensus.draw import draw
from pacha.annotation.consensus.review_queue import ReviewQueue
from pacha.annotation.defaults import DEFAULT_RULE, FieldRole
from pacha.annotation.errors import RuleChangedMeanwhile
from pacha.annotation.rule_records import RULE_SETTING_TABLES
from pacha.shared_kernel.dtos import AcceptedRank, RuleParameters, SequenceDoneChange
from pacha.shared_kernel.enumerations import (
    FieldState,
    MembershipEnd,
    ReviewReason,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    BatchCode,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    RuleVersionNumber,
    SequenceId,
    SpeciesGroupId,
    SpeciesId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict, make_record
from tests.support.annotation import PartitionWorld
from tests.support.answers import insert_row
from tests.support.bus import arrival
from tests.support.calibration_contract import foreign_field, signed_calibration
from tests.support.clock import START
from tests.support.consensus import land_waiting, open_track
from tests.support.fields import draft
from tests.support.rule_contract import GROUP_NAME, RuleScene, bare_parameters
from tests.support.rule_fields import AnsweredFields, HeldBatch
from tests.support.rule_versions import groups_in
from tests.support.take import Scene
from tests.support.value_tables import species_row, species_table
from tests.support.weights import grant, removal

_GROUPS_IN_FORCE: Final = (
    "SELECT g.name, s.accepted_rank, p.species FROM consensus_rule r"
    " JOIN group_consensus_setting s ON s.consensus_rule = r.id"
    " JOIN species_group g ON g.id = s.species_group"
    " LEFT JOIN species_in_group p ON p.consensus_rule = r.id AND p.species_group = g.id"
    " WHERE r.organisation_ruled IS NOT NULL ORDER BY g.name, p.species"
)


@pytest.fixture
def organisation(tmp_path: Path) -> Iterator[AnsweredFields]:
    """Found an organisation with version 1 in force in a file of the test's own."""
    with PartitionWorld.open(tmp_path) as world:
        yield AnsweredFields.found(world)


def _group(
    name: str,
    *species: SpeciesId,
    group: SpeciesGroupId | None = None,
    rank: TaxonRank = TaxonRank.SPECIES,
) -> AcceptedRank:
    return AcceptedRank(species_group=group, name=name, rank=rank, species=frozenset(species))


def _sign(rule: RuleScene, replaces: int, *items: AcceptedRank) -> Record:
    # A version with the given groups, in which two people suffice and no species is sensitive.
    rule.world.service.update_consensus_rule(
        rule.coordinator,
        RuleVersionNumber(replaces),
        bare_parameters(minimum_agreeing_people=2, accepted_ranks=items),
    )
    return rule.written()


def _change(rule: RuleScene, replaces: int, *items: AcceptedRank) -> None:
    rule.world.arrive(_sign(rule, replaces, *items))


def _formed(world: PartitionWorld, name: str) -> SpeciesGroupId:
    ((group,),) = world.rows("SELECT id FROM species_group WHERE name = ?", name)
    return SpeciesGroupId(uuid.UUID(str(group)))


def _rows_of_the_rule(world: PartitionWorld) -> list[list[tuple[object, ...]]]:
    return [
        world.rows(f"SELECT * FROM {table}")  # noqa: S608  # The names come from a constant.
        for table in ("consensus_rule", *RULE_SETTING_TABLES)
    ]


def _lead(organisation: AnsweredFields, sequence: SequenceId) -> tuple[object, ...]:
    ((lead, state),) = organisation.world.rows(
        "SELECT round(lead, 2), state FROM field_of_a_sequence WHERE id = ?",
        str(organisation.row(sequence)),
    )
    return lead, state


def _final_and_drawn(
    organisation: AnsweredFields, sequence: SequenceId
) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
    # The arrival that made the field Final, and what the draw of the checks put in the queue.
    world = organisation.world
    return (
        world.rows(
            "SELECT state, final_stamp, final_record FROM field_of_a_sequence WHERE id = ?",
            str(organisation.row(sequence)),
        ),
        world.rows("SELECT reason, waiting FROM review_queue_entry ORDER BY id"),
    )


def _learned(
    organisation: AnsweredFields, group: SpeciesGroupId, figures: dict[PersonId, float]
) -> Record:
    # A calibration that keeps one figure of each person on one species group (D-715).
    values = domain.CalibrationValues(
        group_reliabilities=tuple(
            domain.GroupReliability(
                species_group=group,
                person=person,
                at_bound=False,
                value=value,
                easy_score=value,
                hard_score=value,
            )
            for person, value in figures.items()
        )
    )
    return signed_calibration(organisation.rule, values)


def test_an_answer_counts_at_the_group_s_figure_once_a_version_places_its_species(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    deer = rule.species
    iker, nadia = organisation.annotators(2)
    _change(rule, 1, _group("Large mammals"))
    mammals = _formed(world, "Large mammals")
    world.arrive(_learned(organisation, mammals, {iker: 0.84, nadia: 0.90}))
    sequence = organisation.answered((iker, nadia))
    unplaced = _lead(organisation, sequence)

    _change(rule, 2, _group("Large mammals", deer, group=mammals))

    # Without a group, each answer counts at the annotators' 0.80: 2 ln 4 = 2.77 points, below
    # the 2.94 that a target of 0.95 asks. With the group, ln(0.84/0.16) + ln(0.90/0.10) = 3.86.
    assert unplaced == (2.77, FieldState.OPEN.value)
    assert _lead(organisation, sequence) == (3.86, FieldState.FINAL.value)


def test_an_answer_to_a_field_of_several_species_counts_at_the_group_s_figure(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    with world.own.transaction() as connection:
        connection.execute("UPDATE observation_field SET several_values = 1 WHERE kind = 'species'")
    (iker,) = organisation.annotators(1)
    _change(rule, 1, _group("Large mammals", rule.species))
    world.arrive(_learned(organisation, _formed(world, "Large mammals"), {iker: 0.84}))

    sequence = organisation.answered((iker,))

    # ln(0.84/0.16) = 1.66 points, where the starting 0.80 gives ln 4 = 1.39 (D-688, D-715).
    assert _lead(organisation, sequence) == (1.66, FieldState.OPEN.value)


def _drawn_under_version_2_alone(final_at: dt.datetime) -> SequenceId:
    # The random check takes a sequence whose value falls below the share. The value depends on the
    # version in force when the sequence became Final, so version 3 would leave this one out
    # (D-1085, D-1095).
    share = DEFAULT_RULE.random_check_share
    candidates = (SequenceId(uuid.UUID(int=number)) for number in itertools.count(1 << 64))
    return next(
        each for each in candidates if draw(each, 2, final_at) < share <= draw(each, 3, final_at)
    )


def test_a_version_that_moves_a_species_leaves_the_arrival_at_which_its_field_became_final(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    people = organisation.annotators(3)
    _change(rule, 1, _group("Sure", rule.species), _group("Unsure"))
    sure, unsure = _formed(world, "Sure"), _formed(world, "Unsure")
    world.arrive(_learned(organisation, sure, dict.fromkeys(people, 0.84)))
    # The answers arrive one minute apart between the calibration and the next version.
    world.clock.advance(dt.timedelta(minutes=world.minutes))
    sequence = _drawn_under_version_2_alone(world.clock.now() + dt.timedelta(minutes=2))
    for person in people:
        world.clock.advance(dt.timedelta(minutes=1))
        organisation.answered((person,), sequence=sequence)
    world.minutes += len(people)
    second = world.rows(
        "SELECT o.id FROM observation o JOIN answer a ON a.id = o.id WHERE a.classified_by = ?",
        str(people[1]),
    )
    with world.own.transaction() as connection:
        ReviewQueue(connection).draw_sequences_of([organisation.row(sequence)])
    before = _final_and_drawn(organisation, sequence)

    _change(rule, 2, _group("Unsure", rule.species, group=unsure))

    # Two answers at 0.84 lead by 3.32 points. In the other group each counts at 0.80, so the
    # field takes all three answers there: 2.77 and then 4.16 points.
    ((state, _, record),), drawn = before
    assert (state, record) == (FieldState.FINAL.value, second[0][0])
    assert drawn == [(ReviewReason.RANDOM_CHECK.value, 1)]
    assert _final_and_drawn(organisation, sequence) == before
    assert _lead(organisation, sequence) == (4.16, FieldState.FINAL.value)


def test_two_more_computers_derive_the_same_groups_from_the_same_arrivals(tmp_path: Path) -> None:
    with (
        PartitionWorld.open(tmp_path / "live") as live,
        PartitionWorld.open(tmp_path / "late") as late,
        PartitionWorld.open(tmp_path / "again") as again,
    ):
        scene = RuleScene.found(live)
        deer = scene.species
        tapir, tapir_value = scene.species_value("Tapirus inventus")
        forming = scene.sign(
            1, accepted_ranks=(_group("Deer", deer), _group("Tapirs", tapir, rank=TaxonRank.GENUS))
        )
        live.history.land(arrival(tapir_value, 9), arrival(forming, 10))
        live.bus.catch_up()
        deer_group = _formed(live, "Deer")
        landed = (
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2),
            arrival(forming, 10),
            # The value of the tapir arrives after the version that places the tapir.
            arrival(tapir_value, 12),
            arrival(
                scene.sign(2, accepted_ranks=(_group("Deer", deer, tapir, group=deer_group),)), 20
            ),
            # Another coordinator's change over the same version arrives second, so it loses.
            arrival(scene.sign(2, accepted_ranks=(_group("Lost", tapir),)), 30),
        )
        for world in (late, again):
            scene.known_in(world)
        late.history.land(*landed[:4])
        late.bus.catch_up()
        unlisted = late.rows('SELECT "group" FROM species WHERE id = ?', str(tapir))
        late.history.land(landed[4])
        late.bus.catch_up()
        placed = late.rows('SELECT "group" FROM species WHERE id = ?', str(tapir))
        late.history.land(*landed[5:])
        late.bus.catch_up()
        # This record lands before the last arrival, so the late computer replays every record,
        # while the other one reads all of them once, in their order.
        joining = arrival(grant(PersonId(uuid.uuid4()), Role.ANNOTATOR), 3)
        late.history.land(joining)
        late.bus.catch_up()
        again.history.land(*landed, joining)
        again.bus.catch_up()

        assert (unlisted, placed) == ([], [(str(_formed(live, "Tapirs")),)])
        assert late.rows(_GROUPS_IN_FORCE) == [
            ("Deer", "species", str(species)) for species in sorted((deer, tapir), key=str)
        ] + [("Tapirs", "genus", None)]
        assert late.rows('SELECT DISTINCT "group" FROM species') == [(str(deer_group),)]
        assert late.rows("SELECT 1 FROM species_group WHERE name = 'Lost'") == []
        assert database_digest(late.own.connection) == database_digest(again.own.connection)


def test_a_version_over_a_change_that_lost_gives_its_group_to_the_one_in_force(
    tmp_path: Path,
) -> None:
    with (
        PartitionWorld.open(tmp_path / "hers") as hers,
        PartitionWorld.open(tmp_path / "another") as another,
    ):
        scene = RuleScene.found(hers)
        scene.known_in(another)
        rival = replace(scene, world=another, coordinator=PersonId(uuid.uuid4()))
        for world in (hers, another):
            world.people.give(rival.coordinator, Role.COORDINATOR)
        tapir, tapir_value = scene.species_value("Tapirus inventus")
        another.history.land(
            arrival(scene.founding, 1),
            arrival(scene.species_record, 2),
            arrival(scene.proposal_record, 2),
            arrival(tapir_value, 9),
        )
        another.bus.catch_up()

        # Each coordinator forms the group over version 1, on her own computer.
        lost = _sign(scene, 1, _group("DEER", scene.species, rank=TaxonRank.GENUS))
        first = _sign(rival, 1, _group("Deer", tapir))
        # Version 3 stands over the change that the replay drops, whose groups the page shows.
        hers.history.land(arrival(tapir_value, 9), arrival(lost, 20))
        hers.bus.catch_up()
        shown = hers.service.get_consensus_rule(scene.coordinator).parameters
        hers.service.update_consensus_rule(
            scene.coordinator,
            RuleVersionNumber(2),
            shown.model_copy(update={"minimum_agreeing_people": 5}),
        )
        later = arrival(scene.written(), 30)
        hers.history.land(later)
        hers.bus.catch_up()
        # The rival's file lands last with the earliest stamp.
        hers.history.land(arrival(first, 10))
        hers.bus.catch_up()
        another.history.land(arrival(first, 10), arrival(lost, 20), later)
        another.bus.catch_up()

        (group,) = groups_in(first)
        kept = SpeciesGroupId(uuid.UUID(str(group["species_group"])))
        in_force = another.service.get_consensus_rule(rival.coordinator).parameters
        assert another.rows(
            "SELECT number, id FROM consensus_rule WHERE number > 1 ORDER BY number"
        ) == [
            (2, str(first.identifier)),
            (3, str(later.record.identifier)),
        ]
        assert in_force.minimum_agreeing_people == 5
        assert set(in_force.accepted_ranks) == {
            _group("Deer", scene.species, group=kept, rank=TaxonRank.GENUS),
            _group(GROUP_NAME, group=scene.group),
        }
        assert database_digest(hers.own.connection) == database_digest(another.own.connection)


def test_a_version_counts_for_answers_on_species_whose_values_arrive_later(tmp_path: Path) -> None:
    with (
        PartitionWorld.open(tmp_path / "hers") as world,
        PartitionWorld.open(tmp_path / "late") as late,
    ):
        scene = RuleScene.found(world)
        scene.known_in(late)
        names = ("Leopardus tigrinus", "Leopardus wiedii")
        world.service.add_field_values(
            scene.coordinator,
            scene.field(FieldRole.SPECIES),
            species_table(*(species_row(f"Gato {name}", name) for name in names)),
        )
        values = world.outbox.appended[-1]
        cats = [
            SpeciesId(uuid.UUID(str(species)))
            for (species,) in world.rows(
                "SELECT id FROM species WHERE scientific_name IN (?, ?)", *names
            )
        ]
        forming = _sign(scene, 1, _small_cats(*cats))
        late.arrive(scene.founding)
        late.arrive_in_one_file(scene.species_record, scene.proposal_record)
        late.arrive(forming)
        organisation = AnsweredFields(replace(scene, world=late), Scene(late))

        first, second = (FieldValueId(cat) for cat in cats)
        sequence = organisation.answered(2, value=first)
        organisation.answered(1, sequence=sequence, value=second)
        waiting = organisation.state(sequence)
        late.arrive_in_one_file(*values)

        # Two votes against one leave the species open, and nothing names its genus until the
        # values arrive. The three answers then agree at the genus, which the group accepts.
        assert (waiting, organisation.state(sequence)) == (FieldState.OPEN, FieldState.FINAL)


def test_a_species_that_a_version_leaves_out_of_its_group_stands_in_none(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    _change(rule, 1, _group("Deer", rule.species))

    _change(rule, 2, _group("Deer", group=_formed(world, "Deer")))

    assert world.rows('SELECT "group" FROM species') == [(None,)]


def test_a_replay_that_stops_counting_a_version_takes_its_groups_away(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        forming = scene.sign(1, accepted_ranks=(_group("Deer", scene.species),))
        world.history.land(arrival(forming, 10))
        world.bus.catch_up()
        formed = world.rows("SELECT count(*) FROM species_group")

        # The removal of the coordinator lands stamped before her version, so the exchange judges
        # the version again as not counted (UC-10 E18, D-370). The fake history takes that verdict
        # by hand.
        not_counted = arrival(forming, 10, Verdict.NOT_COUNTED)
        world.history.arrivals[not_counted.key] = not_counted
        world.history.land(arrival(removal(grant(scene.coordinator, Role.COORDINATOR), START), 5))
        world.bus.catch_up()

        # The scene writes its own group by hand, so a replay clears that one too.
        assert formed == [(2,)]
        _, *settings = _rows_of_the_rule(world)
        assert not any(settings)
        assert world.rows('SELECT "group" FROM species') == [(None,)]


type _Operation = Callable[[RuleScene, RuleParameters], object]

_READING_THE_GROUPS: Final[dict[str, _Operation]] = {
    "update_consensus_rule": lambda scene, given: scene.world.service.update_consensus_rule(
        scene.coordinator, RuleVersionNumber(1), given
    ),
    "get_rule_preview": lambda scene, given: scene.world.service.get_rule_preview(
        scene.coordinator, given
    ),
    "get_rule_feasibility_warning": (
        lambda scene, given: scene.world.service.get_rule_feasibility_warning(
            scene.coordinator, given
        )
    ),
}


@pytest.mark.parametrize("operation", _READING_THE_GROUPS.values(), ids=_READING_THE_GROUPS)
@pytest.mark.parametrize(
    ("problem", "item"),
    [
        (InvalidInputError, _group(GROUP_NAME.upper())),
        (UnknownIdentifierError, _group("Deer", group=SpeciesGroupId(uuid.UUID(int=5)))),
        (UnknownIdentifierError, _group("Deer", SpeciesId(uuid.UUID(int=6)))),
    ],
    ids=["the name of a group she leaves out", "an unknown group", "an unknown species"],
)
def test_each_operation_that_reads_the_groups_refuses_them(
    organisation: AnsweredFields,
    operation: _Operation,
    problem: type[Exception],
    item: AcceptedRank,
) -> None:
    # Three annotators and two experts can meet the default rule, so no warning comes first.
    organisation.annotators(3)
    organisation.experts(2)
    written = len(organisation.world.outbox.appended)

    with pytest.raises(problem):
        operation(organisation.rule, bare_parameters(accepted_ranks=(item,)))

    assert len(organisation.world.outbox.appended) == written


@pytest.mark.parametrize(
    "item",
    [
        _group(""),
        _group("Deer", group=SpeciesGroupId(uuid.UUID(int=5))),
        _group("Deer", SpeciesId(uuid.UUID(int=6))),
    ],
    ids=["a group without a name", "an unknown group", "an unknown species"],
)
def test_a_change_of_the_rule_is_told_before_a_problem_of_the_groups(
    organisation: AnsweredFields, item: AcceptedRank
) -> None:
    organisation.rule.change(1)

    with pytest.raises(RuleChangedMeanwhile):
        organisation.rule.sign(1, accepted_ranks=(item,))


def test_a_species_of_another_organisation_is_unknown(organisation: AnsweredFields) -> None:
    rule = organisation.rule
    foreign = SpeciesId(uuid.uuid4())
    its_field = foreign_field(organisation.world, rule.field(FieldRole.SPECIES))
    rule.add_species(foreign, "Mazama inventa", field=its_field)

    with pytest.raises(UnknownIdentifierError):
        rule.sign(1, accepted_ranks=(_group("Deer", foreign),))


def test_a_retired_species_may_join_a_group(organisation: AnsweredFields) -> None:
    rule, world = organisation.rule, organisation.world
    with world.own.transaction() as connection:
        connection.execute("UPDATE field_value SET retired = 1 WHERE id = ?", (str(rule.species),))

    _change(rule, 1, _group("Deer", rule.species))

    # The answers already given to a retired species keep counting, so its group matters (D-241).
    assert world.rows('SELECT "group" FROM species') == [(str(_formed(world, "Deer")),)]


def test_the_rule_page_reads_each_group_whole_and_signs_it_again(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    genus = SpeciesId(uuid.uuid4())
    rule.add_species(genus, "Mazama")
    with world.own.transaction() as connection:
        connection.execute("UPDATE species SET rank = 'genus' WHERE id = ?", (str(genus),))

    rule.change(1, accepted_ranks=(_group("Deer", rule.species, genus, rank=TaxonRank.GENUS),))
    shown = world.service.get_consensus_rule(rule.coordinator).parameters
    rule.change(2, accepted_ranks=shown.accepted_ranks)

    deer = _formed(world, "Deer")
    assert {each.species_group: each for each in shown.accepted_ranks} == {
        rule.group: _group(GROUP_NAME, group=rule.group),
        deer: _group("Deer", rule.species, genus, group=deer, rank=TaxonRank.GENUS),
    }
    assert world.service.get_consensus_rule(rule.coordinator).parameters.accepted_ranks == (
        shown.accepted_ranks
    )


def test_a_species_that_left_the_list_shows_in_no_group_and_one_that_waits_keeps_its_place(
    tmp_path: Path,
) -> None:
    with (
        PartitionWorld.open(tmp_path / "hers") as world,
        PartitionWorld.open(tmp_path / "another") as other,
    ):
        scene = RuleScene.found(world)
        scene.known_in(other)
        tapir, _ = scene.species_value("Tapirus inventus")
        forming = _sign(scene, 1, _group("Mammals", scene.species, tapir))
        other.arrive(scene.founding)
        other.arrive_in_one_file(scene.species_record, scene.proposal_record)
        other.arrive(forming)

        # The tapir's value waits elsewhere, and a coordinator who signs what she sees keeps it.
        (shown,) = other.service.get_consensus_rule(scene.coordinator).parameters.accepted_ranks
        other.service.update_consensus_rule(
            scene.coordinator, RuleVersionNumber(2), bare_parameters(accepted_ranks=(shown,))
        )
        with other.own.transaction() as connection:
            connection.execute("DELETE FROM species WHERE id = ?", (str(scene.species),))
        (after,) = other.service.get_consensus_rule(scene.coordinator).parameters.accepted_ranks

        assert shown.species == {scene.species, tapir}
        assert after.species == {tapir}


def test_a_version_whose_groups_break_a_rule_over_those_in_force_changes_no_row(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    record = rule.sign(1, accepted_ranks=(_group(GROUP_NAME, rule.species, group=rule.group),))
    (given,) = groups_in(record)
    # Only another program gives a formed group another name.
    renamed = {**record.body, "accepted_ranks": [{**given, "name": "Deer"}]}
    before = _rows_of_the_rule(world)

    world.arrive(record.model_copy(update={"body": renamed}))

    assert _rows_of_the_rule(world) == before


def _cat(organisation: AnsweredFields, name: str) -> SpeciesId:
    species = SpeciesId(uuid.uuid4())
    organisation.rule.add_species(species, name)
    return species


def _two_cats(organisation: AnsweredFields) -> tuple[SpeciesId, SpeciesId]:
    return _cat(organisation, "Leopardus tigrinus"), _cat(organisation, "Leopardus wiedii")


def _small_cats(*cats: SpeciesId, group: SpeciesGroupId | None = None) -> AcceptedRank:
    # The genus Leopardus is enough for the cats of the group.
    return _group("Small cats", *cats, group=group, rank=TaxonRank.GENUS)


def _split_vote(
    organisation: AnsweredFields, held: HeldBatch, holders: list[PersonId], *cats: SpeciesId
) -> list[SequenceId]:
    # In each sequence of the batch, two people name the first cat and a third the second one.
    first, second = (FieldValueId(cat) for cat in cats)
    for sequence in held.offer.sequences:
        organisation.answered(holders[:2], sequence=sequence, value=first, batch=held)
        organisation.answered(holders[2:], sequence=sequence, value=second, batch=held)
    return list(held.offer.sequences)


def _free(world: PartitionWorld, sequence: SequenceId, end: MembershipEnd) -> None:
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch_membership SET held = 0, freed_because = ? WHERE sequence = ?",
            (end.value, str(sequence)),
        )


def test_the_preview_lists_the_sequences_that_the_signed_groups_complete_and_reopen(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    tigrinus, wiedii = _two_cats(organisation)
    holders = organisation.annotators(3)
    held = organisation.held_batch(2, holders)
    sequences = _split_vote(organisation, held, holders, tigrinus, wiedii)
    small_cats = bare_parameters(accepted_ranks=(_small_cats(tigrinus, wiedii),))

    completing = world.service.get_rule_preview(rule.coordinator, small_cats).effect
    world.service.update_consensus_rule(rule.coordinator, RuleVersionNumber(1), small_cats)
    world.arrive(rule.written())
    completed = [organisation.state(each) for each in sequences]
    # One sequence left the batch as complete, and a coordinator moved the other one out.
    _free(world, sequences[0], MembershipEnd.COMPLETE)
    _free(world, sequences[1], MembershipEnd.MOVED_OUT_BY_A_COORDINATOR)
    split = bare_parameters(
        accepted_ranks=(_small_cats(tigrinus, group=_formed(world, "Small cats")),)
    )
    reopening = world.service.get_rule_preview(rule.coordinator, split).effect
    world.service.update_consensus_rule(rule.coordinator, RuleVersionNumber(2), split)
    world.arrive(rule.written())

    # The three answers agree at the genus Leopardus, which is enough only while one group that
    # accepts the genus holds both species.
    code = BatchCode(held.code)
    assert {each.sequence for each in completing.becoming_final} == set(sequences)
    assert completing.sequences_done_changing == tuple(
        SequenceDoneChange(sequence=each, becomes_done=True, batch=code)
        for each in sorted(sequences, key=str)
    )
    assert completed == [FieldState.FINAL, FieldState.FINAL]
    assert reopening.sequences_done_changing == (
        SequenceDoneChange(sequence=sequences[0], becomes_done=False, batch=code),
    )
    assert {each.sequence for each in reopening.leaving_final} == set(sequences)
    assert [organisation.state(each) for each in sequences] == [FieldState.OPEN, FieldState.OPEN]


def test_the_preview_lists_a_sequence_that_the_accepted_rank_alone_completes(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    cats = _two_cats(organisation)
    holders = organisation.annotators(3)
    held = organisation.held_batch(1, holders)
    (sequence,) = _split_vote(organisation, held, holders, *cats)
    _change(rule, 1, _group("Small cats", *cats, rank=TaxonRank.SPECIES))

    at_the_genus = _small_cats(*cats, group=_formed(world, "Small cats"))
    effect = world.service.get_rule_preview(
        rule.coordinator, bare_parameters(accepted_ranks=(at_the_genus,))
    ).effect

    assert effect.sequences_done_changing == (
        SequenceDoneChange(sequence=sequence, becomes_done=True, batch=BatchCode(held.code)),
    )


def test_the_preview_spares_the_fields_without_a_row_of_a_sequence_that_is_final_as_blank(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    cats = _two_cats(organisation)
    holders = organisation.annotators(5)
    asked = (FieldRole.SPECIES, FieldRole.OBSERVATION_TYPE, FieldRole.BEHAVIOUR)
    held = organisation.held_batch(1, holders, asked)
    (sequence,) = _split_vote(organisation, held, holders, *cats)
    ((blank,),) = world.rows("SELECT id FROM field_value WHERE camtrap_term = 'blank'")
    organisation.answered(
        holders,
        sequence=sequence,
        value=FieldValueId(uuid.UUID(str(blank))),
        role=FieldRole.OBSERVATION_TYPE,
        batch=held,
    )
    small_cats = bare_parameters(accepted_ranks=(_small_cats(*cats),))

    completing = world.service.get_rule_preview(rule.coordinator, small_cats).effect
    world.service.update_consensus_rule(rule.coordinator, RuleVersionNumber(1), small_cats)
    world.arrive(rule.written())
    split = bare_parameters(
        accepted_ranks=(_small_cats(cats[0], group=_formed(world, "Small cats")),)
    )
    reopening = world.service.get_rule_preview(rule.coordinator, split).effect

    # Nobody answered the behaviour, and the Final blank spares it. The groups therefore decide
    # alone, through the species, whether the sequence is complete.
    done = [
        [each.becomes_done for each in effect.sequences_done_changing]
        for effect in (completing, reopening)
    ]
    assert done == [[True], [False]]


def _unanswered_animal(world: PartitionWorld, field: ObservationFieldId) -> TrackId:
    # An animal of another sequence, with the row of one field that nobody answered.
    sequence = SequenceId(uuid.uuid4())
    track = open_track(world, sequence)
    insert_row(world, sequence, field, track)
    return track


@pytest.mark.parametrize("unanswered", [0, 1], ids=["the first animal", "the second animal"])
def test_a_sequence_with_an_animal_that_nobody_answered_is_not_done(
    organisation: AnsweredFields, unanswered: int
) -> None:
    rule, world = organisation.rule, organisation.world
    cats = _two_cats(organisation)
    holders = organisation.annotators(3)
    held = organisation.held_batch(1, holders)
    # The unanswered animal's row stands before the answered one in the first case and after it in
    # the second, so neither the first row nor the last may stand for the field. The row joins the
    # sequence after the votes, since the scene finds a field's row by the sequence alone.
    before = _unanswered_animal(world, rule.field(FieldRole.SPECIES))
    (sequence,) = _split_vote(organisation, held, holders, *cats)
    after = _unanswered_animal(world, rule.field(FieldRole.SPECIES))
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET sequence = ? WHERE track = ?",
            (str(sequence), str((before, after)[unanswered])),
        )

    effect = world.service.get_rule_preview(
        rule.coordinator, bare_parameters(accepted_ranks=(_small_cats(*cats),))
    ).effect

    assert [each.sequence for each in effect.becoming_final] == [sequence]
    assert effect.sequences_done_changing == ()


def _row_of(world: PartitionWorld, sequence: SequenceId, field: ObservationFieldId) -> Record:
    # The record of a field of the sequence that a person's work on another computer wrote.
    return make_record(
        world.clock,
        record_type=domain.FieldOfASequence.record_type,
        version=1,
        author=PersonId(uuid.uuid4()),
        key=world.key,
        body={"sequence": str(sequence), "field": str(field), "track": None},
    )


def test_a_row_of_a_deleted_field_counts_in_the_preview_only_while_the_batch_asks_the_field(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    cats = _two_cats(organisation)
    holders = organisation.annotators(3)
    held = organisation.held_batch(1, holders, (FieldRole.SPECIES, FieldRole.BEHAVIOUR))
    (sequence,) = _split_vote(organisation, held, holders, *cats)
    (expert,) = organisation.experts(1)
    small_cats = bare_parameters(accepted_ranks=(_small_cats(*cats),))

    # The expert deletes the field, and the deletion waits on this computer. A record of the field
    # that another computer wrote then arrives, and PACHA keeps its row unanswered (D-370).
    world.service.delete_observation_field(expert, rule.field(FieldRole.BEHAVIOUR))
    world.arrive(_row_of(world, sequence, rule.field(FieldRole.BEHAVIOUR)))
    waiting = world.service.get_rule_preview(rule.coordinator, small_cats).effect
    land_waiting(world)
    arrived = world.service.get_rule_preview(rule.coordinator, small_cats).effect

    # A batch stops asking a field once the field's deletion arrives (D-904).
    assert waiting.sequences_done_changing == ()
    assert arrived.sequences_done_changing == (
        SequenceDoneChange(sequence=sequence, becomes_done=True, batch=BatchCode(held.code)),
    )
    assert len(world.rows("SELECT 1 FROM field_of_a_sequence")) == 2


def test_a_sequence_whose_batch_asks_a_field_that_has_not_arrived_is_not_done(
    tmp_path: Path,
) -> None:
    with (
        PartitionWorld.open(tmp_path / "hers") as hers,
        PartitionWorld.open(tmp_path / "late") as late,
    ):
        scene = RuleScene.found(hers)
        scene.known_in(late)
        hers.service.create_observation_field(scene.coordinator, draft("Collar"))
        creation = hers.outbox.appended[-1]
        collar = ObservationFieldId(uuid.UUID(str(creation[0].identifier)))
        hers.arrive_in_one_file(*creation)
        people = Scene(hers)
        offer = people.annotation_batch(
            sequences=1, founded=(scene.field(FieldRole.SPECIES), collar)
        )
        (sequence,) = offer.sequences
        batch = [each for each in people.written() if each not in creation]
        late.arrive(scene.founding, *batch, _row_of(late, sequence, collar))

        # The late computer holds the batch, the answers and the row, and no field «Collar» yet.
        organisation = AnsweredFields(replace(scene, world=late), Scene(late))
        first, second = _two_cats(organisation)
        organisation.answered(2, sequence=sequence, value=FieldValueId(first))
        organisation.answered(1, sequence=sequence, value=FieldValueId(second))
        effect = late.service.get_rule_preview(
            scene.coordinator, bare_parameters(accepted_ranks=(_small_cats(first, second),))
        ).effect

        assert late.rows("SELECT 1 FROM observation_field WHERE id = ?", str(collar)) == []
        assert (str(collar),) in late.rows(
            "SELECT observation_field FROM annotation_batch_asked_fields"
        )
        assert [each.sequence for each in effect.becoming_final] == [sequence]
        assert effect.sequences_done_changing == ()


def test_the_preview_lists_no_sequence_that_the_other_values_alone_reopen(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    holders = organisation.annotators(3)
    held = organisation.held_batch(1, holders)
    organisation.answered(holders, sequence=held.offer.sequences[0], batch=held)

    raised = world.service.get_rule_preview(
        rule.coordinator,
        bare_parameters(minimum_agreeing_people=4, accepted_ranks=(_group("Deer", rule.species),)),
    ).effect

    assert [each.sequence for each in raised.leaving_final] == list(held.offer.sequences)
    assert raised.sequences_done_changing == ()


def test_a_sequence_with_an_unanswered_field_of_its_batch_is_not_done(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    tigrinus, wiedii = _two_cats(organisation)
    holders = organisation.annotators(3)
    held = organisation.held_batch(1, holders, (FieldRole.SPECIES, FieldRole.SEX))
    _split_vote(organisation, held, holders, tigrinus, wiedii)

    effect = world.service.get_rule_preview(
        rule.coordinator,
        bare_parameters(accepted_ranks=(_small_cats(tigrinus, wiedii),)),
    ).effect

    assert [each.sequence for each in effect.becoming_final] == list(held.offer.sequences)
    assert effect.sequences_done_changing == ()


def test_a_new_group_counts_its_answers_as_those_of_a_species_without_a_group(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    people = organisation.annotators(2)
    _change(rule, 1, _group("Mammals", rule.species))
    world.arrive(_learned(organisation, _formed(world, "Mammals"), dict.fromkeys(people, 0.9)))
    sequence = organisation.answered(people)
    parameters = bare_parameters(
        minimum_agreeing_people=2, accepted_ranks=(_group("Deer", rule.species),)
    )

    (leaving,) = world.service.get_rule_preview(rule.coordinator, parameters).effect.leaving_final
    _change(rule, 2, *parameters.accepted_ranks)

    # No calibration has learned a figure on the new group, so each answer counts at 0.80 (D-695).
    assert (leaving.sequence, round(leaving.sureness, 3)) == (sequence, round(16 / 17, 3))
    assert math.isclose(leaving.asked, 0.95)
    assert _lead(organisation, sequence) == (2.77, FieldState.OPEN.value)


def test_the_preview_and_the_warning_count_at_the_figures_of_the_group_that_takes_a_species(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    iker, nadia = organisation.annotators(2)
    _change(rule, 1, _group("Mammals"))
    mammals = _formed(world, "Mammals")
    world.arrive(_learned(organisation, mammals, {iker: 0.84, nadia: 0.90}))
    sequence = organisation.answered((iker, nadia))
    empty, filled = (
        bare_parameters(minimum_agreeing_people=2, accepted_ranks=(item,))
        for item in (
            _group("Mammals", group=mammals),
            _group("Mammals", rule.species, group=mammals),
        )
    )

    (becoming,) = world.service.get_rule_preview(rule.coordinator, filled).effect.becoming_final
    warnings = [
        world.service.get_rule_feasibility_warning(rule.coordinator, parameters)
        for parameters in (empty, filled)
    ]

    # A starting reliability of 0.80 needs three annotators, and two are active, so both warn.
    # The 3.86 points of the learned figures leave no field waiting for an expert.
    assert (becoming.sequence, round(becoming.sureness, 3)) == (sequence, 0.979)
    assert [each and each.fields_waiting_for_expert for each in warnings] == [1, 0]


def test_the_preview_lists_no_sequence_that_stays_open_because_of_a_changed_group(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    people = organisation.annotators(2)
    held = organisation.held_batch(1, people, (FieldRole.SPECIES, FieldRole.SEX))
    (sequence,) = held.offer.sequences
    _change(rule, 1, _group("Unsure"))
    unsure = _formed(world, "Unsure")
    world.arrive(_learned(organisation, unsure, dict.fromkeys(people, 0.6)))
    organisation.answered(people, sequence=sequence, batch=held)
    organisation.answered(
        people, sequence=sequence, batch=held, role=FieldRole.SEX, value=FieldValueId(uuid.uuid4())
    )
    easier, moving = (
        bare_parameters(
            minimum_agreeing_people=2,
            ordinary_target=0.9,
            detector_blank_weight=1.0,
            accepted_ranks=(item,),
        )
        for item in (
            _group("Unsure", group=unsure),
            _group("Unsure", rule.species, group=unsure),
        )
    )

    changed, moved = (
        world.service.get_rule_preview(rule.coordinator, parameters).effect
        for parameters in (easier, moving)
    )

    # The easier target ends both fields, while the move to the unsure group leaves the species
    # open, and the sex counts as Final only while its species is Final (D-865). The sequence is
    # not done now, so nothing about it changes.
    assert (len(changed.becoming_final), len(moved.becoming_final)) == (2, 0)
    assert moved.sequences_done_changing == ()


@pytest.mark.parametrize(
    "unlisted",
    [
        "UPDATE batch SET state = 'Cancelled'",
        "UPDATE batch_membership SET arrived = 0",
        "UPDATE annotation_batch SET arrived = 0",
    ],
    ids=["a cancelled batch", "a membership that waits", "a batch that waits"],
)
def test_the_preview_names_only_an_open_batch_whose_records_arrived(
    organisation: AnsweredFields, unlisted: str
) -> None:
    rule, world = organisation.rule, organisation.world
    tigrinus, wiedii = _two_cats(organisation)
    holders = organisation.annotators(3)
    held = organisation.held_batch(1, holders)
    _split_vote(organisation, held, holders, tigrinus, wiedii)
    small_cats = bare_parameters(accepted_ranks=(_small_cats(tigrinus, wiedii),))
    listed = world.service.get_rule_preview(rule.coordinator, small_cats).effect
    with world.own.transaction() as connection:
        connection.execute(unlisted)

    effect = world.service.get_rule_preview(rule.coordinator, small_cats).effect

    assert len(listed.sequences_done_changing) == 1
    assert len(effect.becoming_final) == 1
    assert effect.sequences_done_changing == ()
