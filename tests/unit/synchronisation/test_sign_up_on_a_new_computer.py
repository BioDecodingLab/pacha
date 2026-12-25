"""sign_up on a computer that holds no record of the organisation that a person joins.

The new computer reaches the store alone: the folders shared with her account, their founding
records and the person files in them. The tests read the folder that her person file reaches, the
person whom her records name, this computer's key and the exchange that ends the sign-up (UC-44
main.2 to main.4, D-1119).
"""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import (
    InterfaceLanguage,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import errors
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.exchange_parts import ThisComputer
from pacha.synchronisation.exchange_sources import this_computer
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import CloudStoreError, PersonFiles, SecretStoreError
from pacha.synchronisation.records import (
    COMPUTER_KEY_REGISTRATION,
    PERSON,
    PersonBody,
    new_identifier,
    read_body,
)
from tests.support.founding import SHARED, FoundingWorld, NotedExchange, founding_world
from tests.support.network_drive import FoundingFile
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    LENA_ACCOUNT,
    ORGANISATION_ROOT,
    add_person,
    deliver,
    founded_world,
    joining_world,
    organisation_of,
    person_ids,
    sign_up_request,
    storage_of,
)
from tests.support.sign_up_queries import (
    FORGED_FOLDER,
    FORGER,
    LOOK_ALIKE,
    LOOK_ALIKE_ID,
    ORGANISATION,
    ORGANISATION_ID,
    SHARER,
    code_for,
    write_folder,
    write_forged_folder,
)

_OWN: Final = (ORGANISATION_ID, ORGANISATION)
_REQUEST: Final = sign_up_request(ORGANISATION_ID)


@pytest.fixture
def exchange() -> NotedExchange:
    return NotedExchange()


@pytest.fixture
def laptop(tmp_path: Path, exchange: NotedExchange) -> Iterator[FoundingWorld]:
    with founding_world(tmp_path, exchange=exchange) as world:
        yield world


def _share_own_folder(world: FoundingWorld, tag: str = "own") -> tuple[str, FoundingFile]:
    """Share the organisation's folder with Iris, and give its «PACHA · name» and its founding."""
    folder, written = write_folder(world, _OWN, SHARER, tag)
    world.console.shared.setdefault(IRIS_ACCOUNT, []).append(folder)
    return folder.folder.removesuffix(f"/{SHARED_FOLDER}"), written


def _write_file_elsewhere(
    world: FoundingWorld,
    root: str,
    *,
    contact: str = IRIS.contact,
    display_name: str | None = None,
) -> PersonId:
    """Write a person file as another computer does, whose record never came here.

    By default the file is the one that a coordinator writes when she records Iris.
    """
    person = PersonId(new_identifier(world.clock))
    RcloneStorageProvider(world.cloud, (), organisation=WholeFolder(root)).write_person_file(
        PersonFiles(
            person=person, full_name=IRIS.full_name, display_name=display_name, contact=contact
        )
    )
    world.clock.advance(dt.timedelta(seconds=1))
    return person


def _made(world: FoundingWorld, kind: str) -> list[Record]:
    return [record for record in world.outbox.records_for(SHARED) if record.type == kind]


def _person_of_the_sign_up(world: FoundingWorld) -> PersonBody:
    (record,) = _made(world, PERSON)
    return read_body(PersonBody, record)


def _folders_with_a_file_of(world: FoundingWorld, person: PersonId) -> list[str]:
    end = f"/{SHARED_FOLDER}/people/{person}.json"
    return [path.removesuffix(end) for path in world.cloud.files if path.endswith(end)]


def test_she_joins_through_the_folder_whose_valid_founding_record_names_the_organisation(
    laptop: FoundingWorld,
) -> None:
    other, _ = write_folder(laptop, (LOOK_ALIKE_ID, LOOK_ALIKE), SHARER, "other")
    write_forged_folder(laptop, ORGANISATION_ID)
    laptop.console.shared[IRIS_ACCOUNT] = [other, FORGED_FOLDER]
    root, _ = _share_own_folder(laptop)

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    person = _person_of_the_sign_up(laptop)
    assert person.organisation == ORGANISATION_ID
    assert _folders_with_a_file_of(laptop, person.person) == [root]


