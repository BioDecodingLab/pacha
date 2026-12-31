"""Service test of the taxonomic groups through the running core (UC-36 main-create.1, D-768).

The founder, a coordinator, reads the list. An annotator chooses no specialty, so the one
enforcement point refuses her (D-190).
"""

from pathlib import Path

import pytest

from tests.support.founded_core import FoundedCore, founded_core
from tests.support.value_tables import species_row, species_table


def _give_a_species_table(founded: FoundedCore) -> None:
    fields = founded.call("/annotation/list_observation_fields", member=founded.founder).json()
    (species,) = [each["field"] for each in fields if each["name"] == "Especie"]
    table = species_table(species_row("Puma", "Puma concolor", order="Carnivora"))
    added = founded.call(
        "/annotation/add_field_values",
        member=founded.founder,
        field=species,
        table=table.model_dump(mode="json"),
    )
    assert added.status_code == 204, added.text


def test_a_coordinator_reads_the_groups_and_an_annotator_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
        _give_a_species_table(founded)
        founded.record_person()

        hers = founded.call("/annotation/list_taxonomic_groups", member=founded.founder)
        refused = founded.call("/annotation/list_taxonomic_groups", member=founded.annotator())

    assert hers.status_code == 200, hers.text
    assert [(each["name"], each["rank"]) for each in hers.json()] == [("Carnivora", "order")]
    assert (refused.status_code, refused.json()) == (403, {"exception": "ActOutsideRole"})
