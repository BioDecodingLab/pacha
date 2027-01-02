"""A change of an observation field that PACHA took back, which she makes again (UC-01 E6, CE-5).

The connection drops before the send of her first change, so PACHA takes the change back through
the real outbox. Nobody else touched the field, so her second try is saved. A change by someone
else that arrives between the two is still refused (UC-43 E4). The restriction, the choice of its
readers and its lift compare with no version themselves, so their tests change the field's
description afterwards.
"""

import dataclasses
from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.annotation.errors import FieldChangedMeanwhile
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.service import Annotation
from pacha.shared_kernel.enumerations import FieldReaders
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.support.dropped_send import send_without_connection
from tests.support.field_restriction_contract import create_burrow, restrict
from tests.support.field_update_contract import change, read_field, text
from tests.support.fields import COORDINATOR, FieldScene
from tests.support.species_list import BEAR, species_list

type _Act = Callable[[Annotation, ObservationFieldId], None]

_ADMITTED = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS


def _describe(service: Annotation, field: ObservationFieldId) -> None:
    described = change(texts=(text("description", "La madriguera que ella ve"),))
    service.update_observation_field(COORDINATOR, field, described)


def _change_readers(service: Annotation, field: ObservationFieldId) -> None:
    service.change_field_readers(COORDINATOR, field, _ADMITTED)


def _lift(service: Annotation, field: ObservationFieldId) -> None:
    service.lift_field_restriction(COORDINATOR, field)


_acts = pytest.mark.parametrize(
    ("operation", "act", "restricted", "reads_first"),
    [
        ("update_observation_field", _describe, False, True),
        ("update_observation_field", _describe, False, False),
        ("restrict_observation_field", restrict, False, True),
        ("change_field_readers", _change_readers, True, True),
        ("lift_field_restriction", _lift, True, True),
    ],
    ids=["change", "change, never read", "restriction", "readers", "lift"],
)


def _version(scene: FieldScene, field: ObservationFieldId) -> int:
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    return found.version


def _taken_back(
    scene: FieldScene, operation: str, act: _Act, *, restricted: bool, reads_first: bool
) -> ObservationFieldId:
    # A field whose change by the coordinator's act goes back. The records before the act arrived,
    # so only the act waits when the connection drops.
    field = create_burrow(scene)
    if restricted:
        restrict(scene.world.service, field)
    scene.world.arrive(*scene.acts_from())
    if reads_first:
        read_field(scene, COORDINATOR, field)
    before = _version(scene, field)

    went_back = send_without_connection(
        scene.world, operation, lambda: act(scene.world.service, field)
    )

    assert (went_back, _version(scene, field)) == (True, before)
    return field


@_acts
def test_after_her_act_went_back_her_change_of_the_field_is_saved(
    tmp_path: Path, operation: str, act: _Act, *, restricted: bool, reads_first: bool
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = _taken_back(scene, operation, act, restricted=restricted, reads_first=reads_first)
        before = _version(scene, field)

        _describe(scene.world.service, field)

        assert _version(scene, field) == before + 1


@_acts
def test_a_change_by_someone_else_after_her_act_went_back_still_refuses_hers(
    tmp_path: Path, operation: str, act: _Act, *, restricted: bool, reads_first: bool
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = _taken_back(scene, operation, act, restricted=restricted, reads_first=reads_first)
        theirs = scene.later_version(
            field,
            at=scene.world.clock.now(),
            becoming=lambda each: dataclasses.replace(each, retired=True),
        )
        scene.world.arrive(theirs)
        after_theirs = _version(scene, field)

        with pytest.raises(FieldChangedMeanwhile):
            _describe(scene.world.service, field)

        assert _version(scene, field) == after_theirs


@pytest.mark.parametrize("reads_first", [True, False], ids=["read", "never read"])
def test_after_her_listing_went_back_she_lists_the_species_again(
    tmp_path: Path, *, reads_first: bool
) -> None:
    with species_list(tmp_path) as species:
        scene = species.scene
        scene.world.arrive(*scene.acts_from())
        if reads_first:
            read_field(scene, COORDINATOR, species.species_field)

        def list_the_bear() -> None:
            species.move(joining=(species.bear,), member=COORDINATOR)

        went_back = send_without_connection(scene.world, "update_observation_field", list_the_bear)
        assert (went_back, species.listed()) == (True, set())

        list_the_bear()

        assert species.listed() == {BEAR}
