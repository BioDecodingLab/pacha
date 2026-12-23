"""The ranks of a species field in Annotation's file: what the vote reads and what it keeps.

Two annotators answer Leopardus tigrinus and a third answers Leopardus wiedii. The three agree
on the genus with 4.16 points, and the species that leads is 1.39 points ahead, so the genus is
Final and the species is not (D-293, D-702). No act fills the species groups yet, so each test
puts its species in a group by hand.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import AcceptedRank
from pacha.shared_kernel.enumerations import FieldState, ReviewReason, TaxonRank
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    RecordId,
    SequenceId,
    SpeciesId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.consensus import land_waiting
from tests.support.rule_contract import bare_parameters
from tests.support.rule_fields import AnsweredFields
from tests.support.value_tables import species_row, species_table


@pytest.fixture
def organisation(tmp_path: Path) -> Iterator[AnsweredFields]:
    """Found an organisation with version 1 in force in a file of the test's own."""
    with PartitionWorld.open(tmp_path) as world:
        yield AnsweredFields.found(world)


def _small_cat(
    organisation: AnsweredFields, name: str, rank: TaxonRank = TaxonRank.SPECIES
) -> FieldValueId:
    # A value of the species list in the scene's species group.
    species = SpeciesId(uuid.uuid4())
    organisation.rule.add_species(species, name)
    with organisation.world.own.transaction() as connection:
        connection.execute(
            'UPDATE species SET rank = ?, "group" = ? WHERE id = ?',
            (rank.value, str(organisation.rule.group), str(species)),
        )
    return FieldValueId(species)


def _two_cats(organisation: AnsweredFields) -> SequenceId:
    names = ("Leopardus tigrinus", "Leopardus wiedii")
    return _answer_cats(organisation, [str(_small_cat(organisation, name)) for name in names])


def _import_cats(organisation: AnsweredFields, *names: str, family: str = "") -> list[str]:
    # A table's import writes the records of its species and of their family (D-768).
    rule = organisation.rule
    organisation.world.service.add_field_values(
        rule.coordinator,
        rule.field(FieldRole.SPECIES),
        species_table(*(species_row(f"Gato {name}", name, family=family) for name in names)),
    )
    listed = {
        name: str(value)
        for name, value in organisation.world.rows("SELECT scientific_name, id FROM species")
    }
    return [listed[name] for name in names]


def _value_of(record: Record) -> object:
    return record.body.get("value")


def _land_rival_first(organisation: AnsweredFields, value: str) -> str:
    # Another computer added the same name too, and its record arrives first (UC-43 E1.1, D-370).
    world = organisation.world
    (own,) = (each for act in world.outbox.appended for each in act if _value_of(each) == value)
    rival = str(uuid.UUID(int=2**128 - 1))
    world.arrive(
        own.model_copy(
            update={
                "identifier": RecordId(uuid.UUID(int=own.identifier.int ^ 1)),
                "body": {**own.body, "value": rival},
            }
        )
    )
    land_waiting(world)
    return rival


def _answer_cats(organisation: AnsweredFields, cats: list[str]) -> SequenceId:
    # Two annotators answer the first cat and a third answers the second.
    first, second = (FieldValueId(uuid.UUID(cat)) for cat in cats)
    return organisation.answered(1, sequence=organisation.answered(2, value=first), value=second)


def _final_ranks(organisation: AnsweredFields, sequence: SequenceId) -> list[tuple[object, ...]]:
    return organisation.world.rows(
        "SELECT rank, taxon, field_value FROM field_of_a_sequence_final_ranks"
        " WHERE field_of_a_sequence = ?",
        str(organisation.row(sequence)),
    )


def _disagreements(organisation: AnsweredFields, sequence: SequenceId) -> list[tuple[object, ...]]:
    # The random check may draw the same field once it is Final (D-1085), so its entry stays out.
    return organisation.world.rows(
        "SELECT waiting FROM review_queue_entry WHERE field_of_a_sequence = ? AND reason = ?",
        str(organisation.row(sequence)),
        ReviewReason.ANSWERS_DISAGREE.value,
    )


