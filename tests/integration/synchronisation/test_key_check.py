"""The check of the new computer keys, over real files, a fake storage and three computers.

Greta coordinates, Mía annotates and Félix joins; all three are invented. Each test runs whole
exchanges, so it shows what a member's computer counts once Greta's computer has answered a key
(UC-10 V6, E15; UC-44 E2, E15; D-954).
"""

import logging
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.shared_kernel.enumerations import (
    NoticeKind,
    Role,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, StorageAccountId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import records
from pacha.synchronisation.key_check import WRONG_WRITER
from pacha.synchronisation.key_trust import KeyTrust
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreUnreachableError,
    FileCopy,
)
from tests.support.exchange_world import ORGANISATION, Computer
from tests.support.membership import grant, person_of, put, revoke
from tests.support.named_writers import (
    KeyOffice,
    account_of,
    counted,
    key_office,
    new_person,
    opens_shared,
)

_STAMPED = [records.COUNTERSIGNATURE]
_REFUSED = [records.REGISTRATION_REJECTION]
_THREE_ANSWERS = ["Answer"] * 3
_SILENCES = [
    pytest.param(CloudStoreUnreachableError("an invented silence"), id="rclone-silent"),
    # rclone answers in the place of a storage that it cannot reach, with a plain error.
    pytest.param(CloudStoreError("an invented storage out of reach"), id="storage-silent"),
]


@pytest.fixture
def office(tmp_path: Path) -> Iterator[KeyOffice]:
    with key_office(tmp_path) as opened:
        yield opened


def _second_copy(office: KeyOffice, of: Computer, account: StorageAccountId | None) -> str:
    """Put a copy of a computer's first file beside it, which the check reads before the file.

    Args:
        office: The office.
        of: The computer whose file it copies.
        account: The account that wrote the copy; None where the storage names nobody.

    Returns:
        The path of the copy.
    """
    path = office.paths_of(of)[0]
    copy = path.replace(".jsonl", " (1).jsonl")
    office.world.store.files[copy] = office.world.store.files[path]
    office.storage.copies[copy] = account
    return copy


# A web storage names the writer ----------------------------------------------------------------


def test_the_answers_of_a_recorded_member_count_everywhere_after_one_exchange_of_a_coordinator(
    office: KeyOffice,
) -> None:
    office.record_person("felix")
    felix = office.sign_up("felix")
    felix.append(3)
    office.synchronise(felix, office.mia)
    before = counted(office.mia, felix)

    office.synchronise(office.greta, office.mia)

    assert before == []
    assert counted(office.mia, felix)[-3:] == _THREE_ANSWERS
    assert office.answers_about(felix.key) == _STAMPED


def test_the_check_finds_and_keeps_the_contact_of_a_person_whom_nobody_recorded(
    office: KeyOffice,
) -> None:
    office.hide_contact("felix")
    office.storage.accesses["shared"] = [opens_shared("mia"), opens_shared("felix")]
    felix = office.sign_up("felix")

    office.synchronise(office.greta)

    contact = office.world.store.files[f"coordinators/people/{felix.author}.json"]
    assert str(account_of("felix")).encode() in contact
    assert office.answers_about(felix.key) == _STAMPED


def test_a_contact_that_differs_in_its_case_alone_is_the_writer_s_account(
    office: KeyOffice,
) -> None:
    office.record_person("felix", contact="Felix@Example.org")
    felix = office.sign_up("felix")

    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == _STAMPED


def test_a_person_who_was_deleted_and_signs_up_anew_keeps_the_shared_folder(
    office: KeyOffice,
) -> None:
    # One person holds Félix's old record and Nora's new one, under Félix's account (UC-36 E13).
    # Greta's computer still keeps that account when it countersigns the new key.
    office.record_person("felix")
    office.hide_contact("nora", account_of("felix"))
    office.storage.accesses["shared"] = [opens_shared("felix")]
    nora = office.sign_up("nora", account="felix")
    removal = {"person": str(person_of("felix")), "organisation": str(ORGANISATION)}
    put(office.greta, records.PERSON_REMOVAL, {**removal})

    office.synchronise(office.greta)

    assert office.answers_about(nora.key) == _STAMPED
    assert office.storage.accesses["shared"] == [opens_shared("felix")]
    assert NoticeKind.FOLDER_ACCESS not in office.kinds_told()


