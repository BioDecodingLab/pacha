"""The steps of UC-48 that read the animal, its candidates, her answer and the vote.

The world is the expert's review batch of tests/support/identification_queries.py. Other people's
answers arrive as the rows that their records give, and the expert's own answers go through the
service and land as they would arrive. Flows main, V5, V6, E1, E4 and E5 run here, and
``uc_48_species`` adds the steps of V1, V2, V3, E2 and E9. Flow E3 runs as
far as the annotators' answers, and flow V7 as far as the coordinators' first screen.
``_WAITING`` names what each of the other flows waits for.

Each step is a function that a decorator registers under its keyword and the pattern of its text.
A Then step reads the state through queries only, as the harness requires.
"""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final, Self

import pytest

from pacha.annotation.consensus.rule import MILLIONTHS, points_of
from pacha.annotation.errors import IndividualMergedOrDeleted, IndividualOnTwoTracks
from pacha.shared_kernel.dtos import (
    AnimalToIdentify,
    Doubt,
    IndividualAnswer,
    IndividualOutcome,
    IndividualSummary,
    MessageDraft,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import (
    FieldState,
    Flank,
    IndividualAnswerKind,
    IndividualState,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    IndividualId,
    MediaId,
    PersonId,
    SpeciesId,
    TrackId,
)
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import RIVAL_EXPERT
from tests.support.exchange_world import World
from tests.support.identification import left_and_right, marked_in_turn
from tests.support.identification_queries import IdentifyingScene
from tests.support.scenario_worlds import ShellBeside, unknown_step

_BOUND: Final = frozenset(
    {"main", "V1", "V2", "V3", "V5", "V6", "V7", "E1", "E2", "E3", "E4", "E5", "E9"}
)
_WAITING: Final = {
    "E10": "the binding of its steps on the notice of a time limit and on the list of late acts",
}
_Handler = Callable[["IdentifyingFlows", Step, re.Match[str]], bool | None]
_STEPS: Final[dict[Keyword, list[tuple[re.Pattern[str], _Handler]]]] = {
    keyword: [] for keyword in Keyword
}
NAMED: Final = r"(?P<name>[\w ]+?)"
CODED: Final = r"«(?P<code>[^»]+)»"
_FILLER: Final = "Oso de relleno {}"
FIRST_BEAR: Final = "Oso andino 1"
_SECOND: Final = "Oso andino 2"
_ANIMALS: Final = 12
"""How many animals the review batch of flow V5 holds."""


def bind(keyword: Keyword, pattern: str) -> Callable[[_Handler], _Handler]:
    """Register a function for the steps of a keyword whose whole text matches a pattern."""

    def register(handler: _Handler) -> _Handler:
        _STEPS[keyword].append((re.compile(pattern), handler))
        return handler

    return register


@dataclass
class IdentifyingFlows:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """The review batch of an expert whose animals wait for an individual, and what she did.

    Attributes:
        scene: The batch, its catalogue and the votes of other people.
        codes: The individuals that the steps named, by their code.
        people: The people that the steps named, by name.
        holder: The name of the expert who holds the batch.
        next: What the last request for the next animal returned.
        refused: The refusal that the last answer met, if it met one.
        rows: The rows of the animals of flow V5, in the order of the batch.
        seeded: The rows of the other people's answers as the Given steps left them.
        shell: The Desktop shell of flows E2 and E9, which lists the notices.
        exchange: The shared folder of flow V1, through which another expert's answer arrives.
        species: The species that the steps named, by name.
        catalogue: The bears of the catalogue as the Given steps of flow E9 left them.
    """

    scene: IdentifyingScene
    codes: dict[str, IndividualId] = field(default_factory=dict)
    people: dict[str, PersonId] = field(default_factory=dict)
    holder: str | None = None
    next: AnimalToIdentify | None = None
    refused: Exception | None = None
    rows: list[FieldOfASequenceId] = field(default_factory=list)
    seeded: list[tuple[object, ...]] = field(default_factory=list)
    shell: ShellBeside | None = None
    exchange: World | None = None
    species: dict[str, SpeciesId] = field(default_factory=dict)
    catalogue: list[IndividualSummary] = field(default_factory=list)

    @classmethod
    def on(cls, world: PartitionWorld) -> Self:
        """Take the batch in a fresh world.

        Args:
            world: A fresh world.

        Returns:
            The world of the flows that read an animal.
        """
        scene = IdentifyingScene.take(world)
        # The scenarios' Andean bear is on the organisation's sensitive list, so its individual
        # field asks the sensitive target of the default rule (D-727).
        with world.own.transaction() as connection:
            connection.execute("UPDATE species SET sensitive = 1")
        return cls(scene)

    # --- The three kinds of step

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        self._run(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self._run(step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return bool(self._run(step))

    def _run(self, step: Step) -> bool | None:
        if step.flow not in _BOUND:
            reason = _WAITING.get(step.flow, "its steps, which no task wrote yet")
            pytest.skip(f"{PENDING} UC-48 flow {step.flow} waits for {reason}")
        for pattern, handler in _STEPS[step.keyword]:
            if (found := pattern.fullmatch(step.text)) is not None:
                return handler(self, step, found)
        return unknown_step("UC-48", step)

    # --- What the steps share

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.scene.world

    @property
    def expert(self) -> PersonId:
        """The expert who holds the batch."""
        return self.scene.scene.expert

    def holder_of(self, name: str) -> PersonId:
        """Give the expert whom a step names, the first to act being the one who holds the batch.

        Args:
            name: The expert's name in the step.

        Returns:
            Her identifier.
        """
        if self.holder is None:
            self.holder = name
            self.people[name] = self.expert
            self.world.people.names[self.expert] = name
        return self.people[name]

    def author_of(self, name: str) -> PersonId:
        """Give the annotator whom a step names, making her on the first mention.

        Args:
            name: The annotator's name in the step.

        Returns:
            Her identifier.
        """
        if name not in self.people:
            self.people[name] = self.scene.person(name, Role.ANNOTATOR)
        return self.people[name]

    def code_of(self, code: str) -> IndividualId:
        """Give the individual that a code names, adding it to the catalogue on the first mention.

        Args:
            code: The individual's code in the step.

        Returns:
            Its identifier.
        """
        if code not in self.codes:
            self.codes[code] = self.scene.scene.individual(code, flanks=left_and_right())
            self.scene.list_reference_photos()
        return self.codes[code]

    def current_track(self) -> TrackId:
        """Give the animal in front of the expert: the last one offered, or the first."""
        return self.next.animal if self.next is not None else self.scene.scene.track

    def answer(self, track: TrackId, code: str, *, expect: type[Exception] | None = None) -> None:
        """Let the expert name an individual; a refusal that the step expects is kept."""
        answer = IndividualAnswer(
            kind=IndividualAnswerKind.CATALOGUE_INDIVIDUAL,
            individual=self.code_of(code),
            views=frozenset(),
        )
        if expect is not None:
            with pytest.raises(expect) as refusal:
                self.world.service.record_individual_answer(self.expert, track, answer)
            self.refused = refusal.value
            return
        self.world.service.record_individual_answer(self.expert, track, answer)
        self.scene.land()

    def cast(self, name: str, code: str | None, *, comment: str | None = None) -> None:
        """Let an annotator's answer arrive: the individual that a code names, or none.

        The annotator marks the flank of each photo of the sequence, whatever she answers.
        """
        self.scene.vote(
            self.author_of(name),
            None if code is None else self.code_of(code),
            role=Role.ANNOTATOR,
            comment=comment,
            flanks=marked_in_turn(self.world.media.media_order(self.scene.scene.sequence)),
        )

    def answer_rows(self) -> list[tuple[object, ...]]:
        """Read the answers of every person but the expert, as the file keeps them."""
        return self.world.rows(
            "SELECT a.id, a.answer_kind, o.named_individual, a.comment, a.state, a.counted"
            " FROM answer a JOIN observation o ON o.id = a.id WHERE a.classified_by != ?"
            " ORDER BY a.id",
            str(self.expert),
        )

    def outcome(self, track: TrackId | None = None) -> IndividualOutcome:
        """Read the outcome of the expert's answer on an animal.

        Args:
            track: The animal; the current one when None.

        Returns:
            The outcome.
        """
        return self.world.service.get_individual_outcome(self.expert, track or self.current_track())

    def make_bears(self) -> None:
        """Make the catalogue of the first flow: three bears, the second seen at the station."""
        catalogue = self.scene.scene.catalogue
        marks = frozenset({catalogue.characteristic("a pale band on the chest")})
        self.codes[_SECOND] = catalogue.individual(
            catalogue.draft(_SECOND, photos=left_and_right(), characteristics=marks)
        )
        for code in (FIRST_BEAR, "Oso andino 3"):
            self.code_of(code)
        self.scene.sighted(self.codes[_SECOND], here=True, days=5)
        self.scene.sighted(self.codes["Oso andino 3"], here=False, days=10)
        self.see_five_photos()

    def see_five_photos(self) -> None:
        """Give the bear five photos in a row, three more than the scene's sequence has."""
        scene = self.scene.scene
        added = tuple(MediaId(uuid.uuid4()) for _ in range(3))
        self.world.media.orders[scene.sequence] = (*scene.views, *added)
        scene.film(added)

    def hold_twelve(self) -> None:
        """Hold twelve animals in the batch, each waiting, the first the least certain."""
        scene = self.scene.scene
        rows = [scene.review.field, self.scene.wait_for_the_second_animal()]
        rows.extend(scene.review.add_animal() for _ in range(_ANIMALS - 2))
        for place, row in enumerate(rows, start=1):
            (found,) = self.world.rows(
                "SELECT track FROM field_of_a_sequence WHERE id = ?", str(row)
            )
            track = TrackId(uuid.UUID(str(found[0])))
            if place > 2:
                scene.settle_species(track)
                self.scene.wait_in_queue(row)
            with self.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE field_of_a_sequence SET lead = ? WHERE id = ?", (float(place), str(row))
                )
            scene.film(scene.views[:1], track=track)
        self.rows = rows

    def answer_until(self, stop: FieldOfASequenceId | None, *, count: int | None = None) -> None:
        """Answer the next animals, each with an individual of its own, until one stops them."""
        service, answered = self.world.service, 0
        while count is None or answered < count:
            animal = service.get_next_animal_to_identify(self.expert)
            if animal is None or animal.field == stop:
                return
            answered += 1
            self.answer(animal.animal, _FILLER.format(len(self.codes)))
            self.next = animal


# --- Flow main


@bind(
    Keyword.GIVEN,
    r"the Andean bear is on the organisation's list of species identified individually and on"
    r" its sensitive list, as vulnerable on the IUCN list",
)
def _species_listed(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert flows.world.rows(
        "SELECT 1 FROM species WHERE identified_individually = 1 AND sensitive = 1"
    )


@bind(
    Keyword.GIVEN,
    r"an individual field of a sensitive species needs a lead of 4.18 points to become Final",
)
def _lead_asked(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert flows.world.rows(
        "SELECT 1 FROM consensus_rule WHERE ordinary_target = 0.95 AND sensitive_target = 0.985"
    )


@bind(Keyword.GIVEN, r"an Andean bear filmed at station EST0[79] has its species field Final")
def _species_final(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert flows.world.rows("SELECT 1 FROM field_of_a_sequence WHERE state = 'Final'")
    flows.make_bears()  # The station's catalogue and the photos.


@bind(
    Keyword.GIVEN,
    rf"{NAMED}, an annotator, answered {CODED} on its individual, and"
    rf" (?P<other>[\w ]+), an annotator, answered «(?P<second>[^»]+)»",
)
def _annotators_answered(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.cast(found["name"], found["code"])
    flows.cast(found["other"], found["second"])
    flows.seeded = flows.answer_rows()


@bind(Keyword.GIVEN, rf"the bear is the next animal of the review batch of {NAMED}, an expert")
def _next_animal_of_the_batch(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])


@bind(
    Keyword.WHEN,
    rf"{NAMED} asks for the next animal whose individual waits for an expert",
)
def _asks_for_the_next(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.next = flows.world.service.get_next_animal_to_identify(flows.holder_of(found["name"]))


@bind(
    Keyword.THEN,
    r"PACHA shows the bear's five photos, each flank marked, beside the catalogue's bears with"
    r" their reference photos and characteristics, those seen at EST07 first",
)
def _shows_the_bear_and_the_candidates(
    flows: IdentifyingFlows, step: Step, found: re.Match[str]
) -> bool:
    del step, found
    animal = flows.next
    assert animal is not None
    service = flows.world.service
    listed = service.list_candidate_individuals(flows.expert, animal.animal, set())
    sightings = service.list_individual_sightings(flows.expert, listed[0].individual)
    return (
        len(animal.views) == 5
        and {view.flank for view in animal.views} == {Flank.LEFT, Flank.RIGHT}
        and tuple(listed) == animal.candidates
        and [each.code for each in listed] == [_SECOND, "Oso andino 3", FIRST_BEAR]
        and listed[0].seen_at_this_station
        and all(each.reference_photos for each in listed)
        and [bool(each.characteristics) for each in listed] == [True, False, False]
        and isinstance(sightings, list)
    )


@bind(Keyword.THEN, r"PACHA hides the earlier answers")
def _hides_the_answers(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    animal = flows.world.service.get_next_animal_to_identify(flows.expert)
    assert animal is not None
    # The result has no part that holds an answer, and the outcome stays closed until she answers.
    with pytest.raises(UnknownIdentifierError):
        flows.outcome(animal.animal)
    return set(type(animal).model_fields) == {"animal", "field", "views", "candidates"}


@bind(Keyword.WHEN, rf"{NAMED} compares the marks on the chest and chooses {CODED}")
def _chooses(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.answer(flows.current_track(), found["code"])


@bind(Keyword.THEN, rf"PACHA shows the answer of {NAMED} saved")
def _shows_her_answer(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    outcome = flows.outcome()
    return (
        outcome.answer.kind is IndividualAnswerKind.NOT_IDENTIFIABLE
        or outcome.answer.individual in flows.codes.values()
    )


@bind(Keyword.THEN, r"PACHA then shows the answers of (?P<first>[\w ]+) and (?P<second>[\w ]+)")
def _shows_the_earlier_answers(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    outcome = flows.outcome()
    return [each.author for each in outcome.earlier_answers] == [found["first"], found["second"]]


@bind(
    Keyword.THEN,
    rf"{CODED} holds (?P<total>[\d.]+) points, the (?P<hers>[\d.]+) of {NAMED} and the"
    r" (?P<annotator>[\d.]+) of (?P<author>[\w ]+), against the (?P<against>[\d.]+) of [\w ]+",
)
def _holds_points(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    standing = flows.outcome().standing
    leading, rival = standing.options[0], standing.options[1]
    expert, annotator = (points_of(each) / MILLIONTHS for each in (0.97, 0.80))
    return (
        leading.option.individual == flows.codes[found["code"]]
        and round(leading.points, 2) == float(found["total"])
        and round(expert, 2) == float(found["hers"])
        and round(annotator, 2) == float(found["annotator"])
        and round(rival.points, 2) == float(found["against"])
    )


@bind(
    Keyword.THEN,
    r"the lead of (?P<lead>[\d.]+) points keeps the individual field Open, one more annotator's"
    r" «[^»]+» being enough to make it Final",
)
def _lead_keeps_it_open(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    standing = flows.outcome().standing
    return (
        round(standing.lead, 2) == float(found["lead"])
        and standing.state is FieldState.OPEN
        and standing.still_needs is not None
        and standing.still_needs.answers_still_needed == 1
        and round(standing.lead_needed, 2) == 4.18
    )


@bind(Keyword.THEN, r"the answers of (?P<first>[\w ]+) and (?P<second>[\w ]+) do not change")
def their_answers_stay(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    flows.outcome()
    return flows.answer_rows() == flows.seeded


# --- Flow E1


@bind(
    Keyword.GIVEN,
    r"a coordinator added the tigrillo to the species identified individually last week",
)
def _tigrillo_listed(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert flows.world.rows("SELECT 1 FROM species WHERE identified_individually = 1")


@bind(Keyword.GIVEN, r"the catalogue holds no tigrillo")
def _no_tigrillo(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert not flows.world.rows("SELECT 1 FROM individual")


@bind(Keyword.WHEN, rf"{NAMED}, an expert, opens the first tigrillo of the review batch")
def _opens_the_tigrillo(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.next = flows.world.service.get_next_animal_to_identify(flows.holder_of(found["name"]))


@bind(Keyword.THEN, r"PACHA shows the tigrillo without candidates")
def _no_candidates(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    animal = flows.next
    assert animal is not None
    listed = flows.world.service.list_candidate_individuals(flows.expert, animal.animal, set())
    return listed == [] and animal.candidates == ()


@bind(Keyword.THEN, rf"{NAMED} can answer only a new individual or not identifiable")
def _only_new_or_unknown(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    animal = flows.next
    assert animal is not None
    return flows.world.service.list_candidate_individuals(flows.expert, animal.animal, set()) == []


@bind(Keyword.WHEN, rf"{NAMED} proposes a new individual")
def _proposes(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.world.service.record_individual_answer(
        flows.expert,
        flows.current_track(),
        IndividualAnswer(
            kind=IndividualAnswerKind.NEW_INDIVIDUAL,
            individual=None,
            views=frozenset(flows.scene.scene.views),
            flanks=marked_in_turn(flows.scene.scene.views),
        ),
    )
    flows.scene.land()


@bind(Keyword.THEN, r"PACHA shows the proposal saved")
def shows_the_proposal(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    answer = flows.outcome().answer
    return answer.kind is IndividualAnswerKind.NEW_INDIVIDUAL and answer.views == set(
        flows.scene.scene.views
    )


# --- Flow E4


@bind(Keyword.GIVEN, r"a clip at EST03 shows two bears walking together, each on its own track")
def _two_bears(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.scene.wait_for_the_second_animal()


@bind(Keyword.GIVEN, rf"{NAMED}, an expert, gave {CODED} to the first bear's track")
def _gave_to_the_first(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.answer(flows.scene.scene.track, found["code"])
    # Another person's answer for the second bear on the first track shows that her own answers
    # alone are read (D-274).
    flows.cast("Ana", _SECOND)


@bind(Keyword.WHEN, rf"{NAMED} gives {CODED} to the second bear's track")
def _gives_to_the_second(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.answer(flows.scene.scene.second_track, found["code"], expect=IndividualOnTwoTracks)


@bind(
    Keyword.THEN,
    r"PACHA refuses and names the first track, since one individual cannot be on two tracks of a"
    r" sequence",
)
def _names_the_first_track(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    scene = flows.scene.scene
    named = flows.world.service.get_track_answered_with_individual(
        flows.expert, scene.second_track, flows.codes[FIRST_BEAR]
    )
    return isinstance(flows.refused, IndividualOnTwoTracks) and named == scene.track


@bind(
    Keyword.THEN,
    rf"PACHA checks only the answers of {NAMED} and shows none of the earlier answers",
)
def _checks_only_hers(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    scene = flows.scene.scene
    by_another = flows.world.service.get_track_answered_with_individual(
        flows.expert, scene.second_track, flows.codes[_SECOND]
    )
    with pytest.raises(UnknownIdentifierError):
        flows.outcome(scene.second_track)
    return by_another is None


@bind(Keyword.WHEN, rf"{NAMED} chooses {CODED} for the second bear")
def _chooses_for_the_second(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.answer(flows.scene.scene.second_track, found["code"])


@bind(Keyword.THEN, r"PACHA shows the answer saved")
def _shows_the_saved_answer(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    track = flows.scene.scene.second_track
    return flows.outcome(track).answer.individual == flows.codes[_SECOND]


# --- Flow E5


@bind(
    Keyword.GIVEN,
    rf"{NAMED}, an expert, merged «(?P<absorbed>[^»]+)» into «(?P<kept>[^»]+)» a minute ago"
    r" \(UC-49 V1\)",
)
def _merged(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.scene.scene.merge(
        flows.code_of(found["kept"]),
        flows.code_of(found["absorbed"]),
    )
    flows.scene.land()


@bind(Keyword.WHEN, rf"{NAMED}, an expert, chooses {CODED}")
def _chooses_a_merged_one(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.answer(flows.scene.scene.track, found["code"], expect=IndividualMergedOrDeleted)


@bind(Keyword.THEN, rf"PACHA shows that {CODED} is now «(?P<kept>[^»]+)»")
def _shows_it_merged(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    status = flows.world.service.get_individual_status(flows.expert, flows.codes[found["code"]])
    return (
        isinstance(flows.refused, IndividualMergedOrDeleted)
        and status.state is IndividualState.MERGED
        and status.merged_into == flows.codes[found["kept"]]
    )


@bind(Keyword.THEN, rf"{NAMED} can choose {CODED}")
def _can_choose(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    status = flows.world.service.get_individual_status(flows.expert, flows.codes[found["code"]])
    return status.state is IndividualState.CONFIRMED and status.merged_into is None


@bind(
    Keyword.GIVEN,
    rf"{NAMED} deleted {CODED}, created by mistake and with no sighting, a minute ago \(UC-49\)",
)
def _deleted(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.world.service.delete_individual(RIVAL_EXPERT, flows.code_of(found["code"]))
    flows.scene.land()


@bind(Keyword.WHEN, rf"{NAMED} chooses {CODED} on another bear")
def _chooses_a_deleted_one(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.scene.wait_for_the_second_animal()
    flows.answer(flows.scene.scene.second_track, found["code"], expect=IndividualMergedOrDeleted)


@bind(Keyword.THEN, rf"PACHA shows {CODED} as deleted")
def _shows_it_deleted(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    status = flows.world.service.get_individual_status(flows.expert, flows.codes[found["code"]])
    return isinstance(flows.refused, IndividualMergedOrDeleted) and (
        status.state is IndividualState.DELETED
    )


@bind(Keyword.WHEN, rf"{NAMED} chooses {CODED} instead")
def _chooses_instead(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.answer(flows.scene.scene.second_track, found["code"])


@bind(Keyword.THEN, rf"no answer names {CODED}")
def _no_answer_names_it(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    track = flows.scene.scene.second_track
    named = flows.world.rows(
        "SELECT 1 FROM observation WHERE named_individual = ?", str(flows.codes[found["code"]])
    )
    return not named and flows.outcome(track).answer.individual == flows.codes[FIRST_BEAR]


# --- Flow E3


@bind(
    Keyword.GIVEN,
    rf"{NAMED} and (?P<second>[\w ]+) are the only active experts",
)
def _two_experts(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.people[found["second"]] = flows.scene.person(found["second"], Role.EXPERT)


@bind(Keyword.GIVEN, rf"{NAMED} compares the bear filmed at EST07 with the catalogue")
def _compares(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.make_bears()
    flows.next = flows.world.service.get_next_animal_to_identify(flows.holder_of(found["name"]))


@bind(
    Keyword.WHEN,
    r"[\w ]+ and two annotators, [\w ]+ and [\w ]+, agree on «[^»]+», and the individual field"
    r" becomes Final",
)
def _others_make_it_final(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del flows, found
    # The Desktop shell already lists the notice that a later step reads, but not the field.
    pytest.skip(
        f"{PENDING} UC-48 flow {step.flow} waits for the binding of its steps on the notice of a"
        " reopened field, and for the task that binds the coordinators' list"
    )


# --- Flow V5


@bind(
    Keyword.GIVEN,
    rf"the review batch of {NAMED}, an expert, holds {_ANIMALS} animals",
)
def _batch_of_twelve(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.hold_twelve()


@bind(
    Keyword.GIVEN,
    rf"{NAMED} has chosen {CODED} for the bear filmed at EST13, the 3rd animal, without saving",
)
def _chose_the_third(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.code_of(found["code"])
    # She works the first two animals, so the third is the one in front of her.
    flows.answer_until(flows.rows[2], count=2)


@bind(Keyword.WHEN, rf"{NAMED} sets the bear aside and asks for the next animal")
def _sets_aside(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    service = flows.world.service
    current = service.get_next_animal_to_identify(flows.expert)
    assert current is not None
    assert current.field == flows.rows[2]
    service.set_aside_field(
        flows.expert,
        current.field,
        UnsavedWork(tracks=(), track_answers=(), chosen_value=str(flows.codes[_SECOND])),
    )
    flows.next = service.get_next_animal_to_identify(flows.expert)


@bind(
    Keyword.THEN,
    rf"PACHA keeps the unsaved choice of {CODED} on the computer of {NAMED}",
)
def _keeps_the_choice(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    return [
        (member, row, work.chosen_value) for member, row, work in flows.world.work.field_work
    ] == [(flows.expert, flows.rows[2], str(flows.codes[found["code"]]))]


@bind(Keyword.THEN, rf"PACHA saves no answer of {NAMED} on the bear")
def _saves_no_answer(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return not flows.world.rows(
        "SELECT 1 FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE o.field_of_a_sequence = ? AND a.classified_by = ?",
        str(flows.rows[2]),
        str(flows.expert),
    )


@bind(Keyword.THEN, r"PACHA shows the views of the 4th animal")
def _shows_the_fourth(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    animal = flows.next
    assert animal is not None
    service = flows.world.service
    service.list_candidate_individuals(flows.expert, animal.animal, set())
    service.list_individual_sightings(flows.expert, flows.codes[_SECOND])
    return animal.field == flows.rows[3] and len(animal.views) == 1


@bind(Keyword.WHEN, rf"{NAMED} finishes the {_ANIMALS}th animal")
def _finishes(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.answer_until(flows.rows[2])
    flows.next = None


@bind(Keyword.THEN, rf"the bear comes back with {CODED} still chosen and unsaved")
def _comes_back(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    animal = flows.world.service.get_next_animal_to_identify(flows.expert)
    kept = [work.chosen_value for _, _, work in flows.world.work.field_work]
    return (
        animal is not None
        and animal.field == flows.rows[2]
        and kept == [str(flows.codes[found["code"]])]
    )


# --- Flow V6


@bind(Keyword.GIVEN, rf"{NAMED}, an expert, answered {CODED}")
def _answered(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.answer(flows.scene.scene.track, found["code"])


@bind(
    Keyword.GIVEN,
    rf"PACHA has shown the earlier answers: {CODED} by (?P<first>[\w ]+) and"
    r" «(?P<other>[^»]+)» by (?P<second>[\w ]+), with a comment on a mark on the chest",
)
def _shown_the_earlier_answers(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.cast(found["first"], found["code"])
    flows.cast(found["second"], found["other"], comment="a mark on the chest")


@bind(Keyword.WHEN, rf"{NAMED} asks to change the answer to {CODED}")
def _asks_to_change(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.world.service.get_answer_lock(flows.expert, flows.scene.scene.review.field)


@bind(
    Keyword.THEN,
    rf"PACHA says that the answer is locked, since {NAMED} has seen the earlier answers and a"
    r" changed answer could copy them",
)
def _says_locked(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    lock = flows.world.service.get_answer_lock(flows.expert, flows.scene.scene.review.field)
    return lock.locked


@bind(
    Keyword.THEN,
    r"PACHA offers to add a comment or to escalate the bear to another expert",
)
def _offers_comment_or_escalation(
    flows: IdentifyingFlows, step: Step, found: re.Match[str]
) -> bool:
    del step, found
    lock = flows.world.service.get_answer_lock(flows.expert, flows.scene.scene.review.field)
    return lock.may_add_comment and lock.may_escalate


@bind(
    Keyword.WHEN,
    rf"{NAMED} adds the comment that the chest mark may be the one [\w ]+ saw",
)
def _adds_a_comment(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    # A locked answer keeps its words and takes a comment as a message of the conversation
    # (UC-45, D-737).
    scene = flows.scene.scene
    draft = MessageDraft(
        sequence=scene.sequence,
        field=scene.review.observation_field,
        text="The mark on the chest may be the one that Martín saw.",
        addressed_to=None,
        reply_to=None,
        reference=None,
    )
    flows.world.service.write_message(flows.expert, draft)
    flows.scene.land()


@bind(Keyword.THEN, rf"the answer of {NAMED} stays {CODED}, counted as before")
def _stays_counted(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    outcome = flows.outcome()
    leading = outcome.standing.options[0]
    expert, annotator = (points_of(each) / MILLIONTHS for each in (0.97, 0.80))
    return (
        outcome.answer.individual == flows.codes[FIRST_BEAR]
        and leading.option.individual == flows.codes[FIRST_BEAR]
        and round(leading.points, 2) == round(expert + annotator, 2)
    )


@bind(
    Keyword.GIVEN,
    rf"{NAMED}, a coordinator, has set (?P<other>[\w ]+) inactive for three months \(UC-36\)",
)
def _expert_set_inactive(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    inactive = flows.scene.person(found["other"], Role.EXPERT)
    flows.world.people.give(inactive, Role.EXPERT, status=PersonStatus.INACTIVE)


@bind(
    Keyword.GIVEN,
    rf"{NAMED} is the organisation's only active expert, and no specialist was named on the"
    r" review batch",
)
def _only_active_expert(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])


@bind(
    Keyword.GIVEN,
    rf"{NAMED} cannot choose between {CODED} and «(?P<second>[^»]+)» for the bear filmed at EST13",
)
def _cannot_choose(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.code_of(found["code"])
    flows.code_of(found["second"])
    flows.cast("Lorena Castillo", found["code"])
    flows.scene.wait_in_queue()
    flows.seeded = flows.answer_rows()


@bind(Keyword.WHEN, rf"{NAMED} passes the bear to nobody")
def _passes_to_nobody(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.world.service.escalate_fields(
        flows.holder_of(found["name"]),
        {flows.scene.scene.review.field},
        Doubt(reason=None, text="the marks fit both"),
        None,
    )
    flows.scene.land()


@bind(Keyword.THEN, rf"PACHA records no answer of {NAMED}")
def _no_answer_of(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    hers = str(flows.holder_of(found["name"]))
    return not flows.world.rows("SELECT 1 FROM answer WHERE classified_by = ?", hers)


@bind(Keyword.THEN, rf"PACHA does not offer the bear again in the batches of {NAMED}")
def _not_offered_again(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    offered = flows.world.service.get_next_animal_to_identify(flows.holder_of(found["name"]))
    return offered is None


@bind(
    Keyword.THEN,
    r"PACHA lists the bear on the coordinators' first screen under «necesita otro experto o un"
    r" especialista»",
)
def _listed_for_coordinators(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del flows, found
    pytest.skip(
        f"{PENDING} UC-48 flow {step.flow} waits for the task that binds its list to the item"
        " FieldNeedingAnotherExpert of the Desktop shell's get_pending_work"
    )
