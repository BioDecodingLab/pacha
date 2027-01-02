"""What a coordinator hears of a newcomer whose key a computer countersigned.

Greta coordinates, and Nora signs up although nobody recorded her; every person is invented. Nora's
record waits until the countersignature of her key arrives. Until then the check of the new keys
tells the access check who she is, so she awaits a role and her account is no stranger's (UC-44
E2.4, UC-10 E10).
"""

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import pytest

from pacha.shared_kernel.enumerations import (
    NoticeKind,
    Role,
)
from pacha.synchronisation import records
from pacha.synchronisation.key_check import WRONG_WRITER
from pacha.synchronisation.key_trust import KeyTrust
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    FolderAccess,
    StorageTellsNothingError,
)
from tests.support.membership import grant, person_of, put
from tests.support.named_writers import (
    KeyOffice,
    account_of,
    counted,
    key_office,
    opens_shared,
)

_STAMPED = [records.COUNTERSIGNATURE]


@pytest.fixture
def office(tmp_path: Path) -> Iterator[KeyOffice]:
    with key_office(tmp_path) as opened:
        yield opened


def _awaiting_a_role(office: KeyOffice) -> list[str]:
    """List the members whom the access check knows and who hold no role, as Greta hears it."""
    texts = [
        text
        for (_, kind, _), text in office.told.told.items()
        if kind is NoticeKind.MEMBER_AWAITING_ROLE
    ]
    return [member for text in texts for member in json.loads(text or "")["members"]]


def test_a_newcomer_keeps_her_access_and_awaits_a_role_once_her_key_is_countersigned(
    office: KeyOffice,
) -> None:
    office.hide_contact("nora")
    office.storage.accesses["shared"] = [opens_shared("nora")]
    nora = office.sign_up("nora")

    office.synchronise(office.greta)

    assert _awaiting_a_role(office) == [str(nora.author)]
    # The access check reports every account of the shared folder that is no member's.
    assert NoticeKind.FOLDER_ACCESS not in office.kinds_told()


def test_a_newcomer_whose_contact_has_capital_letters_is_no_stranger(office: KeyOffice) -> None:
    # A coordinator typed the address with capitals, and the storage lists it without them.
    office.storage.write_contact_file(person_of("nora"), "Nora@Example.org")
    office.storage.accesses["shared"] = [opens_shared("nora")]
    nora = office.sign_up("nora")

    office.synchronise(office.greta)

    assert office.answers_about(nora.key) == _STAMPED
    # The access check tells of every account of the folder that it takes for a stranger's.
    assert NoticeKind.FOLDER_ACCESS not in office.kinds_told()


def test_a_member_whom_a_coordinator_recorded_awaits_no_role(office: KeyOffice) -> None:
    office.record_person("felix")
    office.storage.accesses["shared"] = [opens_shared("felix")]
    office.sign_up("felix")
    office.world.silence_notaries()

    # The first exchange answers his key, and the second reads that answer, which still waits.
    office.synchronise(office.greta, office.greta)

    assert NoticeKind.MEMBER_AWAITING_ROLE not in office.kinds_told()


def test_a_counted_key_whose_person_never_signed_up_makes_no_newcomer(office: KeyOffice) -> None:
    # The file registers a key and holds no Person record, so it leaves her without a row.
    office.hide_contact("nora")
    office.storage.accesses["shared"] = [opens_shared("nora")]
    nora = office.add_computer("nora")
    office.synchronise(office.greta, office.greta)
    office.told.told.clear()

    office.synchronise(office.greta)

    assert nora.key in KeyTrust.read(office.greta.own).trusted
    assert _awaiting_a_role(office) == []


@pytest.mark.parametrize("contact", ["lena@example.org", "LENA@EXAMPLE.ORG"])
def test_a_coordinator_keeps_her_folder_when_a_newcomer_shares_her_account(
    office: KeyOffice, contact: str
) -> None:
    office.record_person("lena")
    grant(office.greta, person_of("lena"), Role.COORDINATOR, office.world.clock.now())
    office.synchronise(office.greta)
    office.storage.write_contact_file(person_of("nora"), contact)
    office.storage.accesses["coordinators"] = [opens_shared("lena")]
    nora = office.sign_up("nora", account="lena")

    office.synchronise(office.greta)

    assert office.answers_about(nora.key) == _STAMPED
    assert office.storage.accesses["coordinators"] == [opens_shared("lena")]


