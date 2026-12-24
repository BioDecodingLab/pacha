"""The scenario binding of UC-38, Report on dataset versions: flows V2, V3 and E1.

Flow V2 reads the counts of the media that two versions lack: the fake of the views of Media holds
why each medium is absent. Flow V3 asks for the versions no longer in use, and flow E1 asks for a
target field that no version carries. The flow main reports pending, since its list warns of a
failed check that a saved version keeps no record of (D-1114).
"""

import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.models.datasets import ScopeContent
from pacha.shared_kernel.dtos import (
    AbsentMedia,
    BinnedMedia,
    DatasetVersionListing,
    DatasetVersionReport,
)
from pacha.shared_kernel.enumerations import DeletionBlocker, ModelState
from pacha.shared_kernel.identifiers import DatasetVersionId
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.datasets import generate, medium_id, scope, station
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.version_scene import BEHAVIOUR
from tests.support.version_views import Absence

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_WAITS: Final = {
    "main": (
        "the warning that RIO09 holds 60% of the test tracks, a check that the kept split no "
        "longer passes: a saved version keeps no record of a failed check (DV15 and QV16 of "
        "docs/design/models-and-datasets.md)"
    ),
}
# Each version's twelve stations hold media of their own, so it counts only the media it lacks.
_SIERRA_FIRST: Final = 1
_BOSQUE_FIRST: Final = 20
_SIERRA_STATION: Final = 7
_BOSQUE_STATION: Final = 27
_PHOTOS_OF_A_STATION: Final = 30