def test_no_shared_folder_that_names_the_organisation_refuses_and_records_nothing(
    laptop: FoundingWorld, exchange: NotedExchange
) -> None:
    write_forged_folder(laptop, ORGANISATION_ID)
    laptop.console.shared[IRIS_ACCOUNT] = [FORGED_FOLDER]

    with pytest.raises(UnknownIdentifierError):
        laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    assert laptop.outbox.records_for(SHARED) == []
    assert laptop.secrets.keys == {}
    assert exchange.runs == []


def _share_twin_folder(world: FoundingWorld) -> str:
    """Share a forger's folder with Iris, and give the code that he sends her.

    The forger founds a folder that names the organisation under his own key, so its founding
    record checks as the organisation's own does, and only a code tells the two apart (UC-44 E12,
    D-772).
    """
    twin, written = write_folder(world, _OWN, FORGER, "twin")
    world.console.shared.setdefault(IRIS_ACCOUNT, []).append(twin)
    return code_for(written, ORGANISATION_ID)


def test_two_founders_folders_that_no_code_tells_apart_refuse_the_sign_up(
    laptop: FoundingWorld,
) -> None:
    _share_twin_folder(laptop)
    _share_own_folder(laptop)

    with pytest.raises(UnknownIdentifierError):
        laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    assert laptop.outbox.records_for(SHARED) == []


def test_of_two_founders_folders_she_joins_the_one_that_her_join_code_matched(
    laptop: FoundingWorld,
) -> None:
    _share_twin_folder(laptop)
    root, written = _share_own_folder(laptop)
    laptop.service.list_organisations_found(IRIS_ACCOUNT, {code_for(written, ORGANISATION_ID)})

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    person = _person_of_the_sign_up(laptop).person
    assert _folders_with_a_file_of(laptop, person) == [root]


def test_the_folder_of_the_code_that_she_pasted_last_replaces_the_one_shown_before(
    laptop: FoundingWorld,
) -> None:
    forged_code = _share_twin_folder(laptop)
    root, written = _share_own_folder(laptop)
    laptop.service.list_organisations_found(IRIS_ACCOUNT, {forged_code})
    laptop.service.list_organisations_found(IRIS_ACCOUNT, {code_for(written, ORGANISATION_ID)})

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    person = _person_of_the_sign_up(laptop).person
    assert _folders_with_a_file_of(laptop, person) == [root]


def test_of_two_organisations_shown_she_joins_the_one_that_she_names(
    laptop: FoundingWorld,
) -> None:
    root, written = _share_own_folder(laptop)
    other, others = write_folder(laptop, (LOOK_ALIKE_ID, LOOK_ALIKE), SHARER, "other")
    laptop.console.shared[IRIS_ACCOUNT].append(other)
    codes = {code_for(written, ORGANISATION_ID), code_for(others, LOOK_ALIKE_ID)}
    laptop.service.list_organisations_found(IRIS_ACCOUNT, codes)

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    person = _person_of_the_sign_up(laptop).person
    assert _folders_with_a_file_of(laptop, person) == [root]


def test_a_folder_shown_to_one_account_opens_for_no_other_account(laptop: FoundingWorld) -> None:
    _, written = _share_own_folder(laptop)
    laptop.service.list_organisations_found(IRIS_ACCOUNT, {code_for(written, ORGANISATION_ID)})

    # Nobody shared the folder with Lena's account (UC-44 E4).
    with pytest.raises(UnknownIdentifierError):
        laptop.service.sign_up(LENA_ACCOUNT, _REQUEST)

    assert laptop.outbox.records_for(SHARED) == []


