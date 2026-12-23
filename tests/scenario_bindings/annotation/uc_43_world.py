"""The world of the scenarios of UC-43 and the helpers that its steps share.

Each step runs the module's commands and queries over a founded organisation, and a change of a
second computer arrives as the cloud store delivers it. A step that needs work that no task has
built reports pending and names the work (D-1047). The flows in WAITING report pending from
their first step.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, NoReturn

import pytest

from pacha.annotation.errors import (
    DependencyCircle,
    DependentFieldsNotRestricted,
    FieldChangedMeanwhile,
    FieldHasCurrentDependents,
    NameAlreadyHeld,
)
from pacha.shared_kernel.dtos import (
    ObservationFieldChange,
    ObservationFieldView,
    ValueDraft,
)
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    MembershipEnd,
    Role,
    ValueStatus,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationFieldId,
    PersonId,
)
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.annotation_founding import founding_record
from tests.support.clock import FakeClock
from tests.support.exchange_world import world_in
from tests.support.field_delete_contract import use_field
from tests.support.field_update_contract import change
from tests.support.fields import (
    COORDINATOR,
    FieldScene,
    draft,
    number_draft,
    value_row,
)
from tests.support.take import Offer, Scene

SPECIES: Final = "Especie"


BEHAVIOUR: Final = "Qué hace"


STAGE: Final = "Etapa de desarrollo"


SEX: Final = "Sexo"


HEIGHT: Final = "Altura de la vegetación"


BURROW: Final = "Madriguera"


CARRIES: Final = "Lleva cría"


TAIL: Final = "Largo de la cola"


WAITING: Final = {
    "V3": "the judge to read replaced_by, so that the answers under merged values agree (D-932)",
    "E8": (
        "a world that joins Annotation, Synchronisation and membership, Models and datasets,"
        " Publication and Media, since its steps read all five"
    ),
}


type StepRun = Callable[["World"], bool | None]


STEPS: Final[dict[str, StepRun]] = {}


def step(line: str) -> Callable[[StepRun], StepRun]:
    def keep(run: StepRun) -> StepRun:
        STEPS[line] = run
        return run

    return keep


@dataclass
class World:
    """The computer of the coordinator, a second computer and what the steps remember."""

    folder: Path
    scene: FieldScene
    other: FieldScene
    # A step keeps what a later step reads, in the type that the later step expects.
    facts: dict[str, Any] = field(default_factory=dict)
    errors: list[Exception] = field(default_factory=list)

    def given(self, step: Step) -> None:
        """Arrange what a Given step names."""
        self._run(step)

    def when(self, step: Step) -> None:
        """Perform the act of a When step."""
        self._run(step)

    def then(self, step: Step) -> bool:
        """Tell whether the outcome of a Then step holds."""
        return bool(self._run(step))

    def snapshot(self) -> bytes:
        """Digest what a Then step must leave alone."""
        world = self.scene.world
        return f"{database_digest(world.own.connection)}/{len(world.outbox.appended)}".encode()

    def _run(self, step: Step) -> bool | None:
        if step.flow in WAITING:
            pytest.skip(f"{PENDING} UC-43 {step.flow} waits for {WAITING[step.flow]}")
        run = STEPS.get(step.text)
        if run is None:
            message = f"the binding of UC-43 has no {step.keyword.value} step «{step.text}»"
            raise AssertionError(message)
        return run(self)

    # What every flow reads

    def field_id(self, name: str) -> ObservationFieldId:
        """Find a field of the coordinator's computer by its name."""
        return self.scene.field_named(name)

    def view(self, name: str, member: PersonId = COORDINATOR) -> ObservationFieldView:
        """Read a field's page as a person sees it."""
        return self.scene.world.service.get_observation_field(member, self.field_id(name))

    def values_of(self, name: str) -> dict[str, FieldValueId]:
        """Give the values of a field by name."""
        return {each.name: each.value for each in self.view(name).values}

    def status_of(self, name: str, value: str) -> ValueStatus:
        """Give the status of one value of a field."""
        return next(each.status for each in self.view(name).values if each.name == value)

    def readers_of(self, name: str) -> FieldReaders:
        """Read who may see a field."""
        rows = self.scene.world.rows(
            "SELECT readers FROM observation_field WHERE id = ?", str(self.field_id(name))
        )
        return FieldReaders(str(rows[0][0]))

    def signed_by_celia(self) -> bool:
        """Tell whether the coordinator made the last act."""
        return self.scene.world.outbox.appended[-1][-1].author == COORDINATOR

    # What every flow does

    def create(self, name: str, *values: str, depends_on: Sequence[str] = ()) -> None:
        """Create a list field with its values, as the expert does."""
        self.scene.create(
            draft(
                name,
                values=tuple(value_row(each) for each in values),
                depends_on=frozenset(self.field_id(each) for each in depends_on),
            )
        )

    def save(
        self, name: str, changes: ObservationFieldChange, *, member: PersonId = COORDINATOR
    ) -> list[Exception]:
        """Show the field as asked and save the change, keeping what each call refuses."""
        service = self.scene.world.service
        found = self.field_id(name)
        refused: list[Exception] = []
        for call in (service.get_field_as_asked, service.update_observation_field):
            try:
                call(member, found, changes)
            except (
                NameAlreadyHeld,
                DependencyCircle,
                FieldHasCurrentDependents,
                FieldChangedMeanwhile,
            ) as error:
                refused.append(error)
        return refused

    def add(self, name: str, *values: ValueDraft, member: PersonId = COORDINATOR) -> None:
        """Add values to a field through Update."""
        self.errors = self.save(name, change(added=values), member=member)

    def retire(self, name: str, value: str) -> None:
        """Retire one value of a field through Update."""
        self.errors = self.save(
            name, change(retired_values=frozenset({self.values_of(name)[value]}))
        )

    def restrict(
        self,
        name: str,
        *,
        agreeing: int = 2,
        readers: FieldReaders = FieldReaders.COORDINATORS_ONLY,
    ) -> list[Exception]:
        """Restrict a field and give what the command refuses over its dependents."""
        try:
            self.scene.world.service.restrict_observation_field(
                COORDINATOR,
                self.field_id(name),
                readers,
                agreeing,
                blank_answers=False,
                warning_confirmed=True,
            )
        except DependentFieldsNotRestricted as error:
            return [error]
        return []

    def answers(self, name: str, value: str, count: int) -> None:
        """Give answers that chose one value of a field."""
        found = self.values_of(name)[value]
        for _ in range(count):
            use_field(self.scene, self.field_id(name), found)

    def synchronise(self) -> None:
        """Run one exchange of the cloud store, as the other computer's change reaches hers."""
        with world_in(self.folder / f"exchange-{uuid.uuid4().hex}") as exchange:
            exchange.computer("irene").synchronise()

    def acts_of_other(self, start: int) -> None:
        """Land the second computer's acts on the coordinator's."""
        self.scene.world.arrive(*self.other.acts_from(start))


