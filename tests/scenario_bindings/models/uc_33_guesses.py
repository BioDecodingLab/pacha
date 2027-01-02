"""The steps of flows V1, E6 and E9 of UC-33, which read what the species programs propose.

``uc_33.py`` hands each step of these flows here. Flow E6 opens two more worlds beside Models':
Annotation's, where the annotators answered, and the Field register's, where the station of a
sensitive guess gets protected (D-949, D-1038).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Final

from pacha.models.run_bodies import ProposalBody
from pacha.models.run_ports import ShellRun
from pacha.models.store import ModelStore
from pacha.models.worker_messages import (
    BoxRanking,
    Detected,
    DetectedBox,
    Ended,
    JobOutcome,
    RankedCategory,
)
from pacha.shared_kernel.dtos import (
    Box,
    CategoryMapping,
    InferenceRequest,
    TrackProposalView,
)
from pacha.shared_kernel.enumerations import (
    FileState,
    InferenceRunState,
    ModelKind,
    ModelState,
    ModelUseRole,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    DetectorId,
    FieldValueId,
    ModelId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import Record
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import AnswerScene, given_value
from tests.support.field_register_reactions import Scene as RegisterScene
from tests.support.field_register_reactions import hand, protected_since, record
from tests.support.inference import EMPTY_SCOPE, current_detector
from tests.support.models import (
    COORDINATOR,
    KEY,
    OBSERVATION_TYPE,
    PRACTITIONER,
    SPECIES,
    declaration,
)
from tests.support.take import Scene as BatchScene

if TYPE_CHECKING:
    from tests.scenario_bindings.models.uc_33 import RunWorld

FLOWS: Final = frozenset({"V1", "E6", "E9"})

_SPECIES_VALUES: Final = {
    "Mazama rufina": FieldValueId(uuid.UUID(int=101)),
    "Leopardus pardinoides": FieldValueId(uuid.UUID(int=102)),
    "Eira barbara": FieldValueId(uuid.UUID(int=103)),
}
_CARD_SIZE: Final = 50
_BOX: Final = Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4)
_FIELD_ROW: Final = (
    "SELECT state, round(lead, 2) FROM field_of_a_sequence WHERE sequence = ? AND field = ?"
    " AND id IN (SELECT field_of_a_sequence FROM observation WHERE id IN (SELECT id FROM answer))"
)


@dataclasses.dataclass
class GuessSteps:  # pylint: disable=too-many-instance-attributes  # One per thing that steps name.
    """Performs the steps of the flows that read the species programs' proposals.

    Attributes:
        run: The world of the scenario.
        models: Each model by the name and version that the steps give it.
        annotation: Annotation's world, once a step needs it.
        answers: The annotators' batch over the card, once they answered.
        hugo: The second annotator of that batch, who answered the even sequences.
        register: The Field register's world, once a step needs it.
        fields_before: Annotation's rows of fields before the proposals reached it.
        guess: The sequence of the proposal that the last step spoke of.
        made_before: The number of records made before the run of PACHA-Sierra v4.
    """

    run: "RunWorld"
    models: dict[str, ModelId] = dataclasses.field(default_factory=dict)
    annotation: PartitionWorld | None = None
    answers: AnswerScene | None = None
    hugo: PersonId = dataclasses.field(default_factory=lambda: PersonId(uuid.uuid4()))
    register: RegisterScene | None = None
    fields_before: list[tuple[object, ...]] = dataclasses.field(default_factory=list)
    guess: int = 0
    made_before: int = 0

    def perform(self, step: Step) -> bool:
        """Perform a step that this module binds.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        performers: dict[str, Callable[[], None]] = {
            **self._replacement_steps(),
            **self._answered_steps(),
            **self._nothing_left_steps(),
        }
        performer = performers.get(step.text)
        if performer is None:
            return False
        performer()
        return True

    def _species(self, name: str) -> ModelId:
        """Import a species program, such as «PACHA-Sierra v4», that names three species."""
        world = self.run.world
        program, version = name.rsplit(" ", 1)
        for category, value in _SPECIES_VALUES.items():
            world.fields.values[SPECIES][category.casefold()] = value
        world.source.categories[program] = tuple(_SPECIES_VALUES)
        mapping = frozenset(
            CategoryMapping(model_category=category, mapped_value=value)
            for category, value in _SPECIES_VALUES.items()
        )
        self.models[name] = world.import_model(
            declaration(
                program,
                version=version,
                kind=ModelKind.CLASSIFIER,
                detector=DetectorId(self.models["detector"]),
                job=SPECIES,
                mapping=mapping,
            )
        )
        return self.models[name]

    def _current_models(self) -> None:
        """Make a detector and PACHA-Sierra v3 the current models."""
        self.models["detector"] = current_detector(self.run.world)
        self.run.world.choose_current(self._species("PACHA-Sierra v3"), job=SPECIES)

    def _start(self) -> None:
        assert self.run.request is not None
        self.run.world.service.start_inference_run(PRACTITIONER, self.run.request)

    def _finish(self, guesses: Mapping[int, tuple[str, float]]) -> None:
        """Let the worker find a box on every medium of the last sheet, name it and end the job.

        Args:
            guesses: The species and probability of a sequence, by its number on a card of one
                photo each. The other sequences get Eira barbara at 0.6.
        """
        world = self.run.world
        sheet = world.worker.submitted[-1]
        # The invented card names its photos in the order of its sequences.
        media = sorted(sheet.media_paths, key=lambda path: path.name)
        for number, medium in enumerate(media, start=1):
            category, share = guesses.get(number, ("Eira barbara", 0.6))
            named = RankedCategory(category=category, probability=share)
            ranking = BoxRanking(classifier=0, field=SPECIES, categories=(named,))
            box = DetectedBox(box=_BOX, category=0, score=0.8, rankings=(ranking,))
            world.runs.receive(Detected(subject=sheet.subject, medium=medium, boxes=(box,)))
        world.runs.receive(Ended(subject=sheet.subject, outcome=JobOutcome.FINISHED))
        world.runs.deliver()

    # --- Flow V1: another model takes the place of the current species program

    def _replacement_steps(self) -> dict[str, Callable[[], None]]:
        detector_boxes = "names the animals in the boxes of the current detector"
        return {
            "people completed the sequences of card LOM09_R2 on the boxes of MegaDetector v6 "
            "(MDV6-mit-yolov9-c) and the proposals of PACHA-Sierra v3": self._a_completed_card,
            "MegaDetector v6 (MDV6-mit-yolov9-c) is still the current detector": (
                self._the_detector_is_current
            ),
            "SpeciesNet v4 is Accepted and never runs by itself on complete sequences": (
                self._speciesnet_is_accepted
            ),
            "PACHA-Sierra v2 is Superseded, and its weights remain": self._v2_is_superseded,
            "Nadia selects card LOM09_R2 and names SpeciesNet v4": lambda: self._plan_with(
                "SpeciesNet v4"
            ),
            "PACHA shows the run it would make with SpeciesNet v4 in the place of PACHA-Sierra "
            "v3": lambda: self._shows_the_replacement("SpeciesNet v4"),
            f"SpeciesNet v4 {detector_boxes}": lambda: self._shows_the_replacement("SpeciesNet v4"),
            "Nadia starts the run": self._start,
            "PACHA shows run inf-37 recorded and running over card LOM09_R2, with SpeciesNet v4 "
            "and its estimated end": lambda: self._runs_with("SpeciesNet v4"),
            "Nadia selects the 2024 cards of station LOM07 and names PACHA-Sierra v2, to compare "
            "the retraining rounds": self._the_cards_of_lom07,
            "PACHA shows the run it would make with PACHA-Sierra v2 in the place of PACHA-Sierra "
            "v3": lambda: self._shows_the_replacement("PACHA-Sierra v2"),
            f"PACHA-Sierra v2 {detector_boxes}": lambda: self._shows_the_replacement(
                "PACHA-Sierra v2"
            ),
            "PACHA shows the run recorded and running over the 2024 cards of LOM07, with "
            "PACHA-Sierra v2 and its estimated end": lambda: self._runs_with("PACHA-Sierra v2"),
        }

    def _a_completed_card(self) -> None:
        self._current_models()
        self.run.card("LOM09_R2", [1] * 3)
        self._start()
        self._finish({})

    def _the_detector_is_current(self) -> None:
        current = self.run.world.rows(
            "SELECT current_model FROM job_setting WHERE job = ?", str(OBSERVATION_TYPE)
        )
        assert current == [(str(self.models["detector"]),)]

    def _speciesnet_is_accepted(self) -> None:
        model = self._species("SpeciesNet v4")
        self.run.world.set_state(model, ModelState.ACCEPTED)
        assert not self.run.world.rows("SELECT 1 FROM model_use WHERE model = ?", str(model))

    def _v2_is_superseded(self) -> None:
        self.run.world.set_state(self._species("PACHA-Sierra v2"), ModelState.SUPERSEDED)

    def _plan_with(self, name: str) -> None:
        assert self.run.request is not None
        self.run.request = self.run.request.model_copy(update={"named_model": self.models[name]})
        self.run.plan = self.run.world.service.get_inference_plan(PRACTITIONER, self.run.request)

    def _shows_the_replacement(self, name: str) -> None:
        assert self.run.plan is not None
        (planned,) = self.run.plan.runs
        assert {(model.model, model.role) for model in planned.models} == {
            (self.models["detector"], ModelUseRole.CURRENT),
            (self.models[name], ModelUseRole.NAMED),
        }

    def _runs_with(self, name: str) -> None:
        """Read the running run over the cards chosen, its classifier and its estimated end."""
        world = self.run.world
        assert self.run.request is not None
        (active,) = world.service.list_active_inference_runs(COORDINATOR)
        assert (active.state, active.covers.cards) == (
            InferenceRunState.RUNNING,
            self.run.request.scope.cards,
        )
        assert set(active.models) == {self.models["detector"], self.models[name]}
        (classifier,) = world.worker.submitted[-1].classifiers
        assert classifier.detector_categories == (0,)
        # The shell knows when the task ends, and a fake answers for it here.
        end = world.clock.now() + dt.timedelta(minutes=5)
        world.run_views.shell[active.inference_run] = ShellRun(
            computer=KEY,
            computer_name="the practitioner's laptop",
            sequences_done=0,
            estimated_end=end,
            queued_behind=None,
        )
        (shown,) = world.service.list_active_inference_runs(COORDINATOR)
        assert shown.estimated_end == end

    def _the_cards_of_lom07(self) -> None:
        self._finish({})  # Run inf-37 ends, so the next run takes the hardware.
        world = self.run.world
        cards = [world.import_card([1, 1]).card for _ in range(2)]
        world.run_views.cards.update(zip(cards, ("LOM07_R1", "LOM07_R2"), strict=True))
        self.run.request = InferenceRequest(
            scope=EMPTY_SCOPE.model_copy(update={"cards": frozenset(cards)}), named_model=None
        )
        self._plan_with("PACHA-Sierra v2")

    # --- Flow E6: sequences that people already answered

    def _answered_steps(self) -> dict[str, Callable[[], None]]:
        return {
            "Sara and Hugo, annotators, answered 50 sequences of card LOM09_R2 on the boxes of "
            "MegaDetector v6 (MDV6-mit-yolov9-c) and the proposals of PACHA-Sierra v3": (
                self._answered_card
            ),
            "PACHA-Sierra v4 is an Accepted model that never ran on card LOM09_R2": (
                self._v4_never_ran
            ),
            "sequence LOM09_R2-0031 is Open, and its species field holds Sara's answer "
            "Tremarctos ornatus with 1.39 points": self._saras_answer_holds,
            "sequence LOM09_R2-0012 is one of the 50, and its species field is Final as Puma "
            "concolor": self._a_final_field,
            "Leopardus pardinoides is a sensitive species": self._leopardus_is_sensitive,
            "Nadia names PACHA-Sierra v4 and runs it over card LOM09_R2": self._run_v4,
            "PACHA shows those 50 sequences": self._shows_the_answered,
            "PACHA writes their proposals to compare PACHA-Sierra v4 with the people's answers": (
                self._writes_the_proposals
            ),
            "PACHA never shows those proposals to Sara or Hugo": self._annotators_see_none,
            "PACHA-Sierra v4 proposes Mazama rufina at 0.88 on sequence LOM09_R2-0031": (
                lambda: self._proposes(31, "Mazama rufina", 0.88)
            ),
            "the field keeps Sara's 1.39 points and gains none for Mazama rufina": (
                self._saras_answer_holds
            ),
            "PACHA-Sierra v4 proposes Leopardus pardinoides at 0.71 on sequence "
            "LOM09_R2-0040": lambda: self._proposes(40, "Leopardus pardinoides", 0.71),
            "station LOM09 becomes protected from that moment, though nobody sees the "
            "proposal": self._the_station_is_protected,
            "PACHA-Sierra v4 proposes Eira barbara at 0.83 on sequence LOM09_R2-0012": (
                lambda: self._proposes(12, "Eira barbara", 0.83)
            ),
            "the species field of LOM09_R2-0012 stays Final as Puma concolor": (
                self._the_field_is_still_final
            ),
            "the run changes no field of those 50 sequences and reopens none that is Final": (
                self._no_field_changed
            ),
        }

    def _scene(self) -> AnswerScene:
        assert self.answers is not None
        return self.answers

    def _sequence(self, number: int) -> SequenceId:
        return self.run.sequences[number - 1]

    def _field_row(self, number: int) -> tuple[object, ...]:
        scene = self._scene()
        (row,) = scene.world.rows(_FIELD_ROW, str(self._sequence(number)), str(scene.listed))
        return row

    def _answered_card(self) -> None:
        """Classify the card with the current models, then let the two annotators answer it."""
        self._current_models()
        self.run.card("LOM09_R2", [1] * _CARD_SIZE)
        self._start()
        self._finish({})
        self.annotation = self.run.stack.enter_context(
            PartitionWorld.open(self.run.folder / "annotation")
        )
        # The founding record gives the organisation its consensus rule, which counts the points.
        self.annotation.arrive(founding_record(self.annotation.clock))
        # The annotators' scene draws its track on the first sequence of the batch.
        held = (self._sequence(31), *self.run.sequences[:30], *self.run.sequences[31:])
        scene = AnswerScene.take(self.annotation, sequences=_CARD_SIZE, held=held)
        self.answers = scene
        others = BatchScene(self.annotation)
        hugo = others.person("Hugo", Role.ANNOTATOR)
        self.annotation.service.take_batch(hugo, scene.offer.batch)
        self.hugo = hugo
        hugos = AssignmentId(others.written()[-1].identifier)
        scene.record()  # Sara's Tremarctos ornatus on sequence 31, the scene's own.
        for number, sequence in enumerate(self.run.sequences, start=1):
            if number != 31:
                turn = (scene.holder, scene.assignment) if number % 2 else (hugo, hugos)
                self._answer(*turn, sequence)
        # An answer counts once it reaches the cloud store (D-371).
        written = [made for act in self.annotation.outbox.appended for made in act]
        self.annotation.arrive(*written)

    def _answer(self, person: PersonId, assignment: AssignmentId, sequence: SequenceId) -> None:
        """Let an annotator name the animal of a track that the detector's box started."""
        scene = self._scene()
        track = scene.add_track(sequence)
        fields = (scene.chose(scene.values[1]), given_value(scene.number, "1"))
        given = scene.answer_tracks({track: fields}, sequence=sequence)
        scene.world.service.record_sequence_answers(person, assignment, sequence, given)

    def _v4_never_ran(self) -> None:
        model = self._species("PACHA-Sierra v4")
        self.run.world.set_state(model, ModelState.ACCEPTED)
        detector = self.models["detector"]
        assert ModelStore(self.run.world.own).usual_results(model, detector) == frozenset()

    def _saras_answer_holds(self) -> None:
        """Read the points that Sara's one answer gives the field on the track."""
        assert self._field_row(31) == ("Open", 1.39)

    def _a_final_field(self) -> None:
        """Make the field of sequence 12 Final.

        One answer leaves a field Open, and the answers that the consensus rule sums into Final
        are UC-21's, so the step sets the state.
        """
        scene = self._scene()
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE sequence = ? AND field = ?",
                (str(self._sequence(12)), str(scene.listed)),
            )
        assert self._field_row(12)[0] == "Final"

    def _leopardus_is_sensitive(self) -> None:
        self.run.world.run_fields.sensitive = {_SPECIES_VALUES["Leopardus pardinoides"]}

    def _run_v4(self) -> None:
        assert self.run.request is not None
        self._plan_with("PACHA-Sierra v4")
        self.made_before = len(self.run.world.outbox.waiting.made)
        self._start()
        self._finish(
            {
                31: ("Mazama rufina", 0.88),
                40: ("Leopardus pardinoides", 0.71),
                12: ("Eira barbara", 0.83),
            }
        )

    def _shows_the_answered(self) -> None:
        """Ask Annotation which sequences of the request people answered (UC-33 E6.1)."""
        assert self.annotation is not None
        nadia = BatchScene(self.annotation).person("Nadia", Role.ML_PRACTITIONER)
        request = self.run.request
        assert request is not None
        # A fake stands for Media's answer to which sequences came from the card.
        self.annotation.consult.requested[request.scope] = frozenset(self.run.sequences)
        answered = self.annotation.service.list_answered_sequences(nadia, request)
        assert set(answered) == set(self.run.sequences)

    def _records_of_v4(self) -> list[Record]:
        return [
            made
            for made in self.run.world.outbox.waiting.made
            if made.type == "Proposal"
            and made.body["proposed_by"] == str(self.models["PACHA-Sierra v4"])
        ]

    def _writes_the_proposals(self) -> None:
        """Read one proposal of v4 for each sequence, and let them all reach Annotation."""
        records = self._records_of_v4()
        assert sorted(str(made.body["sequence"]) for made in records) == sorted(
            map(str, self.run.sequences)
        )
        assert self.annotation is not None
        self.fields_before = self._answered_fields()
        # The two modules' test worlds give the species field two identifiers, so the records take
        # Annotation's here.
        listed = str(self._scene().listed)
        self.annotation.arrive(
            *(made.model_copy(update={"body": {**made.body, "field": listed}}) for made in records)
        )

    def _annotators_see_none(self) -> None:
        """Read each sequence as the annotator who answered it, and as one who did not."""
        sara, hugo = self._scene().holder, self.hugo
        for number in range(1, _CARD_SIZE + 1):
            hers = number % 2 == 1  # Sara answered the odd sequences, and Hugo the even ones.
            assert not self._proposals_seen_by(sara if hers else hugo, number)
            # The other one reads the proposal, so it is there to be hidden.
            assert len(self._proposals_seen_by(hugo if hers else sara, number)) == 1

    def _proposals_seen_by(self, person: PersonId, number: int) -> tuple[TrackProposalView, ...]:
        """Read what the annotation screen gives a person of the models' proposals."""
        service = self._scene().world.service
        return service._proposals_of(  # noqa: SLF001  # pylint: disable=protected-access  # No operation shows an answered sequence.
            self._sequence(number), person
        )

    def _answered_fields(self) -> list[tuple[object, ...]]:
        """Read the fields of the tracks that people answered; the new tracks bring others."""
        assert self.annotation is not None
        return self.annotation.rows(
            "SELECT * FROM field_of_a_sequence WHERE id IN (SELECT field_of_a_sequence"
            " FROM observation o JOIN answer a ON a.id = o.id) ORDER BY id"
        )

    def _record_of(self, number: int) -> Record:
        (made,) = [
            found
            for found in self._records_of_v4()
            if found.body["sequence"] == str(self._sequence(number))
        ]
        return made

    def _proposes(self, number: int, category: str, probability: float) -> None:
        """Read the proposal of v4 on the sequence that the step names."""
        body = ProposalBody.model_validate_json(json.dumps(self._record_of(number).body))
        assert (body.value, body.classification_probability) == (
            _SPECIES_VALUES[category],
            probability,
        )
        self.guess = number

    def _the_station_is_protected(self) -> None:
        """Place the sequence's photo at the station, and hand the register the proposal."""
        self.register = self.run.stack.enter_context(
            RegisterScene.open(self.run.folder / "register")
        )
        world = self.register.world
        station = world.station_of(self.register.first)
        assert protected_since(world, station) is None
        placed = record(
            world,
            "CardMedium",
            {
                "id": str(uuid.uuid4()),
                "deployment": str(self.register.first),
                "sequence": str(self._sequence(self.guess)),
                "file_state": FileState.AVAILABLE.value,
                "file_name": "IMG_0040.JPG",
            },
            0,
        )
        hand(world, placed, self._record_of(self.guess))
        assert protected_since(world, station) is not None

    def _the_field_is_still_final(self) -> None:
        assert self._field_row(12)[0] == "Final"

    def _no_field_changed(self) -> None:
        assert self.annotation is not None
        assert self._answered_fields() == self.fields_before
        # The run of v4 wrote no record that could count as an answer.
        written = self.run.world.outbox.waiting.made[self.made_before :]
        assert {made.type for made in written} == {"InferenceRun", "Proposal"}

    # --- Flow E9: nothing left to classify

    def _nothing_left_steps(self) -> dict[str, Callable[[], None]]:
        return {
            "MegaDetector v6 (MDV6-mit-yolov9-c) is the current detector and PACHA-Sierra v3 "
            "the current species program": self._current_models,
            "both models ran on every sequence of card LOM12_R1 on 14 October with the usual "
            "settings": self._both_ran,
            "PACHA shows that the proposals were made on 14 October": self._made_on_14_october,
            "PACHA says that nothing is left to classify": self._nothing_is_left,
        }

    def _both_ran(self) -> None:
        world = self.run.world
        today = world.clock.now()
        # The scenario names no year, and the trusted clock never goes back.
        world.clock.advance(dt.datetime(today.year, 10, 14, 9, 0, tzinfo=dt.UTC) - today)
        self.run.card("LOM12_R1", [1] * 3)
        self._start()
        self._finish({})
        store = ModelStore(world.own)
        for model in (self.models["detector"], self.models["PACHA-Sierra v3"]):
            boxes_of = self.models["detector"]
            assert store.usual_results(model, boxes_of) == frozenset(self.run.sequences)

    def _made_on_14_october(self) -> None:
        assert self.run.request is not None
        found = self.run.world.service.list_existing_results(COORDINATOR, self.run.request)
        models = (self.models["detector"], self.models["PACHA-Sierra v3"])
        assert {(result.sequence, result.model) for result in found} == {
            (sequence, model) for sequence in self.run.sequences for model in models
        }
        assert {(result.made_at.month, result.made_at.day) for result in found} == {(10, 14)}

    def _nothing_is_left(self) -> None:
        assert self.run.refused is not None
