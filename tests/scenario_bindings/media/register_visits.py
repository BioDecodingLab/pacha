"""The Field register's side of UC-14 V7 and V11, which the import's scenario world composes.

V7 imports a card at a revision and reads its visit and its deployment from the register, which
reacts to Media's Card record as the core's bus would hand it (D-1056). V11 starts from a register
that holds no visit of the card's station.
"""

import datetime as dt
import re
import uuid
from contextlib import ExitStack
from typing import Final

import pytest

from pacha.field_register.tables import VisitRow
from pacha.shared_kernel.dtos import CardVisit, FolderStation, NewStation
from pacha.shared_kernel.enumerations import DeploymentState, VisitAction
from pacha.shared_kernel.identifiers import StationId, VisitId
from pacha.shared_kernel.values import Interval
from tests.support.card_queries import plain_request
from tests.support.field_register import COORDINATOR as REGISTER_COORDINATOR
from tests.support.field_register import (
    HERE,
    RegisterWorld,
    card_record,
    entry,
    new_deployment,
    new_visit,
    typed_time,
)
from tests.support.media_world import MediaWorld, burst, deployment_view, local

PROPOSED_DEPLOYMENT: Final = (
    "the deployment that the register proposes from the card's four entries, and the visits that "
    "the two cards then find, wait for a task that binds them, and no merged task does (QFR-6 in "
    "docs/design/field-register.md)"
)
DELETED_MEANWHILE: Final = (
    "UC-14 E17 runs since get_deployment_status has a body, and its binding belongs to the task "
    "that drives a deletion from another computer during an import, which no merged task does"
)
_SECOND_CARD: Final = "/cards/UNIT22_R2"
_SERVICE_VISIT: Final = dt.datetime(2026, 9, 8, 15, 0, tzinfo=dt.UTC)
_PLACED: Final = dt.datetime(2026, 8, 1, 14, 0, tzinfo=dt.UTC)
_RETRIEVED: Final = dt.datetime(2026, 10, 1, 15, 0, tzinfo=dt.UTC)


