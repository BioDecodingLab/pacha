"""Unit tests of the versions that each person last saw (CE-5, UC-01 E6).

A version is a number here, since each module chooses what a version is. Her own act writes the
next number, and PACHA may take the act back because it never reached the cloud store.
"""

import uuid
from collections.abc import Mapping

from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.bus import NeverReached, RecordBus
from pacha.shared_kernel.identifiers import CameraId, PersonId, RecordId
from pacha.shared_kernel.seen_versions import SeenVersions
from tests.support.bus import History, Waiting

_READER = PersonId(uuid.UUID(int=1))
_COLLEAGUE = PersonId(uuid.UUID(int=2))
_CAMERA = CameraId(uuid.UUID(int=5))
_FIRST = RecordId(uuid.UUID(int=11))
_SECOND = RecordId(uuid.UUID(int=12))


def _gone(*records: RecordId) -> Mapping[RecordId, NeverReached]:
    return dict.fromkeys(records, NeverReached(writes=None))


def test_a_person_who_saw_no_version_meets_no_refusal() -> None:
    seen = SeenVersions[CameraId, int]()

    assert not seen.changed_since(_READER, _CAMERA, 1)
    assert seen.last_seen(_READER, _CAMERA) is None


@given(read=st.integers(), current=st.integers())
def test_only_a_version_other_than_the_one_she_read_refuses(read: int, current: int) -> None:
    seen = SeenVersions[CameraId, int]()
    seen.note_read(_READER, _CAMERA, read)

    changed = seen.changed_since(_READER, _CAMERA, current)

    assert changed == (read != current)


def test_her_note_refuses_nobody_else() -> None:
    seen = SeenVersions[CameraId, int]()
    seen.note_read(_READER, _CAMERA, 1)

    assert not seen.changed_since(_COLLEAGUE, _CAMERA, 2)


def test_her_own_change_is_the_version_that_she_saw_last() -> None:
    seen = SeenVersions[CameraId, int]()
    seen.note_read(_READER, _CAMERA, 1)

    seen.note_change(_READER, _CAMERA, over=1, version=2, by=_FIRST)

    assert seen.last_seen(_READER, _CAMERA) == 2


def test_an_act_taken_back_returns_her_to_the_version_that_she_read_before_it() -> None:
    seen = SeenVersions[CameraId, int]()
    seen.note_read(_READER, _CAMERA, 1)
    # Someone else wrote version 2, which she never saw, and an act that compares nothing, such as
    # a deletion, replaced it.
    seen.note_change(_READER, _CAMERA, over=2, version=3, by=_FIRST)

    seen.acts_taken_back(_gone(_FIRST))

    assert seen.last_seen(_READER, _CAMERA) == 1


def test_an_act_taken_back_leaves_the_version_that_it_replaced_when_she_had_read_none() -> None:
    seen = SeenVersions[CameraId, int]()
    seen.note_change(_READER, _CAMERA, over=1, version=2, by=_FIRST)

    seen.acts_taken_back(_gone(_FIRST))

    assert seen.last_seen(_READER, _CAMERA) == 1


def test_a_look_at_her_own_undecided_change_keeps_the_version_before_it() -> None:
    seen = SeenVersions[CameraId, int]()
    seen.note_read(_READER, _CAMERA, 1)
    seen.note_change(_READER, _CAMERA, over=1, version=2, by=_FIRST)
    # Her upload broke off, so the act stays undecided while she opens the camera again (UC-01 E9).
    seen.send_ended()
    seen.note_read(_READER, _CAMERA, 2)

    seen.acts_taken_back(_gone(_FIRST))

    assert seen.last_seen(_READER, _CAMERA) == 1


def test_a_look_at_someone_elses_later_change_outlives_her_act() -> None:
    seen = SeenVersions[CameraId, int]()
    seen.note_change(_READER, _CAMERA, over=1, version=2, by=_FIRST)
    seen.note_read(_READER, _CAMERA, 3)

    seen.acts_taken_back(_gone(_FIRST))

    assert seen.last_seen(_READER, _CAMERA) == 3


@given(number=st.integers(min_value=1, max_value=6), data=st.data())
def test_after_any_of_her_acts_go_back_the_last_one_that_stands_is_the_version_she_saw(
    number: int, data: st.DataObject
) -> None:
    acts = [RecordId(uuid.UUID(int=100 + each)) for each in range(1, number + 1)]
    gone = data.draw(st.lists(st.sampled_from(acts), unique=True))
    seen = SeenVersions[CameraId, int]()
    seen.note_read(_READER, _CAMERA, 0)
    for version, act in enumerate(acts, start=1):
        seen.note_change(_READER, _CAMERA, over=version - 1, version=version, by=act)

    for act in gone:
        seen.acts_taken_back(_gone(act))

    standing = [version for version, act in enumerate(acts, start=1) if act not in gone]
    assert seen.last_seen(_READER, _CAMERA) == max(standing, default=0)


def test_an_act_taken_back_moves_the_notes_of_its_own_objects_alone() -> None:
    other = CameraId(uuid.UUID(int=6))
    seen = SeenVersions[CameraId, int]()
    for camera, record in ((_CAMERA, _FIRST), (other, _SECOND)):
        seen.note_change(_READER, camera, over=1, version=2, by=record)

    seen.acts_taken_back(_gone(_FIRST))

    assert (seen.last_seen(_READER, _CAMERA), seen.last_seen(_READER, other)) == (1, 2)


def test_the_notes_hear_from_the_bus_what_it_takes_back() -> None:
    history = History()
    bus = RecordBus(history, Waiting(history))
    seen = SeenVersions[CameraId, int].following(bus)
    seen.note_change(_READER, _CAMERA, over=1, version=2, by=_FIRST)

    bus.tell_taken_back(_gone(_FIRST))

    assert seen.last_seen(_READER, _CAMERA) == 1
