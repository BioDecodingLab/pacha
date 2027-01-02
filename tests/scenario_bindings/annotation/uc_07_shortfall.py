"""The steps of UC-07 E8, where a person's computer lacks room for the media of her batch.

Annotation's world assigns the batch and Media's laptop holds the person's local store. Her
computer's record of the refusal then arrives in Annotation's world, where the shell lists the
notice that the coordinators read (D-1056).
"""

import json
import re
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Final

from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.identifiers import AssignmentId, BatchId, PersonId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.assign_flows import AssignFlows
from tests.support.media_shortfall import (
    GIB,
    MEDIA_BYTES,
    NEEDED,
    PHOTOS,
    SEQUENCES,
    ShortLaptop,
    short_laptop,
)
from tests.support.scenario_worlds import ShellBeside, run_bound_step
from tests.support.take import Offer

_FREE: Final = int(1.1 * GIB)
_FREED: Final = int(3.5 * GIB)
_CODE: Final = "shortfall"

type _Act = Callable[["ShortfallFlows", re.Match[str]], None]
type _Check = Callable[["ShortfallFlows"], bool]


@dataclass
class ShortfallFlows:
    """The world of E8, which builds Media's laptop and the shell beside Annotation's world.

    Attributes:
        flows: Annotation's world, which holds the people and assigns the batch.
        stack: Closes at the scenario's end what the flow opens beside the module.
        folder: A folder of the scenario's own.
    """

    flows: AssignFlows
    stack: ExitStack
    folder: Path
    laptop: ShortLaptop | None = None
    shell: ShellBeside | None = None
    offer: Offer | None = None

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        # A background step belongs to Annotation's world.
        if not run_bound_step(self._STEPS, self, Keyword.GIVEN, step):
            self.flows.given(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states.

        Args:
            step: The step to perform.
        """
        assert run_bound_step(self._STEPS, self, Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds.

        Args:
            step: The step to check.
        """
        check = next(
            method for pattern, method in self._CHECKS if pattern.fullmatch(step.text) is not None
        )
        return check(self)

    @property
    def iker(self) -> PersonId:
        """The annotator whose computer lacks room."""
        return self.flows.scene.people["Iker"]

    @property
    def alma(self) -> PersonId:
        """The coordinator who assigns the batch."""
        return self.flows.scene.people["Alma"]

    def _laptop(self) -> ShortLaptop:
        assert self.laptop is not None
        return self.laptop

    def _offer(self) -> Offer:
        assert self.offer is not None
        return self.offer

    def _has_no_room(self, found: re.Match[str]) -> None:
        del found
        scene = self.flows.scene
        scene.person("Alma", Role.COORDINATOR)
        scene.person("Iker", Role.ANNOTATOR)
        world = self.flows.world
        # The warning of step 3 reads the disk of the computer that the person works on.
        world.people.keys[world.key] = self.iker
        world.store.free = _FREE

    def _holds_the_batch(self, found: re.Match[str]) -> None:
        del found
        batch = BatchId(self.flows.scene.people["Iker"])
        laptop = self.stack.enter_context(short_laptop(self.folder / "laptop", self.iker, batch))
        laptop.store.free_bytes = _FREE
        sequences = tuple(sorted(laptop.assignments.batches[batch]))
        self.offer = self.flows.scene.annotation_batch(sequences=SEQUENCES, held=sequences)
        # Media's laptop knows the batch by the identifier that Annotation gave it.
        laptop.assignments.batches[self.offer.batch] = set(sequences)
        laptop.batch = self.offer.batch
        self.flows.world.media.sizes[self.offer.batch] = MEDIA_BYTES
        self.laptop = laptop
        self.shell = self.stack.enter_context(
            ShellBeside.beside(self.flows.world, self.folder / "shell")
        )
        self.shell.audience.coordinator_set = frozenset({self.alma})

    def _names_iker(self, found: re.Match[str]) -> None:
        # Naming writes nothing; the next step reads the checks of step 3.
        del found

    def _naming(self) -> BatchNaming:
        named = NamedPerson(person=self.iker, time_limit=None)
        return BatchNaming(batch=self._offer().batch, people=frozenset({named}))

    def _confirms(self, found: re.Match[str]) -> None:
        del found
        service = self.flows.world.service
        naming = self._naming()
        service.list_refused_people(self.alma, {naming}, None)
        service.list_room_warnings(self.alma, {naming})
        service.list_excluded_batches(self.alma, {naming.batch})
        service.assign_batch(self.alma, {naming})
        self.flows.answering.land_all()
        # The assignment reaches Iker's computer, whose next preparation runs after an exchange.
        self._laptop().take()
        self._laptop().start()
        self._send_reports()

    def _send_reports(self) -> None:
        self.flows.world.arrive(*self._laptop().reports())

    def _waits(self, found: re.Match[str]) -> None:
        del found

    def _frees_room(self, found: re.Match[str]) -> None:
        del found
        self._laptop().store.free_bytes += _FREED
        self._laptop().start()

    def _answers(self, found: re.Match[str]) -> None:
        del found
        (held,) = self.flows.world.rows(
            "SELECT id FROM batch_assignment WHERE batch = ?", str(self._offer().batch)
        )
        self.flows.batches[_CODE] = self._offer()
        self.flows.assignments[("Iker", _CODE)] = AssignmentId(uuid.UUID(str(held[0])))
        for index in range(SEQUENCES):
            self.flows.answer("Iker", _CODE, index, "tapir", land=False, checked=True)
        self.flows.answering.land_all()

    def _answers_recorded(self) -> bool:
        held = self.flows.assignments[("Iker", _CODE)]
        rows = self.flows.world.rows("SELECT id FROM answer WHERE assignment = ?", str(held))
        return len(rows) == SEQUENCES

    def _warned(self) -> bool:
        (warning,) = self.flows.world.service.list_room_warnings(self.alma, {self._naming()})
        return (warning.person, warning.room_above_floor, warning.free_room) == (
            self.iker,
            0,
            _FREE,
        )

    def _refused(self) -> bool:
        (report,) = self._laptop().reports()
        return self._laptop().held() == 0 and report.author == self.iker

    def _iker_told(self) -> bool:
        return self._report_listed() and self._figures_told(self.iker)

    def _coordinators_told(self) -> bool:
        return self._report_listed() and self._figures_told(self.alma)

    def _report_listed(self) -> bool:
        laptop = self._laptop()
        (listed,) = laptop.world.service.list_media_shortfalls(self.alma)
        return (
            listed.person == self.iker
            and listed.batch == laptop.batch
            and (listed.sequences_waiting, listed.room_free_above_floor) == (SEQUENCES, 0)
            and listed.room_needed == NEEDED
        )

    def _figures_told(self, person: PersonId) -> bool:
        assert self.shell is not None
        (notice,) = (
            each
            for each in self.shell.notices_of(person)
            if each.kind is NoticeKind.MEDIA_DID_NOT_FIT
        )
        assert notice.text is not None
        told: dict[str, object] = json.loads(notice.text)
        return (
            told["person"] == str(self.iker)
            and told["batch"] == str(self._offer().batch)
            and told["sequences_waiting"] == SEQUENCES
            and told["room_needed"] == NEEDED
            and told["room_free_above_floor"] == 0
        )

    def _still_holds(self) -> bool:
        rows = self.flows.world.rows(
            "SELECT a.state FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " WHERE b.batch = ?",
            str(self._offer().batch),
        )
        return rows == [("Issued",)]

    def _arrived(self) -> bool:
        return self._laptop().held() == PHOTOS

    _STEPS: ClassVar[tuple[tuple[Keyword, re.Pattern[str], _Act], ...]] = (
        (Keyword.GIVEN, re.compile(r'annotator "Iker" has 1\.1 GB free, .*'), _has_no_room),
        (
            Keyword.GIVEN,
            re.compile(r'batch "[\w-]+" holds 24 sequences whose media need 1\.8 GB'),
            _holds_the_batch,
        ),
        (Keyword.WHEN, re.compile(r"Alma names Iker on the batch"), _names_iker),
        (Keyword.WHEN, re.compile(r"Alma confirms"), _confirms),
        (Keyword.WHEN, re.compile(r"Alma waits instead of replacing Iker"), _waits),
        (Keyword.WHEN, re.compile(r"Iker frees 3\.5 GB, .*"), _frees_room),
        (Keyword.WHEN, re.compile(r"Iker answers the 24 sequences"), _answers),
    )

    _CHECKS: ClassVar[tuple[tuple[re.Pattern[str], _Check], ...]] = (
        (re.compile(r"PACHA warns Alma, without blocking, .*"), _warned),
        (re.compile(r"the computer of Iker refuses the media"), _refused),
        (re.compile(r"the computer of Iker tells Iker that .*"), _iker_told),
        (re.compile(r"PACHA tells the coordinators at once, .*"), _coordinators_told),
        (
            re.compile(r"the assignment of Iker stays Issued and holds the batch"),
            _still_holds,
        ),
        (re.compile(r"PACHA replaces nobody by itself, .*"), _still_holds),
        (re.compile(r"the media of the 24 sequences arrive"), _arrived),
        (re.compile(r"the 24 answers of Iker .*"), _answers_recorded),
    )