def test_the_key_of_a_removed_person_waits(office: KeyOffice) -> None:
    office.record_person("felix")
    removal = {"person": str(person_of("felix")), "organisation": str(ORGANISATION)}
    put(office.greta, records.PERSON_REMOVAL, {**removal})
    office.synchronise(office.greta)

    felix = office.sign_up("felix")
    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == []


def test_the_key_of_an_anonymised_person_waits_and_her_address_is_written_nowhere(
    office: KeyOffice,
) -> None:
    # Her fingerprint still lies in the shared folder, and her account still opens it.
    office.record_person("felix")
    erased = {"person": str(person_of("felix")), "organisation": str(ORGANISATION)}
    put(office.greta, records.PERSON, {**erased, "anonymised": True})
    office.synchronise(office.greta, office.greta)
    del office.world.store.files[f"coordinators/people/{person_of('felix')}.json"]
    (felix,) = office.newcomers_sign_up("felix")

    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == []
    assert office.contact_file_of("felix") is None


def test_a_damaged_contact_file_keeps_the_key_waiting_and_stays_as_it_is(
    office: KeyOffice,
) -> None:
    (felix,) = office.newcomers_sign_up("felix")
    damaged = b'{"person": "cut in the mid'
    office.world.store.files[f"coordinators/people/{felix.author}.json"] = damaged

    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == []
    assert office.contact_file_of("felix") == damaged


def test_a_file_of_another_name_among_the_contact_files_keeps_no_key_waiting(
    office: KeyOffice,
) -> None:
    for name in ("notes.txt", "Copia de notas.json"):
        office.world.store.files[f"coordinators/people/{name}"] = b"a coordinator's own notes"
    (nora,) = office.newcomers_sign_up("nora")

    office.synchronise(office.greta)

    assert office.answers_about(nora.key) == _STAMPED


def test_a_key_waits_until_the_store_keeps_the_contact_file_of_its_person(
    office: KeyOffice,
) -> None:
    (nora,) = office.newcomers_sign_up("nora")

    def refuse(person: PersonId, contact: str) -> None:
        del person, contact
        message = "an invented full store"
        raise CloudStoreFullError(message)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(office.storage, "write_contact_file", refuse)
        office.synchronise(office.greta)
    without_the_file = office.answers_about(nora.key)
    office.synchronise(office.greta)

    assert without_the_file == []
    assert office.answers_about(nora.key) == _STAMPED
    assert str(account_of("nora")).encode() in (office.contact_file_of("nora") or b"")


def test_one_account_becomes_the_contact_of_one_newcomer_alone(office: KeyOffice) -> None:
    # Nora signs up, and a second key registers in the name of Félix from Nora's account, with
    # Nora's fingerprint in his file. Nobody recorded either of them.
    office.hide_contact("nora")
    office.hide_contact("felix", account_of("nora"))
    office.storage.accesses["shared"] = [opens_shared("nora")]
    keys = [office.sign_up("nora").key, office.sign_up("felix", account="nora").key]

    office.synchronise(office.greta, office.greta)

    answers = [office.answers_about(key) for key in keys]
    assert sorted(answers) == [[], _STAMPED]
    files = [office.contact_file_of(name) for name in ("nora", "felix")]
    assert files.count(None) == 1


def test_the_account_of_an_earlier_newcomer_vouches_for_no_second_one_in_another_case(
    office: KeyOffice,
) -> None:
    # Nora's own record waits for the stamps, so her contact file alone names her account.
    office.storage.write_contact_file(person_of("nora"), "Nora@Example.org")
    nora = office.sign_up("nora")
    office.world.silence_notaries()
    office.synchronise(office.greta)
    shouted = replace(opens_shared("nora"), account=StorageAccountId("NORA@example.org"))
    office.storage.accesses["shared"] = [shouted]
    office.hide_contact("felix", "NORA@example.org")
    felix = office.sign_up("felix", account="nora")

    office.synchronise(office.greta)

    assert office.answers_about(nora.key) == _STAMPED
    assert office.answers_about(felix.key) == []