class RegisterVisits:
    """The register of the office computer, opened in a folder of its own when a flow needs it."""

    def __init__(self, world: MediaWorld, stack: ExitStack) -> None:
        """Keep Media's world, whose fake reads the register's visits, and the scenario's stack.

        Args:
            world: The office computer's Media world.
            stack: Closes the register at the scenario's end.
        """
        self._media = world
        self._stack = stack
        self.register: RegisterWorld | None = None
        self.state_before: DeploymentState | None = None
        self.hollow_creek: StationId | None = None

    def opened(self) -> RegisterWorld:
        """Open the register once, beside Media's data folder."""
        if self.register is None:
            folder = self._media.folder / "register"
            self.register = self._stack.enter_context(RegisterWorld.open(folder))
        return self.register

    def swapped(self, folder: str) -> None:
        """Place UNIT 201 at CAM03 on 1 August 2026, revise it on 8 September, fill its card."""
        register = self.opened()
        place = NewStation(code="CAM03", location_name="Upper lookout", coordinates=HERE)
        surveys = frozenset({register.survey()})
        request = new_deployment(register.camera("UNIT 201"), surveys, start=_PLACED)
        deployment = register.place(request.model_copy(update={"new_station": place}))
        register.service.add_visit_by_hand(
            REGISTER_COORDINATOR, deployment, new_visit(VisitAction.REVISION, _SERVICE_VISIT)
        )
        # Media reads the register's visit through its port, which no adapter serves yet, so the
        # fake carries the visit that the register holds (MQ1 in docs/design/media.md).
        self._media.reads.visit = CardVisit(
            visit=self._visit_of(VisitAction.REVISION),
            action=VisitAction.REVISION,
            moment=_SERVICE_VISIT,
            camera=register.camera_id("UNIT 201"),
            deployment=deployment,
            deployment_state=DeploymentState.ACTIVE,
            station="CAM03",
        )
        self._media.reads.deployment = deployment_view(Interval(_PLACED, None))
        self._media.source.add_card(folder, burst(local(2026, 8, 20, 8, 0), [10, 10, 600, 10]))

    def retrieval_card_first(self) -> None:
        """Retrieve UNIT 201 on 1 October 2026 and land the record of its card CAM03_R6 first."""
        register = self.opened()
        register.service.add_visit_by_hand(
            REGISTER_COORDINATOR,
            self._media.reads.visit.deployment,
            new_visit(VisitAction.RETRIEVAL, _RETRIEVED),
        )
        retrieval = self._visit_of(VisitAction.RETRIEVAL)
        register.outbox.append(card_record(register, "CAM03_R6", retrieval))
        self._media.reads.deployment = deployment_view(Interval(_PLACED, _RETRIEVED))

    def import_at_revision(self, folder: str) -> None:
        """Read the card, import it at the revision and hand its Card record to the register."""
        register = self.opened()
        revision = self._media.reads.visit
        self.state_before = register.service.get_deployment_status(
            REGISTER_COORDINATOR, revision.deployment
        ).state
        self._media.service.get_card_import_preview(self._media.coordinator, plain_request(folder))
        self._media.import_card(folder, visit=revision.visit)
        cards = [r for r in self._media.outbox.waiting.made if r.type == "Card"]
        register.outbox.append(*cards)

    def revision_holds_card(self, folder: str) -> bool:
        """Tell whether the register shows the card at the revision, the state left as it was."""
        shown = self.opened().service.get_card_visit(REGISTER_COORDINATOR, folder)
        return (
            shown.visit == self._media.reads.visit.visit
            and shown.action is VisitAction.REVISION
            and shown.station == "CAM03"
            and shown.deployment_state is self.state_before
        )

    def media_shown(self, folder: str) -> bool:
        """Tell whether the import's result shows the card's five media in two sequences."""
        result = self._media.service.get_card_import_result(
            self._media.coordinator, folder, self._media.reads.visit.visit
        )
        return (result.media_recorded, result.sequence_count) == (5, 2)

    def state_after(self, found: re.Match[str]) -> bool:
        """Tell whether the deployment is in the state that the step names."""
        status = self.opened().service.get_deployment_status(
            REGISTER_COORDINATOR, self._media.reads.visit.deployment
        )
        if found[1] == "Active":
            return status.state is DeploymentState.ACTIVE and status.end is None
        return status.state is DeploymentState.INGESTED and status.end == _RETRIEVED

    def no_visits(self) -> None:
        """Leave the register without any visit of UNIT 22, and save the project's pattern."""
        self.opened()
        self._media.reads.registered = False
        self._media.service.save_folder_name_pattern(
            self._media.coordinator, "{station}_R{revision}"
        )

    def unit_22(self, folder: str) -> None:
        """Fill card UNIT22_R1 with a photo a day from 1 to 28 March 2025."""
        self._media.source.add_card(folder, burst(local(2025, 3, 1, 9, 0), [86_400] * 27))

    def entries(self) -> None:
        """Put the four entries of UNIT 22 at Hollow Creek, a station of an older deployment."""
        register = self.opened()
        place = NewStation(code="HC01", location_name="Hollow Creek", coordinates=HERE)
        older = new_deployment(register.camera("UNIT 7"), frozenset({register.survey()}))
        self.hollow_creek = register.station_of(
            register.place(older.model_copy(update={"new_station": place}))
        )
        typed = [
            (VisitAction.PLACEMENT, typed_time(2025, 2, 27, 9, 0)),
            (VisitAction.REVISION, typed_time(2025, 3, 28, 10, 0)),
            (VisitAction.REVISION, typed_time(2025, 5, 7, 10, 0)),
            (VisitAction.RETRIEVAL, typed_time(2025, 7, 2, 11, 0)),
        ]
        register.epicollect.add(
            *(entry(n, a, t, camera_label="UNIT 22") for n, (a, t) in enumerate(typed, 1)),
            station=self.hollow_creek,
        )

    def second_card(self) -> None:
        """Fill card UNIT22_R2 beside the first, a photo a day from 29 March to 6 May 2025."""
        photos = burst(local(2025, 3, 29, 9, 0), [86_400] * 38)
        self._media.source.add_card(_SECOND_CARD, photos)

    def no_visit_found(self, folder: str) -> None:
        """Read the card, whose visits are not in PACHA, so no visit took it out (UC-14 V11)."""
        with pytest.raises(LookupError, match="no visit took"):
            self._media.service.get_card_import_preview(
                self._media.coordinator, plain_request(folder)
            )

    def folder_unmatched(self, folder: str) -> bool:
        """Tell whether the folder's name matches no station by the project's pattern."""
        return self._folder_station(folder).station is None

    def map_to_hollow_creek(self, folder: str) -> None:
        """Map the folder to Hollow Creek, under the name that PACHA gives for a mapping."""
        assert self.hollow_creek is not None
        name = self._folder_station(folder).folder_name
        self._media.service.save_folder_mapping(self._media.coordinator, name, self.hollow_creek)

    def mapping_kept(self, folder: str) -> bool:
        """Tell whether the one mapping gives Hollow Creek for this card and for the second."""
        found = {self._folder_station(card).station for card in (folder, _SECOND_CARD)}
        return found == {self.hollow_creek}

    def _folder_station(self, folder: str) -> FolderStation:
        """Ask Media which station the folder's name stands for."""
        return self._media.service.get_folder_station(self._media.coordinator, folder)

    def snapshot(self) -> bytes:
        """Digest the register's file and records, or nothing while no flow opened it."""
        return b"" if self.register is None else self.register.snapshot()

    def _visit_of(self, action: VisitAction) -> VisitId:
        """Give the register's one visit of an action."""
        (row,) = self.opened().rows(VisitRow, VisitRow.action == action.value)
        return VisitId(uuid.UUID(row.id))
