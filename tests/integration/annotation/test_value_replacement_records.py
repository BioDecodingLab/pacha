"""A merge or a split of values, from the service to the rows that the subscriber derives.

Each test runs against the module's real SQLite file: it arranges a founded organisation with a
list field and the species field, acts through the service or lands a record by hand, and asserts
what the rows show once the records arrived, in any order (UC-43 V3, E1; D-370, C52 of D-1079).
"""

from pathlib import Path

import pytest

from pacha.annotation.errors import NameAlreadyHeld
from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.enumerations import ThreatCategory
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from pacha.shared_kernel.records import Verdict
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import replayed_digest
from tests.support.clock import FakeClock
from tests.support.field_update_contract import two_computers
from tests.support.fields import EXPERT, FieldScene, draft, value_row
from tests.support.value_replacement_contract import ReplacementScene, species_draft, threaten
from tests.support.value_tables import species_row, species_table

_FOUNDING = founding_record(FakeClock())
_LINKS = "SELECT replaced_values, replacing_values FROM field_value_replacing_values"


def _names(scene: FieldScene, field: ObservationFieldId) -> dict[str, FieldValueId]:
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    return {each.name.original: each.id for each in found.values}


def _links(scene: FieldScene) -> set[tuple[str, str]]:
    return {(str(each[0]), str(each[1])) for each in scene.world.rows(_LINKS)}


def _count_of(scene: FieldScene, value: FieldValueId) -> int:
    rows = scene.world.rows(
        "SELECT counts FROM field_version WHERE entity = ? AND number = 1", str(value)
    )
    return int(str(rows[0][0]))


# What the service writes, and what the rows show once it arrived.


def test_a_merge_writes_the_new_value_then_each_retirement_that_names_it(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)
        merged = {old.old[0], old.old[2]}
        (new_value,) = old.drafts(count=1)

        scene.world.service.merge_values(EXPERT, old.field, merged, new_value)

        records = scene.last_act()
        assert [each.type for each in records] == ["FieldValue"] * 3
        created, *retirements = records
        assert {str(each.superseded_record) for each in retirements} == {
            str(each) for each in merged
        }
        assert all(each.body["replaced_by"] == [str(created.identifier)] for each in retirements)
        assert all(each.body["retired"] is True for each in retirements)


def test_a_split_links_the_retired_value_to_each_new_one_after_arrival(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)

        scene.world.service.split_value(EXPERT, old.field, old.old[1], old.drafts(count=2))
        scene.world.arrive(*scene.acts_from())

        names = _names(scene, old.field)
        expected = {
            (str(old.old[1]), str(names[each])) for each in ("Pelaje nuevo 1", "Pelaje nuevo 2")
        }
        assert _links(scene) == expected


def test_the_values_that_a_merge_does_not_join_keep_no_link_and_stay_current(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)

        scene.world.service.merge_values(
            EXPERT, old.field, set(old.old[:2]), old.drafts(count=1)[0]
        )
        scene.world.arrive(*scene.acts_from())

        found = FieldReads(scene.world.own.connection).find(old.field)
        assert found is not None
        retired = {each.name.original: each.retired for each in found.values}
        assert retired == {
            "Claro": True,
            "Oscuro": True,
            "Manchado": False,
            "Pelaje nuevo 1": False,
        }
        assert {first for first, _ in _links(scene)} == {str(each) for each in old.old[:2]}


def test_a_new_value_goes_to_the_end_of_the_list(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)

        scene.world.service.split_value(EXPERT, old.field, old.old[0], old.drafts(count=2))

        found = FieldReads(scene.world.own.connection).find(old.field)
        assert found is not None
        assert [each.name.original for each in found.values][-2:] == [
            "Pelaje nuevo 1",
            "Pelaje nuevo 2",
        ]


