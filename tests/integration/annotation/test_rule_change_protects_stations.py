"""A change of the sensitive species, from the rule page to the Field register's stations.

Annotation's service signs each answer, version and split over its real file, and the Field
register reacts to the same records over its own. The preview reads the register's file, so each
test compares what the page promised with what the records then did (UC-37 V2, UC-43 V3, D-949).
"""

from pathlib import Path

from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import StationPositionChange
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import FieldValueId, RuleVersionNumber, SpeciesId
from tests.support.bus import stamp_at
from tests.support.register_beside import RegisterBeside
from tests.support.value_replacement_contract import species_draft


def _mark(beside: RegisterBeside, replaces: int, *species: SpeciesId) -> None:
    rule = beside.rule
    in_force = rule.world.service.get_consensus_rule(rule.coordinator).parameters
    marked = in_force.model_copy(update={"sensitive_species": frozenset(species)})
    rule.world.service.update_consensus_rule(rule.coordinator, RuleVersionNumber(replaces), marked)


def _changing(beside: RegisterBeside, *species: SpeciesId) -> tuple[StationPositionChange, ...]:
    rule = beside.rule
    in_force = rule.world.service.get_consensus_rule(rule.coordinator).parameters
    entered = in_force.model_copy(update={"sensitive_species": frozenset(species)})
    return rule.world.service.get_rule_preview(rule.coordinator, entered).effect.stations_changing


def test_a_new_version_protects_the_stations_that_its_preview_listed(tmp_path: Path) -> None:
    with RegisterBeside.open(tmp_path) as beside:
        # Answers named the species at CAM06 and CAM25, and a guess named it at CAM11, before any
        # version marked it. Nobody named it at CAM30.
        for code in ("CAM30", "CAM25", "CAM11", "CAM06"):
            beside.station(code)
        beside.answer("CAM25", beside.rule.species)
        beside.answer("CAM06", beside.rule.species)
        beside.guess("CAM11", beside.rule.species)
        beside.carry()
        promised = _changing(beside, beside.rule.species)
        before = beside.protected()

        _mark(beside, 1, beside.rule.species)
        beside.carry()

        arrived = stamp_at(beside.rule.world.minutes)
        assert before == {}
        assert promised == tuple(
            StationPositionChange(station=code, from_km=1, to_km=11)
            for code in ("CAM06", "CAM11", "CAM25")
        )
        assert beside.protected() == dict.fromkeys(("CAM06", "CAM11", "CAM25"), arrived)


def test_a_species_that_leaves_the_rule_keeps_its_stations(tmp_path: Path) -> None:
    with RegisterBeside.open(tmp_path) as beside:
        for code in ("CAM06", "CAM30"):
            beside.station(code)
        beside.answer("CAM06", beside.rule.species)
        _mark(beside, 1, beside.rule.species)
        beside.carry()
        protected = beside.protected()
        promised = _changing(beside)

        _mark(beside, 2)
        beside.carry()
        beside.answer("CAM30", beside.rule.species)
        beside.carry()

        assert promised == (StationPositionChange(station="CAM06", from_km=11, to_km=11),)
        assert set(protected) == {"CAM06"}
        assert beside.protected() == protected


def test_an_answer_that_names_a_marked_species_protects_its_station_before_it_arrives(
    tmp_path: Path,
) -> None:
    with RegisterBeside.open(tmp_path) as beside:
        beside.station("CAM06")
        _mark(beside, 1, beside.rule.species)
        beside.carry()

        answered = beside.answer("CAM06", beside.rule.species)
        beside.show_waiting()

        assert beside.protected() == {"CAM06": answered}


def test_the_first_answer_with_a_species_that_a_split_made_protects_its_station(
    tmp_path: Path,
) -> None:
    with RegisterBeside.open(tmp_path) as beside:
        rule = beside.rule
        rule.world.people.give(rule.coordinator, Role.COORDINATOR, Role.EXPERT)
        beside.station("CAM06")
        beside.station("RIO08")
        rule.world.service.update_consensus_rule(
            rule.coordinator, RuleVersionNumber(1), rule.parameters()
        )
        beside.carry()
        rule.world.service.split_value(
            rule.coordinator,
            rule.field(FieldRole.SPECIES),
            FieldValueId(rule.species),
            [
                species_draft("Tigrillo andino", "Leopardus inventus"),
                species_draft("Tigrillo norteño", "Leopardus novus"),
            ],
        )
        beside.carry()
        andean = beside.species_named("Leopardus inventus")
        before = beside.protected()

        answered = beside.answer("RIO08", andean)
        beside.carry()

        assert before == {}
        assert beside.protected() == {"RIO08": answered}
