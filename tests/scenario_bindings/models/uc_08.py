"""The scenario binding of UC-08, Generate dataset: flows V1 and V3.

Flow V1 deletes versions that were generated wrongly and reads the list of versions, which hides
a version no longer in use. Flow V3 abandons a version, with or without the record of a begun
version. The other flows draw, preview, extend and export a version, and the scenario runtime
reports each pending while an operation of its steps keeps its skeleton body (D-1114). The task
that builds such an operation writes its steps here.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import dataclasses
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.models.errors import DatasetVersionInUse, DatasetVersionNotYours
from pacha.shared_kernel.dtos import DatasetPreview
from pacha.shared_kernel.errors import ContractError
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    ObservationFieldId,
    PersonId,
    RetrainingRequestId,
)
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.datasets import generate, request, scope
from tests.support.models import COORDINATOR, PRACTITIONER, ModelsWorld

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_BACKGROUND: Final = (
    "an organisation with the default settings",
    'coordinator "Alma" and ML practitioner "Kofi" are identified',
)
_PEOPLE: Final = {"Alma": COORDINATOR, "Kofi": PRACTITIONER}
_MONITORING_2024: Final = "the monitoring of 2024"
_BEHAVIOUR: Final = ObservationFieldId(uuid.UUID(int=45))
_PHOTOS_WITH_THE_BEHAVIOUR: Final = 2_980
_STATIONS_OF_THE_BEHAVIOUR: Final = 20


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
    """

    world: ModelsWorld
    versions: dict[str, DatasetVersionId] = dataclasses.field(default_factory=dict)
    failure: ContractError | None = None
    deleted: DatasetVersionId | None = None
    shown: list[str] = dataclasses.field(default_factory=list)
    preview: DatasetPreview | None = None
    versions_before: int = 0
    request: RetrainingRequestId | None = None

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

    @_step(Keyword.WHEN, r"Kofi starts a version with the behaviour as its target field")
    def starts_a_version_on_the_behaviour(self, step: Step) -> None:
        """Read the preview of a scope whose photos hold the behaviour (UC-08 main.1)."""
        del step
        per_station = _PHOTOS_WITH_THE_BEHAVIOUR // _STATIONS_OF_THE_BEHAVIOUR
        self.world.sources.content = scope(_STATIONS_OF_THE_BEHAVIOUR, media=per_station)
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


@contextmanager
def open_world(folder: Path) -> Iterator[VersionsWorld]:
    """Open the two people's computers in the folder; the cloud store accepts each act at once."""
    with ModelsWorld.open(folder, accepting=True) as world:
        yield VersionsWorld(world)