def test_a_merge_may_keep_the_name_of_a_value_it_joins_when_its_act_lands_as_one_file(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        old = ReplacementScene.list_field(scene)
        scene.world.arrive(*scene.acts_from())
        keeps_a_name = value_row("Claro", english="Light")

        scene.world.service.merge_values(EXPERT, old.field, set(old.old[:2]), keeps_a_name)
        scene.world.arrive_in_one_file(*scene.last_act())

        found = FieldReads(scene.world.own.connection).find(old.field)
        assert found is not None
        assert [(each.name.original, each.retired) for each in found.values] == [
            ("Claro", True),
            ("Oscuro", True),
            ("Manchado", False),
            ("Claro", False),
        ]


def test_a_split_refuses_the_name_of_the_value_it_divides_and_writes_nothing(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)
        before = len(scene.world.outbox.appended)

        with pytest.raises(NameAlreadyHeld, match="Claro"):
            scene.world.service.split_value(
                EXPERT, old.field, old.old[0], [value_row("Claro"), value_row("Otro")]
            )

        assert len(scene.world.outbox.appended) == before


def test_two_new_values_of_one_split_may_not_share_a_name(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)

        with pytest.raises(NameAlreadyHeld, match="Repetido"):
            scene.world.service.split_value(
                EXPERT, old.field, old.old[0], [value_row("Repetido"), value_row("repetido")]
            )


def test_a_new_value_may_take_the_name_of_its_own_field(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)

        scene.world.service.merge_values(EXPERT, old.field, set(old.old[:2]), value_row("Pelaje"))

        assert [each.type for each in scene.last_act()] == ["FieldValue"] * 3


def test_a_new_value_may_not_take_the_name_of_a_field(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)

        with pytest.raises(NameAlreadyHeld, match="a field of the organisation"):
            scene.world.service.merge_values(
                EXPERT, old.field, set(old.old[:2]), value_row("Cuántos")
            )


@pytest.mark.parametrize("mistake", ["no value to retire", "a foreign value", "no name"])
def test_a_merge_round_the_screen_is_refused_as_an_invalid_input_and_writes_nothing(
    tmp_path: Path, mistake: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)
        replaced, new_value = set(old.old[:1]), old.drafts(count=1)[0]
        if mistake == "no value to retire":
            replaced = set()
        if mistake == "a foreign value":
            replaced = {FieldValueId(old.field)}
        if mistake == "no name":
            new_value = value_row("  ")
        before = len(scene.world.outbox.appended)

        with pytest.raises(InvalidInputError):
            scene.world.service.merge_values(EXPERT, old.field, replaced, new_value)

        assert len(scene.world.outbox.appended) == before


@pytest.mark.parametrize("act", ["merge", "split"])
def test_a_merge_or_a_split_of_the_values_of_a_fixed_field_is_refused_and_writes_nothing(
    tmp_path: Path, act: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        fixed = FieldReads(scene.world.own.connection).find(
            scene.field_named("Tipo de observación")
        )
        assert fixed is not None
        assert fixed.fixed
        first, second = (each.id for each in fixed.values[:2])
        service = scene.world.service
        acts = {
            "merge": lambda: service.merge_values(
                EXPERT, fixed.id, {first, second}, value_row("Otro tipo")
            ),
            "split": lambda: service.split_value(
                EXPERT, fixed.id, first, [value_row("Otro tipo"), value_row("Un tipo más")]
            ),
        }
        before = len(scene.world.outbox.appended)

        with pytest.raises(InvalidInputError, match="fixed"):
            acts[act]()

        assert len(scene.world.outbox.appended) == before


@pytest.mark.parametrize("mistake", ["no new value", "a foreign value", "no name"])
def test_a_split_round_the_screen_is_refused_as_an_invalid_input_and_writes_nothing(
    tmp_path: Path, mistake: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)
        replaced, drafts = old.old[0], old.drafts(count=2)
        if mistake == "no new value":
            drafts = []
        if mistake == "a foreign value":
            replaced = FieldValueId(old.field)
        if mistake == "no name":
            drafts = [value_row("  ")]
        before = len(scene.world.outbox.appended)

        with pytest.raises(InvalidInputError):
            scene.world.service.split_value(EXPERT, old.field, replaced, drafts)

        assert len(scene.world.outbox.appended) == before


def test_a_species_without_its_scientific_name_is_refused(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)
        bare = species_draft("Venado andino", "").model_copy(update={"scientific_name": None})

        with pytest.raises(InvalidInputError, match="scientific name"):
            scene.world.service.merge_values(EXPERT, old.field, set(old.old), bare)


def test_a_merge_of_species_may_keep_a_scientific_name_that_it_joins_and_a_split_may_not(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)
        joined = species_draft("Venado unido", "Mazama exampla")

        scene.world.service.merge_values(EXPERT, old.field, set(old.old), joined)
        with pytest.raises(NameAlreadyHeld, match="another species holds the scientific name"):
            scene.world.service.split_value(
                EXPERT, old.field, old.old[0], [species_draft("Venado otro", "Mazama exampla")]
            )


def test_a_merge_of_species_lands_the_new_species_under_the_scientific_name_that_it_joins(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)
        scene.world.arrive(*scene.acts_from())

        scene.world.service.merge_values(
            EXPERT, old.field, set(old.old), species_draft("Venado unido", "Mazama exampla")
        )
        scene.world.arrive_in_one_file(*scene.last_act())

        found = FieldReads(scene.world.own.connection).find(old.field)
        assert found is not None
        current = [each.id for each in found.values if each.name.original == "Venado unido"]
        assert len(current) == 1
        assert _count_of(scene, current[0]) == 1
        assert [each.retired for each in found.values if each.id in old.old] == [True, True]
        names = scene.world.rows(
            "SELECT scientific_name FROM species WHERE id = ?", str(current[0])
        )
        assert names == [("Mazama exampla",)]


def test_a_merge_may_not_take_the_scientific_name_of_a_species_it_does_not_join(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)

        with pytest.raises(NameAlreadyHeld, match="another species holds the scientific name"):
            scene.world.service.merge_values(
                EXPERT,
                old.field,
                {old.old[0]},
                species_draft("Venado otro", "Mazama rubra"),
            )


# The settings of the new species.


def test_the_species_of_a_split_take_the_setting_of_the_species_it_divides(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)

        scene.world.service.split_value(EXPERT, old.field, old.old[0], old.drafts(count=2))
        scene.world.arrive(*scene.acts_from())

        rows = scene.world.rows(
            "SELECT s.iucn_category, s.national_category, s.sensitive, p.sensitive"
            " FROM species_consensus_setting s JOIN species p ON p.id = s.species"
            " WHERE s.species IN (SELECT replacing_values FROM field_value_replacing_values)"
        )
        assert (
            sorted(tuple(each) for each in rows)
            == [(ThreatCategory.VULNERABLE.value, None, 1, 1)] * 2
        )


def test_the_species_of_a_merge_take_the_setting_of_the_most_threatened_one(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)

        scene.world.service.merge_values(EXPERT, old.field, set(old.old), old.drafts(count=1)[0])
        scene.world.arrive(*scene.acts_from())

        rows = scene.world.rows(
            "SELECT iucn_category, national_category, sensitive FROM species_consensus_setting"
            " WHERE species IN (SELECT replacing_values FROM field_value_replacing_values)"
        )
        assert [tuple(each) for each in rows] == [
            (ThreatCategory.ENDANGERED.value, ThreatCategory.NEAR_THREATENED.value, 0)
        ]


def test_a_species_whose_old_values_hold_no_setting_takes_none(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)
        with scene.world.own.transaction() as connection:
            connection.execute("DELETE FROM species_consensus_setting")

        scene.world.service.split_value(EXPERT, old.field, old.old[0], old.drafts(count=1))
        scene.world.arrive(*scene.acts_from())

        rows = scene.world.rows(
            "SELECT iucn_category, national_category, sensitive FROM species_consensus_setting"
        )
        assert [tuple(each) for each in rows] == [(None, None, 0)]


def test_a_new_species_keeps_no_setting_when_its_value_lost_the_name_to_a_rival(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        old = ReplacementScene.species_field(first)
        made = first.acts_from()
        acts = len(first.world.outbox.appended)
        first.world.arrive(*made)
        second.world.arrive(*made)
        (rival,) = old.drafts(count=1)
        second.world.service.split_value(EXPERT, old.field, old.old[0], [rival])
        first.world.service.split_value(EXPERT, old.field, old.old[1], [rival])
        theirs, mine = second.acts_from(), first.acts_from(acts)

        first.world.arrive(*theirs, *mine)

        winner = _names(first, old.field)[rival.name]
        settled = {
            str(each[0])
            for each in first.world.rows("SELECT species FROM species_consensus_setting")
        }
        assert str(winner) in settled
        assert not settled - {str(each) for each in old.old} - {str(winner)}
        assert _count_of(first, winner) == 1


def test_a_new_species_joins_the_group_of_its_family_when_the_list_holds_it(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.field_named("Especie")
        scene.world.service.add_field_values(
            EXPERT,
            field,
            species_table(
                species_row(
                    "Venado colorado",
                    "Mazama exampla",
                    taxon_class="Mammalia",
                    order="Artiodactyla",
                    family="Cervidae",
                )
            ),
        )
        old = _names(scene, field)["Venado colorado"]
        threaten(scene, old, None, None, sensitive=False)

        scene.world.service.split_value(
            EXPERT,
            field,
            old,
            [
                species_draft("Venado andino", "Mazama andina").model_copy(
                    update={"taxon_family": "Cervidae"}
                )
            ],
        )
        scene.world.arrive(*scene.acts_from())

        groups = scene.world.rows(
            "SELECT taxonomic_group FROM species WHERE id IN (?, ?)",
            str(old),
            str(_names(scene, field)["Venado andino"]),
        )
        assert groups[0][0] is not None
        assert groups[0] == groups[1]


def test_a_split_writes_no_group_for_a_family_that_the_list_lacks(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)
        unlisted = species_draft("Venado andino", "Mazama andina").model_copy(
            update={"taxon_family": "Nuevaceae"}
        )

        scene.world.service.split_value(EXPERT, old.field, old.old[0], [unlisted])
        scene.world.arrive(*scene.acts_from())

        assert "TaxonomicGroup" not in [each.type for each in scene.last_act()]
        created = scene.world.rows(
            "SELECT taxonomic_group FROM species WHERE id = ?",
            str(_names(scene, old.field)["Venado andino"]),
        )
        assert created == [(None,)]


def test_a_retirement_that_names_a_value_of_another_field_leaves_no_link(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)
        other = scene.create(draft("Otra lista", values=(value_row("Ajeno"),)))
        foreign = _names(scene, other)["Ajeno"]
        scene.world.arrive(*scene.acts_from())
        scene.world.service.merge_values(
            EXPERT, old.field, set(old.old[:1]), old.drafts(count=1)[0]
        )
        created, retirement = scene.last_act()
        forged = retirement.model_copy(
            update={"body": {**retirement.body, "replaced_by": [str(foreign)]}}
        )

        scene.world.arrive(created, forged)

        assert _links(scene) == set()


def test_a_retirement_that_the_arrival_check_refuses_leaves_no_link_and_no_retirement(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.list_field(scene)
        scene.world.arrive(*scene.acts_from())
        scene.world.service.merge_values(
            EXPERT, old.field, set(old.old[:2]), old.drafts(count=1)[0]
        )
        created, kept, refused = scene.last_act()

        scene.world.arrive(created, kept)
        scene.world.arrive(refused, verdict=Verdict.NOT_COUNTED)

        assert {first for first, _ in _links(scene)} == {str(kept.superseded_record)}
        found = FieldReads(scene.world.own.connection).find(old.field)
        assert found is not None
        assert [each.retired for each in found.values[:2]] == [True, False]


def test_a_species_setting_that_the_arrival_check_refuses_leaves_no_row(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = ReplacementScene.species_field(scene)
        scene.world.service.split_value(EXPERT, old.field, old.old[0], old.drafts(count=1))
        *values, setting = scene.last_act()
        assert setting.type == "SpeciesConsensusSetting"
        before = len(scene.world.rows("SELECT 1 FROM species_consensus_setting"))

        scene.world.arrive(*values)
        scene.world.arrive(setting, verdict=Verdict.NOT_COUNTED)

        assert len(scene.world.rows("SELECT 1 FROM species_consensus_setting")) == before - 1


# What arrives out of order, and what a rival takes.


def test_a_rival_that_took_the_name_first_leaves_the_new_value_uncounted_and_unlinked(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        old = ReplacementScene.list_field(first)
        made = first.acts_from()
        start = len(first.world.outbox.appended)
        first.world.arrive(*made)
        second.world.arrive(*made)
        (rival,) = old.drafts(count=1)
        second.world.service.split_value(EXPERT, old.field, old.old[2], [rival])
        first.world.service.merge_values(EXPERT, old.field, set(old.old[:2]), rival)
        theirs, mine = second.acts_from(), first.acts_from(start)

        first.world.arrive(*theirs, *mine)

        winner = _names(first, old.field)[rival.name]
        assert {second_value for _, second_value in _links(first)} == {str(winner)}
        assert {each for each, _ in _links(first)} == {str(old.old[2])}
        retired = FieldReads(first.world.own.connection).find(old.field)
        assert retired is not None
        assert [each.name.original for each in retired.values if each.retired] == [
            "Claro",
            "Oscuro",
            "Manchado",
        ]


def test_the_rows_of_a_merge_and_a_split_replay_to_the_same_file_in_any_landing_order(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        old = ReplacementScene.species_field(scene)
        # The settings that the scene seeded by hand come from no record, so a replay could not
        # derive them; the new species derive theirs from the records of the split and the merge.
        with scene.world.own.transaction() as connection:
            connection.execute("DELETE FROM species_consensus_setting")
        scene.world.service.split_value(EXPERT, old.field, old.old[0], old.drafts(count=2))
        scene.world.service.merge_values(
            EXPERT, old.field, {old.old[1]}, species_draft("Venado unido", "Mazama unida")
        )
        scene.world.arrive(*scene.acts_from())
        records = [each.record for each in scene.world.history.arrivals.values()]

        replayed = replayed_digest(tmp_path / "replay", records, live=scene.world)
        late = replayed_digest(
            tmp_path / "late",
            records,
            live=scene.world,
            landing=list(reversed(range(len(records)))),
        )

        live = database_digest(scene.world.own.connection)
        assert replayed == live
        assert late == live


def test_a_split_of_a_value_that_lost_its_name_to_a_late_rival_leaves_no_link(
    tmp_path: Path,
) -> None:
    # The first computer splits the value that its own merge created. The second computer gave the
    # same name earlier, so once its file lands the merged value has no row, and a link that names
    # it would stay on the first computer alone (QA-4).
    with two_computers(tmp_path / "live", _FOUNDING) as (first, second):
        old = ReplacementScene.list_field(first)
        made = first.acts_from()
        start = len(first.world.outbox.appended)
        first.world.arrive(*made)
        second.world.arrive(*made)
        merged, *parts = old.drafts(count=3)
        second.world.service.split_value(EXPERT, old.field, old.old[2], [merged])
        first.world.service.merge_values(EXPERT, old.field, set(old.old[:2]), merged)
        first.world.service.split_value(
            EXPERT, old.field, _names(first, old.field)[merged.name], parts
        )
        theirs, mine = second.acts_from(), first.acts_from(start)
        records = [_FOUNDING, *made, *theirs, *mine]
        rival = range(1 + len(made), len(records) - len(mine))
        landed_late = [each for each in range(len(records)) if each not in rival] + [*rival]

        in_order = replayed_digest(tmp_path / "in-order", records, live=first.world)
        late = replayed_digest(tmp_path / "late", records, live=first.world, landing=landed_late)

        assert late == in_order
