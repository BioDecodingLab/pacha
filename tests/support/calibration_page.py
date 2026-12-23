"""The scene that the flows of UC-47 share: two coordinators, a laptop and the day's times.

The Annotation module runs over a file of its own, and Valeria's laptop runs the exchange of
Synchronisation beside it. A step that synchronises runs that exchange, and then lands in
Annotation's file the records that the cloud stamped.
"""

import datetime as dt
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Protocol, Self

from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import CalibrationPreview, ValidationReport
from pacha.shared_kernel.enumerations import Role, SynchronisationTrigger, TaxonRank
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
    SpeciesId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.bus import stamp_at
from tests.support.calibration_contract import CalibrationScene, calibration_of
from tests.support.calibration_fields import Reply, add_replies, draw_at_random, write_field
from tests.support.clock import START
from tests.support.consensus import FakeExperts
from tests.support.exchange_world import Computer, world_in
from tests.support.scenario_worlds import unknown_step

COUNTERS: Final = ("Samuel", "Alicia", "Martín")
"""The three annotators whose agreement makes a field Final at the starting values."""

DRAWN: Final = stamp_at(10)
"""When the random check takes a species field, after its annotators and before its expert."""

VALERIA: Final = "Valeria Montes"
TERESA: Final = "Teresa Ortega"

_DAY: Final = stamp_at(0).date() + dt.timedelta(days=1)
"""The day of the review: the one after the organisation was founded."""


class Act(Protocol):  # pylint: disable=too-few-public-methods  # One call is the whole role.
    """What a step does, which tells whether what the step states holds."""

    def __call__(self) -> bool:
        """Do it."""


