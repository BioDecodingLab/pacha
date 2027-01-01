"""The step definitions of UC-26, Set the current model (D-1047).

Each scenario runs against the real service of Models and datasets over its real file. The
measurement log of the Desktop shell and the stored results of the detectors are fakes of the
views of other modules (D-1038), and the records are those that the world's subscriber applies.
The people, stations and models are the scenarios' invented ones (D-1082).

The trusted clock of the world starts on 7 January 2030 and never goes back, so a scenario's
times of day are times of that day, and 3 November 2030 stands for the date of flow V3.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import contextlib
import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.models.errors import (
    ComparisonSettingChanged,
    CurrentModelChanged,
    DetectionThresholdChanged,
    ModelNotUsable,
    ThresholdOutOfRange,
)
from pacha.models.run_bodies import InferenceRunBody
from pacha.shared_kernel.dtos import (
    CategoryMapping,
    ErrorsPer1000,
    ModelComparison,
    ModelOffer,
    ModelRow,
    ThresholdPreview,
)
from pacha.shared_kernel.enumerations import ModelKind, ModelState
from pacha.shared_kernel.identifiers import DetectorId, FieldValueId, ModelId, PersonId
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.classification import ImportedCard
from tests.support.clock import START
from tests.support.comparison import accept, evaluate
from tests.support.models import (
    COORDINATOR,
    EXPERT,
    OBSERVATION_TYPE,
    SPECIES,
    ModelsWorld,
    declaration,
)
from tests.support.run_line import run_lines

_ELISA: Final = EXPERT
_CARLA: Final = COORDINATOR
_NORA: Final = PersonId(uuid.UUID(int=61))
_V3: Final = "PACHA-Valle v3"
_V4: Final = "PACHA-Valle v4"
_V5: Final = "PACHA-Valle v5"
_UNTESTED: Final = "SpeciesNet v4"

_SPECIES_OF: Final = {
    _V3: ("tapir", "puma"),
    _V4: ("tapir", "puma", "venado", "zorro"),
    _V5: ("tapir", "puma", "venado"),
    _UNTESTED: ("tapir", "zorro"),
}
"""The species that each model names, chosen so that the numbers of flow E2 come out."""

_VALUES: Final = {
    name: FieldValueId(uuid.uuid5(uuid.NAMESPACE_OID, name))
    for name in ("tapir", "puma", "venado", "zorro")
}

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method of the world as the binding of the steps that match a pattern."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


def _named_wrongly(animals: int) -> ErrorsPer1000:
    """Give the errors of a species model: the animals that it names wrongly per 1,000."""
    return ErrorsPer1000(animals_missed=None, false_alarms=None, animals_named_wrongly=animals)


def _wait_for(flow: str, what: str) -> None:
    """Report a flow pending at the step that needs behaviour that no task has built."""
    pytest.skip(f"{PENDING} UC-26 flow {flow} waits for {what}")


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field for each result that a step reads.
class World:
    """One scenario of UC-26 over Models and datasets.

    Attributes:
        world: The module's world.
        detector: MegaDetector v6, the current detector at its default threshold of 0.2.
        models: Each species model by its name.
        flow: The flow of the scenario, since one step text means two acts in two flows.
        comparison: The last comparison that the expert read.
        preview: The last preview of a threshold.
        card: The card that arrives after the expert's choice of flow main.
        offered: The last models offered for the comparison slot.
        lost: The species that the last selected model does not name.
        refusal: The message of the last act that PACHA refused.
    """

    world: ModelsWorld
    detector: ModelId = dataclasses.field(init=False)
    models: dict[str, ModelId] = dataclasses.field(default_factory=dict)
    flow: str = ""
    comparison: ModelComparison | None = None
    preview: ThresholdPreview | None = None
    card: ImportedCard | None = None
    offered: list[ModelOffer] = dataclasses.field(default_factory=list)
    lost: set[FieldValueId] = dataclasses.field(default_factory=set)
    refusal: str = ""

    def __post_init__(self) -> None:
        """Put MegaDetector v6 in use, which every flow of UC-26 starts from."""
        self.world.fields.values[SPECIES].update(_VALUES)
        self.detector = self.world.detector()
        self.world.service.set_current_model(
            _ELISA, OBSERVATION_TYPE, self.detector, warning_confirmed=False
        )

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step describes."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Do the act of a When step."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check the outcome of a Then step."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Give a digest of all that the scenario may change."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        self.flow = step.flow
        for registered, pattern, method in _REGISTRY:
            match = pattern.fullmatch(step.text)
            if registered is keyword and match is not None:
                method(self, **match.groupdict())
                return
        message = f"UC-26 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # Arranging and reading

    def _species_model(self, name: str, species: tuple[str, ...] | None = None) -> ModelId:
        """Import a species model that names the given species, or those of its entry."""
        species = _SPECIES_OF[name] if species is None else species
        self.world.source.categories[name] = species
        model = self.world.import_model(
            declaration(
                name,
                kind=ModelKind.CLASSIFIER,
                detector=DetectorId(self.detector),
                job=SPECIES,
                mapping=frozenset(
                    CategoryMapping(model_category=one, mapped_value=_VALUES[one])
                    for one in species
                ),
            )
        )
        self.models[name] = model
        return model

    def _accepted_model(self, name: str, accuracy: float) -> ModelId:
        """Import a species model, accept it on an evaluation with an unseen accuracy."""
        model = self.models.get(name) or self._species_model(name)
        accept(self.world, model)
        evaluate(self.world, model, accuracy=accuracy)
        return model

    def _make_current(self, name: str, by: PersonId = _ELISA) -> None:
        self.world.service.set_current_model(by, SPECIES, self.models[name], warning_confirmed=True)

    def _at(self, hour: str, minute: str) -> None:
        """Move the trusted clock to a time of the first day."""
        instant = dt.datetime.combine(START.date(), dt.time(int(hour), int(minute)), tzinfo=dt.UTC)
        self.world.clock.advance(instant - self.world.clock.now())

    def _compare(self, *, job_of_detector: bool) -> None:
        """Open the choice of a job, which reads the comparison and posts the notice."""
        job = OBSERVATION_TYPE if job_of_detector else SPECIES
        self.comparison = self.world.service.get_model_comparison(_ELISA, job)
        self.world.service.post_choice_notice(_ELISA, job)

    def _rows(self) -> dict[ModelId, ModelRow]:
        assert self.comparison is not None
        return {row.model: row for row in self.comparison.models}

    def _preview(self, threshold: float) -> None:
        self.preview = self.world.service.get_threshold_preview(
            _ELISA, DetectorId(self.detector), threshold
        )

    def _threshold_in_use(self) -> float | None:
        """Give the threshold that the choice of the detector shows, set or default."""
        comparison = self.world.service.get_model_comparison(_ELISA, OBSERVATION_TYPE)
        (row,) = (row for row in comparison.models if row.model == self.detector)
        return row.detection_threshold

    def _threshold(self) -> float | None:
        return self.world.service.get_detection_setting(
            _ELISA, DetectorId(self.detector)
        ).detection_threshold

    def _current(self) -> ModelId:
        return self.world.service.get_current_model(_ELISA, SPECIES).current

    # The background

    @_step(Keyword.GIVEN, r"Elisa Montero is an identified expert")
    def _identified(self) -> None:
        assert self.world.holds_role(_ELISA, "Expert")

    @_step(Keyword.GIVEN, r"PACHA-Valle v4 is Accepted on evaluation 12")
    def _v4_accepted(self) -> None:
        self._accepted_model(_V4, accuracy=0.815)

    # The species model in use

    @_step(Keyword.GIVEN, r"PACHA-Valle v3 is the current species model")
    def _v3_current(self) -> None:
        self._accepted_model(_V3, accuracy=0.8)
        self._make_current(_V3)

    @_step(Keyword.GIVEN, r"PACHA-Valle v4 is the current species model")
    def _v4_current(self) -> None:
        self._make_current(_V4)

    @_step(Keyword.GIVEN, r"SpeciesNet v4 is an imported public model marked «sin probar»")
    def _untested(self) -> None:
        self._species_model(_UNTESTED)

    @_step(Keyword.GIVEN, r"on Elisa's laptop PACHA timed PACHA-Valle v3 at 32 minutes .* v4 at 47")
    def _timed(self) -> None:
        self.world.timing_log.measured[self.models[_V3]] = dt.timedelta(minutes=32)
        self.world.timing_log.measured[self.models[_V4]] = dt.timedelta(minutes=47)
        # The scenario gives no figure for SpeciesNet's minutes, which the comparison shows too.
        self.world.timing_log.measured[self.models[_UNTESTED]] = dt.timedelta(minutes=61)

    @_step(Keyword.GIVEN, r"at the unseen stations PACHA-Valle v4 names 15 fewer animals .*")
    @_step(Keyword.GIVEN, r"PACHA-Valle v4 names every species that PACHA-Valle v3 names")
    @_step(Keyword.GIVEN, r"PACHA-Valle v3 names every species that PACHA-Valle v4 names")
    def _arranged_with_the_models(self) -> None:
        """The accuracies and species of the models above already say this."""

    @_step(Keyword.WHEN, r"Elisa asks to choose the species model")
    def _chooses_species(self) -> None:
        self._compare(job_of_detector=False)

    @_step(Keyword.THEN, r"PACHA shows side by side PACHA-Valle v3 as the current model, .*")
    def _side_by_side(self) -> None:
        rows = self._rows()
        assert set(rows) == {self.models[name] for name in (_V3, _V4, _UNTESTED)}
        assert rows[self.models[_V3]].is_current
        assert rows[self.models[_V4]].state is ModelState.ACCEPTED
        assert rows[self.models[_UNTESTED]].untested

    @_step(Keyword.THEN, r"each model shows its minutes per 1,000 media and the errors .*")
    def _minutes_and_errors(self) -> None:
        rows = self._rows()
        assert [
            (rows[self.models[name]].minutes_per1000_media, rows[self.models[name]].errors)
            for name in (_V3, _V4)
        ] == [
            (dt.timedelta(minutes=32), _named_wrongly(200)),
            (dt.timedelta(minutes=47), _named_wrongly(185)),
        ]

    @_step(Keyword.THEN, r"SpeciesNet v4 shows «sin probar» in place of its errors .*")
    def _no_figures(self) -> None:
        row = self._rows()[self.models[_UNTESTED]]
        assert (row.errors, row.evaluation_measures) == (None, ())
        assert row.minutes_per1000_media == dt.timedelta(minutes=61)

    @_step(Keyword.THEN, r"PACHA names the trade-off: 15 fewer animals .*")
    def _trade_off(self) -> None:
        assert self.comparison is not None
        trade_off = self.comparison.suggestion
        assert trade_off is not None
        assert trade_off.better_model == self.models[_V4]
        assert trade_off.errors_less_per1000 == 15
        assert trade_off.extra_minutes_per1000 == dt.timedelta(minutes=15)

    @_step(Keyword.WHEN, r"Elisa selects (?P<name>PACHA-Valle v\d)")
    @_step(Keyword.WHEN, r"Elisa selects (?P<name>SpeciesNet v4) again")
    def _selects(self, name: str) -> None:
        self.lost = self.world.service.list_values_not_named(_ELISA, SPECIES, self.models[name])

    @_step(Keyword.THEN, r"PACHA lists no species that .* does not name")
    def _loses_nothing(self) -> None:
        assert self.lost == set()

    @_step(Keyword.THEN, r"PACHA lists the 2 species that PACHA-Valle v4 proposes .*")
    def _loses_two(self) -> None:
        assert self.lost == {_VALUES["puma"], _VALUES["venado"]}

    @_step(Keyword.WHEN, r"Elisa makes (?P<name>PACHA-Valle v\d) current")
    def _makes_current(self, name: str) -> None:
        # In flow E3 the window warns before it calls, so this act sends nothing (P5).
        if self.flow != "E3":
            self._make_current(name)
        if self.flow == "main":
            # A card arrives after the choice, so that the Then step can read what PACHA ran.
            self.card = self.world.import_card([2])
            self.world.runs.start_owed()

    @_step(Keyword.WHEN, r"Elisa makes (?P<name>PACHA-Valle v\d) current again")
    def _makes_current_again(self, name: str) -> None:
        self._make_current(name)

    @_step(Keyword.THEN, r"PACHA shows PACHA-Valle v4 as the current species model and .*")
    def _shows_v4(self) -> None:
        shown = self.world.service.get_current_model(_ELISA, SPECIES)
        assert (shown.current, shown.superseded) == (self.models[_V4], self.models[_V3])
        assert self.world.column(self.models[_V3], "state") == ModelState.SUPERSEDED.value

    @_step(Keyword.THEN, r"from now on PACHA runs PACHA-Valle v4 on every card .*")
    def _runs_v4(self) -> None:
        assert self.card is not None
        run = InferenceRunBody.model_validate_json(run_lines(self.world)[-1])
        assert self.card.card in run.cards
        assert self.models[_V4] in {use.model for use in run.model_uses}

    @_step(
        Keyword.THEN, r"a sequence of an old card gets the proposals .* when a computer opens it"
    )
    def _on_opening(self) -> None:
        _wait_for(self.flow, "the run that PACHA starts when a computer opens a sequence (D-833)")

    # Reverting to a superseded model

    @_step(Keyword.GIVEN, r"PACHA-Valle v3 is Superseded and still has its weights")
    def _v3_superseded(self) -> None:
        # Flow V1 has v3 name what v4 names, so v3 takes v4's species.
        model = self._species_model(_V3, _SPECIES_OF[_V4])
        self.world.set_state(model, ModelState.SUPERSEDED)

    @_step(Keyword.WHEN, r"a week later Elisa finds that PACHA-Valle v4 names tapirs wrongly .*")
    def _a_week_later(self) -> None:
        self.world.clock.advance(dt.timedelta(days=7))

    @_step(Keyword.THEN, r"PACHA shows PACHA-Valle v3 as the current species model")
    def _shows_v3(self) -> None:
        assert self._current() == self.models[_V3]

    @_step(Keyword.THEN, r"PACHA-Valle v4 becomes Superseded and keeps its weights")
    def _v4_superseded(self) -> None:
        assert self.world.column(self.models[_V4], "state") == ModelState.SUPERSEDED.value
        assert self.world.column(self.models[_V4], "weights_retired") == 0

    # The comparison model

    @_step(Keyword.GIVEN, r"Carla Solís is a coordinator who is also an expert")
    def _carla(self) -> None:
        assert self.world.holds_role(_CARLA, "Coordinator")

    @_step(Keyword.GIVEN, r"PACHA-Valle v4 is the only Accepted model other than PACHA-Valle v3")
    def _only_v4(self) -> None:
        assert set(self.models) == {_V3, _V4}

    @_step(Keyword.GIVEN, r"PACHA-Valle v4 alone proposes, .* sensitive list")
    def _alone_proposes(self) -> None:
        """A proposal is Annotation's record, which the step that needs it waits for."""

    @_step(Keyword.WHEN, r"Carla asks to set the comparison model of the species model")
    def _carla_asks(self) -> None:
        self.offered = self.world.service.list_comparison_candidates(_CARLA)

    @_step(Keyword.THEN, r"PACHA offers PACHA-Valle v4")
    def _offers_v4(self) -> None:
        assert [offer.model for offer in self.offered] == [self.models[_V4]]

    @_step(Keyword.WHEN, r"Carla sets PACHA-Valle v4 as the comparison model")
    def _carla_sets(self) -> None:
        self.world.service.set_comparison_model(_CARLA, self.models[_V4])

    @_step(Keyword.THEN, r"PACHA shows PACHA-Valle v4 as the comparison model beside .*v3")
    def _shows_comparison(self) -> None:
        setting = self.world.service.get_comparison_setting(_CARLA)
        assert (setting.current_species_model, setting.comparison_model) == (
            self.models[_V3],
            self.models[_V4],
        )

    @_step(Keyword.THEN, r"PACHA runs PACHA-Valle v4 beside PACHA-Valle v3 on the sequences .*")
    def _runs_comparison(self) -> None:
        _wait_for(
            self.flow,
            "the run of the comparison model over the sequences not yet complete, and the "
            "proposals that Annotation keeps (D-306)",
        )

    # The detector's threshold

    @_step(Keyword.GIVEN, r"MegaDetector v6 \(MDV6-mit-yolov9-c\) is the current detector .*")
    @_step(Keyword.GIVEN, r"MegaDetector v6 is the current detector at 0\.2")
    def _default_threshold(self) -> None:
        assert self._threshold_in_use() == 0.2

    @_step(Keyword.GIVEN, r"at 0\.2 the organisation's benchmark found .*")
    @_step(Keyword.GIVEN, r"each stored detector result keeps every box down to .* 0\.05")
    def _background_fact(self) -> None:
        """The fact explains the scenario and changes nothing that PACHA reads."""

    @_step(Keyword.GIVEN, r"of the sequences nobody has answered, 52 show «nothing found» .*")
    def _fifty_two(self) -> None:
        # Two of the 52 are the sequences at EST16 and EST05 of the next two steps.
        self.world.detector_results.open_with_scores(self.detector, *[0.17] * 50)

    @_step(Keyword.GIVEN, r"a sequence nobody has answered at EST16 holds a box of score 0\.17")
    def _at_est16(self) -> None:
        self.world.detector_results.open_with_scores(self.detector, 0.17)

    @_step(Keyword.GIVEN, r"one of the 52 sequences, at EST05, holds a person box .*")
    def _at_est05(self) -> None:
        self.world.detector_results.open_with_scores(self.detector, 0.16)

    @_step(Keyword.GIVEN, r"the annotator Paula Ortiz answered a sequence .* at 0\.2")
    def _answered(self) -> None:
        # Her sequence holds a box that 0.15 would show, and the preview leaves it out.
        (sequence,) = self.world.detector_results.open_with_scores(self.detector, 0.17)
        self.world.detector_results.open_sequences.remove(sequence)

    @_step(Keyword.WHEN, r"Elisa opens the choice of the detector, selects .* and types 0\.15")
    def _types_015_at_once(self) -> None:
        self._preview(0.15)

    @_step(Keyword.THEN, r"PACHA shows at once, from the stored results .* 52 sequences .*")
    def _fifty_two_move(self) -> None:
        assert self.preview is not None
        assert self.preview.moving_to_detection == 52
        assert self.preview.sequences_with_stored_result == 52
        assert not self.world.worker.submitted

    @_step(Keyword.THEN, r"none would move the other way")
    def _none_back(self) -> None:
        assert self.preview is not None
        assert self.preview.moving_to_nothing_found == 0

    @_step(Keyword.WHEN, r"Elisa confirms 0\.15")
    def _confirms_015(self) -> None:
        if self.flow == "V3":
            day = dt.datetime(2030, 11, 3, 10, 0, tzinfo=dt.UTC)
            self.world.clock.advance(day - self.world.clock.now())
        try:
            self.world.service.set_detection_threshold(_ELISA, DetectorId(self.detector), 0.15)
        except DetectionThresholdChanged as refused:
            self.refusal = str(refused)

    @_step(Keyword.THEN, r"PACHA records 0\.15 as the threshold of MegaDetector v6, with .*")
    def _records_with_name(self) -> None:
        setting = self.world.service.get_detection_setting(_ELISA, DetectorId(self.detector))
        assert (setting.detection_threshold, setting.set_by) == (0.15, _ELISA)
        assert (setting.set_at.day, setting.set_at.month) == (3, 11)

    @_step(Keyword.THEN, r"the annotator Iván, opening the sequence at EST16, sees the box .*")
    def _sees_box(self) -> None:
        _wait_for(
            self.flow,
            "the boxes of a stored result that Annotation shows on opening a sequence (D-965)",
        )

    # Flow E1: a model that may not be used

    @_step(Keyword.GIVEN, r"PACHA-Valle v4b is Registered, was never evaluated .*")
    def _registered(self) -> None:
        self.world.source.categories["PACHA-Valle v4b"] = ("tapir",)
        model = self.world.classifier(self.detector, name="PACHA-Valle v4b")
        self.models["PACHA-Valle v4b"] = model
        with self.world.own.transaction() as connection:
            connection.execute("UPDATE model SET imported_public = 0 WHERE id = ?", (str(model),))

    @_step(Keyword.WHEN, r"the expert Nora tries to make PACHA-Valle v4b current")
    def _tries_v4b(self) -> None:
        with pytest.raises(ModelNotUsable) as refused:
            self._make_current("PACHA-Valle v4b", by=_NORA)
        self.refusal = str(refused.value)

    @_step(Keyword.THEN, r"PACHA says that PACHA-Valle v4b is Registered")
    def _says_registered(self) -> None:
        notice = self.world.service.get_model_state_notice(_NORA, self.models["PACHA-Valle v4b"])
        assert notice.state is ModelState.REGISTERED
        assert "Registered" in self.refusal

    @_step(Keyword.THEN, r"PACHA says that only an imported public model may become current .*")
    def _says_public_only(self) -> None:
        notice = self.world.service.get_model_state_notice(_NORA, self.models["PACHA-Valle v4b"])
        assert not notice.imported_public

    @_step(Keyword.THEN, r"PACHA-Valle v4 stays the current species model")
    def _v4_stays(self) -> None:
        assert self._current() == self.models[_V4]

    @_step(Keyword.THEN, r"the use case fails")
    def _fails(self) -> None:
        assert self._current() != self.models["PACHA-Valle v4b"]

    # Flow E2: the current model changed meanwhile

    @_step(Keyword.GIVEN, r"Elisa reads the comparison, which lists 1 species .*")
    def _reads_comparison(self) -> None:
        self._compare(job_of_detector=False)
        lost = self.world.service.list_values_not_named(_ELISA, SPECIES, self.models[_UNTESTED])
        assert lost == {_VALUES["puma"]}

    @_step(Keyword.WHEN, r"the expert Nora makes PACHA-Valle v4 current on her own laptop at .*")
    def _nora_makes_v4(self) -> None:
        self._at("10", "12")
        self._make_current(_V4, by=_NORA)

    @_step(Keyword.WHEN, r"Elisa asks to make SpeciesNet v4 current")
    def _asks_untested(self) -> None:
        with pytest.raises(CurrentModelChanged):
            self._make_current(_UNTESTED)

    @_step(Keyword.THEN, r"PACHA shows that PACHA-Valle v4 is now current, set by Nora .*")
    def _shows_noras(self) -> None:
        shown = self.world.service.get_current_model(_ELISA, SPECIES)
        assert (shown.current, shown.set_by) == (self.models[_V4], _NORA)
        assert (shown.set_at.hour, shown.set_at.minute) == (10, 12)

    @_step(Keyword.THEN, r"PACHA shows the comparison again")
    def _comparison_again(self) -> None:
        comparison = self.world.service.get_model_comparison(_ELISA, SPECIES)
        assert [row.model for row in comparison.models if row.is_current] == [self.models[_V4]]

    @_step(Keyword.THEN, r"until Elisa chooses again, PACHA-Valle v4 stays .*")
    def _nothing_changed(self) -> None:
        assert self._current() == self.models[_V4]
        assert self.world.column(self.models[_UNTESTED], "state") != ModelState.CURRENT.value

    # Flow E3: a retired value

    @_step(Keyword.GIVEN, r"the organisation retired the value «Zorro» .*")
    def _retired(self) -> None:
        self.world.fields.retired.add(_VALUES["zorro"])

    @_step(Keyword.GIVEN, r"PACHA-Valle v4 still proposes «Zorro»")
    def _proposes_zorro(self) -> None:
        assert "zorro" in _SPECIES_OF[_V4]

    @_step(Keyword.THEN, r"PACHA warns that its proposals of «Zorro» will show as retired")
    def _warns(self) -> None:
        retired = self.world.service.list_retired_values_proposed(_ELISA, self.models[_V4])
        assert retired == {_VALUES["zorro"]}

    @_step(Keyword.WHEN, r"Elisa declines")
    def _declines(self) -> None:
        """The window sends nothing when the expert declines."""

    @_step(Keyword.THEN, r"PACHA-Valle v3 stays the current species model, .*")
    def _v3_stays(self) -> None:
        assert self._current() == self.models[_V3]

    @_step(Keyword.WHEN, r"Elisa makes PACHA-Valle v4 current again and confirms")
    def _confirms_v4(self) -> None:
        self._make_current(_V4)

    # Flow E4: timings

    @_step(Keyword.GIVEN, r"Elisa uses a laptop the organisation gave her this week")
    def _new_laptop(self) -> None:
        assert not self.world.timing_log.measured
        # The organisation's photos, over which every timing runs (UC-26 E4).
        self.world.import_card([2])

    @_step(Keyword.THEN, r"PACHA shows PACHA-Valle v3, .* marked not timed on this computer")
    def _not_timed(self) -> None:
        assert {
            name: self._rows()[self.models[name]].minutes_per1000_media
            for name in (_V3, _V4, _UNTESTED)
        } == dict.fromkeys((_V3, _V4, _UNTESTED))

    @_step(Keyword.THEN, r"PACHA says that timing them .* takes about 9 minutes")
    def _about_nine(self) -> None:
        total = sum((row.minutes_to_time for row in self._rows().values()), dt.timedelta())
        assert round(total / dt.timedelta(minutes=1)) == 9

    @_step(Keyword.WHEN, r"Elisa asks PACHA to time them")
    def _times_them(self) -> None:
        minutes = {self.models[_V3]: 32.0, self.models[_V4]: 47.0, self.models[_UNTESTED]: 61.0}
        worker = self.world.worker

        def measure_each() -> None:
            subject = ModelId(uuid.UUID(worker.measured[-1].subject))
            worker.minutes_per_1000_media = minutes[subject]

        worker.during_measure = measure_each
        self.world.service.time_models(_ELISA, set(minutes))

    @_step(Keyword.THEN, r"the comparison reads 32, 47 and 61 minutes per 1,000 media")
    def _reads_minutes(self) -> None:
        names = (_V3, _V4, _UNTESTED)
        timings = self.world.service.list_model_timings(
            _ELISA, {self.models[name] for name in names}
        )
        assert {timing.model: timing.minutes_per1000_media for timing in timings} == {
            self.models[name]: dt.timedelta(minutes=minutes)
            for name, minutes in zip(names, (32, 47, 61), strict=True)
        }

    # Flow E6: a change made meanwhile

    @_step(Keyword.GIVEN, r"the expert Nora has had the choice of the detector open since 9:45")
    def _nora_opens(self) -> None:
        self._at("9", "45")
        self.world.service.post_choice_notice(_NORA, OBSERVATION_TYPE)
        # 21 of the 52 sequences move from 0.18 to 0.15, and 31 already show a detection there.
        self.world.detector_results.open_with_scores(self.detector, *[0.16] * 21, *[0.19] * 31)

    @_step(Keyword.WHEN, r"Elisa opens the choice of the detector at 9:50")
    def _opens_detector(self) -> None:
        self._at("9", "50")
        self._compare(job_of_detector=True)

    @_step(Keyword.THEN, r"PACHA tells her that Nora has the same choice open since 9:45")
    def _tells_nora(self) -> None:
        assert self.comparison is not None
        other = self.comparison.other_chooser
        assert other is not None
        assert (other.expert, other.since.hour, other.since.minute) == (_NORA, 9, 45)

    @_step(Keyword.WHEN, r"Elisa selects MegaDetector v6, at 0\.2, and types 0\.15")
    def _types_015(self) -> None:
        self._preview(0.15)

    @_step(Keyword.THEN, r"the preview shows 52 sequences moving to a detection")
    def _shows_52(self) -> None:
        assert self.preview is not None
        assert self.preview.moving_to_detection == 52

    @_step(Keyword.WHEN, r"Nora records 0\.18 on her own laptop at 9:58")
    def _nora_records(self) -> None:
        self._at("9", "58")
        self.world.service.set_detection_threshold(_NORA, DetectorId(self.detector), 0.18)

    @_step(Keyword.THEN, r"PACHA shows that Nora set 0\.18 at 9:58")
    def _shows_018(self) -> None:
        setting = self.world.service.get_detection_setting(_ELISA, DetectorId(self.detector))
        assert self.refusal
        assert (setting.detection_threshold, setting.set_by) == (0.18, _NORA)
        assert (setting.set_at.hour, setting.set_at.minute) == (9, 58)

    @_step(Keyword.THEN, r"PACHA shows the preview again from 0\.18")
    def _previews_again(self) -> None:
        self._preview(0.15)

    @_step(Keyword.THEN, r"the preview shows that 21 sequences .*")
    def _shows_21(self) -> None:
        assert self.preview is not None
        assert (self.preview.moving_to_detection, self.preview.moving_to_nothing_found) == (21, 0)

    @_step(Keyword.THEN, r"the threshold of MegaDetector v6 stays 0\.18 until Elisa confirms again")
    def _stays_018(self) -> None:
        assert self._threshold() == 0.18

    @_step(Keyword.WHEN, r"Elisa confirms 0\.15 again")
    def _confirms_again(self) -> None:
        self.world.service.set_detection_threshold(_ELISA, DetectorId(self.detector), 0.15)

    @_step(Keyword.THEN, r"PACHA records 0\.15 as the threshold of MegaDetector v6")
    def _records_015(self) -> None:
        assert self._threshold() == 0.15

    @_step(Keyword.GIVEN, r"PACHA-Valle v3 is the current species model, with no comparison .*")
    def _v3_alone(self) -> None:
        self._v3_current()

    @_step(Keyword.GIVEN, r"PACHA-Valle v5 is Accepted on evaluation 17")
    def _v5_accepted(self) -> None:
        self._accepted_model(_V5, accuracy=0.82)

    @_step(Keyword.WHEN, r"Elisa asks to set the comparison model of the species model")
    def _elisa_asks(self) -> None:
        self.offered = self.world.service.list_comparison_candidates(_ELISA)

    @_step(Keyword.THEN, r"PACHA offers PACHA-Valle v4 and PACHA-Valle v5")
    def _offers_two(self) -> None:
        assert {offer.model for offer in self.offered} == {self.models[_V4], self.models[_V5]}

    @_step(Keyword.WHEN, r"Nora sets PACHA-Valle v5 as the comparison model .* at 10:20, .*")
    def _nora_sets(self) -> None:
        self._at("10", "20")
        self.world.service.set_comparison_model(_NORA, self.models[_V5])

    @_step(Keyword.WHEN, r"Elisa sets PACHA-Valle v4 as the comparison model")
    def _elisa_sets(self) -> None:
        with pytest.raises(ComparisonSettingChanged):
            self.world.service.set_comparison_model(_ELISA, self.models[_V4])

    @_step(Keyword.THEN, r"PACHA shows that Nora set PACHA-Valle v5 as the comparison .*10:20")
    def _shows_noras_comparison(self) -> None:
        setting = self.world.service.get_comparison_setting(_ELISA)
        assert (setting.comparison_model, setting.set_by) == (self.models[_V5], _NORA)
        assert (setting.set_at.hour, setting.set_at.minute) == (10, 20)

    @_step(Keyword.THEN, r"PACHA offers again PACHA-Valle v4 and PACHA-Valle v5, .*")
    def _offers_again(self) -> None:
        offered = self.world.service.list_comparison_candidates(_ELISA)
        assert {offer.model for offer in offered} == {self.models[_V4], self.models[_V5]}

    @_step(Keyword.THEN, r"PACHA-Valle v5 stays the comparison model until Elisa chooses again")
    def _v5_stays(self) -> None:
        setting = self.world.service.get_comparison_setting(_ELISA)
        assert setting.comparison_model == self.models[_V5]

    @_step(Keyword.WHEN, r"Elisa sets PACHA-Valle v4 as the comparison model again")
    def _elisa_sets_again(self) -> None:
        self.world.service.set_comparison_model(_ELISA, self.models[_V4])

    @_step(Keyword.THEN, r"PACHA shows .*v4 as the comparison model beside .*in place of .*v5")
    def _replaced(self) -> None:
        setting = self.world.service.get_comparison_setting(_ELISA)
        assert (setting.current_species_model, setting.comparison_model) == (
            self.models[_V3],
            self.models[_V4],
        )

    # Flow E7: a threshold out of range

    @_step(Keyword.WHEN, r"Elisa selects MegaDetector v6 and types (?P<typed>0\.02)")
    @_step(Keyword.WHEN, r"Elisa types (?P<typed>1\.5|0\.15)")
    def _types(self, typed: str) -> None:
        try:
            self._preview(float(typed))
        except ThresholdOutOfRange as refused:
            self.refusal = str(refused)

    @_step(Keyword.THEN, r"PACHA refuses 0\.02 and says that the stored results keep .*")
    def _refuses_low(self) -> None:
        assert self.refusal == (
            "the stored results keep boxes only down to 0.05, so a lower threshold could be "
            "neither previewed nor shown"
        )

    @_step(Keyword.THEN, r"PACHA refuses 1\.5 as above 1")
    def _refuses_high(self) -> None:
        assert self.refusal == "a threshold lies from 0.05 to 1"

    @_step(Keyword.THEN, r"PACHA shows the preview for 0\.15")
    def _shows_preview(self) -> None:
        assert self.preview is not None
        assert self.preview.detection_threshold == 0.15

    @_step(Keyword.THEN, r"the threshold of MegaDetector v6 stays 0\.2 until Elisa confirms")
    def _stays_02(self) -> None:
        assert self._threshold_in_use() == 0.2


@contextlib.contextmanager
def open_world(folder: Path) -> Iterator[World]:
    """Open the world of one scenario in a folder of its own."""
    with ModelsWorld.open(folder, accepting=True) as world:
        yield World(world)
