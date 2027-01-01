"""An accepted calibration derives every field again within QA-8's 36 ms a sequence.

QA-8 asks that the states of 100,000 sequences follow a change of the rule within an hour, which is
36 ms a sequence, and a calibration judges every field again as a change of the rule does
(D-731). The test writes a generated store of 400 sequences, each with a sex field on which three
annotators agree and the boxes that the three drew of the animal on ten photos. It lands
calibrations that alternately lower the three to 0.51, which leaves every field Open, and return to
the roles' starting values, which makes every field Final again. Each arrival runs the real
subscriber over the real SQLite file: the calibration's handler, the judge of every field of the
organisation and the vote on the boxes of every sequence (D-687).

The strategy measures this budget in the nightly run, so the test carries the marker `nightly`
and the pull-request checks leave it out (D-1119).
"""

import uuid
from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.annotation.calibration_records import CalibrationReads
from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, SequenceId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.boxes_by_hand import answers_to, boxes_by_hand, track_by_hand
from tests.support.calibration_contract import CalibrationScene, calibration_of

pytestmark = pytest.mark.nightly

SECONDS_PER_SEQUENCE: Final = 0.036
SEQUENCES: Final = 400
PHOTOS: Final = 10


def _add_boxed_sequence(
    scene: CalibrationScene, sex: ObservationFieldId, voters: tuple[tuple[PersonId, Role], ...]
) -> None:
    """Add a sequence whose animal's sex the people agree on, each with a box on every photo."""
    sequence = SequenceId(uuid.uuid4())
    field = scene.confirm(sequence, sex, scene.other_sex, voters=voters)
    with scene.world.by_hand() as rows:
        track = track_by_hand(rows, sequence, field)
        lefts = dict.fromkeys(answers_to(scene.world, field).values(), 0.2)
        boxes_by_hand(rows, track, lefts, PHOTOS)


def test_an_accepted_calibration_derives_every_sequence_within_its_budget(
    benchmark: BenchmarkFixture, tmp_path: Path
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = CalibrationScene.found(world)
        people = [PersonId(uuid.uuid4()) for _ in range(3)]
        for person in people:
            world.people.give(person, Role.ANNOTATOR)
        voters = tuple((person, Role.ANNOTATOR) for person in people)
        sex = scene.rules.field(FieldRole.SEX)
        for _ in range(SEQUENCES - 1):
            _add_boxed_sequence(scene, sex, voters)
        reads = CalibrationReads(world.own.connection)
        signed = iter(range(100))

        def sign() -> tuple[tuple[Record], dict[str, object]]:
            counted = reads.counted(world.people.organisation)
            replaced = None if counted is None else counted[0]
            figure = 0.51 if next(signed) % 2 == 0 else 0.8
            return (calibration_of(scene, people, figure, replaced),), {}

        benchmark.pedantic(  # type: ignore[no-untyped-call]  # pytest-benchmark gives no types.
            world.arrive, setup=sign, rounds=4, iterations=1, warmup_rounds=0
        )
        states = world.rows(
            "SELECT DISTINCT f.state FROM field_of_a_sequence f WHERE f.field = ?", str(sex)
        )
        boxes_kept = world.rows("SELECT COUNT(*) FROM box_in_force")

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    per_sequence = benchmark.stats["mean"] / SEQUENCES
    # The last calibration gives the three annotators 0.8 again, so every sex field is Final.
    assert states == [("Final",)]
    # The batch asks no species, so the three starting values of their role put each box in force.
    assert boxes_kept == [((SEQUENCES - 1) * PHOTOS,)]
    assert per_sequence <= SECONDS_PER_SEQUENCE, f"{per_sequence * 1000:.1f} ms a sequence"