@pytest.mark.parametrize(
    ("record_type", "told"),
    [(records.PERSON_REMOVAL, {}), (records.PERSON, {"anonymised": True})],
    ids=["removed", "anonymised"],
)
def test_the_contact_file_of_a_person_who_left_keeps_no_account_from_a_newcomer(
    office: KeyOffice, record_type: str, told: dict[str, JsonValue]
) -> None:
    # Nora joins again under a new identifier, with the account that her old file still names.
    before = person_of("nora-before")
    put(office.greta, records.PERSON, new_person(before, "nora"))
    office.synchronise(office.greta, office.greta)
    left: dict[str, JsonValue] = {"person": str(before), "organisation": str(ORGANISATION)}
    put(office.greta, record_type, left | told)
    office.synchronise(office.greta, office.greta)
    office.storage.write_contact_file(before, account_of("nora"))
    (nora,) = office.newcomers_sign_up("nora")

    office.synchronise(office.greta)

    assert office.answers_about(nora.key) == _STAMPED


def test_a_fingerprint_of_somebody_else_s_account_keeps_her_out_of_nothing(
    office: KeyOffice,
) -> None:
    # Mía signs up in the name of Félix with the fingerprint of Nora's address, before Nora does.
    office.hide_contact("felix", account_of("nora"))
    office.storage.accesses["shared"] = [opens_shared("nora")]
    forged = office.sign_up("felix", account="mia")
    office.synchronise(office.greta)
    office.hide_contact("nora")
    nora = office.sign_up("nora")

    office.synchronise(office.greta)

    assert office.answers_about(forged.key) == _REFUSED
    assert office.contact_file_of("felix") is None
    assert office.answers_about(nora.key) == _STAMPED


def test_an_account_that_is_the_contact_of_another_person_vouches_for_no_second_one(
    office: KeyOffice,
) -> None:
    # Mía signs up as an unrecorded Félix and hides her own address in his file. Greta recorded
    # that address with a capital letter.
    office.record_person("mia", contact="Mia@example.org")
    office.hide_contact("felix", account_of("mia"))
    office.storage.accesses["shared"] = [opens_shared("mia")]
    felix = office.sign_up("felix", account="mia")

    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == []


@pytest.mark.parametrize(
    "silent_part", ["storage", "writer", "account", "bytes"], ids=lambda part: f"no-{part}"
)
def test_a_key_waits_while_the_storage_proves_nothing(office: KeyOffice, silent_part: str) -> None:
    office.record_person("felix")
    felix = office.sign_up("felix")
    if silent_part == "storage":
        office.storage.failure = CloudStoreUnreachableError("an invented silence")
    elif silent_part == "writer":
        del office.storage.accounts[felix.key]
    elif silent_part == "account":
        # Nobody recorded her contact, and no account of the folder matches her fingerprint. A
        # group may carry the address, and it names no one person (D-357).
        office.hide_contact("nora")
        group = replace(opens_shared("nora"), audience=records.Audience.GROUP)
        office.storage.accesses["shared"] = [opens_shared("mia"), group]
        felix = office.sign_up("nora")
        del office.storage.accounts[office.world.computers["felix"].key]
    else:
        # Greta's computer holds the first bytes when somebody writes others over them.
        account = office.storage.accounts.pop(felix.key)
        office.synchronise(office.greta)
        office.storage.accounts[felix.key] = account
        files = office.world.store.files
        files[office.paths_of(felix)[0]] = files[office.paths_of(office.greta)[0]]

    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == []


def test_a_key_that_waited_for_a_silent_storage_is_answered_at_the_next_exchange(
    office: KeyOffice,
) -> None:
    office.record_person("felix")
    felix = office.sign_up("felix")
    office.storage.failure = CloudStoreUnreachableError("an invented silence")
    office.synchronise(office.greta)

    office.storage.failure = None
    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == _STAMPED


@pytest.mark.parametrize("silence", _SILENCES)
def test_a_silent_storage_is_asked_about_one_key_alone(
    office: KeyOffice, silence: CloudStoreError
) -> None:
    for name in ("felix", "nora"):
        office.record_person(name)
    for name in ("felix", "nora"):
        office.sign_up(name)
    office.storage.failure = silence

    office.synchronise(office.greta)

    assert len(office.storage.asked) == 1


def _leave_the_first_file_undescribed(office: KeyOffice) -> str:
    """Let the storage describe no longer the file that Greta's computer asks about first.

    Random keys name the files, so only a question tells their order. A silence ends the questions
    of an exchange at the first one, which gives that file's path.
    """
    office.storage.failure = CloudStoreUnreachableError("an invented silence")
    office.synchronise(office.greta)
    office.storage.failure = None
    first = office.storage.asked[-1]
    office.storage.untold.add(first)
    return first


