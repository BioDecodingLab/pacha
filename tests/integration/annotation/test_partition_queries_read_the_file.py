"""The partition queries read the rows of Annotation's real SQLite file, as a restart finds them.

The test writes rows with plain SQL into a file in its own folder, closes the module, opens the
file again as a new start does, and asks the queries: they must read what the file holds, with
the other modules' facts coming only through the fakes (D-1057, UC-06 E2 and V5).
"""

import datetime as dt
import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import PartitionRequest, PartitionScope
from pacha.shared_kernel.enumerations import BatchKind, FieldState
from pacha.shared_kernel.identifiers import PartitionLockId, SequenceId
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.partition_data import (
    add_card,
    field_id,
    give_restricted_and_open_fields,
    give_state,
    hold,
    person,
    request_of,
    station,
)

_ALMA = person("Alma")
_BRUNA = person("Bruna")
_SPECIES = field_id("Especie")


def test_the_queries_read_the_rows_that_a_restart_finds(tmp_path: Path) -> None:
    """Rows of an open batch and of waiting fields answer the queries after the file reopens."""
    folder = tmp_path / "annotation"
    with PartitionWorld.open(folder) as first:
        sequences = add_card(
            first, card="C1", station_code="S1", deployment_code="S1A", count=6, per_day=2
        )
        give_restricted_and_open_fields(first)
        batch = hold(first, _BRUNA, tuple(sequences[:3]), frozenset({_SPECIES}), name="three")
        give_state(first, sequences[0], _SPECIES, FieldState.FINAL)
        give_state(
            first,
            SequenceId(uuid.UUID(int=77)),
            _SPECIES,
            FieldState.OPEN,
            waiting=True,
            entered=first.clock.now() - dt.timedelta(days=5),
        )
    with PartitionWorld.open(folder) as again:
        # The second world has its own fakes, which describe the same card again.
        add_card(again, card="C1", station_code="S1", deployment_code="S1A", count=6, per_day=2)
        scope = station_scope(station("S1"))
        lock = PartitionLockId(new_record_id(again.clock.now()))
        again.service.lock_partition(_ALMA, lock, scope)
        held = again.service.get_held_sequences(
            _ALMA,
            _request(scope),
        )
        assert held.count == 3
        assert [b.batch for b in held.batches] == [batch]
        assert [(p.final, p.asked) for p in held.batches[0].progress] == [(1, 3)]
        waiting = again.service.list_waiting_sequences(_ALMA, batch)
        assert {w.sequence for w in waiting} == set(sequences[1:3])
        reminder = again.service.get_review_reminder(_ALMA)
        assert reminder is not None
        assert (reminder.fields_waiting, reminder.longest_wait) == (1, dt.timedelta(days=5))
        assert again.service.get_batch_size_range(_ALMA, scope).max == 6
        assert again.service.get_last_batch_size(_ALMA, BatchKind.ANNOTATION) == 100


def _request(scope: PartitionScope) -> PartitionRequest:
    return request_of(scope, frozenset({_SPECIES}))
