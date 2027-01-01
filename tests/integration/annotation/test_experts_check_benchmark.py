"""An answer looks for a due experts' check within QA-8's 36 ms among 100,000 sequences.

QA-8 allows 36 ms to derive the states of one sequence. The generated store holds 100,000 Final
sequences of five fields, all in one survey. The setting asks each campaign for more Final
sequences than exist, the costliest case that repeats: every answer that makes a sequence Final
counts for the start and for the survey, and neither count reaches the number. The timed step
lands that answer through the real subscriber, so it includes the judge of the consensus rule and
the notes for the report of the exchange. The judge reads the exchange of each record from
Synchronisation's real file, which holds the 2,000 exchanges and the 16,000 record files of a
season (UC-10 main.2).

The strategy measures this budget in the nightly run, so the test carries the marker `nightly`
(D-1119).
"""

import uuid
from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.shared_kernel.enumerations import ExpertsCheckTrigger, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import SequenceId, SurveyId
from pacha.shared_kernel.records import Record
from tests.support.annotation_records import created_field
from tests.support.bus import stamp_at
from tests.support.consensus import FakeExperts
from tests.support.experts_check_scene import (
    SINGLE_ANSWER_FIELDS,
    CheckComputer,
    CheckRecords,
)
from tests.support.season_of_exchanges import SeasonOfExchanges

pytestmark = pytest.mark.nightly

SECONDS_PER_ANSWER: Final = 0.036
SEQUENCES: Final = 100_000
FIELDS_PER_SEQUENCE: Final = 5
SURVEY: Final = SurveyId(uuid.UUID(int=601))


def _fill(computer: CheckComputer, records: CheckRecords) -> None:
    """Write the generated sequences with their Final fields, as arrived records leave them."""
    asked = str(computer.field(SINGLE_ANSWER_FIELDS[0]))
    arrived = to_column(stamp_at(1))
    sequences = [str(uuid.UUID(int=(1 << 64) + number)) for number in range(SEQUENCES)]
    template = records.field_row(SequenceId(uuid.UUID(int=500)), computer.field("Sexo"))
    computer.land(template)
    with computer.world.own.transaction() as connection:
        columns = [
            str(row[1]) for row in connection.execute("PRAGMA table_info(field_of_a_sequence)")
        ]
        replaced = {"id": "?", "sequence": "?", "state": "'Final'", "field": "?", "arrived_at": "?"}
        connection.executemany(
            f"INSERT INTO field_of_a_sequence ({', '.join(columns)})"  # noqa: S608  # The table's own columns.
            f" SELECT {', '.join(replaced.get(name, name) for name in columns)}"
            " FROM field_of_a_sequence WHERE id = ?",
            (
                (
                    *_cells(
                        columns,
                        (str(uuid.uuid5(uuid.UUID(one), str(place))), one, asked, arrived),
                    ),
                    str(created_field(template)),
                )
                for one in sequences
                for place in range(FIELDS_PER_SEQUENCE)
            ),
        )
        connection.executemany(
            "INSERT INTO final_sequence (sequence, organisation) VALUES (?, ?)",
            ((one, str(records.organisation)) for one in sequences),
        )
        connection.executemany(
            "INSERT INTO final_sequence_surveys (survey, sequence) VALUES (?, ?)",
            ((str(SURVEY), one) for one in sequences),
        )


def _cells(columns: list[str], values: tuple[object, ...]) -> tuple[object, ...]:
    cells = dict(zip(("id", "sequence", "field", "arrived_at"), values, strict=True))
    return tuple(cells[name] for name in columns if name in cells)


def test_an_answer_that_makes_a_sequence_final_looks_for_a_due_check_within_36_ms(
    tmp_path: Path, benchmark: BenchmarkFixture
) -> None:
    experts = FakeExperts()
    for _ in range(2):
        experts.grant(Role.EXPERT, stamp_at(0))
    records = CheckRecords()
    experts.organisation = records.organisation
    with (
        SeasonOfExchanges.open(tmp_path / "synchronisation") as season,
        CheckComputer.open(tmp_path / "annotation", experts, exchanges=season.view) as computer,
    ):
        spring = records.batch(SURVEY)
        each_campaign = frozenset({ExpertsCheckTrigger.EVERY_CAMPAIGN})
        computer.land(
            *records.opening(), spring, records.settings(needed=2 * SEQUENCES, when=each_campaign)
        )
        _fill(computer, records)

        def last_answer() -> tuple[tuple[Record], dict[str, object]]:
            sequence = SequenceId(uuid.UUID(int=(1 << 65) + records.made))
            row = records.field_row(sequence, computer.field(SINGLE_ANSWER_FIELDS[0]))
            *earlier, last = records.answers(row)
            held = (records.membership(spring, sequence), row, *earlier)
            season.bring(*held, last)
            computer.land(*held)
            return (last,), {}

        benchmark.pedantic(  # type: ignore[no-untyped-call]  # pytest-benchmark gives no types.
            computer.land, setup=last_answer, rounds=20, iterations=1, warmup_rounds=1
        )
        counted = computer.world.rows(
            "SELECT COUNT(*) FROM final_sequence_surveys WHERE survey = ?", str(SURVEY)
        )
        checks = computer.checks()
        noted = computer.world.rows(
            "SELECT COUNT(*) FROM field_state_change WHERE state_after = 'Final'"
        )

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    assert (counted, checks) == ([(SEQUENCES + 21,)], [])
    # Each timed answer left the note that makes its field Final, so the time includes the notes.
    assert noted == [(21,)]
    seconds = benchmark.stats["mean"]
    assert seconds <= SECONDS_PER_ANSWER, f"{seconds * 1000:.1f} ms an answer"