@dataclass
class CalibrationPage:
    """The scene in which Valeria reviews a calibration.

    Attributes:
        scene: The founded organisation, whose coordinator is Valeria.
        laptop: Valeria's laptop, with the real exchange.
        experts: Tells the subscriber which experts are on hand, the scene's expert from the start.
        people: The people whom the steps name, by name.
    """

    scene: CalibrationScene
    laptop: Computer
    experts: FakeExperts
    people: dict[str, PersonId] = field(default_factory=dict)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open the scene in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The scene.
        """
        experts = FakeExperts()
        with (
            PartitionWorld.open(folder / "annotation", experts=experts) as world,
            world_in(folder / "exchange") as exchange,
        ):
            page = cls(CalibrationScene.found(world), exchange.computer("valeria"), experts)
            experts.organisation = world.people.organisation
            page.put_on_hand(page.scene.expert)
            page.people[VALERIA] = page.scene.rules.coordinator
            world.people.names[page.scene.rules.coordinator] = VALERIA
            yield page

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    @property
    def valeria(self) -> PersonId:
        """The coordinator who reviews the calibration."""
        return self.people[VALERIA]

    def person(self, name: str, role: Role = Role.ANNOTATOR) -> PersonId:
        """Give a person by name, who joins at the first call.

        Args:
            name: The name.
            role: The role with which she joins.

        Returns:
            The person.
        """
        if name not in self.people:
            self.people[name] = self.world.people.give(PersonId(uuid.uuid4()), role)
            self.world.people.names[self.people[name]] = name
        return self.people[name]

    def make_expert(self, name: str, person: PersonId) -> None:
        """Name a person and add the role of expert to the roles that she holds.

        Args:
            name: The name by which the steps call her.
            person: The person.
        """
        self.people[name] = person
        people = self.world.people
        known = people.readings.get(person)
        people.give(person, *(known.roles_in_force if known else ()), Role.EXPERT)
        people.names[person] = name
        self.put_on_hand(person)

    def put_on_hand(self, person: PersonId) -> None:
        """Let the subscriber count a person among the experts on hand from the start.

        Args:
            person: The person; one whose grant landed already keeps its arrival.
        """
        if all(held != person for held, *_ in self.experts.grants):
            self.experts.grants.append(
                (person, Role.EXPERT, START, ArrivalKey(START, RecordId(uuid.UUID(int=0))))
            )

    @staticmethod
    def moment(hour: int, minute: int = 0) -> dt.datetime:
        """Give a time of the day of the review.

        Args:
            hour: The hour.
            minute: The minute.

        Returns:
            The instant.
        """
        return dt.datetime.combine(_DAY, dt.time(hour, minute), tzinfo=dt.UTC)

    def reach(self, hour: int, minute: int = 0) -> None:
        """Move the clock to a time of the day, at which the next record takes its stamp.

        Args:
            hour: The hour.
            minute: The minute.
        """
        moment = self.moment(hour, minute)
        self.world.clock.advance(moment - self.world.clock.now())
        self.world.minutes = int((moment - stamp_at(0)).total_seconds() // 60) - 1

    def synchronise(self, records: Sequence[Record] = ()) -> None:
        """Run the laptop's exchange, then land what the cloud stamped.

        Args:
            records: The records in the order of their stamps, one minute apart.
        """
        self.laptop.synchronise(SynchronisationTrigger.REQUEST)
        self.world.arrive(*records)

    def preview(self, first: dt.datetime | None = None) -> CalibrationPreview:
        """Compute the calibration for Valeria, as the page does when she opens it.

        Args:
            first: When PACHA first computed the values that she reviews.

        Returns:
            The preview.
        """
        return self.world.service.get_calibration_preview(self.valeria, first)

    def report(self) -> ValidationReport:
        """Read the validation report for Valeria.

        Returns:
            The report.
        """
        return self.world.service.get_validation_report(self.valeria)

    def count(self, given: Mapping[str, float], at: dt.datetime) -> FieldOfASequenceId:
        """Write the count of a new sequence with one answer of each annotator.

        Args:
            given: The number that each annotator counted, by her name.
            at: When the answers arrived.

        Returns:
            The field.
        """
        replies = [Reply(self.person(name), number, at) for name, number in given.items()]
        with self.world.own.transaction() as connection:
            return write_field(
                connection,
                SequenceId(uuid.uuid4()),
                self.scene.rules.field(FieldRole.COUNT),
                replies,
            )

    def answer(self, counted: FieldOfASequenceId, number: float, at: dt.datetime) -> None:
        """Write the expert's blind count on a field.

        Args:
            counted: The field.
            number: The number she counted.
            at: When her answer arrived.
        """
        with self.world.own.transaction() as connection:
            add_replies(
                connection, counted, [Reply(self.scene.expert, number, at, role=Role.EXPERT)]
            )

    def stop_the_draws(self) -> None:
        """Set both shares of the judge's own draw to none, so that only a test draws a field."""
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE consensus_rule SET random_check_share = 0, blank_audit_share = 0"
            )

    def add_species(self, name: str) -> FieldValueId:
        """Add an invented species, and give its value in the species field.

        Args:
            name: Its scientific name.

        Returns:
            The value.
        """
        species = uuid.uuid4()
        self.scene.rules.add_species(SpeciesId(species), name)
        return FieldValueId(species)

    def expert_reply(self, minute: int = 20, *, read_others: bool = False) -> Reply:
        """Give the reply by which the scene's expert confirms the scene's species.

        Args:
            minute: When it arrives.
            read_others: Whether she had read the others' answers.

        Returns:
            The reply.
        """
        species = FieldValueId(self.scene.rules.species)
        return Reply(self.scene.expert, species, stamp_at(minute), Role.EXPERT, read_others)

    def check_species(
        self,
        *replies: Reply,
        value: FieldValueId | None = None,
        drawn: dt.datetime | None = DRAWN,
        sequence: SequenceId | None = None,
    ) -> FieldOfASequenceId:
        """Write a species on which the three annotators agree, with the replies that follow.

        Args:
            *replies: The replies beside theirs.
            value: The species that the three give; the scene's by default.
            drawn: When a random check takes the field, or None while none does.
            sequence: The sequence; a new one by default.

        Returns:
            The field.
        """
        species = value or FieldValueId(self.scene.rules.species)
        given = [Reply(self.person(name), species, stamp_at(1)) for name in COUNTERS]
        with self.world.own.transaction() as connection:
            field = write_field(
                connection,
                sequence or SequenceId(uuid.uuid4()),
                self.scene.rules.field(FieldRole.SPECIES),
                [*given, *replies],
            )
            if drawn is not None:
                draw_at_random(connection, field, drawn)
        return field

    def check(self, given: Mapping[str, float], number: float) -> None:
        """Teach the calibration: a count drawn at random, on which an expert then answered blind.

        Args:
            given: The number that each annotator counted, by her name.
            number: The number that the expert counted.
        """
        counted = self.count(given, stamp_at(0))
        with self.world.own.transaction() as connection:
            draw_at_random(connection, counted, stamp_at(1))
        self.answer(counted, number, stamp_at(2))

    def sign(
        self,
        people: Sequence[str],
        figure: float,
        by: str = VALERIA,
        replaces: str = "",
        on: FieldRole = FieldRole.COUNT,
    ) -> Record:
        """Sign a calibration that weighs the people's answers on one field at one figure.

        Args:
            people: Their names.
            figure: The probability that each one's answer is right.
            by: The coordinator who signs it.
            replaces: The identifier of the calibration it replaces; none by default.
            on: The observation field, the count by default.

        Returns:
            Its record, which waits for its stamp.
        """
        return calibration_of(
            self.scene,
            [self.person(name) for name in people],
            figure,
            CalibrationId(uuid.UUID(replaces)) if replaces else None,
            field_role=on,
            author=self.person(by, Role.COORDINATOR),
        )

    def state(self, asked: FieldOfASequenceId) -> tuple[object, ...]:
        """Read a field's state and how many answers it still needs.

        Args:
            asked: The field.

        Returns:
            Both, as the module's file keeps them.
        """
        row = self.scene.row(
            "SELECT state, answers_still_needed FROM field_of_a_sequence WHERE id = ?", str(asked)
        )
        assert row is not None
        return row


