"""Unit tests of the handler that sets the organisation's default licences (UC-11 V4, D-1057).

Each test founds an invented organisation, lets Publication append a licence record, and reads
the licences back through Synchronisation's view, as Publication and the screens do. The licences
change only once the record arrives and counts (D-370), and the record that arrived last gives
them (D-694).
"""

from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import DefaultLicences
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import OrganisationView, OwnerFile
from pacha.synchronisation.licences import LicenceHandler
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import stamp_at
from tests.support.publication import PublicationWorld

FIRST = DefaultLicences(data_licence="CC BY 4.0", media_licence="CC BY-NC 4.0")
SECOND = DefaultLicences(data_licence="CC0 1.0", media_licence="CC BY 4.0")
NONE_SET = DefaultLicences(data_licence="", media_licence="")


def _set(world: PublicationWorld, licences: DefaultLicences) -> Record:
    world.service.set_default_licences(
        world.coordinator, licences.data_licence, licences.media_licence
    )
    return world.outbox.made[-1]


def test_an_organisation_reads_empty_licences_until_it_sets_some(tmp_path: Path) -> None:
    with PublicationWorld.open(tmp_path) as world:
        assert world.licences() == NONE_SET


def test_a_first_pair_counts_once_its_record_arrives(tmp_path: Path) -> None:
    with PublicationWorld.open(tmp_path) as world:
        _set(world, FIRST)
        waiting = world.licences()

        world.arrive()

        assert (waiting, world.licences()) == (NONE_SET, FIRST)


def test_a_second_pair_supersedes_the_first(tmp_path: Path) -> None:
    with PublicationWorld.open(tmp_path, accepting=True) as world:
        _set(world, FIRST)

        _set(world, SECOND)

        assert world.licences() == SECOND


def test_a_record_that_failed_the_arrival_check_keeps_the_licences_in_force(
    tmp_path: Path,
) -> None:
    with PublicationWorld.open(tmp_path, accepting=True) as world:
        _set(world, FIRST)
        world.outbox.accepting = False
        _set(world, SECOND)

        world.arrive(Verdict.NOT_COUNTED)

        assert world.licences() == FIRST


def test_a_second_handing_of_a_record_sets_the_same_licences(tmp_path: Path) -> None:
    with PublicationWorld.open(tmp_path, accepting=True) as world:
        record = _set(world, FIRST)
        handler = LicenceHandler(world.founding.own)
        key = ArrivalKey(stamp_at(99), record.identifier)

        with world.founding.own.connection:
            handler.handle(record.model_copy(update={"verdict": Verdict.COUNTS}), key)

        assert world.licences() == FIRST


@pytest.mark.parametrize(
    "change",
    [
        {"version": 2},
        {"body": {"default_data_licence": 4}},
        {"body": {"default_data_licence": "CC0 1.0"}},
    ],
    ids=["a later version", "a number for a licence", "a body without the media licence"],
)
def test_a_record_that_does_not_read_sets_nothing(
    tmp_path: Path, change: dict[str, object]
) -> None:
    with PublicationWorld.open(tmp_path) as world:
        record = _set(world, SECOND)
        unreadable = record.model_copy(update={**change, "verdict": Verdict.COUNTS})
        handler = LicenceHandler(world.founding.own)

        with world.founding.own.connection:
            handler.handle(unreadable, ArrivalKey(stamp_at(99), record.identifier))

        assert world.licences() == NONE_SET


def test_a_computer_of_no_organisation_has_no_licences(tmp_path: Path) -> None:
    with open_own_file(tmp_path):
        view = OrganisationView(OwnerFile.of(tmp_path, Module.SYNCHRONISATION))

        with pytest.raises(UnknownIdentifierError, match="no organisation"):
            view.default_licences()
