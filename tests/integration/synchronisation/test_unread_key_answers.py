"""An answer to a new key whose file no exchange has read back, and that may never arrive.

Greta coordinates, Mía annotates and Nora joins; all three are invented. Greta's computer answers
Nora's key, and its copy of the answer's file goes once the store has the file. Until an exchange
reads the file back, somebody can delete or edit it there (UC-10 E13, E14). The connection can also
drop before the answer leaves, and PACHA then takes back an answer that Greta gave by hand (UC-01
E6).
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final, NoReturn

import pytest

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.records import Record
from pacha.synchronisation import records
from pacha.synchronisation.given_answers import KeyAnswerRows
from pacha.synchronisation.key_trust import KeyTrust
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.bus import PowerCutError
from tests.support.exchange_world import Computer
from tests.support.membership import grant, person_of
from tests.support.named_writers import KeyOffice, counted, key_office

_STAMPED: Final = [records.COUNTERSIGNATURE]
_REFUSED: Final = [records.REGISTRATION_REJECTION]
_STOLEN: Final = "the coordinator heard that the laptop was stolen"


@pytest.fixture
def office(tmp_path: Path) -> Iterator[KeyOffice]:
    with key_office(tmp_path) as opened:
        yield opened


def _path_of_the_file_that_greta_sends(office: KeyOffice) -> str:
    """Let Greta's computer synchronise, and give the store's path of the one file that it sent."""
    before = set(office.paths_of(office.greta))
    office.synchronise(office.greta)
    (path,) = set(office.paths_of(office.greta)) - before
    return path


def _nora_s_laptop_that_greta_refused_in_vain(office: KeyOffice) -> Computer:
    """Let Greta refuse by hand a key that the check would countersign, and lose her refusal.

    Nora registers the key from her own account. The file of the refusal goes up, and somebody
    deletes it from the store before any computer reads it.
    """
    office.record_person("nora")
    laptop = office.add_computer("nora")
    office.only_receive(office.greta)
    office.answer_by_hand(office.greta, laptop.key, refusal=_STOLEN)

    def lose_the_connection() -> NoReturn:
        message = "an invented silence"
        raise CloudStoreUnreachableError(message)

    with pytest.MonkeyPatch.context() as patch:
        # The file goes up first, and the connection drops before the exchange receives.
        patch.setattr(office.greta.incoming, "receive", lose_the_connection)
        path = _path_of_the_file_that_greta_sends(office)
    del office.world.store.files[path]
    return laptop


# The store lost the file of an answer ------------------------------------------------------------


@pytest.mark.parametrize("loss", ["deleted", "edited"])
def test_a_key_whose_countersignature_the_store_lost_counts_after_the_next_exchange(
    office: KeyOffice, loss: str
) -> None:
    office.record_person("nora")
    nora = office.sign_up("nora")
    nora.append(3)
    office.synchronise(nora, office.mia)
    path = _path_of_the_file_that_greta_sends(office)
    files = office.world.store.files
    if loss == "deleted":
        del files[path]
    else:
        files[path] = files[path].replace(nora.key.encode(), office.mia.key.encode())

    office.synchronise(office.greta, office.mia)

    assert office.answers_about(nora.key) == _STAMPED
    assert counted(office.mia, nora)[-3:] == ["Answer"] * 3


def test_a_refusal_by_hand_that_the_store_lost_is_given_again_with_its_reason(
    office: KeyOffice,
) -> None:
    laptop = _nora_s_laptop_that_greta_refused_in_vain(office)

    # Greta's second exchange must not give the refusal again, since each copy stays for good.
    office.synchronise(office.greta, office.mia, office.greta)

    (refusal,) = (
        item.record
        for item in office.mia.arrived()
        if item.record.type == records.REGISTRATION_REJECTION
    )
    assert refusal.body["reason"] == _STOLEN
    assert office.answers_about(laptop.key) == _REFUSED


def test_a_power_cut_while_an_answer_is_given_again_does_not_lose_it(office: KeyOffice) -> None:
    laptop = _nora_s_laptop_that_greta_refused_in_vain(office)

    def cut_the_power(*_records: Record) -> NoReturn:
        message = "the power went out before the outbox kept the answer"
        raise PowerCutError(message)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(office.greta.outbox, "append", cut_the_power)
        with pytest.raises(PowerCutError):
            office.synchronise(office.greta)

    office.synchronise(office.greta)

    assert office.answers_about(laptop.key) == _REFUSED


def test_a_lost_refusal_of_a_key_that_another_coordinator_countersigned_is_told_to_nobody(
    office: KeyOffice,
) -> None:
    office.record_person("lena")
    grant(office.greta, person_of("lena"), Role.COORDINATOR, office.world.clock.now())
    lena = office.sign_up("lena")
    office.synchronise(office.greta, lena)
    laptop = _nora_s_laptop_that_greta_refused_in_vain(office)
    office.synchronise(lena)

    office.synchronise(office.greta)

    assert laptop.key in KeyTrust.read(office.greta.own).trusted
    assert office.refusals_told(office.greta) == []


# An answer that no longer stands ------------------------------------------------------------------


# Greta's answer by hand is the opposite of the one that the check gives to a key that this account
# registered under Nora's record.
@pytest.mark.parametrize(
    ("writer", "refusal", "answer"),
    [("nora", _STOLEN, _STAMPED), ("mia", None, _REFUSED)],
    ids=["refusal", "countersignature"],
)
def test_an_answer_by_hand_that_pacha_took_back_leaves_the_key_to_the_check(
    office: KeyOffice, writer: str, refusal: str | None, answer: list[str]
) -> None:
    office.record_person("nora")
    laptop = office.add_computer("nora", account=writer)
    office.only_receive(office.greta)
    with office.greta.outbox.act_needing_store():
        office.answer_by_hand(office.greta, laptop.key, refusal=refusal)
    office.lose_the_connection()
    office.synchronise(office.greta)
    office.world.store.unreachable = False

    office.synchronise(office.greta)

    assert office.answers_about(laptop.key) == answer


@pytest.mark.parametrize("refusal", [_STOLEN, None], ids=["refusal", "countersignature"])
def test_the_answer_of_another_computer_leaves_with_its_file_and_never_reads_as_an_own_one(
    office: KeyOffice, refusal: str | None
) -> None:
    office.record_person("nora")
    laptop = office.add_computer("nora")
    office.only_receive(office.greta)
    office.answer_by_hand(office.greta, laptop.key, refusal=refusal)
    path = _path_of_the_file_that_greta_sends(office)
    office.synchronise(office.mia)
    trust = KeyTrust.read(office.mia.own)
    counted_first = laptop.key in (trust.trusted.keys() | trust.refused.keys())
    answers = KeyAnswerRows(office.mia.own.connection)
    own_while_it_counted = list(answers.not_arrived())
    file = office.mia.store.file_at(path)
    assert file is not None

    # Greta's file named another predecessor than the one that arrived late (UC-10 E14.2).
    office.mia.store.withdraw(file, "an invented break of its series")

    assert counted_first
    assert own_while_it_counted == list(answers.not_arrived()) == []
