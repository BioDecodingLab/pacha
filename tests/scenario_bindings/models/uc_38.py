"""The scenario binding of UC-38, Report on dataset versions: flows V3 and E1.

Flow V3 asks for the versions no longer in use, and flow E1 asks for a target field that no version
carries. The flow main reports pending, since its list warns of a failed check that a saved
version keeps no record of, and the flow V2 reports pending until issue 228 marks the absent media
(D-1114).
"""

import dataclasses
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import DatasetVersionListing, DatasetVersionReport
from pacha.shared_kernel.enumerations import DeletionBlocker, ModelState
from pacha.shared_kernel.identifiers import DatasetVersionId
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.datasets import generate, scope
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.version_scene import BEHAVIOUR

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_WAITS: Final = {
    "main": (
        "the warning that RIO09 holds 60% of the test tracks, a check that the kept split no "
        "longer passes: a saved version keeps no record of a failed check (DV15 and QV16 of "
        "docs/design/models-and-datasets.md)"
    ),
    "V2": (
        "the media that await a restore, were lost, wait in the bin, were erased or were "
        "retained, which Media's view of the held media does not serve before issue 228 marks "
        "them"
    ),
}


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclasses.dataclass
class ListWorld:
    """The practitioner's computer, with the versions that the steps generate.

    Attributes:
        world: Models and datasets with its fakes.
        versions: Each version by the name that the steps give it.
        listing: What the list of versions in use last showed.
        old: What the list of versions no longer in use last showed.
    """

    world: ModelsWorld
    versions: dict[str, DatasetVersionId] = dataclasses.field(default_factory=dict)
    listing: DatasetVersionListing | None = None
    old: list[DatasetVersionReport] = dataclasses.field(default_factory=list)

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
        Keyword.THEN,
        r'PACHA records nothing, and "[^"]+", its hash and its labels do not change',
    )
    def pacha_records_nothing(self, step: Step) -> None:
        """Read that the old version's hash is the one its row keeps; the runtime reads the rest."""
        report = self._report(step.quoted[0])
        assert self.world.rows("SELECT 1 FROM dataset_version WHERE hash = ?", report.hash)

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
