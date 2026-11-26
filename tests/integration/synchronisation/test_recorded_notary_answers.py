"""The recorded answers of PACHA's six notaries read and check without the network.

Each file of tests/fixtures/notaries/ holds one answer of one listed notary, recorded on 26
November 2026 over the SHA-256 of an invented text, exactly as the notary sent it. Four answers
carry their certificates out of DER order, which rfc3161-client refuses unless PACHA reorders
them first. A stamp checks at its own time (D-599), so the recordings keep checking after their
certificates expire.
"""

import datetime as dt
import hashlib
from pathlib import Path
from typing import Final

import pytest
from rfc3161_client import decode_timestamp_response

from pacha.local_api.core import NO_STORE_SIGNED_IN
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.notaries import (
    PACHA_NOTARIES,
    ListedNotary,
    Rfc3161StampChecker,
)
from pacha.synchronisation.domain import StampAnswer

RECORDINGS: Final = Path(__file__).parents[2] / "fixtures" / "notaries"
FINGERPRINT: Final = Fingerprint(
    hashlib.sha256(b"An invented record file, stamped once for the tests").hexdigest()
)
RECORDED_ON: Final = dt.date(2026, 11, 26)
# The time of a file's arrival comes from its stamps, never from the sending computer (D-371).
# The claim therefore falls on another day than the recordings, so a checker that returned the
# claim would fail the date check below.
CLAIMED: Final = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)


def _recording(notary: ListedNotary) -> StampAnswer:
    name = notary.name.lower().replace(".", "")
    return StampAnswer(notary.name, CLAIMED, (RECORDINGS / f"{name}.tsr").read_bytes())


@pytest.mark.parametrize("notary", PACHA_NOTARIES, ids=lambda notary: notary.name)
def test_the_recorded_answer_of_each_listed_notary_checks_under_its_root(
    notary: ListedNotary,
) -> None:
    checker = Rfc3161StampChecker.from_table(PACHA_NOTARIES)

    certified = checker.certified_time(FINGERPRINT, _recording(notary))

    assert certified is not None
    assert certified.date() == RECORDED_ON


@pytest.mark.parametrize("notary", PACHA_NOTARIES, ids=lambda notary: notary.name)
def test_the_core_checks_the_stamps_of_every_listed_notary(notary: ListedNotary) -> None:
    assert NO_STORE_SIGNED_IN.stamps.certified_time(FINGERPRINT, _recording(notary))


def test_four_notaries_send_their_certificates_out_of_der_order() -> None:
    refused: list[str] = []
    for notary in PACHA_NOTARIES:
        try:
            decode_timestamp_response(_recording(notary).response)
        except ValueError:
            refused.append(notary.name)

    assert refused == ["Sectigo", "Certum", "DigiCert", "GlobalSign"]


@pytest.mark.parametrize("notary", PACHA_NOTARIES, ids=lambda notary: notary.name)
def test_a_recorded_answer_with_one_byte_changed_is_refused(notary: ListedNotary) -> None:
    recording = _recording(notary)
    at = recording.response.index(bytes.fromhex(FINGERPRINT))
    changed = bytearray(recording.response)
    changed[at] ^= 0x01
    checker = Rfc3161StampChecker.from_table(PACHA_NOTARIES)

    assert (
        checker.certified_time(FINGERPRINT, StampAnswer(notary.name, CLAIMED, bytes(changed)))
        is None
    )


def test_a_recorded_answer_under_another_notarys_root_is_refused() -> None:
    # Each notary takes the root of the next one in the list, so no stamp meets its own root.
    roots = [notary.root for notary in PACHA_NOTARIES]
    shifted = {
        notary.name: [roots[(at + 1) % len(roots)]] for at, notary in enumerate(PACHA_NOTARIES)
    }
    checker = Rfc3161StampChecker(shifted)

    for notary in PACHA_NOTARIES:
        assert checker.certified_time(FINGERPRINT, _recording(notary)) is None, notary.name