def test_a_newcomer_is_no_stranger_while_her_countersignature_waits_for_its_stamps(
    office: KeyOffice,
) -> None:
    (nora,) = office.newcomers_sign_up("nora")
    office.world.silence_notaries()
    office.synchronise(office.greta)
    office.told.told.clear()

    office.synchronise(office.greta)

    assert office.answers_about(nora.key) == _STAMPED
    assert _awaiting_a_role(office) == [str(nora.author)]


@pytest.mark.parametrize("last_act", ["countersignature-by-hand", "answer", "role"])
def test_a_newcomer_is_no_stranger_after_an_exchange_that_a_full_store_stopped(
    office: KeyOffice, last_act: str
) -> None:
    (nora,) = office.newcomers_sign_up("nora")
    if last_act == "countersignature-by-hand":
        # Nobody wrote her contact file yet, and the full store refuses it.
        office.only_receive(office.greta)
        office.answer_by_hand(office.greta, nora.key)
    else:
        office.synchronise(office.greta)
        if last_act == "answer":
            office.greta.append()
        else:
            office.give_mia_a_role()
    office.told.told.clear()
    office.fill_the_store()

    office.synchronise(office.greta)

    assert _awaiting_a_role(office) == [str(nora.author)]
    assert NoticeKind.FOLDER_ACCESS not in office.kinds_told()


def test_a_newcomer_is_no_stranger_while_her_file_waits_behind_a_countersignature_that_arrived(
    office: KeyOffice,
) -> None:
    (nora,) = office.newcomers_sign_up("nora")
    office.synchronise(office.greta)
    office.told.told.clear()
    # The store refuses the last new file. The exchange therefore stops after it received its own
    # countersignature, and before it applies Nora's file.
    last = f"{office.paths_of(nora)[0].rpartition('/')[0]}/zz.jsonl"
    office.world.store.files[last] = b"a file that nobody reads"
    read_file = office.world.store.read_file

    def refuse_the_last(path: str) -> bytes:
        if path == last:
            message = "an invented refusal"
            raise CloudStoreRefusedError(message)
        return read_file(path)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(office.world.store, "read_file", refuse_the_last)
        office.synchronise(office.greta)

    assert counted(office.greta, nora) == []
    assert nora.key in KeyTrust.read(office.greta.own).trusted
    assert _awaiting_a_role(office) == [str(nora.author)]
    assert NoticeKind.FOLDER_ACCESS not in office.kinds_told()


def test_a_newcomer_whose_key_another_coordinator_refused_awaits_no_role(
    office: KeyOffice,
) -> None:
    office.record_person("lena")
    grant(office.greta, person_of("lena"), Role.COORDINATOR, office.world.clock.now())
    # One exchange of this world stamps one file, so the grant goes up before the countersignature.
    office.synchronise(office.greta)
    lena = office.sign_up("lena")
    office.synchronise(office.greta, office.greta, lena)
    (nora,) = office.newcomers_sign_up("nora")
    refusal = {
        "person": str(nora.author),
        "computer_key": nora.key,
        "signed_by": lena.key,
        "reason": WRONG_WRITER,
    }
    put(lena, records.REGISTRATION_REJECTION, {**refusal})
    # Lena's refusal arrives while Greta's own countersignature still waits for its stamps.
    office.world.silence_notaries()
    office.synchronise(office.greta)
    office.world.silence_notaries(silent=False)
    office.synchronise(lena)
    office.world.silence_notaries()
    office.told.told.clear()

    office.synchronise(office.greta)

    assert nora.key in KeyTrust.read(office.greta.own).refused
    assert records.COUNTERSIGNATURE in [record.type for record in office.greta.waiting()]
    assert _awaiting_a_role(office) == []


