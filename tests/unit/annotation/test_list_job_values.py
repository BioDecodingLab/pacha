"""Unit tests of list_job_values: what an ML practitioner reads of a job's field (UC-28).

Each test arranges a field and its values in Annotation's real SQLite file
(tests/support/job_values.py) and calls the query. The order and the texts of a value have their
own tests in test_job_values.py, so these tests check what only the file decides: which values
the query reads, which of them carry a species, and who may read a restricted field (D-955).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.field_reads import FieldReads
from pacha.annotation.job_values import Taxon
from pacha.shared_kernel.enumerations import FieldReaders, Role, TaxonRank, ValueStatus
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId
from tests.support.annotation import PartitionWorld
from tests.support.job_values import TAPIR_TAXON, JobField


@pytest.fixture(name="job")
def _job(tmp_path: Path) -> Iterator[JobField]:
    with PartitionWorld.open(tmp_path) as world:
        yield JobField.open(world)


def test_current_and_retired_values_both_come_with_their_status(job: JobField) -> None:
    current = job.add("Cóndor")
    retired = job.add("Venado", retired=True)

    listed = job.listed()

    assert [(each.value, each.status) for each in listed] == [
        (current, ValueStatus.CURRENT),
        (retired, ValueStatus.RETIRED),
    ]


def test_a_species_carries_the_scientific_name_and_rank_that_its_row_holds(job: JobField) -> None:
    job.add("Tapir", taxon=TAPIR_TAXON)
    job.add("Zorro", taxon=Taxon("Lycalopex", TaxonRank.GENUS))
    job.add("Hembra")

    listed = job.listed()

    assert [(each.name, each.scientific_name, each.rank) for each in listed] == [
        ("Hembra", None, None),
        ("Tapir", "Tapirus pinchaque", TaxonRank.SPECIES),
        ("Zorro", "Lycalopex", TaxonRank.GENUS),
    ]


def test_a_retired_species_keeps_its_scientific_name_and_rank(job: JobField) -> None:
    # A model's category mapped to a retired species still shows which species that was.
    job.add("Tapir", retired=True, taxon=TAPIR_TAXON)

    (listed,) = job.listed()

    assert (listed.status, listed.scientific_name, listed.rank) == (
        ValueStatus.RETIRED,
        "Tapirus pinchaque",
        TaxonRank.SPECIES,
    )


def test_only_the_values_of_the_job_s_field_come(job: JobField) -> None:
    other = ObservationFieldId(uuid.uuid4())
    job.world.give_field(other, FieldReaders.EVERY_MEMBER)
    mine = job.add("Cóndor")
    job.add("Venado", field=other)

    listed = job.listed()

    assert [each.value for each in listed] == [mine]


def test_a_field_with_no_value_lists_none(job: JobField) -> None:
    assert job.listed() == []


def test_the_taxa_of_a_field_hold_the_species_of_that_field_alone(job: JobField) -> None:
    other = ObservationFieldId(uuid.uuid4())
    job.world.give_field(other, FieldReaders.EVERY_MEMBER)
    mine = job.add("Tapir", taxon=TAPIR_TAXON)
    job.add("Zorro", taxon=Taxon("Lycalopex", TaxonRank.GENUS), field=other)

    taxa = FieldReads(job.world.own.connection).taxa_of(job.field)

    assert taxa == {mine: TAPIR_TAXON}


def _values_read(tmp_path: Path, readers: FieldReaders, beside: tuple[Role, ...]) -> int:
    # The practitioner holds her role and the extra ones, and the field holds one value.
    with PartitionWorld.open(tmp_path) as world:
        job = JobField.open(world, readers, beside)
        job.add("Cóndor")
        return len(job.listed())


@pytest.mark.parametrize(
    ("readers", "beside"),
    [
        (FieldReaders.COORDINATORS_ONLY, ()),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, ()),
        (FieldReaders.COORDINATORS_ONLY, (Role.EXPERT,)),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, (Role.ANNOTATOR,)),
    ],
)
def test_a_restricted_field_lists_no_value_to_a_practitioner_whom_its_readers_do_not_admit(
    tmp_path: Path, readers: FieldReaders, beside: tuple[Role, ...]
) -> None:
    assert _values_read(tmp_path, readers, beside) == 0


@pytest.mark.parametrize(
    ("readers", "beside"),
    [
        (FieldReaders.EVERY_MEMBER, ()),
        (FieldReaders.COORDINATORS_ONLY, (Role.COORDINATOR,)),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, (Role.EXPERT,)),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, (Role.SPECIALIST,)),
    ],
)
def test_a_field_lists_its_values_to_a_practitioner_whom_its_readers_admit(
    tmp_path: Path, readers: FieldReaders, beside: tuple[Role, ...]
) -> None:
    assert _values_read(tmp_path, readers, beside) == 1


def test_a_field_that_the_file_does_not_hold_is_unknown(job: JobField) -> None:
    with pytest.raises(UnknownIdentifierError):
        job.world.service.list_job_values(job.practitioner, ObservationFieldId(uuid.uuid4()))


def test_a_person_that_the_people_view_does_not_hold_is_unknown(job: JobField) -> None:
    with pytest.raises(UnknownIdentifierError):
        job.world.service.list_job_values(PersonId(uuid.uuid4()), job.field)