def _final_values(organisation: AnsweredFields, sequence: SequenceId) -> list[tuple[object, ...]]:
    return organisation.world.rows(
        "SELECT field_value FROM field_of_a_sequence_final_values WHERE field_of_a_sequence = ?",
        str(organisation.row(sequence)),
    )


def test_an_open_species_field_keeps_the_genus_that_is_final(organisation: AnsweredFields) -> None:
    genus = _small_cat(organisation, "Leopardus", TaxonRank.GENUS)

    sequence = _two_cats(organisation)

    assert organisation.state(sequence) is FieldState.OPEN
    assert _final_ranks(organisation, sequence) == [("genus", "genus leopardus", str(genus))]
    assert _final_values(organisation, sequence) == []


def test_a_species_open_under_a_final_genus_waits_in_the_review_queue(
    organisation: AnsweredFields,
) -> None:
    sequence = _two_cats(organisation)
    rule = organisation.rule
    accepted = (AcceptedRank(species_group=rule.group, rank=TaxonRank.GENUS),)

    rule.change(1, accepted_ranks=())
    waiting = _disagreements(organisation, sequence)
    rule.change(2, accepted_ranks=accepted)

    # The three annotators name two species, so the species waits until the genus is enough.
    assert waiting == [(1,)]
    assert _disagreements(organisation, sequence) == [(0,)]


def test_a_rank_that_is_final_no_more_leaves_the_file(organisation: AnsweredFields) -> None:
    sequence = _two_cats(organisation)
    assert len(_final_ranks(organisation, sequence)) == 1

    organisation.answered(1, sequence=sequence, value=_small_cat(organisation, "Puma concolor"))

    # Three against one lead by 2.77 points at the genus, below 2.94.
    assert _final_ranks(organisation, sequence) == []


def test_a_field_that_takes_several_species_keeps_no_rank(organisation: AnsweredFields) -> None:
    with organisation.world.own.transaction() as connection:
        connection.execute("UPDATE observation_field SET several_values = 1 WHERE kind = 'species'")

    sequence = _two_cats(organisation)

    # Each species is voted on alone, present or absent, so no rank holds the vote (D-688).
    assert _final_ranks(organisation, sequence) == []


def test_a_version_that_accepts_the_genus_makes_the_field_final_from_its_arrival(
    organisation: AnsweredFields,
) -> None:
    genus = _small_cat(organisation, "Leopardus", TaxonRank.GENUS)
    sequence = _two_cats(organisation)
    rule = organisation.rule
    accepted = (AcceptedRank(species_group=rule.group, rank=TaxonRank.GENUS),)

    preview = organisation.world.service.get_rule_preview(
        rule.coordinator, bare_parameters(accepted_ranks=accepted)
    )
    before = organisation.state(sequence)
    organisation.world.arrive(rule.sign(accepted_ranks=accepted))

    assert [each.sequence for each in preview.effect.becoming_final] == [sequence]
    assert (before, organisation.state(sequence)) == (FieldState.OPEN, FieldState.FINAL)
    assert _final_values(organisation, sequence) == [(str(genus),)]


@pytest.mark.parametrize(
    ("given", "leaves", "after"),
    [(None, False, FieldState.FINAL), (TaxonRank.SPECIES, True, FieldState.OPEN)],
    ids=["she leaves the group out", "she asks its species"],
)
def test_the_preview_lists_the_fields_that_the_signed_version_takes_out_of_final(
    organisation: AnsweredFields, given: TaxonRank | None, *, leaves: bool, after: FieldState
) -> None:
    rule = organisation.rule
    rule.change(1, accepted_ranks=(AcceptedRank(species_group=rule.group, rank=TaxonRank.GENUS),))
    sequence = _two_cats(organisation)
    ranks = () if given is None else (AcceptedRank(species_group=rule.group, rank=given),)

    preview = organisation.world.service.get_rule_preview(
        rule.coordinator, rule.parameters(accepted_ranks=ranks)
    )
    before = organisation.state(sequence)
    rule.change(2, accepted_ranks=ranks)

    # A version keeps the accepted rank of each group that it leaves out, so the genus stays
    # enough for the group unless she gives another rank.
    assert before is FieldState.FINAL
    assert [each.sequence for each in preview.effect.leaving_final] == [sequence] * leaves
    assert organisation.state(sequence) is after


