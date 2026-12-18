"""A file whose proof changes leaves its place and counts from its new arrival (D-694, D-908).

Each test runs one computer's ``ExchangeStore`` over its own SQLite file. A witness or a stamp
that comes or goes moves an accepted file as a late record moves; ``Incoming`` decides when, and
these tests check what ``ExchangeStore.move`` keeps. Every record and file is invented.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import RefusedActReason
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record, Verdict, encode_record
from pacha.synchronisation.act_check import ActCheck, ActRefusal, ArrivedAct
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    Dating,
    ExchangeStore,
    FileState,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import stamp_at
from tests.support.exchange_world import waiting_file
from tests.support.records import sample_record

_KEY: Final = ComputerKeyId("b" * 64)
_GRANT: Final = "RoleGrant"


class _GrantFirst(ActCheck):
    """Counts an answer only after a counted grant, as a role allows the acts after it (D-370)."""

    @property
    def types(self) -> frozenset[str]:
        """Fold the grants that arrived before the acts judged."""
        return frozenset({_GRANT})

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Refuse each answer that no grant precedes.

        Args:
            earlier: The counted grants before the first act judged.
            arriving: The acts to judge, in arrival order.
            holders: Unused.

        Yields:
            Each act with its refusal, or with None.
        """
        del holders  # The grant alone decides.
        granted = any(True for _ in earlier)
        for act in arriving:
            granted = granted or act.arrival.record.type == _GRANT
            refusal = ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, "no grant came before it")
            yield act, None if granted else refusal


def _settle(
    store: ExchangeStore, name: str, minute: int, record: Record, mark: Dating | None = None
) -> ReceivedFile:
    """Accept a file of one record at a stamp, with its bytes and its mark, and give its row."""
    line = encode_record(record)
    content = b"\n".join((b"{}", line, b"{}")) + b"\n"
    file = replace(waiting_file(name, name.rjust(64, "0")), content=content)
    file = replace(file, key=_KEY, folder="shared", number=1)
    store.settle(file, [ReadRecord.read(line)], stamp_at(minute), mark=mark)
    row = store.file_at(file.path)
    assert row is not None
    return row


def _answer_verdicts(history: ArrivalHistory) -> list[Verdict | None]:
    return [item.record.verdict for item in history.after(None) if item.record.type == "Answer"]


def test_a_file_moved_earlier_lets_an_act_count_that_it_now_precedes(tmp_path: Path) -> None:
    grant = sample_record(record_type=_GRANT)
    with open_own_file(tmp_path) as own:
        store, history = ExchangeStore(own), ArrivalHistory(own)
        granted = _settle(store, "grant", 45, grant)
        _settle(store, "answer", 43, sample_record())
        store.judge_acts(_GrantFirst(), {})
        before = _answer_verdicts(history)
        moved = replace(granted, reason=Dating.WITNESSED, arrived_at=stamp_at(41))

        store.move(granted, moved, [ReadRecord.read(encode_record(grant))])
        store.judge_acts(_GrantFirst(), {})

        # A witness moves the grant from minute 45 to minute 41, before the answer of minute
        # 43, so the answer is judged again and counts (D-370, D-694).
        assert before == [Verdict.NOT_COUNTED]
        assert _answer_verdicts(history) == [Verdict.COUNTS]


def test_a_file_moved_later_refuses_an_act_that_it_no_longer_precedes(tmp_path: Path) -> None:
    grant = sample_record(record_type=_GRANT)
    with open_own_file(tmp_path) as own:
        store, history = ExchangeStore(own), ArrivalHistory(own)
        granted = _settle(store, "grant", 41, grant, Dating.ONE_STAMP)
        _settle(store, "answer", 43, sample_record())
        store.judge_acts(_GrantFirst(), {})
        before = _answer_verdicts(history)
        moved = replace(granted, reason=None, arrived_at=stamp_at(45))

        store.move(granted, moved, [ReadRecord.read(encode_record(grant))])
        store.judge_acts(_GrantFirst(), {})

        # The second stamp moves the grant from minute 41 to minute 45, after the answer of
        # minute 43, so the answer is judged again from minute 41 and refused, as on a computer
        # that read both stamps at once (UC-10 E11.2, D-370, D-694).
        assert before == [Verdict.COUNTS]
        assert _answer_verdicts(history) == [Verdict.NOT_COUNTED]


def test_a_file_that_waits_again_leaves_the_held_files(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        store = ExchangeStore(own)
        accepted = _settle(store, "witnessed", 41, sample_record())
        assert accepted.fingerprint is not None
        held = store.held.content_of(accepted.fingerprint)
        waiting = replace(
            accepted, state=FileState.WAITING_FOR_STAMPS, arrived_at=None, content=held
        )

        store.move(accepted, waiting, ())

        # The file's bytes stay in its row, as every waiting file keeps them, so the repair
        # uploads no copy of a file that counts nowhere (D-267).
        assert held is not None
        assert store.held.content_of(accepted.fingerprint) is None
        assert not store.held_files()
