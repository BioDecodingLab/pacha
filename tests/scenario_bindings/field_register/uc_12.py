"""The scenario binding of UC-12, Manage cameras, on one invented computer.

The binding runs the flows of _MINE through the Field register's service. The other flows report
pending: V6 and E7 wait for Media to keep the camera names that a card's photos carry
(MediaView.camera_names_of_last_card), and the rest wait for their steps here, which the next
task of the camera queries writes. Every camera, owner and station is the feature file's, and
every name is invented (D-1082).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.tables import CameraRow, OwnerRow
from pacha.shared_kernel.dtos import CameraSummary, NewStation
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    DeploymentWarning,
    Role,
)
from pacha.shared_kernel.errors import ContractError
from pacha.shared_kernel.identifiers import CameraId, OwnerId, PersonId
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.contract_bindings.field_register.camera_events import event
from tests.contract_bindings.field_register.cameras import details
from tests.contract_bindings.field_register.surveys import EXPERT
from tests.support.field_register import COORDINATOR, HERE, PLACED, RegisterWorld, new_deployment

_MINE: Final = frozenset({"main-create", "main-delete", "main-list", "V2", "E2"})
"""The flows that this binding runs; the module's docstring says what the others wait for."""

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_Q: Final = r'"([^"]+)"'


def _step(*keywords: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.extend((keyword, re.compile(pattern), method) for keyword in keywords)
        return method

    return register


@dataclasses.dataclass
class CamerasWorld:
    """One computer's Field register and what the scenario's steps keep between them.

    Attributes:
        world: The register, with its file and fakes.
        shown: The arguments and the result of the last list that a When step asked for.
        refusal: The error of the last act that PACHA refused.
    """

    world: RegisterWorld
    shown: tuple[PersonId, OwnerId | None, list[CameraSummary]] | None = None
    refusal: Exception | None = None

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the module's file and the records made."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow not in _MINE:
            reason = "camera names on a card" if step.flow in {"V6", "E7"} else "its steps"
            pytest.skip(f"{PENDING} UC-12 {step.flow} waits for {reason} (uc_12.py)")
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-12 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def _camera(self, label: str) -> CameraId:
        (row,) = self.world.rows(CameraRow, CameraRow.identifier == label)
        return CameraId(uuid.UUID(row.id))

    def _register(self, label: str, **given: str) -> CameraId:
        self.world.service.create_camera(COORDINATOR, details(label, **given))
        return self._camera(label)

    def _place(self, camera: CameraId, code: str, start: dt.datetime = PLACED) -> None:
        """Place a camera at a new station, its warnings of UC-13 E4 and E5 confirmed."""
        place = NewStation(code=code, location_name="Ridge trail", coordinates=HERE)
        request = new_deployment(camera, frozenset(), start=start, place=place)
        warned = frozenset(DeploymentWarning)
        self.world.place(request.model_copy(update={"acknowledged_warnings": warned}))

    def _list(self, member: PersonId, owner: OwnerId | None = None) -> list[CameraSummary]:
        return self.world.service.list_cameras(member, None, owner)

    # Arrangements that need no act: the clock already reads 19 October 2026, and create_camera
    # records a make, a model or an owner on its first use (D-616, D-623).

    @_step(
        Keyword.GIVEN,
        pattern=r"the coordinator is identified|the owners .+ are recorded|"
        r"the make .+ with its model .+ is recorded|today is 19 October 2026 by PACHA's clock|"
        r"no deployment names .+",
    )
    def _nothing_to_arrange(self, found: re.Match[str]) -> None:
        del found  # The fresh world already holds this state.

    @_step(Keyword.GIVEN, pattern=rf"the camera {_Q}, a {_Q} {_Q}, was registered on .+")
    def _registered(self, found: re.Match[str]) -> None:
        self._register(found[1], camera_make=found[2], camera_model=found[3])

    @_step(
        Keyword.GIVEN,
        pattern=rf"the cameras {_Q}, owned by {_Q}, and {_Q}, owned by {_Q}, are registered",
    )
    def _two_registered(self, found: re.Match[str]) -> None:
        self._register(found[1], owner=found[2])
        self._register(found[3], owner=found[4])

    @_step(Keyword.GIVEN, pattern=rf"{_Q} is Deployed at the station {_Q}")
    def _deployed(self, found: re.Match[str]) -> None:
        self._place(self._camera(found[1]), found[2])

    @_step(
        Keyword.GIVEN,
        pattern=rf"the camera {_Q} has been Lost at the station {_Q} since 28 April 2026",
    )
    def _lost(self, found: re.Match[str]) -> None:
        camera = self._register(found[1])
        self._place(camera, found[2], PLACED.replace(month=4, day=28))
        # A registered camera's events start on its registration of 19 October, so the loss
        # takes that day (FR4's allowed dates, D-622).
        loss = event(CameraEventKind.LOST, last_verified_working=PLACED.date())
        self.world.service.record_camera_event(COORDINATOR, camera, loss)

    # Acts.

    @_step(
        Keyword.WHEN,
        pattern=rf"the coordinator registers the camera {_Q} with the make {_Q}, the model "
        rf"{_Q}, the owner {_Q} and the comment {_Q}",
    )
    def _registers(self, found: re.Match[str]) -> None:
        fields = ("camera_make", "camera_model", "owner", "comment")
        given = dict(zip(fields, found.groups()[1:], strict=True))
        self._register(found[1], **given)

    @_step(Keyword.WHEN, pattern=rf"the coordinator deletes {_Q}")
    def _deletes(self, found: re.Match[str]) -> None:
        camera = self._camera(found[1])
        self.world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)

    @_step(Keyword.WHEN, pattern=rf"the coordinator asks for the cameras owned by {_Q}")
    def _asks_by_owner(self, found: re.Match[str]) -> None:
        (row,) = self.world.rows(OwnerRow, OwnerRow.name == found[1])
        owner = OwnerId(uuid.UUID(row.id))
        self.shown = (COORDINATOR, owner, self._list(COORDINATOR, owner))

    @_step(Keyword.WHEN, pattern=r"an expert asks for the cameras")
    def _expert_asks(self, found: re.Match[str]) -> None:
        del found
        self.shown = (EXPERT, None, self._list(EXPERT))

    @_step(
        Keyword.WHEN,
        pattern=r"the coordinator starts to register the camera .+|the coordinator cancels",
    )
    def _withdraws(self, found: re.Match[str]) -> None:
        del found  # The window keeps what she types until she saves.

    @_step(Keyword.WHEN, pattern=rf"the coordinator records the event {_Q} for {_Q}")
    def _records(self, found: re.Match[str]) -> None:
        kind = CameraEventKind(found[1])
        # Two events of one day keep the order of their records' making time, and the fake
        # clock stands still, so each act takes a later minute (rules.last_event).
        self.world.clock.advance(dt.timedelta(minutes=1))
        try:
            self.world.service.record_camera_event(COORDINATOR, self._camera(found[2]), event(kind))
        except ContractError as refused:
            self.refusal = refused

    # Checks.

    def _shown_again(self) -> list[CameraSummary]:
        """Ask for the last list again, so each Then step reads it through list_cameras."""
        assert self.shown is not None, "no When step asked for a list"
        member, owner, listed = self.shown
        assert self._list(member, owner) == listed
        return listed

    @_step(Keyword.THEN, pattern=rf"PACHA shows the camera {_Q} Registered|{_Q} is Registered")
    def _is_registered(self, found: re.Match[str]) -> None:
        label = found[1] or found[2]
        profile = self.world.service.get_camera(COORDINATOR, self._camera(label))
        assert profile.state is CameraState.REGISTERED

    @_step(
        Keyword.THEN,
        pattern=rf"the camera {_Q} has the make {_Q}, the model {_Q}, the owner {_Q} and the "
        rf"comment {_Q}",
    )
    def _has_details(self, found: re.Match[str]) -> None:
        profile = self.world.service.get_camera(COORDINATOR, self._camera(found[1]))
        shown = (profile.camera_make, profile.camera_model, profile.owner, profile.comment)
        assert shown == found.groups()[1:]

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA shows {_Q} removed from the lists|{_Q} is not in the list of cameras",
    )
    def _not_listed(self, found: re.Match[str]) -> None:
        label = found[1] or found[2]
        assert label not in {item.identifier for item in self._list(COORDINATOR)}

    @_step(Keyword.THEN, pattern=r"PACHA discards what the coordinator entered")
    def _discarded(self, found: re.Match[str]) -> None:
        del found
        assert not self._list(COORDINATOR)

    @_step(Keyword.THEN, pattern=rf"{_Q} is among the deleted cameras that can be restored")
    def _restorable(self, found: re.Match[str]) -> None:
        offers = self.world.service.list_deleted_cameras(COORDINATOR)
        assert [(o.camera.identifier, o.needs_fix) for o in offers] == [(found[1], False)]

    @_step(Keyword.THEN, pattern=rf"PACHA lists {_Q} with its state and its owner")
    def _listed_with_owner(self, found: re.Match[str]) -> None:
        (item,) = self._shown_again()
        assert (item.identifier, item.state, item.owner) == (
            found[1],
            CameraState.REGISTERED,
            "Owl Ridge Trust",
        )

    @_step(Keyword.THEN, pattern=rf"PACHA does not list {_Q}")
    def _left_out(self, found: re.Match[str]) -> None:
        assert found[1] not in {item.identifier for item in self._shown_again()}

    @_step(Keyword.THEN, pattern=r"the expert sees each camera with its state and no owner")
    def _no_owner(self, found: re.Match[str]) -> None:
        del found
        listed = self._shown_again()
        assert [(item.state, item.owner) for item in listed] == [
            (CameraState.REGISTERED, None),
            (CameraState.DEPLOYED, None),
        ]

    @_step(Keyword.THEN, pattern=rf"the expert sees {_Q} at the station's code {_Q} only")
    def _code_only(self, found: re.Match[str]) -> None:
        (item,) = [item for item in self._shown_again() if item.identifier == found[1]]
        assert item.station == found[2]

    @_step(Keyword.THEN, pattern=rf"PACHA says that {_Q} is Lost")
    def _says_lost(self, found: re.Match[str]) -> None:
        assert self.refusal is not None, "PACHA recorded the event"
        profile = self.world.service.get_camera(COORDINATOR, self._camera(found[1]))
        assert profile.state is CameraState.LOST

    @_step(Keyword.THEN, pattern=rf"PACHA says that from Lost only {_Q}, {_Q} and {_Q} fit")
    def _fitting(self, found: re.Match[str]) -> None:
        (camera,) = [CameraId(uuid.UUID(row.id)) for row in self.world.rows(CameraRow)]
        fitting = self.world.service.list_possible_camera_events(COORDINATOR, camera)
        assert fitting == {CameraEventKind(text) for text in found.groups()}


@contextmanager
def open_world(folder: Path) -> Iterator[CamerasWorld]:
    """Open the computer's Field register in the folder, with an expert beside the coordinator."""
    with RegisterWorld.open(folder) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        yield CamerasWorld(world)