def test_a_file_that_the_storage_does_not_describe_stops_no_other_key(office: KeyOffice) -> None:
    for name in ("felix", "nora"):
        office.record_person(name)
    members = [office.sign_up(name) for name in ("felix", "nora")]
    first = _leave_the_first_file_undescribed(office)

    office.synchronise(office.greta)

    unread, other = sorted(members, key=lambda each: first not in office.paths_of(each))
    assert office.answers_about(unread.key) == []
    assert office.answers_about(other.key) == _STAMPED


def test_the_log_names_the_error_of_a_silent_storage_and_no_account(
    office: KeyOffice, caplog: pytest.LogCaptureFixture
) -> None:
    office.record_person("felix")
    felix = office.sign_up("felix")
    office.storage.failure = CloudStoreUnreachableError(f"no answer about {account_of('felix')}")

    with caplog.at_level(logging.WARNING, logger="pacha"):
        office.synchronise(office.greta)

    (line,) = [each for each in caplog.messages if "unchecked" in each]
    assert line == f"the check leaves the new key {felix.key} unchecked: CloudStoreUnreachableError"


def test_one_copy_by_the_contact_is_enough(office: KeyOffice) -> None:
    office.record_person("felix")
    felix = office.sign_up("felix")
    _second_copy(office, felix, account_of("mia"))

    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == _STAMPED


def test_a_copy_without_a_writer_forbids_a_refusal(office: KeyOffice) -> None:
    office.record_person("nora")
    nora = office.sign_up("nora")
    _second_copy(office, nora, account_of("mia"))
    del office.storage.accounts[nora.key]

    office.synchronise(office.greta)

    assert office.answers_about(nora.key) == []


def test_a_key_stays_countersigned_when_another_account_uploads_its_file_again(
    office: KeyOffice,
) -> None:
    office.record_person("felix")
    felix = office.sign_up("felix")
    office.synchronise(office.greta)

    office.storage.accounts[felix.key] = account_of("mia")
    office.synchronise(office.greta, office.mia, office.greta)

    assert office.answers_about(felix.key) == _STAMPED
    assert felix.key in KeyTrust.read(office.mia.own).trusted


# Another account wrote it ----------------------------------------------------------------------


def _mia_registers_a_key_as_nora(office: KeyOffice) -> Computer:
    office.record_person("nora")
    forged = office.add_computer("nora", account="mia")
    forged.append(3)
    office.synchronise(forged)
    return forged


def _two_forged_keys(office: KeyOffice) -> Sequence[Computer]:
    """Let Mía register one key in the name of Nora and one in the name of Félix."""
    for name in ("nora", "felix"):
        office.record_person(name)
    return [office.add_computer(name, account="mia") for name in ("nora", "felix")]


def test_a_key_in_the_name_of_another_member_is_refused_and_no_record_of_it_counts(
    office: KeyOffice,
) -> None:
    forged = _mia_registers_a_key_as_nora(office)

    office.synchronise(office.greta, office.mia, office.greta)

    assert office.answers_about(forged.key) == _REFUSED
    assert counted(office.mia, forged) == counted(office.greta, forged) == []


def test_a_file_that_names_another_person_proves_nothing_for_the_key(office: KeyOffice) -> None:
    # Mía's key first registers under her own name, in a file that Nora uploads for her, and then
    # under Nora's. Nora's account wrote the first file, and it must not vouch for the second.
    office.record_person("nora")
    forged = office.computer("nora")
    office.storage.accounts[forged.key] = account_of("mia")
    for person in (office.mia.author, forged.author):
        body = {
            "person": str(person),
            "computer": str(ORGANISATION),
            "computer_key": forged.key,
            "public_key": forged.signer.public_key().hex(),
        }
        put(forged, records.COMPUTER_KEY_REGISTRATION, {**body})
        office.synchronise(forged)
    office.storage.copies[office.paths_of(forged)[0]] = account_of("nora")

    office.synchronise(office.greta)

    assert office.answers_about(forged.key) == _REFUSED