def add_cat(
    page: CalibrationPage,
    name: str,
    rank: TaxonRank = TaxonRank.SPECIES,
    *,
    family: TaxonomicGroupId | None = None,
    listed_in: ObservationFieldId | None = None,
) -> FieldValueId:
    """Add an invented cat to the scene's species group, whose genus version 2 accepts.

    The version in force takes the cat into the group by hand, so that the test signs only
    the versions that it is about (D-294).

    Args:
        page: The scene.
        name: Its scientific name.
        rank: Its rank, a species or a genus.
        family: The family that the list gives it, or None when the list leaves it out.
        listed_in: The species field that lists it; the scene's by default.

    Returns:
        The value.
    """
    cat = SpeciesId(uuid.uuid4())
    page.scene.rules.add_species(cat, name, field=listed_in)
    page.scene.rules.place(cat)
    with page.world.own.transaction() as connection:
        connection.execute("UPDATE species SET rank = ? WHERE id = ?", (rank.value, str(cat)))
        if family is not None:
            connection.execute(
                "INSERT INTO species_taxonomic_group (species, rank, taxonomic_group)"
                " VALUES (?, ?, ?)",
                (str(cat), TaxonRank.FAMILY.value, str(family)),
            )
    return FieldValueId(cat)


@dataclass
class FlowSteps:
    """The steps of one flow of UC-47, each found by the words it opens with.

    Attributes:
        page: The scene.
    """

    page: CalibrationPage

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        raise NotImplementedError

    def perform(self, step: Step) -> bool:
        """Do what a step states.

        Args:
            step: The step.

        Returns:
            True when what it states holds.
        """
        for opening, act in self.acts().items():
            if step.text.startswith(opening):
                return act()
        return unknown_step("UC-47", step)