def test_a_genus_that_joins_the_list_later_names_the_fields_final_at_it(
    organisation: AnsweredFields,
) -> None:
    cats = _import_cats(organisation, "Leopardus tigrinus", "Leopardus wiedii")
    land_waiting(organisation.world)
    sequence = _answer_cats(organisation, cats)

    unnamed = _final_ranks(organisation, sequence)
    (genus,) = _import_cats(organisation, "Leopardus")
    waiting = _final_ranks(organisation, sequence)
    land_waiting(organisation.world)

    assert unnamed == [("genus", "genus leopardus", None)]
    # Her own computer shows the genus while its record waits, and every other from its arrival.
    assert waiting == [("genus", "genus leopardus", genus)]
    assert _final_ranks(organisation, sequence) == waiting


def test_a_genus_that_loses_its_name_to_a_rival_names_no_field(
    organisation: AnsweredFields,
) -> None:
    cats = _import_cats(organisation, "Leopardus tigrinus", "Leopardus wiedii")
    land_waiting(organisation.world)
    (genus,) = _import_cats(organisation, "Leopardus")
    sequence = _answer_cats(organisation, cats)
    own = _final_ranks(organisation, sequence)

    rival = _land_rival_first(organisation, genus)

    assert own == [("genus", "genus leopardus", genus)]
    assert _final_ranks(organisation, sequence) == [("genus", "genus leopardus", rival)]


def test_answers_with_a_species_that_loses_its_name_support_its_genus_no_more(
    organisation: AnsweredFields,
) -> None:
    (wiedii,) = _import_cats(organisation, "Leopardus wiedii")
    land_waiting(organisation.world)
    (tigrinus,) = _import_cats(organisation, "Leopardus tigrinus")
    sequence = _answer_cats(organisation, [tigrinus, wiedii])
    own = _final_ranks(organisation, sequence)

    _land_rival_first(organisation, tigrinus)

    # The answers name a value that the list no longer holds, as on every other computer (QA-4).
    assert (own, _final_ranks(organisation, sequence)) == (
        [("genus", "genus leopardus", None)],
        [],
    )


def test_a_deleted_genus_no_longer_names_the_fields_final_at_it(
    organisation: AnsweredFields,
) -> None:
    rule, world = organisation.rule, organisation.world
    *cats, genus = _import_cats(organisation, "Leopardus tigrinus", "Leopardus wiedii", "Leopardus")
    land_waiting(world)
    sequence = _answer_cats(organisation, cats)
    named = _final_ranks(organisation, sequence)

    world.service.delete_field_value(
        rule.coordinator, rule.field(FieldRole.SPECIES), FieldValueId(uuid.UUID(genus))
    )
    land_waiting(world)

    assert named == [("genus", "genus leopardus", genus)]
    assert _final_ranks(organisation, sequence) == [("genus", "genus leopardus", None)]


def test_a_deleted_species_leaves_no_row_of_its_groups(organisation: AnsweredFields) -> None:
    rule, world = organisation.rule, organisation.world
    (cat,) = _import_cats(organisation, "Leopardus tigrinus", family="Felidae")
    land_waiting(world)
    joined = world.rows("SELECT species, rank FROM species_taxonomic_group")

    world.service.delete_field_value(
        rule.coordinator, rule.field(FieldRole.SPECIES), FieldValueId(uuid.UUID(cat))
    )
    land_waiting(world)

    assert joined == [(cat, "family")]
    assert world.rows("SELECT species FROM species_taxonomic_group") == []


def test_two_groups_that_two_computers_gave_one_name_are_one_family(
    organisation: AnsweredFields,
) -> None:
    cats = [str(_small_cat(organisation, name)) for name in ("Leopardus tigrinus", "Puma concolor")]
    with organisation.world.own.transaction() as connection:
        for cat, name in zip(cats, ("Felidae", "felidae"), strict=True):
            group = str(uuid.uuid4())
            connection.execute(
                "INSERT INTO taxonomic_group (id, name, rank, organisation) VALUES (?, ?, ?, ?)",
                (group, name, "family", str(organisation.world.people.organisation)),
            )
            connection.execute(
                "INSERT INTO species_taxonomic_group VALUES (?, 'family', ?)", (cat, group)
            )

    sequence = _answer_cats(organisation, cats)

    assert _final_ranks(organisation, sequence) == [("family", "family felidae", None)]