def test_a_refusal_of_the_founder_s_key_leaves_it_trusted(office: KeyOffice) -> None:
    office.record_person("lena")
    grant(office.greta, person_of("lena"), Role.COORDINATOR, office.world.clock.now())
    lena = office.sign_up("lena")
    office.synchronise(office.greta, office.greta, lena)
    refusal = {
        "person": str(office.greta.author),
        "computer_key": office.greta.key,
        "signed_by": lena.key,
        "reason": WRONG_WRITER,
    }

    put(lena, records.REGISTRATION_REJECTION, {**refusal})
    office.synchronise(lena, office.greta)

    assert records.REGISTRATION_REJECTION in counted(office.greta, lena)
    assert office.greta.key in KeyTrust.read(office.greta.own).trusted
    assert office.refusals_told(office.greta) == []


def test_a_refusal_wins_over_a_countersignature_of_the_same_key(office: KeyOffice) -> None:
    office.record_person("felix")
    felix = office.sign_up("felix")
    office.synchronise(office.greta, office.mia)
    before = KeyTrust.read(office.mia.own)
    refusal = {
        "person": str(felix.author),
        "computer_key": felix.key,
        "signed_by": office.greta.key,
        "reason": WRONG_WRITER,
    }

    put(office.greta, records.REGISTRATION_REJECTION, {**refusal})
    office.synchronise(office.greta, office.mia)
    after = KeyTrust.read(office.mia.own)

    assert felix.key in before.trusted
    assert felix.key not in after.trusted
    assert after.refused == {felix.key: felix.author}


def test_a_refusal_names_the_check_and_no_account(office: KeyOffice) -> None:
    forged = _mia_registers_a_key_as_nora(office)

    office.synchronise(office.greta)

    office.synchronise(office.mia)
    (refusal,) = (
        item.record
        for item in office.mia.arrived()
        if item.record.type == records.REGISTRATION_REJECTION
    )
    assert refusal.body["reason"] == WRONG_WRITER
    assert refusal.body["computer_key"] == forged.key
    assert "@" not in str(refusal.body)


def test_the_coordinators_read_the_account_and_the_refused_computer_tells_its_person(
    office: KeyOffice,
) -> None:
    forged = _mia_registers_a_key_as_nora(office)

    office.synchronise(office.greta, forged, office.mia, office.greta)

    assert office.refusals_told(office.greta) == [
        {
            "account": account_of("mia"),
            "computer_key": forged.key,
            "person": str(forged.author),
        }
    ]
    assert office.refusals_told(forged) == [{"computer_key": forged.key, "this_computer": True}]
    assert office.refusals_told(office.mia) == []
    # Nobody added this computer, so no notice asks a coordinator to check a new one.
    assert NoticeKind.COMPUTER_ADDED not in office.kinds_told()


def test_a_refusal_whose_account_the_storage_does_not_name_reaches_the_coordinator_without_it(
    office: KeyOffice,
) -> None:
    forged = _mia_registers_a_key_as_nora(office)
    office.synchronise(office.greta)
    office.told.told.clear()
    del office.storage.accounts[forged.key]

    office.synchronise(office.greta)

    assert office.refusals_told(office.greta) == [
        {"computer_key": forged.key, "person": str(forged.author)}
    ]


def test_the_notice_names_the_writer_of_the_next_copy_when_the_first_has_none(
    office: KeyOffice,
) -> None:
    forged = _mia_registers_a_key_as_nora(office)
    office.synchronise(office.greta)
    office.told.told.clear()
    _second_copy(office, forged, None)

    office.synchronise(office.greta)

    assert [told["account"] for told in office.refusals_told(office.greta)] == [account_of("mia")]


@pytest.mark.parametrize("silence", _SILENCES)
def test_a_storage_that_falls_silent_is_asked_about_one_refusal_alone(
    office: KeyOffice, silence: CloudStoreError
) -> None:
    _two_forged_keys(office)
    office.synchronise(office.greta)
    office.told.told.clear()
    before = len(office.storage.asked)
    office.storage.failure = silence

    office.synchronise(office.greta)

    assert len(office.storage.asked) - before == 1


def test_a_file_that_the_storage_does_not_describe_stops_no_other_refusal(
    office: KeyOffice,
) -> None:
    forged = _two_forged_keys(office)
    # The second exchange brings both refusals back, so their order changes no more.
    office.synchronise(office.greta, office.greta)
    office.told.told.clear()
    first = _leave_the_first_file_undescribed(office)

    office.synchronise(office.greta)

    (other,) = [each for each in forged if first not in office.paths_of(each)]
    assert [told["computer_key"] for told in office.refusals_told(office.greta)] == [other.key]


