"""Test of how this computer reads its records that wait, for the exchange and for a home alike.

A record waits in the outbox, in a file that went up and still lacks its stamps, or in both for a
moment (D-597).
"""

from pacha.shared_kernel.records import encode_record
from pacha.synchronisation.exchange_store import waiting_records_of
from tests.support.answer_history import answer


def test_each_waiting_record_comes_once_in_the_order_made_with_its_last_copy() -> None:
    in_a_file, in_the_outbox, made_later = answer(1, "Se baña"), answer(1, "Bebe"), answer(2)

    found = waiting_records_of(map(encode_record, [made_later, in_a_file, in_the_outbox]))

    assert [waiting.record for waiting in found] == [in_the_outbox, made_later]
