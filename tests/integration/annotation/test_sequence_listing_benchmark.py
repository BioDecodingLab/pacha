"""The listing of 4,000 sequences answers within the 2 s of QA-6 on the node.

QA-6 asks that a query at the level of sequences answer in under 2 s. A season holds more than
100,000 files (TC-8), so one survey's listing holds thousands of sequences. The test generates
4,000 sequences on the invented world of ``ConsultScene``: each has three rows of fields, a
proposal, two answers and a place in an open batch. It then asks ``get_sequence_listing`` for the
whole scope through the real service and the real SQLite file. A listing that scanned every read
once for each sequence would take time that grows with the square of the scope, and 4,000
sequences would show it (UC-52 main.1).

The time of the listing grows with the number of rows that it decodes. The test therefore holds
the budget for 4,000 sequences only; a larger scope takes longer, and the test says nothing of it.

The strategy measures this budget in the nightly run, so the test carries the marker `nightly`
and the pull-request checks leave it out (D-1119). The node approximates the reference laptop,
so the release gate repeats the budget on one (TC-4).
"""

import datetime as dt
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.shared_kernel.enumerations import SequenceOrder
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from tests.support.consult_scene import CONFIDENCE, NO_FILTERS, ConsultScene, describe

pytestmark = pytest.mark.nightly

SECONDS: Final = 2.0
SEQUENCES: Final = 4_000
_WHEN: Final = dt.datetime(2030, 3, 1, 8, 0, tzinfo=dt.UTC)


@dataclass(frozen=True)
class _Shared:
    """What every generated sequence shares: its fields, value, model, answerers and batch."""

    first: ObservationFieldId
    second: ObservationFieldId
    value: FieldValueId
    model: ModelId
    authors: tuple[PersonId, ...]
    batch: BatchId


def _rows_of(sequence: SequenceId, shared: _Shared) -> dict[str, list[tuple[object, ...]]]:
    """Give the rows of one generated sequence: three rows of fields, a proposal, two answers."""
    stamp = _WHEN.isoformat()
    fields = [
        (uuid.uuid4(), shared.first),
        (uuid.uuid4(), shared.first),
        (uuid.uuid4(), shared.second),
    ]
    proposal = uuid.uuid4()
    answers = [uuid.uuid4() for _ in shared.authors]
    observed = [(proposal, "machine", None), *((answer, "human", stamp) for answer in answers)]
    return {
        "field": [
            (str(row), "Open", 0.0, 1, 0, 0, 0, 0, 0, stamp, str(sequence), "[]", str(field))
            for row, field in fields
        ],
        "observation": [
            (str(each), method, stamp, arrived, str(sequence), str(fields[0][0]))
            for each, method, arrived in observed
        ],
        "proposal": [(str(proposal), 0.5, str(shared.model), str(uuid.uuid4()))],
        "answer": [
            (str(answer), str(author))
            for answer, author in zip(answers, shared.authors, strict=True)
        ],
        "value": [(str(each), str(shared.value)) for each, _, _ in observed],
        "membership": [
            (
                str(uuid.uuid4()),
                json.dumps({"start": stamp, "end": None}),
                str(sequence),
                str(shared.batch),
            )
        ],
    }


_INSERTS: Final = {
    "field": (
        "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
        " needs_another_expert, final_under_waiver, names_sensitive_species, disputed_blank,"
        " refused, arrived_at, sequence, shown_by, field)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    ),
    "observation": (
        "INSERT INTO observation (id, classification_method, classification_timestamp,"
        " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
        " VALUES (?, ?, ?, ?, NULL, ?, ?, NULL)"
    ),
    "proposal": (
        "INSERT INTO proposal (id, classification_probability, model_category, proposed_by,"
        " inference_run) VALUES (?, ?, NULL, ?, ?)"
    ),
    "answer": (
        "INSERT INTO answer (id, answer_kind, flagged, comment, time_taken, time_estimated,"
        " author_role, not_counted_reason, counted_later_at, counted, accepted_proposal,"
        " reply_opened_at, locked, not_blind, blanked, state, classified_by, picked_views,"
        " assignment, accepted_from) VALUES (?, 'value', 0, NULL, NULL, 0, NULL, NULL, NULL,"
        " 1, 0, NULL, 0, 0, 0, 'Current', ?, '[]', NULL, '[]')"
    ),
    "value": "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
    "membership": (
        "INSERT INTO batch_membership (id, rank, period, held, freed_because, sequence, batch,"
        " freeing, arrived) VALUES (?, NULL, ?, 1, NULL, ?, ?, NULL, 1)"
    ),
}


def _generate(scene: ConsultScene) -> list[SequenceId]:
    """Add the sequences with their rows to Annotation's file and describe them for the fakes."""
    assign = scene.assign
    shared = _Shared(
        first=assign.answered.fields[0],
        second=assign.review.fields[0],
        value=assign.values[0],
        model=ModelId(uuid.uuid4()),
        authors=(assign.wanda, assign.iker),
        batch=assign.fresh.batch,
    )
    sequences = [SequenceId(uuid.uuid4()) for _ in range(SEQUENCES)]
    rows: dict[str, list[tuple[object, ...]]] = {name: [] for name in _INSERTS}
    for place, sequence in enumerate(sequences, start=1):
        scene.world.consult.descriptions[sequence] = describe(
            sequence, place, confidence=CONFIDENCE
        )
        for name, made in _rows_of(sequence, shared).items():
            rows[name].extend(made)
    with scene.world.own.transaction() as connection:
        for name, statement in _INSERTS.items():
            connection.executemany(statement, rows[name])
    return sequences


def test_the_listing_of_4000_sequences_answers_within_the_budget(
    benchmark: BenchmarkFixture, tmp_path: Path
) -> None:
    with ConsultScene.open(tmp_path / "world") as scene:
        sequences = _generate(scene)
        scene.world.consult.covered[scene.scope] = frozenset(sequences)

        listing = benchmark.pedantic(  # type: ignore[no-untyped-call]  # pytest-benchmark gives no types.
            scene.world.service.get_sequence_listing,
            args=(scene.coordinator, scene.scope, NO_FILTERS, SequenceOrder.CAMERA_ORDER),
            rounds=3,
            iterations=1,
            warmup_rounds=1,
        )

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    assert listing.match_count == SEQUENCES
    assert listing.in_open_batch == SEQUENCES
    assert benchmark.stats["mean"] <= SECONDS, f"{benchmark.stats['mean']:.2f} s"