def test_a_check_that_found_the_storage_silent_asks_nothing_about_a_refusal(
    office: KeyOffice,
) -> None:
    _mia_registers_a_key_as_nora(office)
    office.synchronise(office.greta)
    office.told.told.clear()
    office.record_person("felix")
    office.told.told.clear()
    office.sign_up("felix")
    before = len(office.storage.asked)
    office.storage.failure = CloudStoreUnreachableError("an invented silence")

    office.synchronise(office.greta)

    assert len(office.storage.asked) - before == 1


def test_a_refusal_of_a_key_whose_file_never_came_is_told_without_an_account(
    office: KeyOffice,
) -> None:
    nobody = ComputerKeyId("ab" * 32)
    refusal = {
        "person": str(person_of("nora")),
        "computer_key": nobody,
        "signed_by": office.greta.key,
        "reason": WRONG_WRITER,
    }
    put(office.greta, records.REGISTRATION_REJECTION, {**refusal})

    office.synchronise(office.greta, office.greta)

    assert office.refusals_told(office.greta) == [
        {"computer_key": nobody, "person": str(person_of("nora"))}
    ]


def test_a_silent_storage_leaves_the_notice_of_a_refusal_for_a_later_exchange(
    office: KeyOffice,
) -> None:
    forged = _mia_registers_a_key_as_nora(office)
    office.synchronise(office.greta)
    office.told.told.clear()
    office.storage.failure = CloudStoreUnreachableError("an invented silence")
    office.synchronise(office.greta)
    silent = office.refusals_told(office.greta)

    office.storage.failure = None
    office.synchronise(office.greta)
    asked = len(office.storage.asked)
    office.synchronise(office.greta)

    assert silent == []
    assert [told["computer_key"] for told in office.refusals_told(office.greta)] == [forged.key]
    # A listed refusal costs no further question, although its files wait here for good.
    assert len(office.storage.asked) == asked


def test_an_exchange_that_lost_its_connection_asks_no_writer_about_a_refusal(
    office: KeyOffice,
) -> None:
    _mia_registers_a_key_as_nora(office)
    # The second exchange brings Greta's own refusal back, which then stands without a connection.
    office.synchronise(office.greta, office.greta)
    office.told.told.clear()
    asked = len(office.storage.asked)

    office.greta.append()
    office.lose_the_connection()
    office.synchronise(office.greta)

    assert len(office.storage.asked) == asked


# Whose computer answers, and when --------------------------------------------------------------


def test_only_the_computer_of_a_coordinator_answers_a_key(office: KeyOffice) -> None:
    # Lena annotates, and her key counts, so nothing but her role stops her computer.
    office.record_person("lena")
    lena = office.sign_up("lena")
    office.synchronise(office.greta, lena)
    office.record_person("felix")
    felix = office.sign_up("felix")
    office.storage.asked.clear()

    office.synchronise(lena)

    assert lena.key in KeyTrust.read(lena.own).trusted
    assert office.answers_about(felix.key) == []
    assert office.storage.asked == []


def test_a_coordinator_s_computer_whose_own_key_does_not_count_answers_nothing(
    office: KeyOffice,
) -> None:
    office.record_person("lena")
    grant(office.greta, person_of("lena"), Role.COORDINATOR, office.world.clock.now())
    # Greta records Félix before Lena signs up, so no exchange of hers answers Lena's key yet.
    office.record_person("felix")
    lena, felix = office.sign_up("lena"), office.sign_up("felix")

    office.synchronise(lena)
    unproved = office.answers_about(felix.key)
    office.synchronise(office.greta, lena)
    revoke(office.greta, lena.key)
    office.record_person("nora")
    office.synchronise(lena)
    nora = office.sign_up("nora")
    office.synchronise(lena)

    assert unproved == []
    assert office.answers_about(nora.key) == []


def test_an_exchange_that_stopped_before_its_end_answers_no_key(office: KeyOffice) -> None:
    # Greta received the registration while the storage could not say who wrote it.
    office.record_person("felix")
    felix = office.sign_up("felix")
    office.only_receive(office.greta)
    office.greta.append()
    office.fill_the_store()

    office.synchronise(office.greta)

    assert office.answers_about(felix.key) == []


