"""The form of sign-up on a computer that holds no record of the organisation (UC-44 main.3).

The new computer reads the store alone: the folder that the person confirmed, the founder's record
files in it and the shared person files. She may still decline, so the form leaves nothing of the
organisation on her computer (UC-44 V2, D-959).
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import SignUpPrefill
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import CloudStoreError, PersonFiles
from pacha.synchronisation.records import (
    CONFIDENTIALITY_COMMITMENT,
    ConfidentialityCommitmentBody,
    new_identifier,
)
from tests.support.founder_files import FounderFiles
from tests.support.founding import FoundingWorld, founding_world
from tests.support.network_drive import founding_file, record_of
from tests.support.people import IRIS, IRIS_ACCOUNT, LENA_ACCOUNT
from tests.support.sign_up_queries import (
    LOOK_ALIKE_ID,
    ORGANISATION,
    ORGANISATION_ID,
    SHARER,
    shared_folder,
)

_TEXT: Final = "Guardo en reserva a las personas que vea en las fotos."


@pytest.fixture
def laptop(tmp_path: Path) -> Iterator[FoundingWorld]:
    """Open an empty computer whose storage shares the organisation's folder with two accounts."""
    with founding_world(tmp_path) as world:
        shared = shared_folder(ORGANISATION, SHARER, "own")
        world.console.shared = {IRIS_ACCOUNT: [shared], LENA_ACCOUNT: [shared]}
        yield world


@pytest.fixture
def root(laptop: FoundingWorld) -> str:
    """Fill the organisation's folder as its founder's computer does, and give its path.

    The founder's second file holds the commitment, and a coordinator recorded Iris, so the folder
    also holds her person file.
    """
    shared = shared_folder(ORGANISATION, SHARER, "own").folder
    root = shared.removesuffix(f"/{SHARED_FOLDER}")
    founder = FounderFiles(laptop.cloud, root, ORGANISATION_ID)
    founding = founding_file(
        shared,
        signer=founder.signer,
        organisation_name=ORGANISATION,
        organisation=ORGANISATION_ID,
    )
    founder.send(founding.records)
    commitment = ConfidentialityCommitmentBody(organisation=ORGANISATION_ID, text=_TEXT)
    founder.send([record_of(founder.signer, CONFIDENTIALITY_COMMITMENT, commitment)])
    iris = PersonId(new_identifier(laptop.clock))
    RcloneStorageProvider(laptop.cloud, (), organisation=WholeFolder(root)).write_person_file(
        PersonFiles(iris, IRIS.full_name, display_name=None, contact=IRIS.contact)
    )
    return root


@pytest.mark.usefixtures("root")
def test_a_person_whom_a_coordinator_recorded_reads_the_text_beside_her_full_name(
    laptop: FoundingWorld,
) -> None:
    before = laptop.snapshot()

    form = laptop.service.get_sign_up_prefill(IRIS_ACCOUNT, ORGANISATION_ID)

    assert form == SignUpPrefill(
        suggested_full_name=IRIS.full_name, recorded_by_coordinator=True, commitment_text=_TEXT
    )
    assert laptop.snapshot() == before


@pytest.mark.usefixtures("root")
def test_a_person_whom_nobody_recorded_reads_the_text_and_writes_her_own_name(
    laptop: FoundingWorld,
) -> None:
    before = laptop.snapshot()

    form = laptop.service.get_sign_up_prefill(LENA_ACCOUNT, ORGANISATION_ID)

    assert form == SignUpPrefill(
        suggested_full_name=None, recorded_by_coordinator=False, commitment_text=_TEXT
    )
    assert laptop.snapshot() == before


def test_on_a_network_drive_the_form_starts_without_a_name(
    laptop: FoundingWorld, root: str
) -> None:
    laptop.service.get_organisation_in_folder(root)
    before = laptop.snapshot()

    form = laptop.service.get_sign_up_prefill(None, ORGANISATION_ID)

    # The drive has no accounts, so nothing tells PACHA that the person is Iris (D-812).
    assert form == SignUpPrefill(
        suggested_full_name=None, recorded_by_coordinator=False, commitment_text=_TEXT
    )
    assert laptop.snapshot() == before


def test_a_store_that_does_not_answer_opens_no_form(laptop: FoundingWorld, root: str) -> None:
    laptop.service.get_organisation_in_folder(root)
    laptop.cloud.unreachable = True

    # An empty text here would let her accept a commitment that she never saw.
    with pytest.raises(CloudStoreError):
        laptop.service.get_sign_up_prefill(None, ORGANISATION_ID)


@pytest.mark.usefixtures("root")
def test_an_organisation_that_no_folder_names_opens_no_form(laptop: FoundingWorld) -> None:
    with pytest.raises(UnknownIdentifierError):
        laptop.service.get_sign_up_prefill(IRIS_ACCOUNT, LOOK_ALIKE_ID)
