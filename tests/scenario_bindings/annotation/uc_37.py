"""The scenario binding of UC-37, Configure the consensus rule.

Flows V1, E1, E2, E4 and E5 run through the queries of the rule page and the command that signs a
version.
Each other flow reports pending with the work it waits for, in the table _WAITING; the coder of
that work replaces its entry with the flow's steps.

The world founds an organisation in a file of its own, so version 1 of the rule is in force, and
lands each signed version as the cloud store would (tests/support/rule_contract.py). Answered
fields and held batches come from tests/support/rule_fields.py. The stations of flow E5 stand in
the Field register's own file beside Annotation's (tests/support/register_beside.py). What PACHA
says in E5 is text of the rule page, so each step checks the fact that the text states.
"""

import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.errors import RuleChangedMeanwhile, SensitiveSpeciesStaysSensitive
from pacha.field_register.tables import StationRow
from pacha.publication.places import rounded
from pacha.shared_kernel.dtos import (
    FeasibilityWarning,
    NumberFieldLimits,
    Position,
    RangeViolation,
    RuleParameters,
    RulePreview,
    SpeciesThreat,
    StationPositionChange,
)
from pacha.shared_kernel.enumerations import FeasibilityKind, FinalityCase, Role, ThreatCategory
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationFieldId,
    PersonId,
    RuleVersionNumber,
    SpeciesId,
)
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.register_beside import RegisterBeside
from tests.support.rule_contract import RuleScene, bare_parameters
from tests.support.rule_fields import AnsweredFields
from tests.support.take import Scene

_WAITING: Final = {
    "main": "the boxes that a change makes appear, which the effect's boxes_changing leaves"
    " empty until a task builds the box vote, and a list in the effect of the fields that go to"
    " the experts with their reason, which RuleEffect lacks",
    "V2": "the coordinators' notice of the proposal, the authors' notice of the reopened fields,"
    " and the reason «Especie sensible» in the effect, which FieldEffect lacks",
    "V3": "the coordinators' notice of a proposal, which the Desktop shell's notices give",
    "E3": "two computers of one coordinator in one exchange world, and the shell's notice",
}
"""Each flow that does not run yet, with the work it waits for."""

_ILSE_SIGNS_AT: Final = dt.time(9, 12)
"""The time at which Ilse confirms version 8 in flow E2."""