@pytest.mark.parametrize(
    ("writer", "answer"), [("felix", _STAMPED), ("mia", _REFUSED)], ids=["stamped", "refused"]
)
def test_a_key_answered_while_the_store_was_full_gets_no_second_answer(
    office: KeyOffice, writer: str, answer: list[str]
) -> None:
    office.record_person("felix")
    felix = office.sign_up("felix", account=writer)
    account_that_wrote = office.storage.account_that_wrote

    def then_the_store_fills(file: FileCopy) -> StorageAccountId | None:
        office.fill_the_store()
        return account_that_wrote(file)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(office.storage, "account_that_wrote", then_the_store_fills)
        office.synchronise(office.greta)
    waiting = [record.type for record in office.greta.waiting()]
    office.world.store.refuse = None
    office.synchronise(office.greta, office.greta)

    assert waiting == answer
    assert office.answers_about(felix.key) == answer


def test_a_refusal_that_waits_for_its_stamps_is_given_once_and_told_at_once(
    office: KeyOffice,
) -> None:
    forged = _mia_registers_a_key_as_nora(office)
    office.world.silence_notaries()

    office.synchronise(office.greta)
    first = office.refusals_told(office.greta)
    office.told.told.clear()
    office.synchronise(office.greta)

    assert [told["computer_key"] for told in first] == [forged.key]
    assert office.refusals_told(office.greta) == first
    assert office.answers_about(forged.key) == _REFUSED


@pytest.mark.parametrize("stop", [KeyOffice.lose_the_connection, KeyOffice.fill_the_store])
@pytest.mark.parametrize("act", ["answer", "role"])
def test_a_refused_key_is_no_new_computer_after_an_exchange_that_stopped(
    office: KeyOffice, act: str, stop: Callable[[KeyOffice], None]
) -> None:
    _mia_registers_a_key_as_nora(office)
    office.synchronise(office.greta)
    if act == "answer":
        office.greta.append()
    else:
        office.give_mia_a_role()
    stop(office)

    office.synchronise(office.greta)

    assert NoticeKind.COMPUTER_ADDED not in office.kinds_told()


@dataclass
class _SavedRecords:
    """Keeps the type of each record that the bus hands on, as a module's listener hears it."""

    types: list[str] = field(default_factory=list)

    def saved(self, records_of_one_act: Sequence[Record]) -> None:
        self.types += [record.type for record in records_of_one_act]


def test_the_modules_hear_of_an_answer_before_its_file_arrives(office: KeyOffice) -> None:
    office.record_person("felix")
    office.sign_up("felix")
    office.world.silence_notaries()
    heard = _SavedRecords()
    office.greta.bus.listen(heard)

    office.synchronise(office.greta)

    assert records.COUNTERSIGNATURE in heard.types


# One verdict for good --------------------------------------------------------------------------


@settings(max_examples=10, suppress_health_check=[HealthCheck.too_slow])
@given(
    writer=st.sampled_from(["felix", "mia"]),
    turns=st.lists(
        st.sampled_from(["greta", "lena", "silent-greta", "silent-lena", "mia"]), max_size=6
    ),
)
def test_a_key_gets_one_verdict_whatever_the_order_of_the_exchanges(
    tmp_path_factory: pytest.TempPathFactory, writer: str, turns: list[str]
) -> None:
    with key_office(tmp_path_factory.mktemp("office")) as office:
        office.record_person("lena")
        grant(office.greta, person_of("lena"), Role.COORDINATOR, office.world.clock.now())
        lena = office.sign_up("lena")
        office.record_person("felix")
        office.synchronise(office.greta, lena)
        felix = office.sign_up("felix", account=writer)
        people = {"greta": office.greta, "lena": lena, "mia": office.mia}

        for turn in turns:
            silent = turn.startswith("silent-")
            office.storage.failure = CloudStoreUnreachableError("silence") if silent else None
            office.synchronise(people[turn.removeprefix("silent-")])
        office.storage.failure = None
        office.synchronise(*people.values(), office.greta)
        given = office.answers_about(felix.key)
        office.synchronise(*people.values(), office.greta)

        assert set(given) == {
            records.COUNTERSIGNATURE if writer == "felix" else records.REGISTRATION_REJECTION
        }
        assert office.answers_about(felix.key) == given
        # Each computer reads one verdict, whichever coordinator's computer answered first.
        trusts = [KeyTrust.read(each.own) for each in people.values()]
        assert {felix.key in trust.trusted for trust in trusts} == {writer == "felix"}
        assert {felix.key in trust.refused for trust in trusts} == {writer == "mia"}