def species_draft(name: str, scientific: str) -> ValueDraft:
    return value_row(name).model_copy(update={"scientific_name": scientific})


@contextmanager
def open_world(folder: Path) -> Iterator[World]:
    """Open the coordinator's computer and a second one of the same organisation."""
    founding = founding_record(FakeClock(dt.datetime(2030, 1, 7, 8, tzinfo=dt.UTC)))
    with (
        FieldScene.open(folder / "celia", founding=founding) as scene,
        FieldScene.open(folder / "irene", founding=founding) as other,
    ):
        # The consensus rule names the founder who signed its first version.
        scene.world.people.give(founding.author, Role.COORDINATOR)
        scene.world.people.names[founding.author] = "Celia"
        yield World(folder, scene, other)


def nothing(world: World) -> None:
    del world  # The step only names who is there, whom the founded organisation already holds.


def unbuilt(reason: str) -> NoReturn:
    pytest.skip(f"{PENDING} UC-43 {reason}")


step("Celia, a coordinator and an expert, is identified")(nothing)


def page_of(world: World) -> ObservationFieldView:
    found = world.facts["page"]
    assert isinstance(found, ObservationFieldView)
    return found


def open_batch(world: World, sequences: int, *names: str) -> None:
    """Cut a batch that asks the fields, take it and finish the species of its first sequences."""
    module = world.scene.world
    batches = Scene(module)
    annotator = batches.person("annotator", Role.ANNOTATOR)
    fields = tuple(world.field_id(each) for each in names)
    offer = batches.annotation_batch(sequences=sequences, founded=fields)
    module.media.sizes[offer.batch] = 1_000
    module.service.take_batch(annotator, offer.batch)
    module.arrive(*batches.written())
    for sequence in offer.sequences:
        for each in fields:
            module.give_field_of_a_sequence(sequence, each)
    world.facts["batch"] = offer


def finish_species(world: World, count: int) -> None:
    offer = world.facts["batch"]
    assert isinstance(offer, Offer)
    with world.scene.world.own.transaction() as connection:
        for sequence in offer.sequences[:count]:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE sequence = ? AND field = ?",
                (str(sequence), str(world.field_id(SPECIES))),
            )


def asked_fields(world: World) -> list[str]:
    offer = world.facts["batch"]
    assert isinstance(offer, Offer)
    rows = world.scene.world.rows(
        "SELECT observation_field FROM annotation_batch_asked_fields WHERE annotation_batch = ?",
        str(offer.batch),
    )
    return [str(row[0]) for row in rows]


def memberships(world: World) -> tuple[int, int]:
    """Count the sequences that left the batch as complete and those that it still holds."""
    offer = world.facts["batch"]
    assert isinstance(offer, Offer)
    rows = world.scene.world.rows(
        "SELECT held, freed_because FROM batch_membership WHERE batch = ?", str(offer.batch)
    )
    return (
        sum(1 for _, because in rows if because == MembershipEnd.COMPLETE.value),
        sum(1 for held, _ in rows if held),
    )


def batch_with_tail(world: World, sequences: int) -> None:
    """Create «Largo de la cola», which depends on the species, and cut a batch that asks it."""
    world.scene.create(number_draft(TAIL, depends_on=frozenset({world.field_id(SPECIES)})))
    open_batch(world, sequences, SPECIES, TAIL)


def state_count(world: World, name: str, state: str) -> object:
    return world.scene.world.rows(
        "SELECT COUNT(*) FROM field_of_a_sequence WHERE field = ? AND state = ?",
        str(world.field_id(name)),
        state,
    )[0][0]
