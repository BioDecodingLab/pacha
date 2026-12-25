"""The steps of UC-02 V4: an annotator flags a field, and an expert answers it later.

Nora's half runs over the world of the scenario, whose organisation has an active expert. Upland
Trust, the second organisation, has none, so a world of its own founds it (D-273). The observation
type of its first animal plays the species, with one value that the rule marks sensitive, and the
observation type of its second animal plays the field that Selma flags.

A Then step leaves the state as it found it. The steps that say how long a field waits therefore
let the later answers arrive in a copy of the world's file.
"""

import datetime as dt
import uuid
from typing import TYPE_CHECKING, Final

from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.dtos import Answer, FieldAnswer, MessageDraft, PersonData
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerOrigin,
    FieldState,
    ReviewHolding,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_16_votes import points
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.annotation import PartitionWorld
from tests.support.answers import START, AnswerScene, answer_on, give_facts, given_value
from tests.support.consensus import (
    FakeExperts,
    Voter,
    draw_nothing,
    land_waiting,
    record_track,
    take_batch,
)
from tests.support.consult_scene import DEPLOYMENT, STATION, consult_scope, describe
from tests.support.copied_world import copied_world
from tests.support.founding import DETAILS, PLACE, access, founding_world
from tests.support.people import founder_of
from tests.support.review_votes import seed_vote
from tests.support.take import Scene

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

_DOUBT: Final = "maybe a male"
_TAPIR: Final = "Animal"
"""The value of the founded observation type that plays the mountain tapir."""
_SCOPE: Final = consult_scope(STATION)


def _choosing(value: FieldValueId) -> Answer:
    return Answer(
        kind=AnswerKind.VALUE, value=str(value), rank=None, count=None, comment=None, tracks=()
    )


def _place(world: PartitionWorld, sequence: SequenceId) -> None:
    # The messages about a doubt name the station of its sequence.
    world.consult.descriptions[sequence] = describe(sequence, 1)
    world.reads.stations[DEPLOYMENT] = "CAM07"


