"""The list of the taxonomic groups against the real SQLite file (UC-36 main-create.1, UC-43 V2).

A coordinator chooses a specialty from the classes, orders and families of the species list. The
tests give the organisation no species table, and then one whose rows follow neither the ranks nor
the names. The case of two groups with one name needs two computers, so test_value_records.py holds
it.
"""

from pathlib import Path

from pacha.shared_kernel.enumerations import TaxonRank
from tests.support.fields import COORDINATOR, EXPERT, FieldScene
from tests.support.value_tables import species_row, species_table


def test_an_organisation_without_a_species_table_has_no_group_to_choose(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        listed = scene.world.service.list_taxonomic_groups(COORDINATOR)

    assert listed == []


def test_the_groups_come_from_the_class_to_the_family_and_by_name_within_a_rank(
    tmp_path: Path,
) -> None:
    # Both cats share one family, and a file that writes «canidae» in lower case keeps it before
    # «Felidae», because the names compare without their capitals.
    table = species_table(
        species_row(
            "Puma", "Puma concolor", taxon_class="Mammalia", order="Carnivora", family="Felidae"
        ),
        species_row(
            "Ocelote",
            "Leopardus pardalis",
            taxon_class="Mammalia",
            order="Carnivora",
            family="Felidae",
        ),
        species_row(
            "Zorro", "Cerdocyon thous", taxon_class="Mammalia", order="Carnivora", family="canidae"
        ),
        species_row(
            "Hormiguero", "Grallaria", taxon_class="Aves", order="Passeriformes", family=""
        ),
    )
    with FieldScene.open(tmp_path) as scene:
        scene.world.service.add_field_values(EXPERT, scene.field_named("Especie"), table)

        listed = scene.world.service.list_taxonomic_groups(COORDINATOR)

    assert [(each.rank, each.name) for each in listed] == [
        (TaxonRank.CLASS, "Aves"),
        (TaxonRank.CLASS, "Mammalia"),
        (TaxonRank.ORDER, "Carnivora"),
        (TaxonRank.ORDER, "Passeriformes"),
        (TaxonRank.FAMILY, "canidae"),
        (TaxonRank.FAMILY, "Felidae"),
    ]