def test_two_folders_under_one_founding_record_serve_her_alike(laptop: FoundingWorld) -> None:
    root, _ = _share_own_folder(laptop)
    laptop.console.shared[IRIS_ACCOUNT] *= 2

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    assert _folders_with_a_file_of(laptop, _person_of_the_sign_up(laptop).person) == [root]


def test_on_a_network_drive_a_sign_up_before_she_opens_a_folder_is_refused(
    laptop: FoundingWorld,
) -> None:
    _share_own_folder(laptop)

    # A drive lists no shared folder, so before she opens one PACHA knows none (UC-44 E3).
    with pytest.raises(UnknownIdentifierError):
        laptop.service.sign_up(None, _REQUEST)

    assert laptop.outbox.records_for(SHARED) == []


def test_on_a_network_drive_she_joins_through_the_folder_that_she_opened(
    laptop: FoundingWorld,
) -> None:
    root, _ = _share_own_folder(laptop)
    laptop.service.get_organisation_in_folder(root)

    laptop.service.sign_up(None, _REQUEST)

    assert _folders_with_a_file_of(laptop, _person_of_the_sign_up(laptop).person) == [root]


def _sign_up_while_the_secure_store_refuses(
    world: FoundingWorld, monkeypatch: pytest.MonkeyPatch, account: StorageAccountId | None
) -> None:

    def refuse(_key: object) -> None:
        message = "the secure store is set to refuse"
        raise SecretStoreError(message)

    with monkeypatch.context() as refusing:
        refusing.setattr(world.secrets, "store_key", refuse)
        with pytest.raises(SecretStoreError):
            world.service.sign_up(account, _REQUEST)


@pytest.mark.parametrize("account", [IRIS_ACCOUNT, None], ids=["an account", "a network drive"])
def test_a_secure_store_that_refuses_her_key_leaves_the_shared_folder_as_it_was(
    laptop: FoundingWorld, monkeypatch: pytest.MonkeyPatch, account: StorageAccountId | None
) -> None:
    # No record would name the person of a file left there, so nothing could erase it, and every
    # new computer would refuse her own display name (UC-44 E6, D-770).
    root, _ = _share_own_folder(laptop)
    laptop.service.get_organisation_in_folder(root)
    files = dict(laptop.cloud.files)

    _sign_up_while_the_secure_store_refuses(laptop, monkeypatch, account)

    assert laptop.cloud.files == files


