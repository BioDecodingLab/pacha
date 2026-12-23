"""The commands add_field_values and mark_values_shown_first through the service and the real file.

Each test gives a table or a mark as an expert or a coordinator and reads back the rows that the
module's subscriber derived from the records (D-1056). Each refusal checks that nothing was
written. The figures are those of UC-43 V2: a table of 44 rows, two of which name species that the
field holds already, adds 42 and names the two that it refused. The names are invented (D-1082).
"""

import uuid
from pathlib import Path

import pytest

from pacha.annotation.domain import ObservationField, ValueImport
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import Refusal
from pacha.shared_kernel.dtos import ValueTable
from pacha.shared_kernel.enumerations import TaxonRank
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.field_update_contract import change
from tests.support.fields import COORDINATOR, EXPERT, FieldScene
from tests.support.value_tables import (
    list_table,
    numbered_species,
    species_row,
    species_table,
    table,
)

_SPECIES = "Especie"
_BEHAVIOUR = "Qué hace"


def _add(
    scene: FieldScene, field: str, given: ValueTable, *, member: PersonId = EXPERT
) -> list[Record]:
    # The records of the act, in the order that the service wrote them; none when it wrote no act.
    before = len(scene.world.outbox.appended)
    scene.world.service.add_field_values(member, scene.field_named(field), given)
    return scene.acts_from(before)


def _read(scene: FieldScene, field: str) -> ObservationField:
    found = FieldReads(scene.world.own.connection).find(scene.field_named(field))
    assert found is not None
    return found


def _names(scene: FieldScene, field: str) -> list[str]:
    return [each.name.original for each in _read(scene, field).values]


def _last_import(scene: FieldScene, field: str, member: PersonId = EXPERT) -> ValueImport:
    # get_value_import_result gives names and categories, while these tests compare the
    # identifiers that the command kept, so they read the private query behind it (UC-43 V2.2).
    service = scene.world.service
    return service._find_last_import(member, scene.field_named(field))  # noqa: SLF001  # pylint: disable=protected-access  # The kept identifiers.


# The figures of UC-43 V2.


def test_a_table_of_44_rows_with_two_species_that_the_field_holds_adds_42_and_names_the_two(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(
                species_row("Oso andino", "Tremarctos ornatus"),
                species_row("Puma", "Puma concolor"),
            ),
        )
        rows = [
            species_row("oso andino", "Otro oso"),
            *numbered_species(21),
            species_row("Cougar", "puma CONCOLOR"),
            *numbered_species(21, first=22),
        ]
        assert len(rows) == 44

        written = _add(scene, _SPECIES, species_table(*rows))

        assert [each.type for each in written].count("Species") == 42
        assert len(_names(scene, _SPECIES)) == 2 + 42
        done = _last_import(scene, _SPECIES)
        assert done.refused_names == {"oso andino", "Cougar"}
        assert len(done.added_values) == 42


# What the command writes.


