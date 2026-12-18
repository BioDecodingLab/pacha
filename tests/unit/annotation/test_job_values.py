"""Unit tests of the order and the texts of the values that the import of a model reads (UC-28).

The import lists the values of a job's field by name, so a practitioner finds a value by reading.
A name comes as its author wrote it, with its translations beside it (D-806, D-807, D-808).
"""

import datetime as dt
import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import FieldValue
from pacha.annotation.job_values import Taxon, job_values
from pacha.shared_kernel.dtos import JobValue, LocalisedText
from pacha.shared_kernel.enumerations import InterfaceLanguage, TaxonRank, ValueStatus
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, RecordId
from pacha.shared_kernel.values import MultilingualText

_FIELD = ObservationFieldId(uuid.UUID(int=1))
_ADDED_AT = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)


def _value(
    name: str | MultilingualText,
    identifier: int = 0,
    *,
    retired: bool = False,
    position: int = 0,
) -> FieldValue:
    wording = (
        MultilingualText(name, InterfaceLanguage.SPANISH, {}) if isinstance(name, str) else name
    )
    value = uuid.UUID(int=identifier or uuid.uuid4().int)
    return FieldValue(
        id=FieldValueId(value),
        field=_FIELD,
        name=wording,
        added_at=_ADDED_AT,
        retired=retired,
        position=position,
        record=RecordId(value),
    )


def _names(listed: list[JobValue]) -> list[str]:
    return [each.name for each in listed]


def test_names_come_by_their_letters_without_case_and_accents() -> None:
    values = [_value("Zorro"), _value("águila"), _value("Cóndor"), _value("ante")]

    listed = job_values(values, {})

    assert _names(listed) == ["águila", "ante", "Cóndor", "Zorro"]


def test_two_names_with_the_same_letters_come_by_the_name_with_its_accents() -> None:
    # «Águila» and «aguila» share their letters, and the name as written puts «aguila» first. The
    # identifiers run the other way, so only the name with its accents can put «aguila» first.
    listed = job_values([_value("Águila", 1), _value("aguila", 2)], {})

    assert _names(listed) == ["aguila", "Águila"]


def test_two_values_with_one_name_come_by_identifier_whatever_the_order_given() -> None:
    first, second = _value("Zorro", 1), _value("Zorro", 2)

    listed = job_values([second, first], {})

    assert [each.value for each in listed] == [first.id, second.id]


def test_the_place_of_a_value_in_its_field_does_not_decide_its_order() -> None:
    # A coordinator may keep «Zorro» first in the field, and the list still comes by name.
    values = [
        _value("Zorro", position=0),
        _value("águila", position=1),
        _value("Cóndor", position=2),
    ]

    listed = job_values(values, {})

    assert _names(listed) == ["águila", "Cóndor", "Zorro"]


def test_the_order_reads_the_name_as_its_author_wrote_it_and_never_a_translation() -> None:
    # By their English translations «Andean fox» would come before «Deer».
    fox = MultilingualText(
        "Zorro", InterfaceLanguage.SPANISH, {InterfaceLanguage.ENGLISH: "Andean fox"}
    )
    deer = MultilingualText(
        "Venado", InterfaceLanguage.SPANISH, {InterfaceLanguage.ENGLISH: "Deer"}
    )

    listed = job_values([_value(fox), _value(deer)], {})

    assert _names(listed) == ["Venado", "Zorro"]


@given(
    names=st.lists(st.text(min_size=1, max_size=8), min_size=1, max_size=8),
    data=st.data(),
)
def test_the_order_does_not_depend_on_the_order_the_values_are_given(
    names: list[str], data: st.DataObject
) -> None:
    values = [_value(name, identifier) for identifier, name in enumerate(names, start=1)]
    shuffled = data.draw(st.permutations(values))

    assert job_values(shuffled, {}) == job_values(values, {})
    assert len(job_values(shuffled, {})) == len(values)


def test_a_retired_value_stays_in_the_list_with_its_status() -> None:
    current, retired = _value("Cóndor"), _value("Venado", retired=True)

    listed = job_values([retired, current], {})

    assert [(each.name, each.status) for each in listed] == [
        ("Cóndor", ValueStatus.CURRENT),
        ("Venado", ValueStatus.RETIRED),
    ]


def test_a_species_carries_its_scientific_name_and_rank_and_another_value_carries_neither() -> None:
    species, plain = _value("Tapir"), _value("Hembra")
    taxa = {species.id: Taxon("Tapirus pinchaque", TaxonRank.SPECIES)}

    listed = job_values([species, plain], taxa)

    assert [(each.name, each.scientific_name, each.rank) for each in listed] == [
        ("Hembra", None, None),
        ("Tapir", "Tapirus pinchaque", TaxonRank.SPECIES),
    ]


def test_a_name_comes_as_its_author_wrote_it_with_each_translation_beside_it() -> None:
    wording = MultilingualText(
        "Tapir de montaña",
        InterfaceLanguage.SPANISH,
        {InterfaceLanguage.ENGLISH: "Mountain tapir"},
    )

    (listed,) = job_values([_value(wording)], {})

    assert listed.name == "Tapir de montaña"
    assert listed.name_translations == (
        LocalisedText(language=InterfaceLanguage.ENGLISH, text="Mountain tapir"),
    )
