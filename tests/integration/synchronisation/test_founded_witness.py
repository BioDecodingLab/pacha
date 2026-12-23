"""The running core's exchange witnesses a pending file and counts it from a valid witness (D-908).

The founder's computer is wired as the core wires it: ``FoundedExchange`` over
``ExchangeServices`` whose ``clock_error`` checks the clock. The founder holds the coordinator
role, and her file holds the row of another key's file that waits for its stamps, which the
witness reads. The send, the author's stamps and the witness share one watch of the notaries, so
the founder's own send tells the witness whether a notary answers. The receiving half reads the
coordinators' roles from her file, so her witness dates a pending file that Iker's computer sent.
Every file is invented.
"""

from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.records import encode_record
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.exchange_store import ExchangeStore, FileState
from pacha.synchronisation.records import WITNESS_RECORD
from pacha.synchronisation.store import MembershipRows
from tests.support.clock_episodes import SetClockError
from tests.support.exchange_world import SHARED, waiting_file
from tests.support.founded_upload import founded_uploader
from tests.support.media_upload import FakeMediaFiles, InlineApart
from tests.support.records import sample_record
from tests.support.synchronisation import FakeCloudStore

_OTHER_KEY: Final = ComputerKeyId("c" * 64)


@pytest.mark.parametrize("answering", [True, False])
def test_the_founders_exchange_witnesses_a_pending_file_only_while_no_notary_answers(
    tmp_path: Path, *, answering: bool
) -> None:
    clock_error = SetClockError()
    with founded_uploader(
        tmp_path, FakeMediaFiles(), InlineApart(), FakeCloudStore(), clock_error=clock_error
    ) as founder:
        line = encode_record(sample_record(key=_OTHER_KEY))
        pending = replace(
            waiting_file("pending", "d" * 64),
            key=_OTHER_KEY,
            folder=SHARED.folder,
            number=1,
            fingerprint=Fingerprint("d" * 64),
            content=b"\n".join((b"{}", line, b"{}")) + b"\n",
        )
        ExchangeStore(founder.own).note_file(pending)
        founder.world.silence_notaries(silent=not answering)

        # The founding records wait in the outbox, so the exchange sends a file and asks the
        # notaries before it witnesses.
        founder.service.synchronise(
            founder.person(), SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )

        witnesses = [r for r in founder.outbox.records_for(SHARED) if r.type == WITNESS_RECORD]
        assert len(witnesses) == (0 if answering else 1)


def test_the_founders_computer_counts_a_pending_file_from_her_own_valid_witness(
    tmp_path: Path,
) -> None:
    records = SynchronisationScope.RECORDS_ONLY
    with founded_uploader(
        tmp_path, FakeMediaFiles(), InlineApart(), FakeCloudStore(), clock_error=SetClockError()
    ) as founder:
        # The founding file goes up with its stamps, so the chain of trust names her key.
        founder.service.synchronise(founder.person(), SynchronisationTrigger.REQUEST, records)
        organisation = MembershipRows(founder.own.connection).organisation_id()
        assert organisation is not None
        iker = founder.world.computer("iker", organisation=organisation)
        founder.world.silence_notaries()
        iker.append()
        iker.synchronise(SynchronisationTrigger.REQUEST, records)
        witnessed_at = founder.world.advance(2)

        # The first exchange witnesses Iker's file, and the second sends the witness, which the
        # receiving half then reads with the coordinators' roles (D-908).
        for _ in range(2):
            founder.service.synchronise(founder.person(), SynchronisationTrigger.REQUEST, records)
            founder.world.advance(2)

        accepted = ExchangeStore(founder.own).files_in(FileState.ACCEPTED)
        assert [file.arrived_at for file in accepted if file.key == iker.key] == [witnessed_at]
