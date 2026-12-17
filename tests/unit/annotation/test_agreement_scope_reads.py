"""Unit tests of PartitionViews.sequences_in, the read of the sequences of a scope of agreement.

The scope names surveys, deployments, batches and people, and a period that bounds the day each
sequence was taken (UC-09 main.1). Each test arranges the owners' rows in its own data folder and
opens Annotation's file as the core does, as the tests of the partition's reads do.
"""

import datetime as dt
import uuid
from collections.abc import Iterator

import pytest

from pacha.annotation.adapters import OwnerViews, PartitionViews
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import AgreementScope
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchId, PersonId
from tests.support.module_files import ModuleFiles
from tests.support.partition_views import PartitionFiles

_NOON = dt.datetime(2030, 3, 10, 12, tzinfo=dt.UTC)


def _scope(**parts: object) -> AgreementScope:
    # A level that the test leaves out is empty, and a period end that it leaves out is open.
    empty: dict[str, object] = {
        "surveys": frozenset(),
        "deployments": frozenset(),
        "batches": frozenset(),
        "people": frozenset(),
        "period_start": None,
        "period_end": None,
    }
    return AgreementScope.model_validate({**empty, **parts})


@pytest.fixture
def reads(module_files: ModuleFiles) -> Iterator[PartitionViews]:
    with open_own_file(module_files.folder) as own:
        yield PartitionViews(own, OwnerViews.in_folder(module_files.folder))


def test_a_scope_that_names_nothing_covers_no_sequence(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    arrange.sequences_at(arrange.deployment(arrange.station(), arrange.survey()).deployment, 2)

    assert reads.sequences_in(_scope()) == frozenset()


def test_a_survey_covers_the_sequences_of_its_deployments_only(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey, other = arrange.survey(), arrange.survey("S27")
    station = arrange.station()
    covered = arrange.sequences_at(arrange.deployment(station, survey).deployment, 2)
    arrange.sequences_at(arrange.deployment(station, other).deployment, 1)

    assert reads.sequences_in(_scope(surveys=frozenset({survey}))) == covered


def test_a_deployment_covers_its_own_sequences_and_a_deleted_one_covers_none(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    live = arrange.deployment(station)
    deleted = arrange.deployment(station, deleted=True)
    arrange.sequences_at(deleted.deployment, 1)
    covered = arrange.sequences_at(live.deployment, 2)

    scope = _scope(deployments=frozenset({live.deployment, deleted.deployment}))

    assert reads.sequences_in(scope) == covered


def test_a_batch_covers_the_sequences_it_holds_now(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    deployment = arrange.deployment(arrange.station()).deployment
    held, left = arrange.sequences_at(deployment, 1), arrange.sequences_at(deployment, 1)
    batch = BatchId(uuid.uuid4())
    rows = (
        {"batch": batch, "sequence": next(iter(held)), "held": True},
        {"batch": batch, "sequence": next(iter(left)), "held": False},
    )
    module_files.arrange(Module.ANNOTATION, "batch_membership", *rows)

    assert reads.sequences_in(_scope(batches=frozenset({batch}))) == held


def test_a_person_covers_the_sequences_where_she_has_a_current_answer_that_counts(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    deployment = arrange.deployment(arrange.station()).deployment
    answered, replaced, uncounted = (arrange.sequences_at(deployment, 1) for _ in range(3))
    person = PersonId(uuid.uuid4())
    for sequences, state, counted in (
        (answered, "Current", True),
        (replaced, "Superseded", True),
        (uncounted, "Current", False),
    ):
        answer = str(uuid.uuid4())
        sequence = next(iter(sequences))
        module_files.arrange(Module.ANNOTATION, "observation", {"id": answer, "sequence": sequence})
        module_files.arrange(
            Module.ANNOTATION,
            "answer",
            {"id": answer, "classified_by": person, "state": state, "counted": counted},
        )

    assert reads.sequences_in(_scope(people=frozenset({person}))) == answered


def test_the_levels_of_a_scope_join_as_alternatives(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey = arrange.survey()
    station = arrange.station()
    in_survey = arrange.sequences_at(arrange.deployment(station, survey).deployment, 1)
    alone = arrange.deployment(station)
    in_deployment = arrange.sequences_at(alone.deployment, 1)

    scope = _scope(surveys=frozenset({survey}), deployments=frozenset({alone.deployment}))

    assert reads.sequences_in(scope) == in_survey | in_deployment


@pytest.mark.parametrize(
    ("start", "end", "kept"),
    [
        (dt.date(2030, 3, 10), dt.date(2030, 3, 10), {"noon"}),
        (dt.date(2030, 3, 11), None, {"later"}),
        (None, dt.date(2030, 3, 9), {"earlier"}),
        (dt.date(2030, 3, 9), dt.date(2030, 3, 11), {"earlier", "noon", "later"}),
        (dt.date(2030, 3, 12), dt.date(2030, 3, 13), set()),
    ],
)
def test_the_period_keeps_the_days_from_its_first_to_its_last_both_included(
    module_files: ModuleFiles,
    reads: PartitionViews,
    start: dt.date | None,
    end: dt.date | None,
    kept: set[str],
) -> None:
    arrange = PartitionFiles(module_files)
    survey = arrange.survey()
    deployment = arrange.deployment(arrange.station(), survey).deployment
    card = arrange.card(deployment)
    days = {
        "earlier": arrange.sequence(deployment, card, captured_at=_NOON - dt.timedelta(days=1)),
        "noon": arrange.sequence(deployment, card, captured_at=_NOON),
        "later": arrange.sequence(deployment, card, captured_at=_NOON + dt.timedelta(days=1)),
    }

    sequences = reads.sequences_in(
        _scope(surveys=frozenset({survey}), period_start=start, period_end=end)
    )

    assert sequences == {days[name] for name in kept}


def test_the_day_of_a_sequence_follows_the_calendar_of_its_place(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey = arrange.survey()
    late = dt.datetime(2030, 3, 10, 23, 30, tzinfo=dt.UTC)
    east = arrange.deployment(arrange.station(), survey, utc_offset=dt.timedelta(hours=5))
    west = arrange.deployment(arrange.station("KUY04"), survey, utc_offset=dt.timedelta(hours=-5))
    eastern = arrange.sequence(east.deployment, arrange.card(east.deployment), captured_at=late)
    western = arrange.sequence(west.deployment, arrange.card(west.deployment), captured_at=late)
    next_day = dt.date(2030, 3, 11)

    sequences = reads.sequences_in(
        _scope(surveys=frozenset({survey}), period_start=next_day, period_end=next_day)
    )

    assert sequences == {eastern}
    assert western not in sequences