def test_after_a_drive_kept_her_file_and_its_answer_was_lost_her_display_name_stays_hers(
    laptop: FoundingWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = _share_own_folder(laptop)
    laptop.service.get_organisation_in_folder(root)
    keep_file = laptop.cloud.write_file

    def keep_without_an_answer(path: str, content: bytes) -> None:
        keep_file(path, content)
        message = "the answer of the store is set to be lost"
        raise CloudStoreError(message)

    with monkeypatch.context() as losing:
        losing.setattr(laptop.cloud, "write_file", keep_without_an_answer)
        with pytest.raises(CloudStoreError):
            laptop.service.sign_up(None, _REQUEST)

    # The file of the first try names no account on a network drive (UC-44 E3).
    laptop.service.sign_up(None, _REQUEST)

    assert _person_of_the_sign_up(laptop).display_name == _REQUEST.display_name
    assert len(laptop.cloud.list_files(f"{root}/{SHARED_FOLDER}/people")) == 2


def test_after_a_sign_up_that_failed_she_may_join_another_organisation(
    laptop: FoundingWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _share_own_folder(laptop)
    other, _ = write_folder(laptop, (LOOK_ALIKE_ID, LOOK_ALIKE), SHARER, "other")
    laptop.console.shared[IRIS_ACCOUNT].append(other)
    _sign_up_while_the_secure_store_refuses(laptop, monkeypatch, IRIS_ACCOUNT)

    laptop.service.sign_up(IRIS_ACCOUNT, sign_up_request(LOOK_ALIKE_ID))

    person = _person_of_the_sign_up(laptop)
    assert person.organisation == LOOK_ALIKE_ID
    assert _folders_with_a_file_of(laptop, person.person) == [
        other.folder.removesuffix(f"/{SHARED_FOLDER}")
    ]


def test_a_store_that_holds_an_organisation_refuses_a_sign_up_for_another(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (office, _):
        folder, _ = write_folder(office, _OWN, SHARER, "own")
        office.console.shared[IRIS_ACCOUNT] = [folder]
        before = office.outbox.records_for(SHARED)

        with pytest.raises(UnknownIdentifierError):
            office.service.sign_up(IRIS_ACCOUNT, _REQUEST)

        assert organisation_of(office) != ORGANISATION_ID
        assert office.outbox.records_for(SHARED) == before


def test_the_person_of_the_matching_file_is_hers_before_her_record_arrives(
    laptop: FoundingWorld,
) -> None:
    root, _ = _share_own_folder(laptop)
    recorded = _write_file_elsewhere(laptop, root)

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    # The one Person record writes her name and language alone, so the coordinator's record keeps
    # her status and her specialties when it arrives (Q5, Q6; D-810).
    assert _person_of_the_sign_up(laptop) == PersonBody(
        person=recorded,
        organisation=ORGANISATION_ID,
        display_name=_REQUEST.display_name,
        language=InterfaceLanguage.SPANISH,
    )
    assert laptop.own.connection.execute('SELECT "id", "full_name" FROM "person"').fetchall() == [
        (str(recorded), IRIS.full_name)
    ]


def test_of_two_matching_files_the_newer_names_the_person_she_became(
    laptop: FoundingWorld,
) -> None:
    # A person who returns after a removal leaves her old file until the record of the removal
    # arrives, and this computer holds neither record (D-770).
    root, _ = _share_own_folder(laptop)
    older, newer = (_write_file_elsewhere(laptop, root) for _ in range(2))

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    assert older < newer
    assert _person_of_the_sign_up(laptop).person == newer


def test_a_person_whose_record_is_here_wins_over_a_file_whose_person_has_none(
    tmp_path: Path,
) -> None:
    for computer in ("office", "laptop"):
        (tmp_path / computer).mkdir()
    with founded_world(tmp_path / "office") as (office, founder):
        # The first file that the lookup reads is the older one, since an identifier starts with
        # the time of its making and names the file.
        older = _write_file_elsewhere(office, ORGANISATION_ROOT)
        recorded = add_person(office, founder, IRIS)
        with joining_world(tmp_path / "laptop", office) as new_computer:
            request = sign_up_request(organisation_of(new_computer))

            new_computer.service.sign_up(IRIS_ACCOUNT, request)

            signed_up = person_ids(new_computer)

    assert older < recorded
    assert signed_up == [founder, recorded]


@pytest.mark.parametrize("account", [IRIS_ACCOUNT, None], ids=["an account", "a network drive"])
def test_a_display_name_in_the_file_of_another_member_is_refused_before_any_write(
    laptop: FoundingWorld, exchange: NotedExchange, account: StorageAccountId | None
) -> None:
    # This computer holds no record of Lena before its first exchange (UC-44 E6).
    root, _ = _share_own_folder(laptop)
    _write_file_elsewhere(
        laptop, root, contact=str(LENA_ACCOUNT), display_name=_REQUEST.display_name
    )
    laptop.service.get_organisation_in_folder(root)
    files = dict(laptop.cloud.files)

    with pytest.raises(errors.DisplayNameInUse):
        laptop.service.sign_up(account, _REQUEST)

    assert laptop.outbox.records_for(SHARED) == []
    assert laptop.cloud.files == files
    assert laptop.secrets.keys == {}
    assert exchange.runs == []


def test_the_display_name_in_an_older_file_of_her_own_stays_hers(laptop: FoundingWorld) -> None:
    # She used the name before a coordinator deleted her, and that file still waits for its
    # erasure when the coordinator records her again (D-770).
    root, _ = _share_own_folder(laptop)
    _write_file_elsewhere(laptop, root, display_name=_REQUEST.display_name)
    recorded = _write_file_elsewhere(laptop, root)

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    assert _person_of_the_sign_up(laptop).person == recorded


def test_a_display_name_in_her_older_file_and_in_another_member_s_is_refused(
    laptop: FoundingWorld,
) -> None:
    # A coordinator deleted Iris, Lena took the free name, and a coordinator recorded Iris again.
    root, _ = _share_own_folder(laptop)
    _write_file_elsewhere(laptop, root, display_name=_REQUEST.display_name)
    _write_file_elsewhere(
        laptop, root, contact=str(LENA_ACCOUNT), display_name=_REQUEST.display_name
    )
    _write_file_elsewhere(laptop, root)

    with pytest.raises(errors.DisplayNameInUse):
        laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    assert laptop.outbox.records_for(SHARED) == []


def test_the_old_file_of_a_deleted_person_names_nobody_where_her_removal_arrived(
    tmp_path: Path,
) -> None:
    for computer in ("office", "laptop"):
        (tmp_path / computer).mkdir()
    with founded_world(tmp_path / "office") as (office, founder):
        deleted = add_person(office, founder, IRIS)
        office.service.delete_person(founder, deleted)
        # The store may hold her file again, as after a restore of the folder (D-228).
        storage_of(office).write_person_file(
            PersonFiles(
                person=deleted, full_name=IRIS.full_name, display_name=None, contact=IRIS.contact
            )
        )
        with joining_world(tmp_path / "laptop", office) as new_computer:
            new_computer.service.sign_up(
                IRIS_ACCOUNT, sign_up_request(organisation_of(new_computer))
            )

            signed_up = person_ids(new_computer)

    assert deleted not in signed_up
    assert len(signed_up) == 2


def test_the_sign_up_ends_with_an_exchange_of_the_records(
    laptop: FoundingWorld, exchange: NotedExchange
) -> None:
    _share_own_folder(laptop)

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    member = _person_of_the_sign_up(laptop).person
    assert exchange.runs == [
        (member, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY)
    ]


@pytest.mark.parametrize(
    "failure",
    [CloudStoreError("the store does not answer"), SecretStoreError("the store is locked")],
    ids=["the cloud store", "the secure store"],
)
def test_a_sign_up_stands_when_its_exchange_fails(
    laptop: FoundingWorld, exchange: NotedExchange, failure: Exception
) -> None:
    _share_own_folder(laptop)
    exchange.failure = failure

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    assert len(exchange.runs) == 1
    assert len(_made(laptop, COMPUTER_KEY_REGISTRATION)) == 1


def test_this_computer_is_known_by_the_sign_up_s_key_before_any_record_arrives(
    laptop: FoundingWorld,
) -> None:
    _share_own_folder(laptop)
    before = this_computer(laptop.own, laptop.secrets)

    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)

    (key,) = laptop.secrets.keys
    assert before is None
    assert this_computer(laptop.own, laptop.secrets) == ThisComputer(ORGANISATION_ID, key)


def test_the_founding_record_names_the_organisation_of_a_key_whose_person_was_deleted(
    tmp_path: Path, laptop: FoundingWorld
) -> None:
    _share_own_folder(laptop)
    laptop.service.sign_up(IRIS_ACCOUNT, _REQUEST)
    (key,) = laptop.secrets.keys
    # Deleting a person removes her row and leaves her key's (D-228).
    with laptop.own.transaction() as connection:
        connection.execute('DELETE FROM "person"')
    without_a_founding = this_computer(laptop.own, laptop.secrets)
    office_folder = tmp_path / "office"
    office_folder.mkdir()
    with founded_world(office_folder) as (office, _):
        deliver(office, laptop)
        organisation = organisation_of(office)

    found = this_computer(laptop.own, laptop.secrets)

    assert without_a_founding is None
    assert found == ThisComputer(organisation, key)