def _stations_from(first: int) -> ScopeContent:
    """Build a scope of twelve stations with thirty photos each, numbered from ``first``."""
    return dataclasses.replace(
        scope(),
        stations=tuple(
            station(number, media=_PHOTOS_OF_A_STATION) for number in range(first, first + 12)
        ),
    )


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclasses.dataclass
# pylint: disable-next=too-many-public-methods  # One method for each step.
class ListWorld:
    """The practitioner's computer, with the versions that the steps generate.

    Attributes:
        world: Models and datasets with its fakes.
        versions: Each version by the name that the steps give it.
        listing: What the list of versions in use last showed.
        old: What the list of versions no longer in use last showed.
        records_before: How many records existed when the list was last asked.
    """

    world: ModelsWorld
    versions: dict[str, DatasetVersionId] = dataclasses.field(default_factory=dict)
    listing: DatasetVersionListing | None = None
    old: list[DatasetVersionReport] = dataclasses.field(default_factory=list)
    records_before: int = 0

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
        """Digest the module's file, the records made and the fakes."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow in _WAITS:
            pytest.skip(f"{PENDING} UC-38 flow {step.flow} waits for {_WAITS[step.flow]}")
        for registered, pattern, method in _REGISTRY:
            if registered is keyword and pattern.fullmatch(step.text) is not None:
                method(self, step)
                return
        message = f"UC-38 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def _report(self, name: str) -> DatasetVersionReport:
        """Find the report of a version among the versions no longer in use."""
        (found,) = [report for report in self.old if report.name == name]
        return found

    def _absent(self, station_number: int, kind: Absence, copies: range) -> None:
        """Mark some photos of a station absent in the views of Media."""
        for copy in copies:
            self.world.versions.absences[medium_id(station_number, copy)] = kind

    @_step(Keyword.GIVEN, r"Teo, an ML practitioner, is identified")
    def teo_is_identified(self, step: Step) -> None:
        """Read nothing: the practitioner of the tests is the world's."""
        del step

    @_step(
        Keyword.GIVEN,
        r"a coordinator's computer reported 12 photos of station RIO07 that "
        r'"(?P<name>[^"]+)" holds missing from the cloud store',
    )
    def twelve_photos_are_missing(self, step: Step) -> None:
        """Generate the version, whose station then lacks twelve photos."""
        self.versions[step.quoted[0]] = generate(
            self.world, line_name="sierra-2026", content=_stations_from(_SIERRA_FIRST)
        )
        self._absent(_SIERRA_STATION, Absence.AWAITING_RESTORE, range(12))

    @_step(
        Keyword.GIVEN,
        r"Celia, a coordinator, marked 2 of those 12 photos lost after the backup proved "
        r"damaged too",
    )
    def two_of_them_are_lost(self, step: Step) -> None:
        """Turn two of the missing photos lost."""
        del step
        self._absent(_SIERRA_STATION, Absence.LOST, range(2))

    @_step(
        Keyword.GIVEN,
        r'Celia emptied from the "Papelera" 3 other photos of RIO07 that "[^"]+" holds, at the '
        r"legal request of a visitor who appears in them",
    )
    def three_photos_are_erased(self, step: Step) -> None:
        """Erase three other photos of the station."""
        del step
        self._absent(_SIERRA_STATION, Absence.ERASED, range(12, 15))

    @_step(
        Keyword.GIVEN,
        r'4 more photos of RIO07 that "[^"]+" holds have waited in the "Papelera" since '
        r"2 November 2026",
    )
    def four_photos_wait_in_the_bin(self, step: Step) -> None:
        """Put four more photos in the recycle bin, which erases them thirty days later."""
        del step
        self._absent(_SIERRA_STATION, Absence.IN_BIN, range(15, 19))

    @_step(
        Keyword.GIVEN,
        r"Celia moved 1 more photo of RIO07 that \"[^\"]+\" holds to the coordinators' folder "
        r"with \"retener\", because the law requires keeping it",
    )
    def one_photo_is_retained(self, step: Step) -> None:
        """Move one more photo to the coordinators' folder."""
        del step
        self._absent(_SIERRA_STATION, Absence.RETAINED, range(19, 20))

    @_step(
        Keyword.GIVEN,
        r'"(?P<name>[^"]+)" lacks only 3 photos of RIO08 that Celia erased, marked "borrado", '
        r"and 1 photo of RIO08 that she moved to the coordinators' folder with \"retener\"",
    )
    def bosque_lacks_four_photos(self, step: Step) -> None:
        """Generate the second version, which lacks three erased photos and a retained one."""
        self.versions[step.quoted[0]] = generate(
            self.world, line_name="bosque-2026", content=_stations_from(_BOSQUE_FIRST)
        )
        self._absent(_BOSQUE_STATION, Absence.ERASED, range(3))
        self._absent(_BOSQUE_STATION, Absence.RETAINED, range(3, 4))

    @_step(Keyword.WHEN, r"Teo asks for the dataset versions(?: again)?")
    def teo_asks_for_the_versions(self, step: Step) -> None:
        """Read the versions in use, and keep how many records were made before."""
        del step
        self.records_before = len(self.world.outbox.waiting.made)
        self.listing = self.world.service.get_dataset_version_listing(
            PRACTITIONER, None, None, None
        )

    def _report_in_use(self, name: str) -> DatasetVersionReport:
        """Find the report of a version that the list last showed."""
        assert self.listing is not None
        (found,) = [report for report in self.listing.versions if report.name == name]
        return found

    def _absent_media(self, name: str) -> AbsentMedia:
        """Give the absent media that the list shows for a version."""
        absent = self._report_in_use(name).absent_media
        assert absent is not None
        return absent

    @_step(
        Keyword.THEN,
        r'"[^"]+" shows a separate count for each kind of absent media:',
    )
    def shows_a_count_for_each_kind(self, step: Step) -> None:
        """Read the count of each kind against the scenario's table."""
        absent = self._absent_media(step.quoted[0])
        shown = [
            absent.awaiting_restore,
            absent.lost,
            sum(found.count for found in absent.in_bin),
            absent.erased,
            absent.retained,
        ]
        assert step.parsed.datatable is not None
        assert shown == [int(row[1]) for row in step.parsed.datatable[1:]]

    @_step(
        Keyword.THEN,
        r'PACHA says that a training or an evaluation on "[^"]+" cannot be repeated until a '
        r"coordinator restores the 10 photos from the backup",
    )
    def a_run_waits_for_the_restore(self, step: Step) -> None:
        """Read the ten photos that await a restore."""
        assert self._absent_media(step.quoted[0]).awaiting_restore == 10  # The scenario's count.

    @_step(
        Keyword.THEN,
        r'PACHA says that a coordinator can still restore the 4 photos in the "Papelera" until '
        r'2 December 2026, and that after that date "[^"]+" can never be repeated in full',
    )
    def the_bin_can_be_restored_until_its_date(self, step: Step) -> None:
        """Read the date on which the bin erases the four photos."""
        absent = self._absent_media(step.quoted[1])
        assert absent.in_bin == (BinnedMedia(count=4, erase_on=dt.date(2026, 12, 2)),)

    @_step(Keyword.THEN, r"PACHA says that a restore skips the 3 erased photos")
    def a_restore_skips_the_erased(self, step: Step) -> None:
        """Read the erased photos, which an export of the version leaves out as well."""
        del step
        export = self.world.service.get_dataset_export(
            PRACTITIONER, self.versions["sierra-2026-v1"], for_publication=False
        )
        assert self._absent_media("sierra-2026-v1").erased == 3  # The scenario's count.
        assert export.media_left_out == 4  # The three erased photos and the retained one.

    @_step(
        Keyword.THEN,
        r'PACHA says that "[^"]+" can never be repeated in full, because of the lost, the '
        r"erased and the retained photos",
    )
    def never_repeated_in_full(self, step: Step) -> None:
        """Read that the version has lost, erased and retained photos."""
        absent = self._absent_media(step.quoted[0])
        assert min(absent.lost, absent.erased, absent.retained) > 0

    @_step(
        Keyword.THEN,
        r"PACHA says that a version reads only the shared folder, where the retained photo no "
        r"longer is",
    )
    def the_retained_photo_left_the_shared_folder(self, step: Step) -> None:
        """Read the retained photo, which left the shared folder."""
        del step
        assert self._absent_media("sierra-2026-v1").retained == 1

    @_step(
        Keyword.THEN,
        r'PACHA records nothing, and "[^"]+", its hash and its labels do not change',
    )
    def pacha_records_nothing(self, step: Step) -> None:
        """Read that no record followed the list and that the hash is the version's own."""
        name = step.quoted[0]
        report = self._report(name) if self.old else self._report_in_use(name)
        ((digest,),) = self.world.rows(
            "SELECT hash FROM dataset_version WHERE id = ?", str(self.versions[name])
        )
        assert (report.hash, report.blanked_values) == (digest, 0)
        assert self.old or len(self.world.outbox.waiting.made) == self.records_before

    @_step(
        Keyword.THEN,
        r'"[^"]+" shows 3 photos erased, marked "borrado", and 1 photo moved to the '
        r"coordinators' folder, with no photo awaiting a restore",
    )
    def shows_the_erased_and_the_retained(self, step: Step) -> None:
        """Read the counts of the second version, which lacks no other media."""
        assert self._absent_media(step.quoted[0]) == AbsentMedia(
            awaiting_restore=0, lost=0, in_bin=(), erased=3, retained=1
        )

    @_step(
        Keyword.THEN,
        r'PACHA says that a restore skips the 3 erased photos and that "[^"]+" can never be '
        r"repeated in full",
    )
    def a_restore_skips_them(self, step: Step) -> None:
        """Read that erased photos keep the second version from being repeated."""
        absent = self._absent_media(step.quoted[0])
        assert (absent.erased, absent.retained) == (3, 1)

    @_step(
        Keyword.GIVEN, r'Teo, an ML practitioner, sees the list of dataset versions offering ".*"'
    )
    def teo_sees_the_list(self, step: Step) -> None:
        """Read nothing: the steps that follow arrange the versions that the list offers."""
        del step

    @_step(
        Keyword.GIVEN,
        r'a training run used "(?P<name>[^"]+)", and its model is now retired',
    )
    def a_run_used_it(self, step: Step) -> None:
        """Generate the first version of a line, with a run whose model is retired."""
        name = step.quoted[0]
        version = generate(self.world, line_name=name.rsplit("-v", 1)[0], content=scope())
        self.versions[name] = version
        model = self.world.detector("Retired detector")
        self.world.set_state(model, ModelState.REJECTED)
        self.world.retire_weights(model)
        self.world.write(
            "training_run",
            id=str(uuid.uuid4()),
            model=str(model),
            dataset_version=str(version),
            state="Finished",
            configured_at="2026-01-01T00:00:00+00:00",
        )

    @_step(
        Keyword.GIVEN,
        r'"(?P<newer>[^"]+)" is a newer version of the line of "(?P<older>[^"]+)"',
    )
    def a_newer_version_exists(self, step: Step) -> None:
        """Generate the extension of the older version, which is the next of its line."""
        newer, older = step.quoted[:2]
        self.versions[newer] = generate(
            self.world, line_name=None, parent_version=self.versions[older]
        )

    @_step(Keyword.WHEN, r'Teo chooses "Mostrar las antiguas \(1\)"')
    def teo_asks_for_the_old_versions(self, step: Step) -> None:
        """Read the versions that are no longer in use."""
        del step
        self.old = self.world.service.list_dataset_versions_no_longer_in_use(
            PRACTITIONER, None, None, None
        )
        self.listing = self.world.service.get_dataset_version_listing(
            PRACTITIONER, None, None, None
        )

    @_step(
        Keyword.THEN,
        r'PACHA adds "[^"]+", marked no longer in use, with its hash, its line, the training run '
        r"that used it and its retired model",
    )
    def pacha_adds_the_old_version(self, step: Step) -> None:
        """Read that the old version carries its hash, its line, its run and its retired model."""
        report = self._report(step.quoted[0])
        ((digest,),) = self.world.rows(
            "SELECT hash FROM dataset_version WHERE id = ?", str(self.versions[step.quoted[0]])
        )
        assert report.no_longer_in_use
        assert (report.hash, report.line) == (digest, "sierra-2025")
        (run,) = report.runs
        assert (run.model, run.model_state) == ("Retired detector", ModelState.REJECTED)
        assert self.world.rows("SELECT 1 FROM model WHERE weights_retired = 1")

    @_step(Keyword.THEN, r'PACHA says that a newer version of its line exists, "[^"]+"')
    def pacha_names_the_newer_version(self, step: Step) -> None:
        """Read that the newer version of the line is in use and stays in the list."""
        assert self.listing is not None
        assert [report.name for report in self.listing.versions] == [step.quoted[0]]
        assert self.listing.versions_left_out == 1

    @_step(
        Keyword.THEN,
        r'PACHA shows that "[^"]+" may not be deleted, since a training run used it',
    )
    def pacha_says_it_may_not_be_deleted(self, step: Step) -> None:
        """Read that the old version cannot be deleted, and why."""
        report = self._report(step.quoted[0])
        assert not report.deletable
        assert DeletionBlocker.TRAINING_RUN_NAMES_VERSION in report.deletion_blockers

    @_step(
        Keyword.GIVEN,
        r"Teo, an ML practitioner, abandoned the only dataset version he started with the "
        r"behaviour as its target field",
    )
    def teo_abandoned_the_only_version(self, step: Step) -> None:
        """Read that no version exists, since the practitioner abandoned the only one he began."""
        del step
        assert not self.world.rows("SELECT 1 FROM dataset_version")

    @_step(
        Keyword.WHEN,
        r"Teo asks for the dataset versions whose target field is the behaviour",
    )
    def teo_asks_for_the_behaviour(self, step: Step) -> None:
        """Read the list of versions that learn the behaviour, and the old ones that do."""
        del step
        self.listing = self.world.service.get_dataset_version_listing(
            PRACTITIONER, None, None, BEHAVIOUR
        )
        self.old = self.world.service.list_dataset_versions_no_longer_in_use(
            PRACTITIONER, None, None, BEHAVIOUR
        )

    @_step(Keyword.THEN, r"PACHA shows an empty list")
    def pacha_shows_an_empty_list(self, step: Step) -> None:
        """Read that no version in use matches."""
        del step
        assert self.listing is not None
        assert self.listing.versions == ()

    @_step(Keyword.THEN, r"PACHA says that no version no longer in use matches either")
    def pacha_says_no_old_version_matches(self, step: Step) -> None:
        """Read that no old version matches, and that none was left out."""
        del step
        assert self.listing is not None
        assert (self.listing.versions_left_out, self.old) == (0, [])

    @_step(Keyword.THEN, r'PACHA offers no "Mostrar las antiguas"')
    def pacha_offers_no_old_versions(self, step: Step) -> None:
        """Read that nothing was left out, so nothing is offered."""
        del step
        assert self.listing is not None
        assert self.listing.versions_left_out == 0

    @_step(Keyword.THEN, r"PACHA records nothing")
    def pacha_records_nothing_at_all(self, step: Step) -> None:
        """Read that no version exists; the runtime reads that nothing changed."""
        del step
        assert not self.world.rows("SELECT 1 FROM dataset_version")


@contextmanager
def open_world(folder: Path) -> Iterator[ListWorld]:
    """Open the practitioner's computer in the folder; the cloud store accepts each act at once."""
    with ModelsWorld.open(folder, accepting=True) as world:
        yield ListWorld(world)
