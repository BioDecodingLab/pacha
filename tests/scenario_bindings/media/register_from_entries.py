"""The Field register's part of UC-14 V11 and E18: deployments that reach PACHA after the card.

UC-14 V11 imports a card whose visits are only in Epicollect, or in no system, and E18 ends a
deployment whose card cannot be read. The steps act on the register world that
``RegisterVisits`` opens, so both bindings read the same stations.
"""

import datetime as dt
import uuid
from typing import Final

from pacha.field_register.tables import VisitRow
from pacha.shared_kernel.dtos import CardVisit, EntryOffer, NewStation, Period
from pacha.shared_kernel.enumerations import DeploymentState, EffortExclusionKind, VisitAction
from pacha.shared_kernel.identifiers import DeploymentId, StationId, VisitId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.scenes import placed, retrieve
from tests.scenario_bindings.media.register_visits import SECOND_CARD, RegisterVisits
from tests.support.card_queries import plain_request
from tests.support.field_register import COORDINATOR as REGISTER_COORDINATOR
from tests.support.field_register import HERE, new_deployment
from tests.support.media_world import MediaWorld, burst, deployment_view, local

_NEW_CARD: Final = "/cards/CAM15_R1"
_CRACKED: Final = "La tarjeta está rota"


class RegisterFromEntries:
    """Proposes, registers and ends the deployments of UC-14 V11 and E18."""

    def __init__(self, world: MediaWorld, visits: RegisterVisits) -> None:
        """Keep the computer's world and the register world of the visits' binding.

        Args:
            world: The computer that imports.
            visits: Opens the register and keeps station HC01.
        """
        self._media = world
        self._visits = visits
        self._offers: list[EntryOffer] = []
        self._recorded: list[CardVisit] = []
        self._cam15: StationId | None = None
        self._registered: DeploymentId | None = None
        self._without_media: DeploymentId | None = None

    def _set_up_station(self) -> StationId:
        """Give station HC01, which a Given sets up before the register proposes from it."""
        assert self._visits.hollow_creek is not None, "a Given sets up station HC01 first"
        return self._visits.hollow_creek

    def proposed_from_entries(self) -> bool:
        """Read the station's entries of the year that no deployment uses yet, to propose (V11)."""
        register = self._visits.opened()
        year = Period(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
        self._offers = register.service.list_unregistered_entries(
            REGISTER_COORDINATOR, self._set_up_station(), year
        )
        return [offer.action for offer in self._offers] == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
            VisitAction.REVISION,
            VisitAction.RETRIEVAL,
        ]

    def register_proposed(self) -> None:
        """Record the proposed deployment and give Media the visits that the register now holds."""
        register = self._visits.opened()
        before = {row.id for row in register.rows(VisitRow)}
        register.service.register_deployment_from_entries(
            REGISTER_COORDINATOR, self._set_up_station(), {offer.entry for offer in self._offers}
        )
        rows = [row for row in register.rows(VisitRow) if row.id not in before]
        reads = self._media.reads
        self._recorded = sorted(
            (
                CardVisit(
                    visit=VisitId(uuid.UUID(str(row.id))),
                    action=VisitAction(str(row.action)),
                    moment=dt.datetime.fromisoformat(str(row.moment)),
                    camera=reads.visit.camera,
                    deployment=reads.visit.deployment,
                    deployment_state=DeploymentState.ENDED,
                    station="HC01",
                )
                for row in rows
            ),
            key=lambda visit: visit.moment,
        )
        reads.registered = True
        reads.visit = self._recorded[1]
        reads.moments = {visit.visit: visit for visit in self._recorded}
        station = self._set_up_station()
        reads.stations["HC01"] = station
        reads.station_visits[station] = list(self._recorded)
        reads.deployment = deployment_view(
            Interval(self._recorded[0].moment, self._recorded[-1].moment)
        )

    def recorded_with_visits(self) -> bool:
        """Tell whether the register holds the deployment with the four entries as its visits."""
        return [visit.action for visit in self._recorded] == [
            offer.action for offer in self._offers
        ]

    def card_goes_to(self, folder: str, day: dt.date) -> bool:
        """Tell whether the register offers, and the preview shows, the revision of a day."""
        media = self._media
        # The first photo of the folder's card stands for the date the screen asks the offers for.
        first_photo = dt.datetime.combine(day, dt.time(9), dt.UTC) - dt.timedelta(days=27)
        offered = {
            offer.moment.date()
            for offer in self._visits.opened().service.list_card_entries(
                REGISTER_COORDINATOR, self._set_up_station(), first_photo
            )
            if offer.action is VisitAction.REVISION
        }
        preview = media.service.get_card_import_preview(media.coordinator, plain_request(folder))
        shown = preview.visit
        return (
            day in offered and shown.action is VisitAction.REVISION and shown.moment.date() == day
        )

    def second_card_goes_to(self, day: dt.date) -> bool:
        """Tell whether the second card of the folder finds the revision of a day by itself."""
        return self.card_goes_to(SECOND_CARD, day)

    def unit_216(self) -> None:
        """Add the card of UNIT 216, set up at station CAM15 with no entry in Epicollect."""
        register = self._visits.opened()
        place = NewStation(code="CAM15", location_name="New lookout", coordinates=HERE)
        first = new_deployment(register.camera("UNIT 8"), frozenset({register.survey("2026")}))
        self._cam15 = register.station_of(
            register.place(first.model_copy(update={"new_station": place}))
        )
        self._media.source.add_card(_NEW_CARD, burst(local(2026, 9, 21, 9, 0), [86_400] * 9))

    def nothing_to_propose(self) -> bool:
        """Tell whether Epicollect holds no entry of CAM15 for the screen to propose."""
        year = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31))
        assert self._cam15 is not None, "a Given sets up station CAM15 first"
        offers = self._visits.opened().service.list_unregistered_entries(
            REGISTER_COORDINATOR, self._cam15, year
        )
        return not offers

    def register_herself(self) -> None:
        """Register CAM15's deployment by hand, as UC-13 does, once nothing was proposed."""
        register = self._visits.opened()
        assert self._cam15 is not None, "a Given sets up station CAM15 first"
        request = new_deployment(
            register.camera("UNIT 216"), frozenset({register.survey("2026 b")}), station=self._cam15
        )
        self._registered = register.place(request)

    def registered_herself(self) -> bool:
        """Tell whether the deployment that she registered stands at station CAM15."""
        assert self._registered is not None, "a When registers the deployment first"
        return self._visits.opened().station_of(self._registered) == self._cam15

    def end_without_media(self) -> None:
        """End UNIT 211's deployment, whose only card cracked, with no media (UC-13 V5.1)."""
        register = self._visits.opened()
        scene = placed(register)
        retrieve(register, scene.deployment, camera_on=True)
        register.service.record_deployment_without_media(
            REGISTER_COORDINATOR, scene.deployment, _CRACKED
        )
        self._without_media = scene.deployment

    def worked_without_data(self) -> bool:
        """Tell whether the register leaves the ended deployment's nights out of the effort."""
        assert self._without_media is not None, "a When ends the deployment first"
        shown = self._visits.opened().service.get_deployment(
            REGISTER_COORDINATOR, self._without_media
        )
        nights = [
            exclusion
            for exclusion in shown.effort_exclusions
            if exclusion.kind is EffortExclusionKind.NIGHTS_WORKED_WITHOUT_DATA
        ]
        return (
            shown.trap_nights == 0
            and [exclusion.reason for exclusion in nights] == [_CRACKED]
            and nights[0].period.start == shown.start.date()
        )