def test_a_family_that_arrives_after_its_species_gives_the_rank_its_name(
    organisation: AnsweredFields,
) -> None:
    world = organisation.world
    cats = _import_cats(organisation, "Leopardus tigrinus", "Puma concolor", family="Felidae")
    ((family,),) = world.rows("SELECT id FROM taxonomic_group")
    # The records of one act arrive in any order (D-1091), so another computer may hold the two
    # species and lack their family. Here only the species arrive before the answers do.
    world.arrive(
        *(each for act in world.outbox.appended for each in act if _value_of(each) in cats)
    )
    with world.own.transaction() as connection:
        connection.execute("DELETE FROM taxonomic_group")
    sequence = _answer_cats(organisation, cats)
    unnamed = _final_ranks(organisation, sequence)

    land_waiting(world)

    assert unnamed == [("family", f"family {family}", None)]
    assert _final_ranks(organisation, sequence) == [("family", "family felidae", None)]


def test_answers_that_arrive_before_their_species_count_at_its_ranks_once_it_arrives(
    organisation: AnsweredFields,
) -> None:
    world = organisation.world
    cats = _import_cats(organisation, "Leopardus tigrinus", "Leopardus wiedii", family="Felidae")
    late = cats[0]
    # Records arrive in any order (D-1091), so another computer may judge the answers while it
    # lacks one of the species. Here everything but that species' record arrives before them.
    world.arrive(
        *(each for act in world.outbox.appended for each in act if _value_of(each) != late)
    )
    with world.own.transaction() as connection:
        connection.execute("DELETE FROM species_taxonomic_group WHERE species = ?", (late,))
        connection.execute("DELETE FROM species WHERE id = ?", (late,))
        connection.execute("DELETE FROM field_value WHERE id = ?", (late,))
    sequence = _answer_cats(organisation, cats)
    before = _final_ranks(organisation, sequence)

    land_waiting(world)

    assert before == []
    assert set(_final_ranks(organisation, sequence)) == {
        ("genus", "genus leopardus", None),
        ("family", "family felidae", None),
    }


def test_a_species_record_without_the_groups_of_each_rank_joins_none(
    organisation: AnsweredFields,
) -> None:
    world = organisation.world
    (cat,) = _import_cats(organisation, "Leopardus tigrinus", family="Felidae")
    (record,) = (each for act in world.outbox.appended for each in act if _value_of(each) == cat)
    body = {key: value for key, value in record.body.items() if key != "taxonomic_groups"}

    # Its author's computer kept the family while the record waited, and another one keeps nothing.
    with world.own.transaction() as connection:
        connection.execute("DELETE FROM species_taxonomic_group")

    # A record keeps the shape of the version of PACHA that wrote it (D-1093).
    world.arrive(record.model_copy(update={"body": body}))

    assert world.rows("SELECT * FROM species_taxonomic_group WHERE species = ?", cat) == []


def test_a_genus_opens_the_finer_rank_until_a_version_accepts_the_genus(
    organisation: AnsweredFields,
) -> None:
    rule = organisation.rule
    genus = _small_cat(organisation, "Leopardus", TaxonRank.GENUS)
    row = organisation.row(organisation.answered(1, value=genus))
    waiting = FieldStates(organisation.world.own.connection).reading(row)
    flags = organisation.world.rows("SELECT flagged FROM answer")
    organisation.world.arrive(
        rule.sign(accepted_ranks=(AcceptedRank(species_group=rule.group, rank=TaxonRank.GENUS),))
    )
    accepted = FieldStates(organisation.world.own.connection).reading(row)

    assert waiting is not None
    assert accepted is not None
    spells = [each.judgement.history.flag for each in (waiting, accepted)]
    assert [spell is not None and spell.holds for spell in spells] == [True, False]
    assert (len(waiting.left_open), len(accepted.left_open)) == (1, 0)
    # The annotator flagged nothing, so her answer keeps no flag of hers (UC-02 V3).
    assert flags == [(0,)]