class DoubtSteps:
    """Performs the steps of V4 over the world of one scenario."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world whose batch the steps work on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._upland: AnimalsUnderReview | None = None
        self._upland_experts = FakeExperts()
        self._flagger: Voter | None = None

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    @property
    def _trust(self) -> AnimalsUnderReview:
        assert self._upland is not None, "the Given step on Upland Trust comes first"
        return self._upland

    # --- Given and When

    def given(self, step: Step) -> bool:
        """Arrange a Given step of V4.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        arrange: dict[str, Callable[[], None]] = {
            "a sequence shows one adult white-tailed deer": self._one_deer,
            'a second organisation, "Upland Trust", has no active expert yet': self._found_upland,
        }
        return self._perform(step, arrange)

    def when(self, step: Step) -> bool:
        """Carry out a When step of V4.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        perform: dict[str, Callable[[], None]] = {
            "Nora answers the species and the life stage": self._name_the_deer,
            'Nora flags the sex with the doubt "maybe a male"': self._flag_the_sex,
            'expert "Petra" answers the sex "male" and replies to the doubt of Nora': (
                self._petra_replies
            ),
            'two annotators answer the sex "male"': self._two_say_male,
            "Nora opens the reply": self._open_the_reply,
            "an annotator of Upland Trust flags the species of a sequence": self._flag_the_species,
            'four other annotators answer the species "mountain tapir", a sensitive species': (
                self._four_name_the_tapir
            ),
            "Selma joins Upland Trust as its first expert": self._selma_joins,
            "Selma, still the only active expert of Upland Trust, flags the sex of a sequence"
            " while annotating": self._selma_flags,
        }
        return self._perform(step, perform)

    @staticmethod
    def _perform(step: Step, acts: "dict[str, Callable[[], None]]") -> bool:
        act = acts.get(step.text) if step.flow == "V4" else None
        if act is None:
            return False
        act()
        return True

    def _one_deer(self) -> None:
        self._world.ask("sex", "life stage")
        self._world.add_value("white-tailed deer")
        self._world.add_value("male", on=self._sex)
        _place(self._world.world, self._scene.sequence)

    def _name_the_deer(self) -> None:
        # PACHA saves an answer only once it holds every field that the batch asks, so this first
        # save names the sex as missing, and her two answers wait for it on the screen (UC-02 E8).
        self._world.draft = {self._scene.track: self._answers("white-tailed deer", "adult")}
        self._world.save()
        assert self._world.refused, "the sex is still missing"

    def _answers(self, species: str, stage: str) -> dict[ObservationFieldId, FieldAnswer]:
        life_stage = self._world.fields["life stage"]
        return {
            self._scene.listed: self._scene.chose(self._world.values[species]),
            life_stage: given_value(life_stage, str(self._world.values[stage])),
        }

    def _flag_the_sex(self) -> None:
        self._world.draft[self._scene.track][self._sex] = FieldAnswer(
            field=self._sex,
            kind=AnswerKind.UNKNOWN,
            value=None,
            doubt=_DOUBT,
            origin=AnswerOrigin.CHOSEN_BY_ANNOTATOR,
            model=None,
        )
        self._world.save()

    def _petra_replies(self) -> None:
        world = self._world.world
        # The world already holds one active expert, whom no earlier step names.
        ((petra, *_),) = self._world.experts.grants
        world.people.give(petra, Role.EXPERT)
        doubt = (self._scene.sequence, self._sex)
        review = Scene(world).review_batch_over((doubt,), ReviewReason.FLAG)
        land_waiting(world)
        take_batch(world, review, petra)
        land_waiting(world)
        world.service.record_answer(petra, self._sex_row, _choosing(self._world.values["male"]))
        land_waiting(world)
        reply = MessageDraft(
            sequence=self._scene.sequence,
            field=self._sex,
            text="the antlers show a male",
            addressed_to=None,
            reply_to=None,
            reference=None,
        )
        world.service.write_message(petra, reply)
        land_waiting(world)

    def _two_say_male(self) -> None:
        scene, world = self._scene, self._world.world
        given = {
            **self._answers("white-tailed deer", "adult"),
            scene.number: given_value(scene.number, "1"),
            self._sex: given_value(self._sex, str(self._world.values["male"])),
        }
        answer = answer_on(scene.sequence, scene.track, *given.values())
        for _ in range(2):
            voter = take_batch(world, scene.offer)
            assert not world.service.list_rule_violations(voter.person, scene.sequence, answer)
            record_track(world, voter, scene.sequence, scene.track, *given.values())
            land_waiting(world)

    def _open_the_reply(self) -> None:
        # The screen shows her answers beside the conversation, and then records the opening.
        service, nora = self._world.world.service, self._scene.holder
        service.get_current_answer(nora, self._scene.sequence)
        service.get_conversation(nora, self._scene.sequence)
        service.open_reply(nora, self._scene.sequence)
        land_waiting(self._world.world)

    def _found_upland(self) -> None:
        folder, stack = self._world.folder, self._world.stack
        assert folder is not None, "the world opens in a folder of the scenario's own"
        assert stack is not None
        upland = folder / "upland"
        upland.mkdir()
        self._upland = stack.enter_context(
            AnimalsUnderReview.open(upland, experts=self._upland_experts)
        )
        # The random check may draw a Final field too; here the doubt alone sends it to Selma.
        draw_nothing(self._upland.world)
        self._upland.make_species(sensitive=_TAPIR, plain="Persona")
        _place(self._upland.world, self._upland.batch.sequence)

    def _flag_the_species(self) -> None:
        self._flagger = self._trust.batch.take()
        self._trust.batch.arrive_waiting()
        self._trust.flag(self._trust.batch, self._flagger)

    def _four_name_the_tapir(self) -> None:
        trust = self._trust
        others = trust.batch.take(), trust.batch.take()
        trust.batch.arrive_waiting()
        batch = trust.batch
        answer = answer_on(
            batch.sequence,
            batch.track,
            given_value(batch.kinds[0], str(batch.kinds[1][_TAPIR])),
            given_value(batch.behaviours[0], str(batch.behaviours[1]["Camina"])),
        )
        voters = (*trust.annotators, *others)
        for voter in voters:
            service = trust.world.service
            assert not service.list_rule_violations(voter.person, batch.sequence, answer)
        trust.annotate(batch, _TAPIR, *voters)

    def _selma_joins(self) -> None:
        # Synchronisation creates her with the expert role. In the world of Annotation alone she is
        # an annotator who answered nothing yet, and her expert grant arrives only now.
        folder = self._world.folder
        assert folder is not None, "the world opens in a folder of the scenario's own"
        members = folder / "members"
        members.mkdir()
        with founding_world(members) as office:
            office.service.found_organisation(access(), PLACE, DETAILS)
            office.service.create_person(
                founder_of(office),
                PersonData(
                    full_name="Selma",
                    contact="selma@example.org",
                    roles=frozenset({Role.EXPERT, Role.ANNOTATOR}),
                    specialty=frozenset(),
                ),
            )
        joined = START + dt.timedelta(minutes=self._trust.world.minutes + 1)
        arrival = ArrivalKey(joined, RecordId(uuid.UUID(int=0)))
        self._upland_experts.grants.append((self._selma.person, Role.EXPERT, joined, arrival))

    def _selma_flags(self) -> None:
        self._trust.flag(self._trust.second, self._selma)

    @property
    def _selma(self) -> Voter:
        return self._trust.her

    @property
    def _sex(self) -> ObservationFieldId:
        return self._world.fields["sex"]

    @property
    def _sex_row(self) -> FieldOfASequenceId:
        row = self._scene.row_of(self._sex, track=self._scene.track)
        return FieldOfASequenceId(uuid.UUID(row))

    # --- Then

    def then(self, step: Step) -> bool | None:
        """Tell whether what a Then step of V4 states holds.

        Args:
            step: The step to read.

        Returns:
            Whether it holds, or None for a step that this module does not read.
        """
        holds: dict[str, Callable[[], bool]] = {
            "PACHA counts 1 from the track": self._counts_one,
            "PACHA saves the answers and records the sex of Nora as unknown, which is not a vote": (
                self._sex_is_no_vote
            ),
            'the doubt "maybe a male" opens the conversation of the sex field': (
                self._doubt_opens_the_conversation
            ),
            "PACHA tells Nora that opening the experts' reply about the sex closes the answers of"
            " Nora on the sequence": self._answers_are_open,
            "the sex becomes Final": self._sex_is_final,
            "PACHA tells Nora that the doubt was answered and that opening the reply closes the"
            " answers of Nora on the sequence": self._told_of_the_reply,
            "Nora can no longer change the answers on the sequence": self._answers_are_closed,
            "the sex answer of Nora stays unknown, since the answer of Petra never becomes the"
            " answer of Nora": self._sex_stays_unknown,
            "their 5.55 points clear the 4.18 points that the waiver asks of a flagged field and"
            " of a sensitive species' species": self._clears_the_waiver,
            "the species becomes Final without an expert": self._final_without_an_expert,
            "PACHA lists the field for the coordinator": self._listed_for_the_coordinator,
            "PACHA tells the annotator who flagged it that the annotators' agreement made the"
            " field Final and that the doubt waits for the first expert": self._flagger_is_told,
            "the species stays Final and enters the review queue of Selma until Selma answers it": (
                self._waits_for_selma
            ),
            "PACHA does not offer that field to Selma again": self._not_offered_again,
            "PACHA lists it on the coordinators' first screen under"
            ' "necesita otro experto o un especialista" until a second expert or a specialist'
            " answers it": self._listed_until_answered,
        }
        check = holds.get(step.text) if step.flow == "V4" else None
        return None if check is None else check()

    def _noras_answer(self, observation_field: ObservationFieldId) -> tuple[object, ...]:
        (answer,) = self._world.world.rows(
            "SELECT a.answer_kind, a.flagged, o.number_value FROM answer a JOIN observation o"
            " ON o.id = a.id JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? AND a.counted = 1 AND s.field = ?",
            str(self._scene.holder),
            str(observation_field),
        )
        return answer

    def _counts_one(self) -> bool:
        return self._noras_answer(self._scene.number)[2] == 1

    def _sex_is_no_vote(self) -> bool:
        reading = FieldStates(self._world.world.own.connection).reading(self._sex_row)
        return (
            self._sex_stays_unknown()
            and reading is not None
            and not reading.judgement.options
            and self._noras_answer(self._scene.listed)[1] == 0
        )

    def _sex_stays_unknown(self) -> bool:
        return self._noras_answer(self._sex)[:2] == (AnswerKind.UNKNOWN.value, 1)

    def _doubt_opens_the_conversation(self) -> bool:
        said = self._world.world.rows(
            "SELECT author, text FROM message WHERE field_of_a_sequence = ?", str(self._sex_row)
        )
        return said == [(str(self._scene.holder), _DOUBT)]

    def _locks(self) -> set[bool]:
        service, nora = self._world.world.service, self._scene.holder
        rows = self._world.world.rows(
            "SELECT o.field_of_a_sequence FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE a.classified_by = ?",
            str(nora),
        )
        named = [FieldOfASequenceId(uuid.UUID(str(row))) for (row,) in rows]
        return {service.get_answer_lock(nora, each).locked for each in named}

    def _answers_are_open(self) -> bool:
        # The window writes the sentence; the core tells it that her answers are still open.
        return self._locks() == {False}

    def _answers_are_closed(self) -> bool:
        return self._locks() == {True}

    def _sex_is_final(self) -> bool:
        ((state,),) = self._world.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(self._sex_row)
        )
        return state == FieldState.FINAL.value

    def _told_of_the_reply(self) -> bool:
        told = self._world.world.service.list_answered_doubts(self._scene.holder)
        return [each.sequence for each in told] == [self._scene.sequence] and (
            self._answers_are_open()
        )

    def _clears_the_waiver(self) -> bool:
        trust = self._trust
        states = FieldStates(trust.world.own.connection, self._upland_experts)
        reading = states.reading(trust.batch.kind_row)
        assert reading is not None, "the annotators answered it"
        # Three of the four annotators give 4.16 points, so the field was Final only from the last
        # one on when the waiver asks for 4.18.
        ((last,),) = trust.world.rows(
            "SELECT id FROM observation WHERE field_of_a_sequence = ?"
            " ORDER BY arrived_at DESC, id DESC LIMIT 1",
            str(trust.batch.kind_row),
        )
        since = reading.judgement.history.final_since
        return (points(reading.judgement.lead), str(since and since.record)) == (5.55, str(last))

    def _final_without_an_expert(self) -> bool:
        return self._trust.world.rows(
            "SELECT state, final_under_waiver FROM field_of_a_sequence WHERE id = ?",
            str(self._trust.batch.kind_row),
        ) == [(FieldState.FINAL.value, 1)]

    def _holding_of(self, row: FieldOfASequenceId) -> ReviewHolding | None:
        # The coordinator's queue shows one line for each row that waits.
        trust = self._trust
        coordinator = trust.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        trust.world.consult.covered[_SCOPE] = frozenset({trust.batch.sequence})
        queue = trust.world.service.get_review_queue(
            coordinator, _SCOPE, None, trust.batch.kinds[0]
        )
        return {line.sequence_field: line.holding for line in queue.lines}.get(row)

    def _listed_for_the_coordinator(self) -> bool:
        return self._holding_of(self._trust.batch.kind_row) is not None

    def _flagger_is_told(self) -> bool:
        assert self._flagger is not None, "the flag comes first"
        trust = self._trust
        told = trust.world.service.list_unreplied_final_doubts(self._flagger.person)
        return [each.sequence for each in told] == [trust.batch.sequence] and (
            ReviewReason.FLAG in trust.waiting()
        )

    def _shown_to_selma(self, *, answers: bool) -> tuple[list[FieldOfASequenceId], int]:
        # Selma takes the review batch of the field in a copy of the world, and answers it or not.
        trust, selma = self._trust, self._selma.person
        doubt = (trust.batch.sequence, trust.batch.kinds[0])
        with copied_world(trust.world) as later:
            service = later.service
            give_facts(later, [trust.batch.sequence])
            cut = Scene(later).review_batch_over((doubt,), ReviewReason.FLAG)
            land_waiting(later)
            take_batch(later, cut, selma)
            land_waiting(later)
            shown = service.get_next_doubtful_field(selma, None, local_media_only=False)
            if answers:
                tapir = _choosing(trust.batch.kinds[1][_TAPIR])
                service.record_answer(selma, trust.batch.kind_row, tapir)
                land_waiting(later)
            left = service.get_next_doubtful_field(selma, None, local_media_only=False)
        return (
            [] if shown is None else [each.field for each in shown.fields],
            0 if left is None else len(left.fields),
        )

    def _waits_for_selma(self) -> bool:
        species = [self._trust.batch.kind_row]
        return (
            self._final_without_an_expert()
            and self._shown_to_selma(answers=False) == (species, 1)
            and self._shown_to_selma(answers=True) == (species, 0)
        )

    def _not_offered_again(self) -> bool:
        # The batch of the sequence brings her the tapir's row, and never the row she flagged.
        shown, _ = self._shown_to_selma(answers=False)
        return shown == [self._trust.batch.kind_row]

    def _listed_until_answered(self) -> bool:
        flagged = self._trust.second.kind_row
        return self._holding_of(flagged) is ReviewHolding.NEEDS_ANOTHER_EXPERT and not any(
            self._listed_after(role, flagged) for role in (Role.EXPERT, Role.SPECIALIST)
        )

    def _listed_after(self, role: Role, row: FieldOfASequenceId) -> bool:
        second = self._upland_experts.grant(role, START)
        with copied_world(self._trust.world) as later:
            seed_vote(later, second, self._trust.batch.kinds[1][_TAPIR], role=role, row=row)
            with later.own.transaction() as connection:
                FieldStates(connection, self._upland_experts).derive(row)
            ((listed,),) = later.rows(
                "SELECT needs_another_expert FROM field_of_a_sequence WHERE id = ?", str(row)
            )
        self._upland_experts.grants.pop()
        return bool(listed)