def test_a_newcomer_is_no_stranger_after_a_silence_about_another_key(office: KeyOffice) -> None:
    office.record_person("felix")
    (nora,) = office.newcomers_sign_up("nora")
    office.world.silence_notaries()
    office.synchronise(office.greta)
    office.told.told.clear()
    felix = office.sign_up("felix")
    office.storage.failure = CloudStoreUnreachableError("an invented silence")

    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == []
    assert _awaiting_a_role(office) == [str(nora.author)]
    assert NoticeKind.FOLDER_ACCESS not in office.kinds_told()


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(CloudStoreError("an invented silence"), id="silent"),
        pytest.param(StorageTellsNothingError("an invented answer"), id="untold"),
    ],
)
def test_no_alert_names_the_account_of_a_newcomer_whose_contact_the_storage_keeps_back(
    office: KeyOffice, error: CloudStoreError
) -> None:
    office.newcomers_sign_up("nora")
    office.world.silence_notaries()
    office.synchronise(office.greta)
    office.told.told.clear()
    contact_file = f"coordinators/people/{person_of('nora')}.json"
    read_file = office.world.store.read_file

    def keep_back(path: str) -> bytes:
        if path == contact_file:
            raise error
        return read_file(path)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(office.world.store, "read_file", keep_back)
        office.synchronise(office.greta)

    assert NoticeKind.FOLDER_ACCESS in office.kinds_told()
    assert not [text for text in office.told.told.values() if account_of("nora") in (text or "")]


def test_a_silence_about_a_newcomer_s_contact_leaves_a_refusal_for_a_later_exchange(
    office: KeyOffice,
) -> None:
    office.record_person("felix")
    (nora,) = office.newcomers_sign_up("nora")
    office.sign_up("felix", account="mia")
    office.synchronise(office.greta)
    office.told.told.clear()
    office.storage.asked.clear()
    office.greta.append()
    office.fill_the_store()
    read_file = office.world.store.read_file

    def fall_silent_at_her_contact(path: str) -> bytes:
        if path == f"coordinators/people/{nora.author}.json":
            message = "an invented silence"
            raise CloudStoreError(message)
        return read_file(path)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(office.world.store, "read_file", fall_silent_at_her_contact)
        office.synchronise(office.greta)

    assert office.storage.asked == []


@pytest.mark.parametrize("halfway", [False, True], ids=["from-the-start", "halfway"])
def test_an_exchange_that_lost_the_connection_asks_for_no_contact_of_a_newcomer(
    office: KeyOffice, caplog: pytest.LogCaptureFixture, *, halfway: bool
) -> None:
    office.newcomers_sign_up("nora")
    office.synchronise(office.greta)

    def lose_the_connection() -> NoReturn:
        office.lose_the_connection()
        message = "an invented silence"
        raise CloudStoreUnreachableError(message)

    with (
        pytest.MonkeyPatch.context() as patch,
        caplog.at_level(logging.WARNING, logger="pacha"),
    ):
        if halfway:
            # The store lists its files and then answers no more, so the exchange counts as
            # stopped and not as one that reached no store (UC-10 E2.1).
            patch.setattr(office.greta.incoming, "receive", lose_the_connection)
        else:
            office.lose_the_connection()
        office.synchronise(office.greta)

    # Each question that the silent store leaves without an answer gives one line.
    assert not [line for line in caplog.messages if line.startswith("the check leaves")]


@pytest.mark.parametrize(
    ("error", "recorded"),
    [
        pytest.param(StorageTellsNothingError("an invented answer"), 1, id="untold"),
        pytest.param(CloudStoreError("an invented silence"), 0, id="silent"),
    ],
)
def test_an_error_about_one_newcomer_s_contact_stops_neither_the_exchange_nor_another_answer(
    office: KeyOffice, error: CloudStoreError, recorded: int
) -> None:
    # Greta countersigned both keys by hand, and the storage fails at the first contact. An answer
    # without the contact leaves the second one to read, and a silence leaves both for later.
    newcomers = office.newcomers_sign_up("nora", "felix")
    office.only_receive(office.greta)
    for newcomer in newcomers:
        office.answer_by_hand(office.greta, newcomer.key)
    office.world.silence_notaries()
    accesses_of, errors = office.storage.accesses_of, [error]

    def fail_once(folder: str) -> list[FolderAccess]:
        if errors:
            raise errors.pop()
        return accesses_of(folder)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(office.storage, "accesses_of", fail_once)
        office.synchronise(office.greta)

    assert not errors
    files = [office.contact_file_of(name) for name in ("nora", "felix")]
    assert len(files) - files.count(None) == recorded
    assert len(_awaiting_a_role(office)) == recorded


def test_the_contact_of_a_newcomer_whom_greta_countersigned_by_hand_is_recorded(
    office: KeyOffice,
) -> None:
    (nora,) = office.newcomers_sign_up("nora")
    office.only_receive(office.greta)
    office.answer_by_hand(office.greta, nora.key)
    office.world.silence_notaries()

    office.synchronise(office.greta)

    assert str(account_of("nora")).encode() in (office.contact_file_of("nora") or b"")
