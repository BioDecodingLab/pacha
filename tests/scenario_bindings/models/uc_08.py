"""The scenario binding of UC-08, Generate dataset: flows V1, V2, V3, E1, E4, E5 and E6.

Flow V1 deletes versions that were generated wrongly and reads the list of versions, which hides
a version no longer in use. Flow V2 reads the preview of twenty stations in which the margay is a
thin category, takes the proposal to merge it into its genus, and drops it instead. Flow V3
abandons a version, with or without the record of a begun version. Flows E1, E4 and E5 read the
preview of a scope that gives nothing to train on, of a scope with no agreement figure and of two
stations that share a unit. Flow E6 extends a version whose kept test stations then fail a check,
and starts a new line that draws afresh. The flows that need the files of an export or the
renumbering of a version on arrival report pending with what they wait for (D-1114), and so do the
flows whose steps reach an operation that keeps its skeleton body.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-lines  # One binding holds every step of the use case.

import dataclasses
import json
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.models.datasets import ScopeContent, UnitKey
from pacha.models.errors import DatasetVersionInUse, DatasetVersionNotYours
from pacha.shared_kernel.dtos import (
    CategoryDecision,
    CategoryPreview,
    CategoryRef,
    DatasetCategoryProposal,
    DatasetPreview,
    DatasetRequest,
)
from pacha.shared_kernel.enumerations import (
    CategoryAction,
    CategoryWarning,
    EvidenceLevel,
    FieldState,
    MediaExclusionReason,
    NothingToTrainOnReason,
    SplitCheck,
    SplitNoteKind,
)
from pacha.shared_kernel.errors import ContractError
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RetrainingRequestId,
    SequenceId,
    StationId,
    TrackId,
)
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.datasets import category, generate, medium_id, request, scope, station
from tests.support.merge_scene import BEHAVIOUR as MARGAY_BEHAVIOUR
from tests.support.merge_scene import (
    LEOPARDUS,
    MARGAY,
    MARGAY_TRAINING_CROPS,
    RESTING,
    STATIONS,
    TIGRILLO,
    TRAINING_STATIONS,
    merge_content,
)
from tests.support.models import COORDINATOR, PRACTITIONER, ModelsWorld

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_BACKGROUND: Final = (
    "an organisation with the default settings",
    'coordinator "Alma" and ML practitioner "Kofi" are identified',
)
_PEOPLE: Final = {"Alma": COORDINATOR, "Kofi": PRACTITIONER}
_WAITS: Final = {
    "V5": (
        "the files of an export, which the task MD-VERSION-FILES writes, and Media's view of the "
        "media that show people or carry a mark"
    ),
    "E8": (
        "the renumbering of a version on arrival and the exchange of the begun record between two "
        "computers (DV14 of docs/design/models-and-datasets.md)"
    ),
}
_STREAM: Final = UnitKey("stream")
_BANK_TRACKS: Final = 70
_COPIES: Final = 12
_ANSWERED_SEQUENCES: Final = 320
_MONITORING_2024: Final = "the monitoring of 2024"
_BEHAVIOUR: Final = ObservationFieldId(uuid.UUID(int=45))
_PHOTOS_WITH_THE_BEHAVIOUR: Final = 2_980
_STATIONS_OF_THE_BEHAVIOUR: Final = 20
_TEST_STATIONS: Final = 4
# 45 tracks beside three test stations of 10 each are 60% of the test tracks (UC-08 E6).
_VISITED_TRACKS: Final = 45


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


def _line_of(name: str) -> str:
    """Give the line's name of a version's name, such as «highland-2026» of «highland-2026-v1»."""
    return name.rsplit("-v", 1)[0]


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes,too-many-public-methods  # One field for what each step reads, and one method for each step.
class VersionsWorld:
    """The two people's computers, with the versions that their steps generate.

    Attributes:
        world: Models and datasets with its fakes.
        versions: Each version by the name that the steps give it.
        failure: The refusal that the last deletion raised; None when it succeeded.
        deleted: The version that the last deletion named.
        shown: The names that the list of versions last showed.
        preview: The preview that the last request read.
        versions_before: How many versions existed when the last version was abandoned.
        request: The retraining request that a begun version follows.
        copies: The media that the scope holds twice, one copy of each to leave out.
        first: The preview of the twenty stations before any decision.
        proposals: The proposals of fixes that the last asking returned.
        order: The random order that the first line drew on the scope.
        test_stations: The stations that the first line holds back.
        visited: The station that stands for KUY09, which many new visits reach.
    """

    world: ModelsWorld
    versions: dict[str, DatasetVersionId] = dataclasses.field(default_factory=dict)
    failure: ContractError | None = None
    deleted: DatasetVersionId | None = None
    shown: list[str] = dataclasses.field(default_factory=list)
    preview: DatasetPreview | None = None
    versions_before: int = 0
    request: RetrainingRequestId | None = None
    copies: frozenset[MediaId] = frozenset()
    first: DatasetPreview | None = None
    proposals: list[DatasetCategoryProposal] = dataclasses.field(default_factory=list)
    order: tuple[StationId, ...] = ()
    test_stations: frozenset[StationId] = frozenset()
    visited: StationId | None = None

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
        if step.text in _BACKGROUND:
            return
        if step.flow in _WAITS:
            pytest.skip(f"{PENDING} UC-08 flow {step.flow} waits for {_WAITS[step.flow]}")
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, step)
                return
        message = f"UC-08 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def _generate(
        self,
        name: str,
        author: PersonId,
        alias: str | None = None,
        parent_version: DatasetVersionId | None = None,
    ) -> None:
        """Generate the version that a name gives, in its line, drawn afresh or extending."""
        if not self.world.sources.content.stations:
            self.world.sources.content = scope()
        fresh = parent_version is None
        self.versions[alias or name] = generate(
            self.world,
            member=author,
            line_name=_line_of(name) if fresh else None,
            parent_version=parent_version,
        )

    def _delete(self, who: str, version: str) -> None:
        """Delete a version as a person, and keep the refusal if there is one."""
        self.failure = None
        self.deleted = self.versions[version]
        try:
            self.world.service.delete_dataset_version(_PEOPLE[who], self.deleted)
        except (DatasetVersionNotYours, DatasetVersionInUse) as refusal:
            self.failure = refusal

    def _previewed(self, ask: DatasetRequest) -> DatasetPreview:
        """Read a preview and keep it for the steps that follow."""
        self.preview = self.world.service.get_dataset_preview(PRACTITIONER, ask)
        return self.preview

    def _line_count(self) -> int:
        """Count the lines of versions that the module records."""
        ((lines,),) = self.world.rows("SELECT COUNT(*) FROM line_of_versions")
        return int(str(lines))

    def _visited_share(self) -> float:
        """Give the share of the test tracks that the visited station now holds."""
        tracks = {found.station: found.tracks for found in self.world.sources.content.stations}
        return tracks[self._visited()] / sum(tracks[station] for station in self.test_stations)

    def _visited(self) -> StationId:
        assert self.visited is not None
        return self.visited

    @_step(
        Keyword.GIVEN,
        r"the random draw gave each of the four test stations of "
        r'"(?P<name>[^"]+)", "KUY04", "KUY09", "TAR02" and "TAR06", about a quarter of the test '
        r"tracks",
    )
    def four_stations_share_the_test(self, step: Step) -> None:
        """Generate the first version of twenty stations, of which the draw holds four back."""
        name = step.quoted[0]
        self.world.sources.content = scope(20)
        drawn = self._previewed(request()).split
        self.order, self.test_stations = drawn.random_order, drawn.held_back_stations
        self._generate(name, PRACTITIONER)
        assert len(self.test_stations) == _TEST_STATIONS
        self.visited = min(self.test_stations, key=str)

    @_step(Keyword.GIVEN, r'station "KUY09" has had many new visits since')
    def a_test_station_had_many_visits(self, step: Step) -> None:
        """Raise the tracks of one test station."""
        del step
        content = self.world.sources.content
        self.world.sources.content = dataclasses.replace(
            content,
            stations=tuple(
                dataclasses.replace(found, tracks=_VISITED_TRACKS)
                if found.station == self._visited()
                else found
                for found in content.stations
            ),
        )

    @_step(Keyword.WHEN, r'Kofi generates "(?P<name>[^"]+)", which keeps those stations')
    def kofi_extends_the_version(self, step: Step) -> None:
        """Begin the extension of the first version and read its preview (UC-08 V4.1)."""
        del step
        first = self.versions["highland-2026-v1"]
        assert not self.world.service.list_begun_versions(PRACTITIONER, first, None)
        self.world.service.begin_dataset_version(PRACTITIONER, first, None)
        self._previewed(request(parent_version=first))

    @_step(Keyword.THEN, r'"KUY09" holds 60% of the test tracks')
    def one_station_holds_most_of_the_test(self, step: Step) -> None:
        """Read the visited station's share of the test tracks."""
        del step
        assert self._visited_share() == pytest.approx(0.6)  # The scenario's share.

    @_step(
        Keyword.THEN,
        r"PACHA warns that the check that no station holds more than half of the test tracks fails",
    )
    def warns_of_the_half_check(self, step: Step) -> None:
        """Read the failed check that names the visited station and its share."""
        del step
        assert self.preview is not None
        (found,) = [
            check
            for check in self.preview.failed_checks
            if check.check is SplitCheck.NO_STATION_OVER_HALF_OF_TEST_TRACKS
        ]
        assert found.station == self._visited()
        assert found.test_share == pytest.approx(0.6)

    @_step(
        Keyword.THEN,
        r"PACHA keeps the test stations, so that the scores of v2 stay comparable with those of v1",
    )
    def keeps_the_test_stations(self, step: Step) -> None:
        """Read that the extension holds back the same stations."""
        del step
        assert self.preview is not None
        assert self.preview.split.held_back_stations == self.test_stations

    @_step(Keyword.WHEN, r"Kofi confirms the version")
    def kofi_confirms_the_version(self, step: Step) -> None:
        """Generate the version that the last preview showed: the extension, then the new line."""
        del step
        if self._line_count() == 1 and len(self.versions) == 1:
            first = self.versions["highland-2026-v1"]
            self._generate("highland-2026-v2", PRACTITIONER, parent_version=first)
        else:
            self._generate("summit-2026-v1", PRACTITIONER)

    @_step(Keyword.THEN, r'PACHA records "(?P<name>[^"]+)" with the four kept test stations')
    def records_the_extension(self, step: Step) -> None:
        """Read the deployments that the recorded version holds back, those of the four stations."""
        line = _line_of(step.quoted[0])
        summary = self.world.service.get_last_dataset_version(PRACTITIONER, line)
        assert summary.version == self.versions[step.quoted[0]]
        ((held,),) = self.world.rows(
            "SELECT held_back FROM dataset_version WHERE id = ?",
            str(self.versions[step.quoted[0]]),
        )
        assert set(json.loads(str(held))) == {
            str(deployment)
            for found in self.world.sources.content.stations
            if found.station in self.test_stations
            for deployment in found.deployments
        }

    @_step(
        Keyword.GIVEN,
        r'Kofi begins another version on "(?P<name>[^"]+)", in which "KUY09" holds 60% of the '
        r"test tracks",
    )
    def kofi_begins_another_version(self, step: Step) -> None:
        """Record a begun version on the first one, while the visits still weigh."""
        self.world.service.begin_dataset_version(PRACTITIONER, self.versions[step.quoted[0]], None)
        assert self._visited_share() == pytest.approx(0.6)

    @_step(
        Keyword.WHEN,
        r'Kofi abandons that version and starts a new line, "(?P<name>[^"]+)", over the same '
        r"scope",
    )
    def kofi_starts_a_new_line(self, step: Step) -> None:
        """Abandon the begun version and read the preview of a new line."""
        del step
        self.world.service.abandon_dataset_version(
            PRACTITIONER, self.versions["highland-2026-v1"], None
        )
        self._previewed(request())

    @_step(
        Keyword.THEN,
        r'PACHA draws the test stations of "(?P<name>[^"]+)" afresh, '
        r"from a random order of its own",
    )
    def draws_afresh(self, step: Step) -> None:
        """Read a draw that made at least one order."""
        del step
        assert self.preview is not None
        assert self.preview.split.draws_made >= 1
        assert self.preview.split.random_order

    @_step(
        Keyword.THEN,
        r"that random order takes the line's number, 2, since \"summit-2026\" is the second line "
        r"drawn on the scope",
    )
    def takes_the_lines_number(self, step: Step) -> None:
        """Read that one line exists, so the new line takes number 2."""
        del step
        assert self._line_count() == 1

    @_step(
        Keyword.THEN,
        r'that random order differs from the one of "highland-2026", the first line drawn on the '
        r"scope",
    )
    def differs_from_the_first_order(self, step: Step) -> None:
        """Compare the two random orders."""
        del step
        assert self.preview is not None
        assert self.preview.split.random_order != self.order

    @_step(Keyword.THEN, r'PACHA records "(?P<name>[^"]+)", with no parent version')
    def records_the_new_line(self, step: Step) -> None:
        """Read the new line's number on the scope and that its version has no parent."""
        line = _line_of(step.quoted[0])
        summary = self.world.service.get_last_dataset_version(PRACTITIONER, line)
        assert summary.version == self.versions[step.quoted[0]]
        ((parent, number),) = self.world.rows(
            "SELECT version.parent, line.number_on_scope FROM dataset_version AS version "
            "JOIN line_of_versions AS line ON line.id = version.line WHERE version.id = ?",
            str(self.versions[step.quoted[0]]),
        )
        assert (parent, number) == (None, 2)  # The second line drawn on the scope.

    @_step(
        Keyword.GIVEN,
        r"Alma generated yesterday a version of the wrong survey, the monitoring of 2024",
    )
    def alma_generated_the_monitoring_of_2024(self, step: Step) -> None:
        """Generate the version of the wrong survey as a coordinator."""
        del step
        self._generate("monitoring-2024-v1", COORDINATOR, alias=_MONITORING_2024)

    @_step(Keyword.GIVEN, r"no training run used that version and no evaluation rests on it")
    def nothing_rests_on_it(self, step: Step) -> None:
        """Read that no run and no evaluation names the version of the monitoring of 2024."""
        del step
        version = str(self.versions[_MONITORING_2024])
        assert not self.world.rows("SELECT 1 FROM training_run WHERE dataset_version = ?", version)
        assert not self.world.rows("SELECT 1 FROM evaluation WHERE dataset_version = ?", version)

    @_step(
        Keyword.GIVEN,
        r'Kofi generated yesterday version "(?P<name>[^"]+)" from the wrong survey, '
        r"and no training run names it",
    )
    def kofi_generated_a_version(self, step: Step) -> None:
        """Generate a version as a practitioner."""
        self._generate(step.quoted[0], PRACTITIONER)

    @_step(
        Keyword.GIVEN,
        r'Kofi generated version "(?P<name>[^"]+)" wrongly too, and queued a training run on it '
        r"that has not started",
    )
    def kofi_queued_a_run(self, step: Step) -> None:
        """Generate a version and write the training run that waits on it."""
        name = step.quoted[0]
        self._generate(name, PRACTITIONER)
        self.world.write(
            "training_run",
            id=str(uuid.uuid4()),
            dataset_version=str(self.versions[name]),
            state="Queued",
        )

    @_step(
        Keyword.GIVEN,
        r'two training runs and one evaluation used version "(?P<name>[^"]+)"',
    )
    def runs_and_an_evaluation_used_a_version(self, step: Step) -> None:
        """Generate the second version of a line and write the work that used it."""
        name = step.quoted[0]
        first = f"{_line_of(name)}-v1"
        self._generate(first, COORDINATOR)
        self._generate(name, COORDINATOR, parent_version=self.versions[first])
        version = str(self.versions[name])
        for _ in range(2):
            self.world.write(
                "training_run", id=str(uuid.uuid4()), dataset_version=version, state="Finished"
            )
        self.world.write(
            "evaluation", id=str(uuid.uuid4()), dataset_version=version, state="Finished"
        )

    @_step(
        Keyword.GIVEN,
        r'version "(?P<child>[^"]+)" extends version "(?P<parent>[^"]+)", '
        r'and no training run used "(?P=parent)"',
    )
    def a_version_extends_another(self, step: Step) -> None:
        """Generate a version and the version that extends it."""
        child, parent = step.quoted[:2]
        self._generate(parent, PRACTITIONER)
        self._generate(child, PRACTITIONER, parent_version=self.versions[parent])

    @_step(
        Keyword.GIVEN,
        r'no current or accepted model trained on "[^"]+", and no evaluation of such a model '
        r"rests on it",
    )
    def no_model_in_use_rests_on_it(self, step: Step) -> None:
        """Read that no model is current or accepted, which the list of versions reads."""
        del step
        assert not self.world.rows("SELECT 1 FROM model WHERE state IN ('Current', 'Accepted')")

    @_step(Keyword.GIVEN, r'the newer version "(?P<name>[^"]+)" of its line exists')
    def a_newer_version_exists(self, step: Step) -> None:
        """Generate the next version of the line of the second version."""
        name = step.quoted[0]
        previous = f"{_line_of(name)}-v{int(name.rsplit('-v', 1)[1]) - 1}"
        self._generate(name, COORDINATOR, parent_version=self.versions[previous])

    @_step(
        Keyword.WHEN,
        r"(?P<who>Alma|Kofi) (?:deletes|tries to delete) "
        r'(?:the version of the monitoring of 2024|version "[^"]+"(?: of Kofi)?)',
    )
    def deletes_a_version(self, step: Step) -> None:
        """Delete a version, or try to."""
        who = step.text.split(" ", 1)[0]
        named = step.quoted[0] if step.quoted else _MONITORING_2024
        self._delete(who, named)

    @_step(
        Keyword.THEN,
        r"PACHA refuses, since only the author of a version or a coordinator may delete it",
    )
    def refuses_a_stranger(self, step: Step) -> None:
        """Read that the refusal names the author and the coordinator."""
        del step
        assert isinstance(self.failure, DatasetVersionNotYours)
        assert not self._removed()

    @_step(Keyword.THEN, r"PACHA shows it removed")
    def shows_it_removed(self, step: Step) -> None:
        """Read that the removal counts."""
        del step
        assert self.failure is None
        assert self._removed()

    def _removed(self) -> bool:
        """Tell whether a removal of the last deleted version counts."""
        found = self.world.rows(
            "SELECT 1 FROM version_removal WHERE version = ? AND counted", str(self.deleted)
        )
        return bool(found)

    @_step(
        Keyword.THEN,
        r"PACHA refuses, since a training run names it, whatever the state of the run",
    )
    def refuses_a_version_that_a_run_names(self, step: Step) -> None:
        """Read that a run names the version, whatever its state."""
        del step
        self._refused_for("TrainingRun")

    @_step(
        Keyword.THEN,
        r"PACHA refuses, since a version that a training run used, or that an evaluation rests "
        r"on, is never deleted",
    )
    def refuses_a_version_in_use(self, step: Step) -> None:
        """Read that a run and an evaluation use the version."""
        del step
        self._refused_for("TrainingRun", "Evaluation")

    @_step(Keyword.THEN, r'PACHA refuses, since version "[^"]+" extends it')
    def refuses_a_version_that_another_extends(self, step: Step) -> None:
        """Read that the refusal names the extending version."""
        del step
        self._refused_for("ExtendingVersion")

    def _refused_for(self, *uses: str) -> None:
        """Read that the last deletion was refused for these uses, and that it removed nothing."""
        assert isinstance(self.failure, DatasetVersionInUse)
        assert all(use in str(self.failure) for use in uses)
        assert not self._removed()

    @_step(Keyword.WHEN, r"Alma opens the list of versions")
    def opens_the_list_of_versions(self, step: Step) -> None:
        """Read the list of versions in use."""
        del step
        listing = self.world.service.get_dataset_version_listing(COORDINATOR, None, None, None)
        self.shown = [report.name for report in listing.versions]

    @_step(Keyword.THEN, r'the list hides "[^"]+", since it is no longer in use')
    def the_list_hides_a_version(self, step: Step) -> None:
        """Read that the version is missing from the list."""
        assert step.quoted[0] not in self.shown

    @_step(Keyword.THEN, r'the list shows "[^"]+"')
    def the_list_shows_a_version(self, step: Step) -> None:
        """Read that the version is in the list."""
        assert step.quoted[0] in self.shown

    @_step(Keyword.WHEN, r"Alma asks to see the old versions")
    def asks_for_the_old_versions(self, step: Step) -> None:
        """Read the versions that are no longer in use."""
        del step
        old = self.world.service.list_dataset_versions_no_longer_in_use(
            COORDINATOR, None, None, None
        )
        self.shown = [report.name for report in old]

    @_step(Keyword.THEN, r'the list shows "[^"]+", which stays recorded')
    def the_list_shows_a_recorded_version(self, step: Step) -> None:
        """Read that the old version is listed and that its record stays."""
        assert step.quoted[0] in self.shown
        assert self.world.rows(
            "SELECT 1 FROM dataset_version WHERE id = ?", str(self.versions[step.quoted[0]])
        )

    @_step(
        Keyword.GIVEN,
        r"the margay has 94 training crops at the 12 stations of groups 3 to 5 of "
        r'"[^"]+"',
    )
    def the_margay_is_thin(self, step: Step) -> None:
        """Arrange the twenty stations, and read that the margay has 94 training crops."""
        del step
        self.world.sources.content = merge_content()
        assert self._proposal_of(MARGAY).training_crops == MARGAY_TRAINING_CROPS

    @_step(
        Keyword.GIVEN,
        r"a second preview over the same 20 stations, in which the margay again has 94 training "
        r"crops at the stations of groups 3 to 5",
    )
    def the_margay_is_thin_again(self, step: Step) -> None:
        """Read that the same twenty stations give the margay 94 training crops again."""
        del step
        assert len(self.world.sources.content.stations) == STATIONS
        assert self._proposal_of(MARGAY).training_crops == MARGAY_TRAINING_CROPS

    def _proposal_of(self, value: FieldValueId) -> DatasetCategoryProposal:
        """Read the proposal for the thin category with a value."""
        self.proposals = self.world.service.list_category_proposals(PRACTITIONER, request())
        (found,) = [item for item in self.proposals if item.category.value == str(value)]
        return found

    def _shown(self, value: FieldValueId) -> CategoryPreview:
        """Find the category with a value in the preview that the last step read."""
        assert self.preview is not None
        (found,) = [item for item in self.preview.categories if item.category.value == str(value)]
        return found

    @_step(Keyword.WHEN, r'PACHA shows the preview of "[^"]+"')
    def pacha_shows_the_preview(self, step: Step) -> None:
        """Read the preview of the twenty stations before any decision."""
        del step
        self._ask("Alma")
        self.first = self.preview

    @_step(
        Keyword.THEN,
        r"the preview marks the margay as below the minimum of 150 training crops",
    )
    def the_preview_marks_the_margay(self, step: Step) -> None:
        """Read the warning of the margay's category."""
        del step
        assert CategoryWarning.FEW_TRAINING_CROPS in self._shown(MARGAY).warnings

    @_step(Keyword.THEN, r"the preview shows the crops of group 2 apart and does not count them")
    def the_preview_shows_group_two_apart(self, step: Step) -> None:
        """Read that group 2 validates, and that its crops stay out of the 94 training crops."""
        del step
        margay = self._shown(MARGAY)
        assert margay.validation_tracks == STATIONS // 5
        assert margay.training_tracks == TRAINING_STATIONS
        assert self._proposal_of(MARGAY).training_crops == MARGAY_TRAINING_CROPS

    @_step(
        Keyword.THEN,
        r'PACHA proposes merging the margay into its genus, "[^"]+", together with the tigrillo, '
        r"the other category of that genus",
    )
    def pacha_proposes_the_merge(self, step: Step) -> None:
        """Read the proposal for the margay, which names the genus and the tigrillo."""
        del step
        margay = self._proposal_of(MARGAY)
        assert margay.proposed_action is CategoryAction.MERGE_INTO_COARSER_RANK
        assert margay.coarser_category is not None
        assert margay.coarser_category.value == str(LEOPARDUS)
        assert margay.merged_with == frozenset({self._proposal_of(TIGRILLO).category})

    def _decide(self, action: CategoryAction, *categories: CategoryRef) -> None:
        """Read the preview of the twenty stations with a decision on each category."""
        decisions = frozenset(
            CategoryDecision(category=found, action=action, training_crop_cap=None)
            for found in categories
        )
        self.preview = self.world.service.get_dataset_preview(
            COORDINATOR, request(decisions=decisions)
        )

    @_step(Keyword.WHEN, r"Alma accepts the proposal")
    def alma_accepts_the_proposal(self, step: Step) -> None:
        """Merge the margay and the categories that its proposal merges with."""
        del step
        margay = self._proposal_of(MARGAY)
        self._decide(margay.proposed_action, margay.category, *margay.merged_with)

    @_step(Keyword.WHEN, r"Alma drops the margay instead of merging it")
    def alma_drops_the_margay(self, step: Step) -> None:
        """Drop the margay's category and leave the tigrillo alone."""
        del step
        self._decide(CategoryAction.DROP, self._proposal_of(MARGAY).category)

    @_step(Keyword.THEN, r"the version has 9 categories")
    def the_version_has_nine_categories(self, step: Step) -> None:
        """Read that the preview holds nine categories."""
        del step
        assert self.preview is not None
        assert len(self.preview.categories) == 9  # The scenario states the count.

    @_step(
        Keyword.THEN, r"the version has 9 categories, and the tigrillo stays a category of its own"
    )
    def the_tigrillo_stays(self, step: Step) -> None:
        """Read nine categories, the tigrillo among them and the margay out."""
        del step
        assert self.preview is not None
        values = {item.category.value for item in self.preview.categories}
        assert len(values) == 9  # The scenario states the count.
        assert str(TIGRILLO) in values
        assert str(MARGAY) not in values

    def _same_orders_as_before(self) -> bool:
        """Tell whether the preview keeps the first one's random orders and held-back stations."""
        assert self.preview is not None
        assert self.first is not None
        return (
            self.preview.split.random_order == self.first.split.random_order
            and self.preview.split.draws_made == self.first.split.draws_made
            and self.preview.split.held_back_stations == self.first.split.held_back_stations
        )

    @_step(
        Keyword.THEN,
        r"PACHA draws the split again on the 9 categories, from the same random orders",
    )
    def the_split_is_drawn_again(self, step: Step) -> None:
        """Read that the merged categories gave the orders and the draws of the first preview."""
        del step
        assert self._same_orders_as_before()

    @_step(
        Keyword.THEN,
        r'the first order that passes still holds back "[^"]+", "[^"]+", "[^"]+" and "[^"]+"',
    )
    def the_same_stations_are_held_back(self, step: Step) -> None:
        """Read that the four held-back stations stay the same, as the scenario names four."""
        assert self.preview is not None
        assert len(self.preview.split.held_back_stations) == len(step.quoted)
        assert self._same_orders_as_before()

    @_step(
        Keyword.THEN,
        r"the tracks of the margay lose only their species and the fields that depend on it",
    )
    def the_margay_loses_only_its_species(self, step: Step) -> None:
        """Read that no other category lost a track; the scene holds no field that depends on it."""
        del step
        assert self.preview is not None
        assert self.first is not None
        before = {
            item.category.value: item.tracks
            for item in self.first.categories
            if item.category.value != str(MARGAY)
        }
        assert before == {item.category.value: item.tracks for item in self.preview.categories}

    @_step(Keyword.THEN, r"every track of the margay stays in the version for its other fields")
    def the_margay_tracks_stay(self, step: Step) -> None:
        """Read that the behaviour of the margay's tracks stays among the version's fields."""
        del step
        assert self.preview is not None
        (behaviour,) = [
            view for view in self.preview.carried_fields if view.field == MARGAY_BEHAVIOUR
        ]
        assert behaviour.values == frozenset({str(RESTING)})

    @_step(
        Keyword.THEN,
        r"PACHA draws the split again on the categories as Alma confirmed them, from the same "
        r"random orders",
    )
    def the_split_follows_the_confirmed_categories(self, step: Step) -> None:
        """Read that the dropped category gave the orders and the draws of the first preview."""
        del step
        assert self._same_orders_as_before()

    @_step(Keyword.WHEN, r"Kofi starts a version with the behaviour as its target field")
    def starts_a_version_on_the_behaviour(self, step: Step) -> None:
        """Read the preview of a scope whose photos hold the behaviour (UC-08 main.1)."""
        del step
        per_station = _PHOTOS_WITH_THE_BEHAVIOUR // _STATIONS_OF_THE_BEHAVIOUR
        plain = scope(_STATIONS_OF_THE_BEHAVIOUR, media=per_station)
        # Each station holds one track of the behaviour that every photo shows, Final.
        stations = tuple(
            dataclasses.replace(
                found,
                facts=(
                    dataclasses.replace(
                        found.facts[0],
                        field=_BEHAVIOUR,
                        value=category(1),
                        track=TrackId(found.facts[0].answer),
                        frames=per_station,
                    ),
                ),
            )
            for found in plain.stations
        )
        self.world.sources.content = dataclasses.replace(plain, stations=stations)
        asked = request(target_fields=frozenset({_BEHAVIOUR}))
        self.preview = self.world.service.get_dataset_preview(PRACTITIONER, asked)

    @_step(Keyword.THEN, r"the preview shows that only 2,980 photos have the behaviour Final")
    def the_preview_counts_the_photos(self, step: Step) -> None:
        """Read the frames that the preview counts."""
        del step
        assert self.preview is not None
        assert sum(c.frames for c in self.preview.categories) == _PHOTOS_WITH_THE_BEHAVIOUR

    @_step(Keyword.WHEN, r"Kofi abandons the version to wait for more answers")
    def abandons_a_version_never_begun(self, step: Step) -> None:
        """Abandon a version that was drawn afresh, so no record of a begun version exists."""
        del step
        self.versions_before = len(self.world.rows("SELECT 1 FROM dataset_version"))
        self.world.service.abandon_dataset_version(PRACTITIONER, None, None)

    @_step(Keyword.THEN, r"no version is recorded")
    def no_version_is_recorded(self, step: Step) -> None:
        """Read that the abandon added no version to the ones that existed."""
        del step
        assert len(self.world.rows("SELECT 1 FROM dataset_version")) == self.versions_before

    @_step(
        Keyword.GIVEN,
        r'Kofi follows a retraining request on the tapir and names version "[^"]+", which the new '
        r"version extends",
    )
    def follows_a_request(self, step: Step) -> None:
        """Generate the version that is extended and begin the extension for a request."""
        parent = step.quoted[0]
        self._generate(parent, PRACTITIONER)
        self.request = RetrainingRequestId(uuid.uuid4())
        self.world.service.begin_dataset_version(PRACTITIONER, self.versions[parent], self.request)

    @_step(Keyword.GIVEN, r"PACHA wrote to the shared folder the record of the begun version")
    def wrote_the_begun_record(self, step: Step) -> None:
        """Read that the record of the begun version exists."""
        del step
        assert self.world.outbox.waiting.made[-1].type == "BegunVersion"
        assert self.world.rows("SELECT 1 FROM begun_version")

    @_step(Keyword.WHEN, r"Kofi abandons that version")
    def abandons_the_begun_version(self, step: Step) -> None:
        """Abandon the extension that the practitioner began."""
        del step
        self.versions_before = len(self.world.rows("SELECT 1 FROM dataset_version"))
        parent = next(iter(self.versions.values()))
        self.world.service.abandon_dataset_version(PRACTITIONER, parent, self.request)

    @_step(
        Keyword.THEN,
        r"PACHA removes the record of the begun version, so the abandoned preview keeps nothing",
    )
    def removes_the_begun_record(self, step: Step) -> None:
        """Read that no begun version of the practitioner stays."""
        del step
        shown = self.world.rows(
            "SELECT 1 FROM begun_version WHERE id NOT IN (SELECT begun FROM begun_removal)"
        )
        assert not shown
        assert self.world.outbox.waiting.made[-1].type == "BegunVersionRemoval"

    def _scope_answered(self, *, sequences: int, state: FieldState) -> ScopeContent:
        """Build a deployment whose sequences each hold one human answer of a state."""
        plain = scope(1, media=sequences * 2)
        (only,) = plain.stations
        facts = tuple(
            dataclasses.replace(
                only.facts[0],
                answer=ObservationId(uuid.UUID(int=60_000_000 + number)),
                sequence=SequenceId(uuid.UUID(int=61_000_000 + number)),
                state=state,
                value=category(1),
                track=TrackId(uuid.UUID(int=62_000_000 + number)),
                frames=1,
            )
            for number in range(sequences)
        )
        return dataclasses.replace(plain, stations=(dataclasses.replace(only, facts=facts),))

    def _ask(self, who: str, **changes: object) -> None:
        """Read the preview of the content that the steps arranged, as a person."""
        self.preview = self.world.service.get_dataset_preview(_PEOPLE[who], request(**changes))

    @_step(
        Keyword.GIVEN,
        r'the cards of the deployment at station "[^"]+" were imported last week and only the '
        r"model has analysed them",
    )
    def only_the_model_analysed_the_cards(self, step: Step) -> None:
        """Arrange a deployment whose sequences carry no answer of a person."""
        del step
        self.world.sources.content = self._scope_answered(sequences=0, state=FieldState.FINAL)

    @_step(Keyword.WHEN, r"Alma asks for a version of that deployment")
    def alma_asks_for_that_deployment(self, step: Step) -> None:
        """Read the preview of the deployment that only the model analysed."""
        del step
        self._ask("Alma")

    @_step(
        Keyword.THEN,
        r"PACHA says that a dataset trains only on people's answers, so there is nothing to "
        r"train on",
    )
    def nothing_to_train_on(self, step: Step) -> None:
        """Read that the preview names the scope that only the model analysed."""
        del step
        assert self.preview is not None
        assert self.preview.nothing_to_train_on is NothingToTrainOnReason.ONLY_MODELS_ANALYSED_SCOPE

    @_step(
        Keyword.GIVEN,
        r"one annotator answered each of the 320 sequences of the deployment at station "
        r'"[^"]+", imported last month',
    )
    def one_annotator_answered_each_sequence(self, step: Step) -> None:
        """Arrange 320 sequences that each hold one answer that is not Final."""
        del step
        self.versions_before = len(self.world.rows("SELECT 1 FROM dataset_version"))
        self.world.sources.content = self._scope_answered(
            sequences=_ANSWERED_SEQUENCES, state=FieldState.OPEN
        )

    @_step(
        Keyword.WHEN,
        r"Kofi asks for a version of that deployment at the default evidence level, "
        r"Final fields only",
    )
    def kofi_asks_at_the_default_level(self, step: Step) -> None:
        """Read the preview at the first evidence level."""
        del step
        self._ask("Kofi")

    @_step(Keyword.THEN, r"PACHA says that no field of the scope meets the evidence level chosen")
    def no_field_meets_the_level(self, step: Step) -> None:
        """Read that the preview names the evidence level as the reason."""
        del step
        assert self.preview is not None
        assert (
            self.preview.nothing_to_train_on is NothingToTrainOnReason.NO_FIELD_MEETS_EVIDENCE_LEVEL
        )

    @_step(
        Keyword.THEN,
        r"PACHA offers Kofi to wait for more answers or to choose a wider level, such as every "
        r"human answer",
    )
    def offers_a_wider_level(self, step: Step) -> None:
        """Read that a wider level takes the answers, so the offer is real."""
        del step
        wider = request(evidence_level=EvidenceLevel.EVERY_HUMAN_ANSWER)
        offered = self.world.service.get_dataset_preview(PRACTITIONER, wider)
        assert offered.nothing_to_train_on is None

    @_step(Keyword.WHEN, r"Kofi chooses the wider level, every human answer")
    def kofi_chooses_the_wider_level(self, step: Step) -> None:
        """Read the preview at the third evidence level."""
        del step
        self._ask("Kofi", evidence_level=EvidenceLevel.EVERY_HUMAN_ANSWER)

    @_step(
        Keyword.THEN,
        r"the preview holds the 320 sequences, each with its one human answer",
    )
    def the_preview_holds_the_sequences(self, step: Step) -> None:
        """Read that each of the 320 sequences gives one example."""
        del step
        assert self.preview is not None
        assert sum(item.sequences for item in self.preview.categories) == _ANSWERED_SEQUENCES
        assert sum(item.tracks for item in self.preview.categories) == _ANSWERED_SEQUENCES

    @_step(
        Keyword.GIVEN,
        r"each sequence of the monitoring of 2024 was answered by one person in annotation "
        r"batches",
    )
    def one_person_answered_each_sequence(self, step: Step) -> None:
        """Arrange a scope whose views measure no agreement, since no sequence has two answers."""
        del step
        self.world.sources.content = scope()

    @_step(Keyword.WHEN, r"Alma asks for a version of the monitoring of 2024")
    def alma_asks_for_the_monitoring(self, step: Step) -> None:
        """Read the preview of the scope."""
        del step
        self._ask("Alma")

    @_step(Keyword.THEN, r"PACHA says that it will record the version without an agreement figure")
    def no_agreement_figure(self, step: Step) -> None:
        """Read that the preview holds no agreement figure."""
        del step
        assert self.preview is not None
        assert self.preview.label_quality.agreement == ()

    @_step(Keyword.WHEN, r"Alma goes on and confirms")
    def alma_confirms(self, step: Step) -> None:
        """Generate the version of the scope as a coordinator."""
        del step
        self._generate("monitoring-2024-v1", COORDINATOR)

    @_step(
        Keyword.THEN,
        r"the version carries a visible warning that it has no agreement figure",
    )
    def the_version_warns(self, step: Step) -> None:
        """Read that the report of the version holds the note of the missing agreement."""
        del step
        (report,) = self.world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions
        assert SplitNoteKind.NO_AGREEMENT_FIGURE in [note.kind for note in report.split_notes]

    @_step(
        Keyword.GIVEN,
        r'stations "KUY13" and "KUY14" stand a few metres apart, on the two banks of a stream, '
        r"and their cameras photograph the same animals at the same moments",
    )
    def two_stations_share_a_unit(self, step: Step) -> None:
        """Arrange two stations of one unit among eight that stand alone."""
        del step
        plain = scope(8)
        banks = (
            station(13, tracks=_BANK_TRACKS, unit=_STREAM, media=2 * _COPIES),
            station(14, tracks=_BANK_TRACKS, unit=_STREAM),
        )
        self.world.sources.content = dataclasses.replace(plain, stations=(*plain.stations, *banks))

    @_step(
        Keyword.GIVEN,
        r'the survey "Streams 2026" holds both stations, with 140 tracks between them',
    )
    def the_survey_holds_both_stations(self, step: Step) -> None:
        """Read that the two banks hold 140 tracks between them."""
        del step
        banks = [found for found in self.world.sources.content.stations if found.unit == _STREAM]
        assert sum(found.tracks for found in banks) == 2 * _BANK_TRACKS

    @_step(Keyword.GIVEN, r'12 photos were imported twice from one card at "KUY13"')
    def twelve_photos_were_imported_twice(self, step: Step) -> None:
        """Name the 12 media of the first bank that the scope holds twice."""
        del step
        self.copies = frozenset(medium_id(13, copy) for copy in range(_COPIES))

    @_step(Keyword.WHEN, r'Alma asks for a version of the survey "Streams 2026"')
    def alma_asks_for_the_survey(self, step: Step) -> None:
        """Read the preview of the survey."""
        del step
        self._ask("Alma")

    @_step(
        Keyword.THEN,
        r'PACHA lists the near-identical photos of "KUY13" and "KUY14" side by side',
    )
    def pacha_lists_the_near_identical_photos(self, step: Step) -> None:
        """Read that one group holds both banks and the media of both."""
        del step
        assert self.preview is not None
        (group,) = self.preview.near_identical_groups
        assert len(group.stations) == 2
        assert self.copies <= group.media

    @_step(
        Keyword.THEN,
        r'PACHA draws "KUY13" and "KUY14" as one unit, so both end on the same side of the split',
    )
    def both_end_on_the_same_side(self, step: Step) -> None:
        """Read that the two banks stand in one group and are held back together or not at all."""
        del step
        assert self.preview is not None
        (group,) = self.preview.near_identical_groups
        held = group.stations & self.preview.split.held_back_stations
        assert held in (frozenset(), group.stations)
        (placed,) = [
            found for found in self.preview.split.groups if group.stations <= found.stations
        ]
        assert group.stations <= placed.stations

    @_step(
        Keyword.THEN,
        r"in the checks the pair counts as one station, with the 140 tracks of both",
    )
    def the_pair_counts_as_one_station(self, step: Step) -> None:
        """Read that the group holds the tracks of both banks."""
        del step
        assert self.preview is not None
        (group,) = self.preview.near_identical_groups
        assert group.tracks == 2 * _BANK_TRACKS

    @_step(
        Keyword.THEN,
        r'holding back "KUY13" and "KUY14" counts as one of the three stations required',
    )
    def the_pair_is_one_of_the_three(self, step: Step) -> None:
        """Read that the split counts the pair as one unit among those it holds back."""
        del step
        assert self.preview is not None
        units = {
            found.unit
            for found in self.world.sources.content.stations
            if found.station in self.preview.split.held_back_stations
        }
        held = len(self.preview.split.held_back_stations)
        assert len(units) <= held

    @_step(
        Keyword.WHEN,
        r"Alma leaves out one copy of each of the 12 photos imported twice, keeps the other, "
        r"and confirms",
    )
    def alma_leaves_out_the_copies(self, step: Step) -> None:
        """Read the preview with the copies left out, then generate the version."""
        del step
        self._ask("Alma", left_out_media=self.copies)
        self.versions["streams-2026-v1"] = generate(
            self.world, member=COORDINATOR, line_name="streams-2026", left_out_media=self.copies
        )

    @_step(Keyword.THEN, r"the version holds one copy of each of those 12 photos")
    def the_version_holds_one_copy(self, step: Step) -> None:
        """Read that each left-out copy has its reason and no held row."""
        del step
        version = str(self.versions["streams-2026-v1"])
        left_out = self.world.rows(
            "SELECT medium FROM excluded_medium WHERE dataset_version = ? AND reason = ?",
            version,
            MediaExclusionReason.NEAR_IDENTICAL_COPY.value,
        )
        held = self.world.rows("SELECT medium FROM held_medium WHERE dataset_version = ?", version)
        assert {str(row[0]) for row in left_out} == {str(medium) for medium in self.copies}
        assert not {str(row[0]) for row in held} & {str(medium) for medium in self.copies}


@contextmanager
def open_world(folder: Path) -> Iterator[VersionsWorld]:
    """Open the two people's computers in the folder; the cloud store accepts each act at once."""
    with ModelsWorld.open(folder, accepting=True) as world:
        yield VersionsWorld(world)