@dataclass
class RuleWorld:  # pylint: disable=too-many-instance-attributes  # One field per part that a flow sets.
    """A founded organisation whose coordinators set the rule.

    Attributes:
        beside: The Field register beside Annotation, which holds the stations of flow E5.
        scene: The founded organisation, whose founder is Greta.
        entered: The values Greta has entered and not signed.
        refused: The refusal of Greta's last confirmation, if one was refused.
        others: The values another coordinator sets in a version that has not reached Greta.
        names: Each person of the scenario by her name.
        held: The codes of the batches that the scenario's annotators hold.
        before: The digest of the state before Greta's last change was previewed.
        bear: The Andean bear of flow E5, once the species table lists it.
    """

    beside: RegisterBeside
    scene: RuleScene
    entered: RuleParameters = field(default_factory=bare_parameters)
    refused: Exception | None = None
    others: dict[str, object] = field(default_factory=dict)
    names: dict[str, PersonId] = field(default_factory=dict)
    held: list[str] = field(default_factory=list)
    before: bytes = b""
    bear: SpeciesThreat | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a founded organisation in a folder of the scenario's own.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with RegisterBeside.open(folder) as beside:
            scene = beside.rule
            scene.world.people.names[scene.coordinator] = "Greta"
            yield cls(beside, scene, names={"Greta": scene.coordinator})

    def given(self, step: Step) -> None:  # noqa: C901, PLR0912  # pylint: disable=too-many-branches  # One branch per Given step of the flows.
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        self._runs(step)
        text = step.text
        if text in self._bear_acts():
            self._bear_acts()[text]()
            return
        if text == "the target confidence 0.95 is in force":
            return
        if version := re.fullmatch(r"version (\d+) of the consensus rule is in force(.*)", text):
            for replaces in range(1, int(version[1])):
                self._land(replaces, self.scene.coordinator, {})
            if version[2] == " with a minimum of 3 agreeing people":
                self._seven_final_fields()
        elif text == "the organisation has four active annotators, Nadia, Iker, Wilma and Oskar V.":
            self._four_annotators_and_37_waiting_fields()
        elif text.startswith("in the rainy season, Greta is the only active expert"):
            self._greta_expert_and_12_sensitive_fields()
        elif match := re.fullmatch(
            r"Greta, a coordinator, looks at the effect of lowering"
            r" the minimum of agreeing people to (\d+)",
            text,
        ):
            self.entered = self.entered.model_copy(
                update={"minimum_agreeing_people": int(match[1])}
            )
            self.scene.world.service.get_rule_preview(self.scene.coordinator, self.entered)
        elif text.startswith("Ilse, the organisation's second coordinator, confirms version 8"):
            ilse = PersonId(uuid.uuid4())
            self.scene.world.people.give(ilse, Role.COORDINATOR)
            self.scene.world.people.names[ilse] = "Ilse"
            self.names["Ilse"] = ilse
        elif "after six annotators' answers instead of five" in text:
            self.others["answers_before_experts"] = 6
        elif text == "version 8 raises the audit share of blanks to 15%":
            self.others["blank_audit_share"] = 0.15
        elif text == "version 8 reaches Greta's computer":
            now = self.scene.world.clock.now()
            moment = dt.datetime.combine(now.date(), _ILSE_SIGNS_AT, tzinfo=now.tzinfo)
            self.scene.world.clock.advance(moment + dt.timedelta(days=1) - now)
            self._land(7, self.names["Ilse"], self.others)
        else:
            self._unknown(step)

    def when(self, step: Step) -> None:  # noqa: C901, PLR0912  # pylint: disable=too-many-branches  # One branch per When step of the flows.
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self._runs(step)
        text = step.text
        service = self.scene.world.service
        if text in self._bear_acts():
            self._bear_acts()[text]()
        elif raised := re.fullmatch(
            r"Greta, a coordinator, raises the minimum of agreeing people (?:from 3 )?to (\d+)",
            text,
        ):
            in_force = service.get_consensus_rule(self.scene.coordinator).parameters
            self.entered = in_force.model_copy(update={"minimum_agreeing_people": int(raised[1])})
            # She sees the effect and the warning as she types (UC-37 main.2, E4.1).
            self.before = self.snapshot()
            service.get_rule_preview(self.scene.coordinator, self.entered)
            service.get_rule_feasibility_warning(self.scene.coordinator, self.entered)
        elif text == "Greta sets the minimum back to 3":
            self._enter(minimum_agreeing_people=3)
        elif beside := re.fullmatch(
            r"Greta sets the annotators beside one expert (?:back )?to (\d+)", text
        ):
            self._enter(annotators_beside_one_expert=int(beside[1]))
        elif text == "Greta keeps the rule in force":
            return
        elif text.startswith("Greta, a coordinator, types 1.2"):
            self._enter(ordinary_target=1.2, minimum_agreeing_people=0, detector_blank_weight=2.0)
        elif text == "Greta types 0.95, 3 and 1.39":
            self._enter(ordinary_target=0.95, minimum_agreeing_people=3, detector_blank_weight=1.39)
        elif text == "Greta lowers the target to 0.94 and leaves the cap at 1.39":
            self._enter(ordinary_target=0.94)
        elif text == "Greta sets the target back to 0.95":
            self._enter(ordinary_target=0.95)
        elif (
            match := re.fullmatch(
                r"Greta gives «Altura del nido», a number field, the range (\d+) to (\d+) m"
                r" and a tolerance of (\d+) m",
                text,
            )
        ) or (
            match := re.fullmatch(
                r"Greta types the range (\d+) to (\d+) m and the tolerance (\d+) m", text
            )
        ):
            self._nest_height(*(float(each) for each in match.groups()))
        elif text in {"Greta confirms", "Greta confirms again"}:
            # She confirms over the version she read: version 7 at first, then the version in
            # force that PACHA showed her (UC-37 E2.1).
            version_in_force = service.get_consensus_rule(self.scene.coordinator)
            replaces = 7 if text == "Greta confirms" else version_in_force.version
            try:
                self._land(replaces, self.scene.coordinator, self._entered_changes())
            except RuleChangedMeanwhile as refusal:
                self.refused = refusal
        else:
            self._unknown(step)

    def then(self, step: Step) -> bool:  # noqa: C901, PLR0911, PLR0912  # pylint: disable=too-many-return-statements,too-many-branches  # One branch per Then step of the flows.
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when the step holds.
        """
        self._runs(step)
        text = step.text
        coordinator = self.scene.coordinator
        service = self.scene.world.service
        if step.flow == "E5":
            return self._bear_stays(step)
        if text.startswith("PACHA says that the target must lie between"):
            return self._violation("ordinary_target") == "0.51 to 0.995"
        if text.startswith("PACHA says that the minimum must lie between"):
            return self._violation("minimum_agreeing_people") == "1 to 10"
        if text.startswith("PACHA says that the detector's cap must lie between 0 and 1.47"):
            return self._violation("detector_blank_weight") == "0 to 1.472219"
        if text.startswith("PACHA marks the three values"):
            violations = service.list_range_violations(coordinator, self.entered)
            return len(violations) == 3 and self.entered.annotator_starting_reliability == 0.8
        if text.startswith("PACHA offers no cap for the species program"):
            listed = {each.parameter for each in service.list_rule_parameters(coordinator)}
            return not any("program" in name or "model" in name for name in listed)
        if text == "PACHA names both the target and the cap":
            cap = self._violations()["detector_blank_weight"]
            return cap.dependent_on == "ordinary_target"
        if text.startswith("PACHA says that at 0.94, 2.75 points"):
            return self._violation("detector_blank_weight") == "0 to 1.375767"
        if text.startswith("PACHA keeps both values"):
            return (self.entered.ordinary_target, self.entered.detector_blank_weight) == (
                0.94,
                1.39,
            )
        if text == "PACHA says that the lower end must lie below the upper end":
            return any(name.endswith(".range_low") for name in self._violations())
        if text == "PACHA says that the tolerance must lie between 0 and the range's width":
            return any(name.endswith(".tolerance") for name in self._violations())
        if text.startswith("PACHA shows that seven fields, each with three people agreeing"):
            leaving = self._previewed().effect.leaving_final
            return len(leaving) == 7 and {each.sureness for each in leaving} == {0.9846}
        if text == "PACHA names the two held batches whose sequences would need more people":
            needing = self._previewed().effect.batches_needing_more
            return sorted((each.batch, each.people_difference) for each in needing) == sorted(
                (code, 1) for code in self.held
            )
        if text == "version 7 stays in force":
            return service.get_consensus_rule(coordinator).version == 7
        if text == "nothing changes":
            return self.snapshot() == self.before
        if text.startswith("PACHA warns, without blocking, that annotators alone"):
            return self._warning().kind is FeasibilityKind.ANNOTATORS_CANNOT_FINISH_FIELDS
        if text == "PACHA says that 37 fields would wait for an expert":
            return self._warning().fields_waiting_for_expert == 37
        if text.startswith("PACHA warns, without blocking, that no species field of a sensitive"):
            (with_expert,) = (
                each.combinations
                for each in service.get_rule_preview(coordinator, self.entered).requirements
                if each.case is FinalityCase.SENSITIVE_SPECIES_SPECIES_WITH_EXPERT
            )
            return self._warning().kind is FeasibilityKind.SENSITIVE_SPECIES_CANNOT_FINISH and [
                (mix.annotators, mix.experts) for mix in with_expert
            ] == [(5, 1), (0, 2)]
        if text.startswith("PACHA says that 12 fields would wait on the coordinators' list"):
            return self._warning().fields_waiting_on_coordinators_list == 12
        if text.startswith("the rule in force does not change"):
            return service.get_consensus_rule(coordinator).version == 1
        if text == "PACHA shows version 8, set by Ilse at 09:12":
            shown = service.get_consensus_rule(coordinator)
            return (
                isinstance(self.refused, RuleChangedMeanwhile)
                and (shown.version, shown.signed_by) == (8, "Ilse")
                and shown.signed_at.time().replace(second=0, microsecond=0) == _ILSE_SIGNS_AT
            )
        if text == "Greta's minimum of 2 stays entered over version 8":
            return self.entered.minimum_agreeing_people == 2
        if text.startswith("the minimum of 2 passes its range check"):
            over = self._over_version_in_force()
            return not service.list_range_violations(coordinator, over)
        if text == "PACHA shows Greta the effect of her values over version 8":
            over = self._over_version_in_force()
            preview = service.get_rule_preview(coordinator, over)
            return preview.requirements[0].combinations[0].annotators == 3
        if text == "version 9 is in force and holds both changes":
            shown = service.get_consensus_rule(coordinator)
            held = shown.parameters
            return (shown.version, held.minimum_agreeing_people) == (9, 2) and (
                held.answers_before_experts,
                held.blank_audit_share,
            ) == (6, 0.15)
        return self._unknown(step)

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return self.scene.digest()

    def _runs(self, step: Step) -> None:
        if step.flow in _WAITING:
            pytest.skip(f"{PENDING} UC-37 {step.flow} waits for {_WAITING[step.flow]}")

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-37 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def _land(self, replaces: int, coordinator: PersonId, changes: dict[str, object]) -> None:
        # A version that another coordinator signs reaches this computer as its arrived record.
        in_force = self.scene.world.service.get_consensus_rule(self.scene.coordinator)
        parameters = in_force.parameters.model_copy(update=changes)
        self.scene.world.service.update_consensus_rule(
            coordinator, RuleVersionNumber(replaces), parameters
        )
        self.scene.world.arrive(self.scene.written())

    def _fields(self) -> AnsweredFields:
        return AnsweredFields(self.scene, Scene(self.scene.world))

    def _seven_final_fields(self) -> None:
        # Three annotators hold two batches and answer four sequences of one and three of the
        # other, which leaves each of them work in both batches (UC-37 V1).
        fields = self._fields()
        holders = fields.annotators(3)
        for sequences, answered in ((5, 4), (4, 3)):
            batch = fields.held_batch(sequences, holders)
            self.held.append(batch.code)
            for sequence in batch.offer.sequences[:answered]:
                fields.answered(holders, sequence=sequence, batch=batch)

    def _four_annotators_and_37_waiting_fields(self) -> None:
        # One annotator answered each of 37 fields with a species that no version marks
        # sensitive, so no field is Final and none joins the coordinators' list.
        fields = self._fields()
        people = fields.annotators(4)
        for name, person in zip(("Nadia", "Iker", "Wilma", "Oskar V."), people, strict=True):
            self.names[name] = person
        other = SpeciesId(uuid.uuid4())
        self.scene.add_species(other, "Dasyprocta inventa")
        for _ in range(37):
            fields.answered(people[:1], value=FieldValueId(other))

    def _greta_expert_and_12_sensitive_fields(self) -> None:
        # Two annotators agree on the scene's species in each of 12 fields, and the values Greta
        # sets keep that species sensitive, so each field waits for experts (D-790).
        self.scene.world.people.give(self.scene.coordinator, Role.COORDINATOR, Role.EXPERT)
        fields = self._fields()
        for _ in range(12):
            fields.answered((self.names["Nadia"], self.names["Iker"]))
        self._enter(sensitive_species=self.entered.sensitive_species | {self.scene.species})

    def _bear_acts(self) -> dict[str, Callable[[], None]]:
        """Give the act of each Given and When step of flow E5."""
        return {
            "the species table lists the Andean bear as vulnerable on the IUCN list": (
                self._listed_bear
            ),
            "the Andean bear is a sensitive species": self._sensitive_bear_at_two_stations,
            "Greta, a coordinator, tries to remove the Andean bear from the sensitive species": (
                self._remove_the_bear
            ),
        }

    def _listed_bear(self) -> None:
        species, record = self.scene.species_value("Tremarctos inventus")
        self.scene.world.arrive(record)
        self.bear = SpeciesThreat(
            species=species, iucn=ThreatCategory.VULNERABLE, national=None, sensitive=True
        )

    def _sensitive_bear_at_two_stations(self) -> None:
        # Version 2 marks the bear, which an answer then names at CAM06. The answer at CAM30 names a
        # species without a mark, as an answer about the bear would if the bear lost its own.
        bear = self._bear()
        self._land(
            1,
            self.scene.coordinator,
            {"threat_categories": (bear,), "sensitive_species": frozenset({bear.species})},
        )
        self.beside.carry()
        for code, species in (("CAM06", bear.species), ("CAM30", self.scene.species)):
            self.beside.station(code)
            self.beside.answer(code, species)
        self.beside.carry()

    def _remove_the_bear(self) -> None:
        service = self.scene.world.service
        in_force = service.get_consensus_rule(self.scene.coordinator)
        without = in_force.parameters.model_copy(update={"sensitive_species": frozenset()})
        try:
            service.update_consensus_rule(self.scene.coordinator, in_force.version, without)
        except SensitiveSpeciesStaysSensitive as refusal:
            self.refused = refusal

    def _bear_stays(self, step: Step) -> bool:
        # Each sentence of the rule page is checked as the fact that it states (texts.ts, «stays»).
        bear = self._bear()
        coordinator = self.scene.coordinator
        service, stations = self.scene.world.service, self.scene.world.stations
        in_force = service.get_consensus_rule(coordinator)
        exact = [row.position for row in self.beside.register.rows(StationRow)]
        exported = {rounded(Position.model_validate_json(each)) for each in exact if each}
        facts = {
            "PACHA keeps the Andean bear sensitive and says why": (
                isinstance(self.refused, SensitiveSpeciesStaysSensitive)
                and service.get_species_threat(coordinator, bear.species) == bear
            ),
            "PACHA says that the bear's stations already protected stay protected": (
                stations.positions_under(bear.species)
                == [StationPositionChange(station="CAM06", from_km=11, to_km=11)]
            ),
            "PACHA says that a station where the bear is answered or guessed from now on would be"
            " shown inside PACHA at about 1 km instead of about 11 km to members other than"
            " coordinators": (
                stations.positions_under(self.scene.species)
                == [StationPositionChange(station="CAM30", from_km=1, to_km=11)]
            ),
            # No act shows a hidden place again, so the bear's station is still the protected one.
            "PACHA says that a position that has leaked cannot be recalled": (
                set(self.beside.protected()) == {"CAM06"}
            ),
            "every file that leaves PACHA shows every station at about 11 km": (
                len(exact) == 2 and exported == {Position(latitude=-0.7, longitude=-78.3)}
            ),
            "the sensitive species do not change": (
                (in_force.version, in_force.parameters.sensitive_species)
                == (2, frozenset({bear.species}))
            ),
        }
        return facts[step.text] if step.text in facts else self._unknown(step)

    def _bear(self) -> SpeciesThreat:
        assert self.bear is not None, "the species table lists no bear yet"
        return self.bear

    def _previewed(self) -> RulePreview:
        return self.scene.world.service.get_rule_preview(self.scene.coordinator, self.entered)

    def _warning(self) -> FeasibilityWarning:
        warning = self.scene.world.service.get_rule_feasibility_warning(
            self.scene.coordinator, self.entered
        )
        assert warning is not None, "PACHA gave no warning"
        return warning

    def _enter(self, **values: object) -> None:
        self.entered = self.entered.model_copy(update=values)

    def _nest_height(self, low: float, high: float, tolerance: float) -> None:
        limits = NumberFieldLimits(
            field=ObservationFieldId(uuid.UUID(int=37)),
            range_low=low,
            range_high=high,
            tolerance=tolerance,
        )
        self._enter(number_field_limits=(limits,))

    def _entered_changes(self) -> dict[str, object]:
        # Greta's entered values change the version in force only where she changed them.
        base = bare_parameters()
        return {
            name: getattr(self.entered, name)
            for name in base.model_dump()
            if getattr(self.entered, name) != getattr(base, name)
        }

    def _over_version_in_force(self) -> RuleParameters:
        in_force = self.scene.world.service.get_consensus_rule(self.scene.coordinator)
        return in_force.parameters.model_copy(update=self._entered_changes())

    def _violations(self) -> dict[str, RangeViolation]:
        listed = self.scene.world.service.list_range_violations(
            self.scene.coordinator, self.entered
        )
        return {each.parameter: each for each in listed}

    def _violation(self, parameter: str) -> str | None:
        found = self._violations().get(parameter)
        return None if found is None else found.range


open_world = RuleWorld.open
