"""The scenario binding of UC-13 E6: the dates of a deployment against the media of its card.

The register refuses a start after, or an end before, the media already imported, and it learns
their times from Media, which never shares a file with it (D-1057). The world therefore joins both
modules: Media imports the card, and the times that its ``get_media_time_bounds`` gives reach the
register as they reach it in the running core. The steps that this module performs belong to flow
E6; the register's other flows run through ``uc_13.py`` and ``uc_13_deployments.py``.
"""

import dataclasses
import datetime as dt
import re
from collections.abc import Callable
from typing import Final

from pacha.field_register.errors import DatesExcludeImportedMedia
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.dtos import MediaTimeBounds, NewStation
from pacha.shared_kernel.identifiers import DeploymentId
from pacha.shared_kernel.values import Interval
from tests.acceptance.steps.scenario import Keyword, Step
from tests.contract_bindings.field_register.scenes import change
from tests.support.field_register import COORDINATOR, HERE, RegisterWorld, new_deployment
from tests.support.media_world import STATION, MediaWorld, burst, deployment_view, local
from tests.support.scenario_worlds import run_bound_step

_ZONE: Final = dt.timezone(dt.timedelta(hours=-5))
_PLACED: Final = dt.datetime(2026, 9, 20, 14, 0, tzinfo=dt.UTC)
_VISITED: Final = dt.datetime(2026, 10, 8, 12, 0, tzinfo=dt.UTC)
_FIRST_PHOTO: Final = local(2026, 10, 7, 23, 49)
"""The camera's time of the first photo; the next ones come a minute after each other."""


def _at_the_clock_of_the_station(
    year: int, month: int, day: int, hour: int, minute: int
) -> dt.datetime:
    """Give an instant by the clock of the station, at UTC minus five."""
    return dt.datetime(year, month, day, hour, minute, tzinfo=_ZONE).astimezone(dt.UTC)


