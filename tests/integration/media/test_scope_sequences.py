"""The sequences of a partition's scope, read from the files that hold them (UC-06 E5.1).

A batches level and a released set come from Annotation's file through BatchView. A level of
deployments or stations comes from the Field register's and Media's files through Media's query
views, which also leave out of a released set the sequences of deleted deployments. Each test
writes rows into the real SQLite files of its own folder (D-1038, D-1057).
"""

import uuid
from collections.abc import Iterator, Sequence

import pytest

from pacha.media.tables import open_own_file
from pacha.shared_kernel.dtos import PartitionRequest, PartitionScope
from pacha.shared_kernel.enumerations import BatchKind, PartitionCriterion, ScopeLevel
from pacha.shared_kernel.files import Module, OwnRows
from pacha.shared_kernel.identifiers import (
    BatchId,
    DeploymentId,
    PrioritisedSetId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.views import BatchView
from tests.integration.media.test_media_query_views_over_files import _views
from tests.support.module_files import ModuleFiles


@pytest.fixture(name="own")
def fixture_own(module_files: ModuleFiles) -> Iterator[OwnRows]:
    """Open Media's own file in the test's folder."""
    with open_own_file(module_files.folder) as own:
        yield own


def _scope(
    level: ScopeLevel,
    *,
    batches: Sequence[BatchId] = (),
    released: PrioritisedSetId | None = None,
    deployments: Sequence[DeploymentId] = (),
    stations: Sequence[StationId] = (),
) -> PartitionScope:
    return PartitionScope(
        kind=BatchKind.ANNOTATION,
        level=level,
        survey=None,
        stations=frozenset(stations),
        deployments=frozenset(deployments),
        prioritised_set=released,
        batches=frozenset(batches),
    )


def _request(scope: PartitionScope) -> PartitionRequest:
    return PartitionRequest(
        scope=scope,
        period=None,
        filters=None,
        criterion=PartitionCriterion.BY_STATION,
        fields=frozenset(),
        doubt_reasons=frozenset(),
        batch_size=100,
        blind=False,
    )


def _ids(count: int) -> list[SequenceId]:
    return [SequenceId(uuid.uuid4()) for _ in range(count)]


def _hold(
    files: ModuleFiles, batch: BatchId, sequences: list[SequenceId], *, held: int = 1
) -> None:
    files.arrange(
        Module.ANNOTATION,
        "batch_membership",
        *({"batch": batch, "sequence": each, "held": held} for each in sequences),
    )


@pytest.mark.parametrize("size", [10, 1000])
def test_batches_give_their_held_and_doubtful_sequences_by_one_statement(
    module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch, size: int
) -> None:
    annotation, review = BatchId(uuid.uuid4()), BatchId(uuid.uuid4())
    members, doubtful, left = _ids(size), _ids(2), _ids(1)
    _hold(module_files, annotation, members)
    _hold(module_files, annotation, left, held=0)
    # The review batch released its third field, so that field's sequence left the scope.
    released = _ids(1)
    fields = module_files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        *({"sequence": each} for each in doubtful + released),
    )
    module_files.arrange(
        Module.ANNOTATION,
        "held_field",
        *(
            {"review_batch": review, "field_of_a_sequence": field, "held": int(index < 2)}
            for index, field in enumerate(fields)
        ),
    )
    asked: list[str] = []
    owner = module_files.owner_file(Module.ANNOTATION)
    rows = owner.rows

    def counted(statement: str, values: tuple[str, ...] = ()) -> object:
        asked.append(statement)
        return rows(statement, values)

    monkeypatch.setattr(owner, "rows", counted)

    found = BatchView(owner).scope_sequences(
        _scope(ScopeLevel.BATCHES, batches=[annotation, review])
    )

    assert (found, len(asked)) == (set(members) | set(doubtful), 1)


def test_a_released_set_gives_its_sequences_until_a_batch_is_cut_from_it(
    module_files: ModuleFiles,
) -> None:
    released, cut = PrioritisedSetId(uuid.uuid4()), PrioritisedSetId(uuid.uuid4())
    sequences = _ids(3)
    module_files.arrange(
        Module.ANNOTATION,
        "prioritised_set",
        *({"id": each, "sequences": sequences} for each in (released, cut)),
    )
    module_files.arrange(Module.ANNOTATION, "annotation_batch", {"cut_from": cut})
    view = BatchView(module_files.owner_file(Module.ANNOTATION))

    given = view.scope_sequences(_scope(ScopeLevel.PRIORITISED_SET, released=released))
    over = view.scope_sequences(_scope(ScopeLevel.PRIORITISED_SET, released=cut))

    assert (given, over) == (set(sequences), set())


def test_a_deployments_level_gives_the_sequences_of_medias_media_of_live_deployments(
    module_files: ModuleFiles, own: OwnRows
) -> None:
    live, deleted = DeploymentId(uuid.uuid4()), DeploymentId(uuid.uuid4())
    module_files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        {"id": live, "deleted_at": None},
        {"id": deleted, "deleted_at": "2026-05-01T00:00:00+00:00"},
    )
    shown, gone = _ids(2), _ids(1)
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        *({"deployment": live, "sequence": each} for each in shown),
        *({"deployment": deleted, "sequence": each} for each in gone),
    )
    found = _views(module_files, own).sequences_in(
        _request(_scope(ScopeLevel.DEPLOYMENTS, deployments=[live, deleted]))
    )

    assert found == set(shown)


def test_a_released_set_leaves_out_the_sequences_of_a_deleted_deployment(
    module_files: ModuleFiles, own: OwnRows
) -> None:
    live, deleted = DeploymentId(uuid.uuid4()), DeploymentId(uuid.uuid4())
    module_files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        {"id": live, "deleted_at": None},
        {"id": deleted, "deleted_at": "2026-05-01T00:00:00+00:00"},
    )
    shown, gone = _ids(2), _ids(1)
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        *({"deployment": live, "sequence": each} for each in shown),
        *({"deployment": deleted, "sequence": each} for each in gone),
    )
    released = PrioritisedSetId(uuid.uuid4())
    module_files.arrange(
        Module.ANNOTATION, "prioritised_set", {"id": released, "sequences": shown + gone}
    )

    found = _views(module_files, own).sequences_in(
        _request(_scope(ScopeLevel.PRIORITISED_SET, released=released))
    )

    assert found == set(shown)


def test_a_stations_level_gives_the_sequences_of_the_deployments_at_those_stations(
    module_files: ModuleFiles, own: OwnRows
) -> None:
    here, elsewhere = StationId(uuid.uuid4()), StationId(uuid.uuid4())
    first, other = DeploymentId(uuid.uuid4()), DeploymentId(uuid.uuid4())
    module_files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        {"id": first, "station": here, "deleted_at": None},
        {"id": other, "station": elsewhere, "deleted_at": None},
    )
    shown, away = _ids(2), _ids(1)
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        *({"deployment": first, "sequence": each} for each in shown),
        *({"deployment": other, "sequence": each} for each in away),
    )

    found = _views(module_files, own).sequences_in(
        _request(_scope(ScopeLevel.STATIONS, stations=[here]))
    )

    assert found == set(shown)


def test_a_level_of_deployments_is_refused_since_annotations_file_holds_none(
    module_files: ModuleFiles,
) -> None:
    view = BatchView(module_files.owner_file(Module.ANNOTATION))
    scope = _scope(ScopeLevel.DEPLOYMENTS, deployments=[DeploymentId(uuid.uuid4())])

    with pytest.raises(ValueError, match="holds no sequences of a"):
        view.scope_sequences(scope)
