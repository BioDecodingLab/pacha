"""The commitment that the founder writes reaches the form of sign-up on a second computer.

The founder writes the text on her computer, and the running core files its record in the shared
folder, which a person reads before she has a role (UC-46 main.4, D-959). A second computer of
the organisation receives the record, whose arrival its bus hands to the module's handler over its
own SQLite file (D-1056, D-1057). There, ``get_sign_up_prefill`` and ``OrganisationView`` read the
text that a person accepts at sign-up (UC-44 main.3).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.local_api.core import folder_rule_of
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import OrganisationView, OwnerFile
from pacha.synchronisation.records import CONFIDENTIALITY_COMMITMENT
from tests.support.bus import arrival
from tests.support.founding import FoundingWorld
from tests.support.people import founded_world, joining_world, organisation_of, waiting_of

_TEXT: Final = "Guardo en reserva a toda persona que muestre una foto o un vídeo."
_SHARED: Final = SharedFolder(folder="shared", shared_by="Highland Nature Trust")
_COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="Highland Nature Trust")
_OTHER: Final = OrganisationId(uuid.UUID("5e0f1a2b-3c4d-4e5f-8a6b-7c8d9e0f1a2b"))


@contextmanager
def _written_beside_a_second_computer(folder: Path) -> Iterator[tuple[FoundingWorld, Record]]:
    # The founder writes the text on the office computer, and the laptop has not received it.
    (folder / "office").mkdir()
    (folder / "laptop").mkdir()
    with (
        founded_world(folder / "office") as (office, founder),
        joining_world(folder / "laptop", office) as laptop,
    ):
        office.service.write_confidentiality_commitment(founder, _TEXT)
        (written,) = waiting_of(office, CONFIDENTIALITY_COMMITMENT)
        yield laptop, written


def _receive(world: FoundingWorld, record: Record) -> None:
    world.arrivals.land(arrival(record, 1))
    world.bus.catch_up()


def _view_of(world: FoundingWorld) -> OrganisationView:
    return OrganisationView(OwnerFile.of(world.folder, Module.SYNCHRONISATION))


def test_the_running_core_files_the_commitment_in_the_shared_folder(tmp_path: Path) -> None:
    folders = {
        FolderKind.SHARED_FOLDER: _SHARED,
        FolderKind.COORDINATORS_FOLDER: _COORDINATORS,
    }
    with founded_world(tmp_path) as (office, founder):
        office.service.write_confidentiality_commitment(founder, _TEXT)

        (written,) = waiting_of(office, CONFIDENTIALITY_COMMITMENT)
        assert folder_rule_of(folders).folder_of(written) == _SHARED


def test_a_second_computer_gives_at_sign_up_the_text_that_the_founder_wrote(
    tmp_path: Path,
) -> None:
    with _written_beside_a_second_computer(tmp_path) as (laptop, written):
        organisation = organisation_of(laptop)

        _receive(laptop, written)

        texts = (
            laptop.service.get_sign_up_prefill(None, organisation).commitment_text,
            _view_of(laptop).commitment_text(organisation),
        )
        assert texts == (_TEXT, _TEXT)


def test_the_view_gives_no_text_to_another_organisation(tmp_path: Path) -> None:
    with _written_beside_a_second_computer(tmp_path) as (laptop, written):
        _receive(laptop, written)

        assert _view_of(laptop).commitment_text(_OTHER) == ""