@dataclasses.dataclass
class CardDatesFlow:
    """One scenario of flow E6, over the register and the Media that imported the card.

    Attributes:
        register: The register's world.
        open_media: Opens Media's world in a folder of the scenario's own, once.
        media: Media's world, once the first step imported the card.
        deployment: The deployment that the card belongs to.
        card: The label of the imported card.
        refused: The refusal that the last end earned.
    """

    register: RegisterWorld
    open_media: Callable[[], MediaWorld]
    media: MediaWorld | None = None
    deployment: DeploymentId | None = None
    card: str | None = None
    refused: DatesExcludeImportedMedia | None = None

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform a step of flow E6 that this module binds.

        Returns:
            False when the step is not one of this module's, such as the coordinator's sign-in,
            which every flow of UC-13 shares.
        """
        return run_bound_step(_STEPS, self, keyword, step)

    def snapshot(self) -> bytes:
        """Digest Media's file and the records it made, which a Then step leaves as they were."""
        return b"" if self.media is None else self.media.snapshot()

    def _bounds(self) -> MediaTimeBounds:
        assert self.media is not None, "the card is imported"
        assert self.deployment is not None, "the card's deployment exists"
        return self.media.service.get_media_time_bounds(self.media.coordinator, self.deployment)

    def _end(self, end: dt.datetime) -> None:
        assert self.deployment is not None, "the card's deployment exists"
        self.register.service.update_deployment(COORDINATOR, self.deployment, change(end=end))

    # --- Given

    def import_card(self, found: re.Match[str]) -> None:
        """Place the camera at the station, and import the card that took it out, in Media."""
        station = found["station"]
        deployment = self.register.place(
            new_deployment(
                self.register.camera(found["camera"]),
                frozenset({self.register.survey()}),
                start=_PLACED,
                place=NewStation(code=station, location_name=f"At {station}", coordinates=HERE),
            )
        )
        media = self.open_media()
        reads = media.reads
        reads.visit = reads.visit.model_copy(
            update={"deployment": deployment, "moment": _VISITED, "station": station}
        )
        reads.deployment = deployment_view(
            Interval(_PLACED, _VISITED + dt.timedelta(days=1)), deleted_at=None
        )
        reads.stations = {station: STATION}
        reads.station_visits = {STATION: [reads.visit]}
        card = f"/cards/{found['card']}"
        media.source.add_card(card, burst(_FIRST_PHOTO, [60, 60]))
        media.import_card(card)
        self.media, self.deployment, self.card = media, deployment, found["card"]

    def confirm_times(self, found: re.Match[str]) -> None:
        """Confirm the time of every photo of the card, as a clock check does (UC-14 E4).

        The register learns the first time and the last confirmed time of a deployment's media
        from Media, and the two files stay apart (D-1057). The step reads both from Media's service
        and hands them to the fakes of the register's two ports, as the running core does through
        its views.
        """
        del found
        assert self.media is not None, "the card is imported"
        assert self.deployment is not None, "the card's deployment exists"
        with self.media.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
            CardMediumRow.update(time_confirmed=True).execute()
        bounds = self._bounds()
        assert bounds.first_medium_time is not None
        assert bounds.last_confirmed_medium_time is not None
        self.register.media.first_times[self.deployment] = bounds.first_medium_time
        self.register.times.times[self.deployment] = bounds.last_confirmed_medium_time

    # --- When

    def end_before_the_photos(self, found: re.Match[str]) -> None:
        """End the deployment on the date of the field sheet, which the photos contradict."""
        del found
        try:
            self._end(_at_the_clock_of_the_station(2026, 10, 1, 9, 0))
        except DatesExcludeImportedMedia as refusal:
            self.refused = refusal

    def correct_the_end(self, found: re.Match[str]) -> None:
        """Correct the end to the day the team retrieved the camera."""
        del found
        self._end(_at_the_clock_of_the_station(2026, 10, 19, 9, 0))

    # --- Then

    def says_where_the_photos_end(self, found: re.Match[str]) -> None:
        """The refusal stood, and Media names the card and the time of its last confirmed photo."""
        assert self.refused is not None, "the end was refused"
        bounds = self._bounds()
        assert bounds.card == found["card"] == self.card
        assert bounds.last_confirmed_medium_time == _at_the_clock_of_the_station(
            2026, 10, 7, 23, 51
        )

    def ends_on_the_corrected_day(self, found: re.Match[str]) -> None:
        """The deployment ends on the corrected day."""
        del found
        assert self.deployment is not None
        shown = self.register.service.get_deployment(COORDINATOR, self.deployment)
        assert shown.end is not None
        assert shown.end.astimezone(_ZONE).date() == dt.date(2026, 10, 19)


_STEPS: Final[
    list[tuple[Keyword, re.Pattern[str], Callable[[CardDatesFlow, re.Match[str]], None]]]
] = [
    (
        Keyword.GIVEN,
        re.compile(
            r'the card "(?P<card>[^"]+)" of the deployment of "(?P<camera>[^"]+)" at the station '
            r'"(?P<station>[^"]+)" is imported'
        ),
        CardDatesFlow.import_card,
    ),
    (
        Keyword.GIVEN,
        re.compile(r"it holds photos with confirmed times until 7 October 2026 at 23:51"),
        CardDatesFlow.confirm_times,
    ),
    (
        Keyword.WHEN,
        re.compile(r"the coordinator ends the deployment on 1 October 2026"),
        CardDatesFlow.end_before_the_photos,
    ),
    (
        Keyword.THEN,
        re.compile(
            r'PACHA says that "(?P<card>[^"]+)" holds photos with confirmed times until '
            r"7 October 2026 at 23:51"
        ),
        CardDatesFlow.says_where_the_photos_end,
    ),
    (
        Keyword.WHEN,
        re.compile(r"the coordinator corrects the end to 19 October 2026"),
        CardDatesFlow.correct_the_end,
    ),
    (
        Keyword.THEN,
        re.compile(r"PACHA ends the deployment on 19 October 2026"),
        CardDatesFlow.ends_on_the_corrected_day,
    ),
]


__all__ = ["CardDatesFlow"]
