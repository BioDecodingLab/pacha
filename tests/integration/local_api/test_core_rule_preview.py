"""Service test of get_rule_preview through the composed core, for the stations of its effect.

The rule page shows the stations that a species would protect (UC-37 main.2, D-949). They come from
the Field register's own file, which only the core's wiring joins to Annotation's service (D-1038,
D-1057). The rule and the species come from Annotation's records, and the station's rows are those
that the register's reactions keep. Every person, species and code here is invented (D-1082).
"""

import datetime as dt
import uuid
from typing import Final

from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import SpeciesId
from tests.support.annotation import PartitionWorld
from tests.support.clock import START
from tests.support.models_api import local_api
from tests.support.module_files import ModuleFiles
from tests.support.rule_contract import RuleScene, bare_parameters

LAUNCH_KEY: Final = "a-launch-key-for-the-stations-of-a-species-0123456789"


def _name_at(files: ModuleFiles, code: str, species: SpeciesId) -> None:
    """Keep the rows of a station whose one photo sits in a sequence that names a species."""
    sequence = uuid.uuid4()
    (station,) = files.arrange(
        Module.FIELD_REGISTER,
        "station",
        {"code": code, "generalised_position": Position(latitude=-0.35, longitude=-78.15)},
    )
    (deployment,) = files.arrange(Module.FIELD_REGISTER, "deployment", {"station": station})
    files.arrange(
        Module.FIELD_REGISTER,
        "medium_placement",
        {
            "record": uuid.uuid4(),
            "medium": uuid.uuid4(),
            "sequence": sequence,
            "deployment": deployment,
            "since": START,
        },
    )
    files.arrange(
        Module.FIELD_REGISTER,
        "species_naming",
        {
            "species": species,
            "sequence": sequence,
            "named_at": START + dt.timedelta(minutes=1),
            "protects_from": None,
        },
    )


def test_the_core_previews_the_stations_that_a_new_sensitive_species_would_protect(
    module_files: ModuleFiles,
) -> None:
    with PartitionWorld.open(module_files.folder) as world:
        rule = RuleScene.found(world)
        organisation, history = world.people.organisation, world.history
    module_files.arrange_coordinator(str(organisation), rule.coordinator, START)
    module_files.arrange(
        Module.SYNCHRONISATION, "person", {"id": rule.coordinator, "organisation": organisation}
    )
    _name_at(module_files, "CAM06", rule.species)
    entered = bare_parameters(sensitive_species=frozenset({rule.species}))

    with local_api(module_files.folder, LAUNCH_KEY, history) as api:
        answer = api.post(
            "/annotation/get_rule_preview",
            json={
                "coordinator": str(rule.coordinator),
                "parameters": entered.model_dump(mode="json"),
            },
            headers={"Authorization": f"Bearer {LAUNCH_KEY}"},
        )

    assert answer.status_code == 200, answer.text
    assert answer.json()["effect"]["stations_changing"] == [
        {"station": "CAM06", "from_km": 1, "to_km": 11}
    ]
