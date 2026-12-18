"""A file stamped by one notary gets its second stamp from the next notary, which answers late.

Two notaries that OpenSSL runs on the loopback address stand in for Sectigo and DigiCert, as in
the notary's contract tests. The second refuses every request until it answers again. The list
then asks only the second notary, and the file counts from the later stamp (UC-10 E11.2, D-597).
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import requests

from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.notaries import NotaryList, Rfc3161Notary, Rfc3161StampChecker
from pacha.synchronisation.stamps import arrival_of, encode_stamp
from tests.support.synchronisation import FakeStopwatch, local_notary

FINGERPRINT = Fingerprint(hashlib.sha256(b"an invented record file 0003").hexdigest())
_SERVICE_UNAVAILABLE = 503


@dataclass
class _LateNotary:
    """Refuses every request until ``answering`` is set, then passes it to a real notary."""

    address: str
    answering: bool = False

    def reply(self, query: bytes) -> tuple[int, bytes]:
        if not self.answering:
            return _SERVICE_UNAVAILABLE, b""
        answer = requests.post(
            self.address,
            data=query,
            headers={"Content-Type": "application/timestamp-query"},
            timeout=10.0,
        )
        return answer.status_code, answer.content


def test_the_list_asks_only_the_next_notary_for_the_second_stamp_once_it_answers(
    tmp_path: Path,
) -> None:
    with (
        local_notary(tmp_path / "first") as first,
        local_notary(tmp_path / "second") as second,
    ):
        late = _LateNotary(second.address)
        stopwatch = FakeStopwatch()
        with local_notary(tmp_path / "front", late.reply) as front:
            notaries = NotaryList(
                [
                    Rfc3161Notary("First notary", first.address, [first.root]),
                    Rfc3161Notary("Second notary", front.address, [second.root]),
                ],
                stopwatch,
            )
            alone = notaries.stamp_fingerprint(FINGERPRINT)
            late.answering = True
            # The list asks a notary at most once in 15 seconds (D-371), so a minute passes.
            stopwatch.advance(60.0)
            second_only = notaries.stamp_fingerprint(FINGERPRINT, frozenset({"First notary"}))
        checker = Rfc3161StampChecker(
            {"First notary": [first.root], "Second notary": [second.root]}
        )
        held = [encode_stamp(answer) for answer in alone]
        both = [*held, *(encode_stamp(answer) for answer in second_only)]

    assert [answer.notary for answer in alone] == ["First notary"]
    assert [answer.notary for answer in second_only] == ["Second notary"]
    assert arrival_of(checker, FINGERPRINT, held) is None
    assert arrival_of(checker, FINGERPRINT, both) == max(
        alone[0].stamped_at, second_only[0].stamped_at
    )
