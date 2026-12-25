"""Which change of her batch the notice of an assignment tells, over the module's own file.

Only a freeing or a restriction that arrived after her assignment was issued counts, and a
Complete assignment tells a freeing only when that freeing completed it, even one that arrived
before a take that landed after it (UC-02 E10, E15).
"""

import json
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import FieldReaders, NoticeKind, Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.answers import AnswerScene
from tests.support.coordinators import FakeCoordinators
from tests.support.take import Scene

# Arrival stamps after the issue of her assignment, in this order, and one before it.
_BEFORE: Final = "2000-01-01T00:00:00.000000+00:00"
_FIRST: Final = "2031-01-01T00:00:00.000000+00:00"
_SECOND: Final = "2031-02-01T00:00:00.000000+00:00"
_THIRD: Final = "2031-03-01T00:00:00.000000+00:00"

_KEPT: Final = FieldReaders.COORDINATORS_ONLY
_OPEN: Final = FieldReaders.EVERY_MEMBER
_FREED: Final = NoticeKind.SEQUENCES_FREED
_RESTRICTED: Final = NoticeKind.FIELD_RESTRICTED


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield AnswerScene.take(world)


def _land(world: PartitionWorld, act: Callable[[], object]) -> None:
    with world.outbox.held() as records:
        act()
    world.arrive_in_one_file(*records)


def _free(scene: AnswerScene, arrived: str, reason: str, *, batch: str | None = None) -> None:
    # A freeing takes memberships, and a batch of one sequence has one, so each freeing gets a
    # copy of it, on her batch unless the test names another.
    freeing = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO freeing (id, freed_at, reason, arrived_stamp) VALUES (?, ?, ?, ?)",
            (freeing, arrived, reason, arrived),
        )
        cursor = connection.execute(
            "SELECT * FROM batch_membership WHERE batch = ? LIMIT 1", (str(scene.offer.batch),)
        )
        row = dict(
            zip([column[0] for column in cursor.description], cursor.fetchone(), strict=True)
        )
        row.update(id=str(uuid.uuid4()), sequence=str(uuid.uuid4()), freeing=freeing, held=0)
        row.update(batch=batch or row["batch"])
        connection.execute(
            f"INSERT INTO batch_membership ({', '.join(row)})"  # noqa: S608  # Only column names join.
            f" VALUES ({', '.join('?' for _ in row)})",
            tuple(row.values()),
        )


def _version(
    scene: AnswerScene,
    arrived: str | None,
    readers: FieldReaders | None,
    *,
    counts: int = 1,
    field: ObservationFieldId | None = None,
) -> None:
    # A version that deletes the field names no readers, and one that waits has no arrival.
    body = {} if readers is None else {"readers": readers.value}
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_version (id, entity, record_type, number, supersedes, author, body,"
            " arrived_stamp, counts) VALUES (?, ?, 'ObservationField', 2, NULL, 'its author',"
            " ?, ?, ?)",
            (str(uuid.uuid4()), str(field or scene.listed), json.dumps(body), arrived, counts),
        )


def _complete(scene: AnswerScene, completed: str, *, take_arrived: str | None = None) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = 'Complete', completed_at = ? WHERE id = ?",
            (completed, str(scene.assignment)),
        )
        if take_arrived is not None:
            connection.execute(
                "UPDATE batch_assignment SET covered_sequences = json_set(covered_sequences,"
                " '$.arrival', json_object('stamp', ?, 'record', ?)) WHERE id = ?",
                (take_arrived, str(scene.assignment), str(scene.assignment)),
            )


def _notice(scene: AnswerScene) -> tuple[NoticeKind, str | None]:
    notice = scene.world.service.get_assignment_notice(scene.holder, scene.assignment)
    return notice.kind, notice.reason


def test_a_freeing_before_her_assignment_explains_neither_completion_nor_restriction(
    scene: AnswerScene,
) -> None:
    _free(scene, _BEFORE, "old")
    _version(scene, _FIRST, _KEPT)

    restricted = _notice(scene)
    _complete(scene, _SECOND)

    assert (restricted, _notice(scene)) == ((_RESTRICTED, None), (NoticeKind.COMPLETED, None))


@pytest.mark.parametrize(
    ("freed", "restricted", "expected"),
    [
        (_FIRST, _SECOND, (_RESTRICTED, None)),
        (_SECOND, _FIRST, (_FREED, "away")),
    ],
)
def test_the_later_of_a_freeing_and_a_restriction_is_told(
    scene: AnswerScene, freed: str, restricted: str, expected: tuple[NoticeKind, str | None]
) -> None:
    _free(scene, freed, "away")
    _version(scene, restricted, _KEPT)

    assert _notice(scene) == expected


