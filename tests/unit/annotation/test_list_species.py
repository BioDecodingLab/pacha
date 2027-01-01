"""The act that puts species on the list of species identified individually, and takes them off.

The list holds the species whose animals the organisation tells apart by their marks (D-284).
``update_observation_field`` changes it, and the version of the species' own record carries the
mark (D-801).
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.errors import FieldChangedMeanwhile, NameAlreadyHeld
from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.dtos import ObservationFieldChange
from pacha.shared_kernel.enumerations import AnswerGranularity, FieldKind, InterfaceLanguage
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from tests.support.field_update_contract import change, text
from tests.support.fields import COORDINATOR, EXPERT, draft, value_row
from tests.support.species_list import BEAR, CAT, SpeciesList, listing, species_list
from tests.support.value_replacement_contract import species_draft


@pytest.fixture(name="species")
def _species(tmp_path: Path) -> Iterator[SpeciesList]:
    with species_list(tmp_path) as opened:
        yield opened


def test_the_first_species_listed_creates_the_individual_field(species: SpeciesList) -> None:
    records = species.move(joining=(species.bear,))

    (identifier,) = species.individual_fields()
    field = FieldReads(species.scene.world.own.connection).find_individual()
    assert field is not None
    assert str(field.id) == identifier
    assert [each.type for each in records] == ["FieldValue", "ObservationField"]
    assert (field.name.original, field.name.original_language, field.name.translations) == (
        "Individuo",
        InterfaceLanguage.SPANISH,
        {InterfaceLanguage.ENGLISH: "Individual"},
    )
    assert field.kind is FieldKind.INDIVIDUAL
    assert field.answer_granularity is AnswerGranularity.ONE_ANSWER_PER_ANIMAL
    assert field.depends_on == {species.species_field}
    assert species.listed() == {BEAR}


def test_a_later_species_joins_the_list_without_another_individual_field(
    species: SpeciesList,
) -> None:
    species.move(joining=(species.bear,))

    records = species.move(joining=(species.cat,))

    assert [each.type for each in records] == ["FieldValue"]
    assert len(species.individual_fields()) == 1
    assert species.listed() == {BEAR, CAT}


def test_a_species_leaves_the_list_and_the_individual_field_stays(species: SpeciesList) -> None:
    species.move(joining=(species.bear, species.cat))

    species.move(leaving=(species.bear,))

    assert species.listed() == {CAT}
    assert len(species.individual_fields()) == 1


def test_a_change_that_leaves_the_list_as_it_is_writes_no_record(species: SpeciesList) -> None:
    species.move(joining=(species.bear,))

    records = species.move(joining=(species.bear,), leaving=(species.cat,))

    assert records == []


def test_a_rename_and_a_retirement_keep_a_species_on_the_list(species: SpeciesList) -> None:
    species.move(joining=(species.bear,))
    service = species.scene.world.service

    service.update_observation_field(
        EXPERT,
        species.species_field,
        change(
            texts=(text("name", "Oso de anteojos", value=species.bear),),
            retired_values=frozenset({species.bear}),
        ),
    )

    assert species.listed() == {"Oso de anteojos"}


def test_a_species_shown_first_stays_on_the_list(species: SpeciesList) -> None:
    species.move(joining=(species.bear,))

    species.scene.world.service.mark_values_shown_first(
        EXPERT, species.species_field, {species.bear}
    )

    assert species.listed() == {BEAR}


def test_a_deleted_individual_field_comes_back_with_the_next_species(
    species: SpeciesList,
) -> None:
    species.move(joining=(species.bear,))
    (first,) = species.individual_fields()
    species.scene.world.service.delete_observation_field(
        EXPERT, ObservationFieldId(uuid.UUID(first))
    )
    species.scene.world.arrive(*species.scene.acts_from(0))

    unchanged = species.move(joining=(species.bear,))
    species.move(joining=(species.cat,))

    assert unchanged == []
    (again,) = species.individual_fields()
    assert again != first


def test_a_retired_individual_field_stays_the_only_one(species: SpeciesList) -> None:
    species.move(joining=(species.bear,))
    (first,) = species.individual_fields()
    species.scene.world.service.update_observation_field(
        EXPERT, ObservationFieldId(uuid.UUID(first)), change(retired=True)
    )

    records = species.move(joining=(species.cat,))

    assert [each.type for each in records] == ["FieldValue"]


def test_a_merge_leaves_the_mark_on_the_species_that_its_individuals_keep(
    species: SpeciesList,
) -> None:
    species.move(joining=(species.bear,))

    species.scene.world.service.merge_values(
        EXPERT,
        species.species_field,
        {species.bear, species.cat},
        species_draft("Oso de anteojos", "Ursus ornatus"),
    )

    assert species.listed() == {BEAR}


def _another_value(species: SpeciesList) -> FieldValueId:
    sex = species.scene.field_named("Sexo")
    reading = FieldReads(species.scene.world.own.connection).find(sex)
    assert reading is not None
    return reading.values[0].id


_Call = tuple[ObservationFieldId, ObservationFieldChange]
_Refused = Callable[[SpeciesList], _Call]


def _a_value_of_another_field(species: SpeciesList) -> _Call:
    return species.species_field, listing(joining=(_another_value(species),))


def _a_value_of_another_field_leaving(species: SpeciesList) -> _Call:
    return species.species_field, listing(leaving=(_another_value(species),))


def _a_field_other_than_the_species_field(species: SpeciesList) -> _Call:
    return species.scene.field_named("Sexo"), listing(joining=(_another_value(species),))


def _a_value_leaving_through_another_field(species: SpeciesList) -> _Call:
    return species.scene.field_named("Sexo"), listing(leaving=(_another_value(species),))


def _a_retired_species(species: SpeciesList) -> _Call:
    # She reads the species before she retires it, so her own retirement is no change meanwhile.
    _read(species, "expert")
    species.scene.world.service.update_observation_field(
        EXPERT, species.species_field, change(retired_values=frozenset({species.bear}))
    )
    return species.species_field, listing(joining=(species.bear,))


def _a_species_that_the_change_retires(species: SpeciesList) -> _Call:
    both = listing(joining=(species.bear,))
    return species.species_field, both.model_copy(
        update={"retired_values": frozenset({species.bear})}
    )


def _a_species_in_both_sets(species: SpeciesList) -> _Call:
    return species.species_field, listing(joining=(species.bear,), leaving=(species.bear,))


@pytest.mark.parametrize(
    "refused",
    [
        _a_value_of_another_field,
        _a_value_of_another_field_leaving,
        _a_field_other_than_the_species_field,
        _a_value_leaving_through_another_field,
        _a_retired_species,
        _a_species_that_the_change_retires,
        _a_species_in_both_sets,
    ],
)
def test_a_list_change_that_the_screen_does_not_offer_writes_nothing(
    species: SpeciesList, refused: _Refused
) -> None:
    field, changes = refused(species)
    acts = len(species.scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        species.scene.world.service.update_observation_field(EXPERT, field, changes)

    assert len(species.scene.world.outbox.appended) == acts
    assert species.listed() == set()


def test_a_species_that_someone_retired_after_she_read_it_may_still_leave_the_list(
    species: SpeciesList,
) -> None:
    species.move(joining=(species.bear,))
    _read(species, "coordinator")
    species.scene.world.service.update_observation_field(
        EXPERT, species.species_field, change(retired_values=frozenset({species.bear}))
    )

    species.move(leaving=(species.bear,), member=COORDINATOR)

    assert species.listed() == set()


def test_a_field_that_holds_the_name_of_the_individual_field_refuses_the_first_species(
    species: SpeciesList,
) -> None:
    species.scene.create(draft("Individuo", values=(value_row("Uno"),)))
    acts = len(species.scene.world.outbox.appended)

    with pytest.raises(NameAlreadyHeld, match="Individuo"):
        species.move(joining=(species.bear,))

    assert len(species.scene.world.outbox.appended) == acts
    assert species.listed() == set()


def _renaming(name: str) -> ObservationFieldChange:
    return change(texts=(text("name", name),))


def test_the_name_that_the_act_gives_the_species_field_refuses_the_first_species(
    species: SpeciesList,
) -> None:
    both = _renaming("Individuo").model_copy(
        update={"species_joining_list": frozenset({species.bear})}
    )

    with pytest.raises(NameAlreadyHeld, match="Individuo"):
        species.scene.world.service.update_observation_field(EXPERT, species.species_field, both)

    assert species.listed() == set()


def test_the_species_field_may_give_up_the_individual_fields_name_as_it_lists_a_species(
    species: SpeciesList,
) -> None:
    service = species.scene.world.service
    service.update_observation_field(EXPERT, species.species_field, _renaming("Individuo"))
    both = _renaming("Animal").model_copy(
        update={"species_joining_list": frozenset({species.bear})}
    )

    service.update_observation_field(EXPERT, species.species_field, both)

    assert len(species.individual_fields()) == 1


def _read(species: SpeciesList, member: str) -> dict[str, bool]:
    reader = {"expert": EXPERT, "coordinator": COORDINATOR}[member]
    view = species.scene.world.service.get_observation_field(reader, species.species_field)
    return {each.name: each.identified_individually for each in view.values}


def test_the_species_field_says_which_species_is_on_the_list(species: SpeciesList) -> None:
    species.move(joining=(species.bear,))

    marks = _read(species, "expert")

    assert marks == {BEAR: True, CAT: False}


def test_a_mark_that_changed_after_she_read_it_refuses_her_change(species: SpeciesList) -> None:
    _read(species, "coordinator")
    species.move(joining=(species.cat,), member=EXPERT)

    with pytest.raises(FieldChangedMeanwhile, match=CAT):
        species.move(joining=(species.cat,), member=COORDINATOR)

    assert _read(species, "coordinator")[CAT] is True
    species.move(leaving=(species.cat,), member=COORDINATOR)
    assert species.listed() == set()


def test_her_own_change_of_the_mark_is_no_meanwhile(species: SpeciesList) -> None:
    _read(species, "coordinator")

    species.move(joining=(species.bear,), member=COORDINATOR)
    species.move(leaving=(species.bear,), member=COORDINATOR)

    assert species.listed() == set()


def test_another_persons_change_of_another_species_is_no_meanwhile(species: SpeciesList) -> None:
    _read(species, "coordinator")
    species.move(joining=(species.cat,), member=EXPERT)

    species.move(joining=(species.bear,), member=COORDINATOR)

    assert species.listed() == {BEAR, CAT}


def test_a_species_that_someone_took_off_after_she_read_it_refuses_her_change(
    species: SpeciesList,
) -> None:
    species.move(joining=(species.bear,))
    _read(species, "coordinator")
    species.move(leaving=(species.bear,), member=EXPERT)

    with pytest.raises(FieldChangedMeanwhile, match=BEAR):
        species.move(leaving=(species.bear,), member=COORDINATOR)


def test_a_species_that_someone_retired_after_she_read_it_refuses_to_list_it(
    species: SpeciesList,
) -> None:
    _read(species, "coordinator")
    species.scene.world.service.update_observation_field(
        EXPERT, species.species_field, change(retired_values=frozenset({species.bear}))
    )

    with pytest.raises(FieldChangedMeanwhile, match=BEAR):
        species.move(joining=(species.bear,), member=COORDINATOR)

    # Once she reads the species as retired, listing it is no change made meanwhile.
    _read(species, "coordinator")
    with pytest.raises(InvalidInputError, match="retired"):
        species.move(joining=(species.bear,), member=COORDINATOR)