def test_the_values_of_a_table_take_the_places_after_those_the_field_holds_in_the_order_of_its_rows(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        before = _read(scene, _BEHAVIOUR)

        written = _add(
            scene, _BEHAVIOUR, list_table(("Se revuelca", "", "", ""), ("Se baña", "", "", ""))
        )

        added = _read(scene, _BEHAVIOUR).values[len(before.values) :]
        assert [each.type for each in written] == ["FieldValue", "FieldValue"]
        assert [(each.name.original, each.position) for each in added] == [
            ("Se revuelca", len(before.values)),
            ("Se baña", len(before.values) + 1),
        ]


def test_a_species_with_no_family_joins_its_order_and_with_neither_its_class(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(
                species_row(
                    "Zorro", "Lycalopex culpaeus", taxon_class="Mammalia", order="Carnivora"
                ),
                species_row("Cóndor", "Vultur gryphus", taxon_class="Aves"),
            ),
        )

        rows = scene.world.rows(
            "SELECT g.name, g.rank FROM species s JOIN field_value v ON v.id = s.id"
            " JOIN taxonomic_group g ON g.id = s.taxonomic_group ORDER BY v.position"
        )
        assert rows == [("Carnivora", "order"), ("Aves", "class")]


def test_a_class_an_order_and_a_family_that_the_list_lacks_become_one_group_each(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        written = _add(
            scene,
            _SPECIES,
            species_table(
                species_row(
                    "Zorro",
                    "Lycalopex culpaeus",
                    taxon_class="Mammalia",
                    order="Carnivora",
                    family="Canidae",
                ),
                species_row(
                    "Puma",
                    "Puma concolor",
                    taxon_class="mammalia",
                    order="Carnivora",
                    family="Felidae",
                ),
            ),
        )

        groups = scene.world.rows("SELECT name, rank FROM taxonomic_group ORDER BY name")
        assert groups == [
            ("Canidae", "family"),
            ("Carnivora", "order"),
            ("Felidae", "family"),
            ("Mammalia", "class"),
        ]
        assert [each.type for each in written[:4]] == ["TaxonomicGroup"] * 4


def test_a_species_joins_the_group_of_every_rank_that_its_row_names(tmp_path: Path) -> None:
    # Its answers count at each of these ranks, so the vote reads them all (D-293, A196).
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(
                species_row(
                    "Zorro",
                    "Lycalopex culpaeus",
                    taxon_class="Mammalia",
                    order="Carnivora",
                    family="Canidae",
                ),
                species_row("Cóndor", "Vultur gryphus", taxon_class="Aves"),
            ),
        )

        rows = scene.world.rows(
            "SELECT s.scientific_name, t.rank, g.name FROM species_taxonomic_group t"
            " JOIN species s ON s.id = t.species JOIN taxonomic_group g ON g.id = t.taxonomic_group"
            " ORDER BY s.scientific_name, g.name"
        )
        assert rows == [
            ("Lycalopex culpaeus", "family", "Canidae"),
            ("Lycalopex culpaeus", "order", "Carnivora"),
            ("Lycalopex culpaeus", "class", "Mammalia"),
            ("Vultur gryphus", "class", "Aves"),
        ]


def test_a_row_that_names_its_own_family_adds_a_value_of_the_rank_family(tmp_path: Path) -> None:
    # Read as a genus, Felidae would vote against every genus of its own family (D-293).
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(
                species_row("Felino", "Felidae", family="Felidae"),
                species_row("Tigrillo", "Leopardus", family="Felidae"),
            ),
        )

        rows = scene.world.rows("SELECT scientific_name, rank FROM species ORDER BY rank")
        assert rows == [("Felidae", "family"), ("Leopardus", "genus")]


def test_a_group_that_the_list_holds_is_not_written_again_and_the_new_species_joins_it(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(species_row("Zorro", "Lycalopex culpaeus", family="Canidae")),
        )
        group = scene.world.rows("SELECT id FROM taxonomic_group")

        written = _add(
            scene,
            _SPECIES,
            species_table(species_row("Lobo", "Chrysocyon brachyurus", family="canidae")),
        )

        assert [each.type for each in written] == ["Species"]
        assert scene.world.rows("SELECT id FROM taxonomic_group") == group
        assert scene.world.rows("SELECT taxonomic_group FROM species ORDER BY id") == [group[0]] * 2


def test_a_class_and_an_order_that_the_list_holds_are_not_written_again(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(
                species_row(
                    "Zorro",
                    "Lycalopex culpaeus",
                    taxon_class="Mammalia",
                    order="Carnivora",
                    family="Canidae",
                )
            ),
        )

        written = _add(
            scene,
            _SPECIES,
            species_table(
                species_row(
                    "Puma",
                    "Puma concolor",
                    taxon_class="mammalia",
                    order="carnivora",
                    family="Felidae",
                )
            ),
        )

        assert [each.type for each in written] == ["TaxonomicGroup", "Species"]
        assert scene.world.rows("SELECT COUNT(*) FROM taxonomic_group") == [(4,)]


def test_a_table_of_a_group_that_two_ranks_name_alike_writes_each_rank_once(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(
                species_row("Zorro", "Lycalopex culpaeus", order="Canidae", family="Canidae")
            ),
        )

        assert scene.world.rows("SELECT name, rank FROM taxonomic_group ORDER BY rank") == [
            ("Canidae", "family"),
            ("Canidae", "order"),
        ]