def test_a_later_version_that_keeps_the_field_restricted_restricts_nothing_anew(
    scene: AnswerScene,
) -> None:
    _version(scene, _FIRST, _KEPT)
    _free(scene, _SECOND, "away")
    _version(scene, _THIRD, _KEPT)

    assert _notice(scene) == (_FREED, "away")


def test_a_restriction_of_a_second_field_after_a_freeing_is_told(scene: AnswerScene) -> None:
    _version(scene, _FIRST, _KEPT)
    _free(scene, _SECOND, "away")
    _version(scene, _THIRD, _KEPT, field=scene.number)

    assert _notice(scene) == (_RESTRICTED, None)


def test_the_last_of_two_freeings_gives_the_reason_also_once_it_completes_her(
    scene: AnswerScene,
) -> None:
    _free(scene, _SECOND, "later")
    _free(scene, _FIRST, "earlier")

    still_open = _notice(scene)
    _complete(scene, _SECOND)

    assert (still_open, _notice(scene)) == ((_FREED, "later"), (_FREED, "later"))


def test_the_freeing_that_completed_her_assignment_gives_its_reason(scene: AnswerScene) -> None:
    _free(scene, _FIRST, "away")
    # A later freeing takes what others held, and lends her notice nothing.
    _free(scene, _SECOND, "another")
    _complete(scene, _FIRST)

    assert _notice(scene) == (_FREED, "away")


def test_a_take_that_lands_after_the_freeing_completes_it_at_its_own_arrival(
    scene: AnswerScene,
) -> None:
    _free(scene, _FIRST, "away")
    _complete(scene, _SECOND, take_arrived=_SECOND)

    assert _notice(scene) == (_FREED, "away")


def test_a_freeing_that_her_take_had_not_read_gives_its_reason_once_it_completes_her(
    scene: AnswerScene,
) -> None:
    _free(scene, _BEFORE, "away")
    _complete(scene, _SECOND, take_arrived=_SECOND)

    assert _notice(scene) == (_FREED, "away")


def test_an_assignment_that_she_completed_after_a_freeing_reads_as_completed(
    scene: AnswerScene,
) -> None:
    _free(scene, _FIRST, "away")
    _complete(scene, _SECOND)

    assert _notice(scene) == (NoticeKind.COMPLETED, None)


@pytest.mark.parametrize(
    "versions",
    [
        # The restriction was lifted again.
        [(_FIRST, _KEPT, 1), (_SECOND, _OPEN, 1)],
        # The version lost to an earlier rival (UC-43 E10).
        [(_FIRST, _KEPT, 0)],
        # The field was deleted, and its last version names no readers.
        [(_FIRST, None, 1)],
        # The field was restricted before her assignment, and a later version keeps it so.
        [(_BEFORE, _KEPT, 1), (_FIRST, _KEPT, 1)],
        # The version still waits for its arrival on the coordinator's computer.
        [(None, _KEPT, 1)],
    ],
)
def test_a_version_that_takes_no_field_from_her_gives_no_notice(
    scene: AnswerScene, versions: list[tuple[str | None, FieldReaders | None, int]]
) -> None:
    for arrived, readers, counts in versions:
        _version(scene, arrived, readers, counts=counts)

    with pytest.raises(InvalidInputError):
        _notice(scene)


def test_a_freeing_before_her_assignment_gives_no_notice(scene: AnswerScene) -> None:
    _free(scene, _BEFORE, "old")

    with pytest.raises(InvalidInputError):
        _notice(scene)


def test_a_freeing_of_another_batch_gives_no_notice(scene: AnswerScene) -> None:
    _free(scene, _FIRST, "away", batch=str(uuid.uuid4()))

    with pytest.raises(InvalidInputError):
        _notice(scene)


def test_a_freeing_that_lands_completes_her_assignment_and_gives_its_reason(
    tmp_path: Path,
) -> None:
    coordinators = FakeCoordinators()
    with PartitionWorld.open(tmp_path, coordinators=coordinators) as world:
        world.arrive(founding_record(world.clock))
        world.people.organisation = ORGANISATION
        # She answers the first of two sequences, so the freeing takes only the second one.
        scene = AnswerScene.take(world, sequences=2)
        _land(world, scene.record)
        coordinator = Scene(world).person("Alma", Role.COORDINATOR)
        coordinators.coordinators.add(coordinator)

        _land(
            world,
            lambda: world.service.free_unanswered_sequences(
                coordinator, scene.offer.batch, "away", warning_confirmed=True
            ),
        )

        assert _notice(scene) == (_FREED, "away")