def test_each_category_that_a_row_gives_becomes_a_proposal_that_waits_for_a_coordinator(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        written = _add(
            scene,
            _SPECIES,
            species_table(
                species_row("Zorro", "Lycalopex culpaeus", iucn="Vulnerable", national="EN"),
                species_row("Puma", "Puma concolor", iucn="LC"),
                species_row("Tapir", "Tapirus pinchaque"),
            ),
            member=COORDINATOR,
        )

        rows = scene.world.rows(
            "SELECT state, rejection_reason, accepted_in FROM threat_category_proposal"
        )
        assert rows == [("Pending", None, None)] * 3
        assert [each.type for each in written].count("ThreatCategoryProposal") == 3
        assert len(_last_import(scene, _SPECIES, COORDINATOR).proposals) == 3


def test_a_species_that_she_deleted_takes_its_proposal_with_it_and_leaves_the_others(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(
                species_row("Zorro", "Lycalopex culpaeus", iucn="VU"),
                species_row("Puma", "Puma concolor", iucn="LC"),
            ),
        )
        values = _read(scene, _SPECIES).values
        fox = next(each.id for each in values if each.name.original == "Zorro")
        scene.world.service.delete_field_value(EXPERT, scene.field_named(_SPECIES), fox)

        # The rows follow a deletion only once it arrives (UC-43 Delete).
        scene.world.arrive(*scene.acts_from())

        assert scene.world.rows(
            "SELECT s.scientific_name FROM threat_category_proposal p JOIN species s"
            " ON s.id = p.species"
        ) == [("Puma concolor",)]
        assert len(scene.world.rows("SELECT id FROM threat_category_proposal")) == 1


def test_the_sensitive_list_stays_as_it_was_whatever_category_the_table_gives(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(species_row("Tapir", "Tapirus pinchaque", iucn="Critically Endangered")),
        )

        assert scene.world.rows("SELECT sensitive FROM species") == [(0,)]


def test_the_records_of_a_table_come_as_groups_then_values_then_proposals(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        written = _add(
            scene,
            _SPECIES,
            species_table(
                species_row("Zorro", "Lycalopex culpaeus", family="Canidae", iucn="VU"),
                species_row("Puma", "Puma concolor", family="Felidae", iucn="LC"),
            ),
        )

        assert [each.type for each in written] == [
            "TaxonomicGroup",
            "TaxonomicGroup",
            "Species",
            "Species",
            "ThreatCategoryProposal",
            "ThreatCategoryProposal",
        ]


# What the command refuses.


@pytest.mark.parametrize("field", ["Cuántos", "Tipo de observación"])
def test_a_field_that_takes_no_table_is_refused_and_nothing_is_written(
    tmp_path: Path, field: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        with pytest.raises(InvalidInputError):
            _add(scene, field, list_table(("Algo", "", "", "")))

        assert not scene.world.outbox.appended


def test_a_table_whose_every_row_is_refused_writes_no_act_and_tells_a_name_in_use_from_a_gap(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(scene, _SPECIES, species_table(species_row("Puma", "Puma concolor")))
        acts = len(scene.world.outbox.appended)

        written = _add(
            scene, _SPECIES, species_table(species_row("PUMA", "Otro"), species_row("Gato", ""))
        )

        assert written == []
        assert len(scene.world.outbox.appended) == acts
        done = _last_import(scene, _SPECIES)
        # «Gato» lacks its scientific name, so the screen must not tell her that the name is in
        # use (UC-43 V2.2, E1.2).
        assert (done.added_values, done.refused_names) == (frozenset(), frozenset({"PUMA"}))
        assert [(each.name, each.why) for each in done.incomplete_rows] == [
            ("Gato", Refusal.NO_SCIENTIFIC_NAME)
        ]


def test_a_name_that_another_field_holds_refuses_the_row_but_the_field_may_hold_its_own_name(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(
            scene,
            _SPECIES,
            species_table(
                species_row("sexo", "Genus sexo"), species_row("Especie", "Genus especie")
            ),
        )

        done = _last_import(scene, _SPECIES)
        # «Sexo» is another field, so the row is refused; «Especie» is the field that takes the
        # table, which holds its own name without clashing (UC-43 E1).
        assert done.refused_names == {"sexo"}
        assert _names(scene, _SPECIES) == ["Especie"]


def test_a_field_that_she_deleted_holds_no_name_against_the_rows_of_a_table(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        scene.world.service.delete_observation_field(EXPERT, sex)

        _add(scene, _SPECIES, species_table(species_row("sexo", "Genus sexo")))

        assert _last_import(scene, _SPECIES).refused_names == frozenset()
        assert _names(scene, _SPECIES) == ["sexo"]


def test_a_value_that_the_field_retired_still_holds_its_name(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.field_named(_BEHAVIOUR)
        walks = next(
            each.id for each in _read(scene, _BEHAVIOUR).values if each.name.original == "Camina"
        )
        scene.world.service.update_observation_field(
            EXPERT, field, change(retired_values=frozenset({walks}))
        )

        _add(scene, _BEHAVIOUR, list_table(("camina", "", "", "")))

        assert _last_import(scene, _BEHAVIOUR).refused_names == {"camina"}


def test_a_list_table_that_gives_categories_adds_its_values_and_proposes_nothing(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        written = _add(
            scene, _BEHAVIOUR, table(("Nombre", "Categoría UICN"), [("Se revuelca", "VU")])
        )

        assert [each.type for each in written] == ["FieldValue"]
        assert scene.world.rows("SELECT COUNT(*) FROM threat_category_proposal") == [(0,)]


def test_a_list_table_that_gives_families_adds_its_values_and_writes_no_group(
    tmp_path: Path,
) -> None:
    # Only the species list has groups (Q11, UC-43 V2, D-768): a list field's family column is no
    # group, and a group would enter the list of specialties (UC-36).
    with FieldScene.open(tmp_path) as scene:
        groups = scene.world.rows("SELECT id FROM taxonomic_group")

        written = _add(
            scene,
            _BEHAVIOUR,
            table(("Nombre", "Familia", "Clase"), [("Se revuelca", "Felidae", "Mammalia")]),
        )

        assert [each.type for each in written] == ["FieldValue"]
        assert scene.world.rows("SELECT id FROM taxonomic_group") == groups


def test_no_import_is_on_record_before_the_person_gives_a_table(tmp_path: Path) -> None:
    with (
        FieldScene.open(tmp_path) as scene,
        pytest.raises(UnknownIdentifierError, match="added no list"),
    ):
        _last_import(scene, _SPECIES)


# mark_values_shown_first (UC-43 V4).


def _marks(scene: FieldScene, field: str) -> dict[str, bool]:
    return {each.name.original: each.shown_first for each in _read(scene, field).values}


def _mark(scene: FieldScene, field: str, *names: str) -> list[Record]:
    reading = _read(scene, field)
    marked = {each.id for each in reading.values if each.name.original in names}
    before = len(scene.world.outbox.appended)
    scene.world.service.mark_values_shown_first(EXPERT, scene.field_named(field), marked)
    return scene.acts_from(before)


def test_a_value_whose_mark_does_not_change_gets_no_version(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        first = _mark(scene, _BEHAVIOUR, "Mira la cámara", "Camina")
        acts = len(scene.world.outbox.appended)
        again = _mark(scene, _BEHAVIOUR, "Mira la cámara", "Camina")
        no_act = len(scene.world.outbox.appended) == acts
        one_less = _mark(scene, _BEHAVIOUR, "Mira la cámara")

        assert (len(first), again, no_act, len(one_less)) == (2, [], True, 1)
        assert one_less[0].superseded_record is not None


def test_a_mark_makes_a_version_of_the_value_that_replaces_the_one_in_force(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        _mark(scene, _BEHAVIOUR, "Camina")
        before = next(
            each for each in _read(scene, _BEHAVIOUR).values if each.name.original == "Camina"
        )

        written = _mark(scene, _BEHAVIOUR)

        assert [each.type for each in written] == ["FieldValue"]
        assert written[0].superseded_record == before.record
        after = next(
            each for each in _read(scene, _BEHAVIOUR).values if each.name.original == "Camina"
        )
        assert (after.version, after.shown_first, after.name) == (
            before.version + 1,
            False,
            before.name,
        )


def test_a_species_that_is_marked_gets_a_value_record_that_keeps_its_taxon(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        _add(scene, _SPECIES, species_table(species_row("Puma", "Puma concolor", family="Felidae")))

        written = _mark(scene, _SPECIES, "Puma")

        assert [each.type for each in written] == ["FieldValue"]
        assert _marks(scene, _SPECIES) == {"Puma": True}
        assert scene.world.rows("SELECT scientific_name, rank FROM species") == [
            ("Puma concolor", TaxonRank.SPECIES.value)
        ]


def test_a_retired_value_that_was_marked_loses_its_mark_with_the_others(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.field_named(_BEHAVIOUR)
        _mark(scene, _BEHAVIOUR, "Camina")
        walks = next(
            each.id for each in _read(scene, _BEHAVIOUR).values if each.name.original == "Camina"
        )
        scene.world.service.update_observation_field(
            EXPERT, field, change(retired_values=frozenset({walks}))
        )

        _mark(scene, _BEHAVIOUR, "Mira la cámara")

        walks_now = next(
            each for each in _read(scene, _BEHAVIOUR).values if each.name.original == "Camina"
        )
        # The version that clears the mark keeps the retirement, so annotators do not see «Camina»
        # again (UC-43 main-update.4).
        assert (walks_now.shown_first, walks_now.retired) == (False, True)


def test_a_mark_on_a_value_of_another_field_is_refused_and_nothing_is_written(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = next(each.id for each in _read(scene, "Sexo").values)

        with pytest.raises(InvalidInputError):
            scene.world.service.mark_values_shown_first(
                EXPERT, scene.field_named(_BEHAVIOUR), {sex}
            )

        assert not scene.world.outbox.appended


def test_a_mark_on_a_field_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene, pytest.raises(UnknownIdentifierError):
        scene.world.service.mark_values_shown_first(
            EXPERT, ObservationFieldId(uuid.UUID(int=99)), set[FieldValueId]()
        )
