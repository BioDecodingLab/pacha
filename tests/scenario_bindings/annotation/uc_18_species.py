"""The steps of UC-18 flow V4: an expert corrects the species of an animal (D-865).

The animal is an Andean bear whose count, sex, life stage and individual are Final. A second
sequence holds the only sighting of the individual that Henrik proposed. The scene keeps both.
"""

import datetime as dt
import uuid
from collections.abc import Callable

from pacha.annotation.catalogue_reads import CatalogueReads
from pacha.shared_kernel.dtos import IndividualDetail, IndividualDraft
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldState,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldOfASequenceId,
    IndividualId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SpeciesId,
    TrackId,
)
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.answers import insert_row
from tests.support.described_sequences import described

_SEEN = dt.datetime(2030, 1, 5, 6, 30, tzinfo=dt.UTC)


class SpeciesCorrectionSteps:  # pylint: disable=too-many-instance-attributes  # The steps of one scenario share these parts.
    """One scenario of flow V4, over the correction scene.

    Attributes:
        scene: The correction scene, which holds the people and the fields.
    """

    def __init__(self, scene: CorrectionScene) -> None:
        """Keep the correction scene.

        Args:
            scene: The correction scene.
        """
        self.scene = scene
        self._rows: dict[str, FieldOfASequenceId] = {}
        self._individuals: dict[str, IndividualId] = {}

    def given_step(self, text: str) -> Callable[[], None] | None:
        """Give the act that arranges the state of a Given step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            'the experts "Henrik" and "Greta" are active': self._experts,
            'the species of the sequence "ST07_R1-0133" is Final as Andean bear from the answers'
            ' of the annotators "Ivo" and "Oskar" and of the expert "Henrik", holding 6.25'
            " points": self._bear,
            'its count is Final as 1, its individual as "Oso andino 2", and its sex and life stage'
            " are Final": self._dependent_fields,
            '"Oso andino 2" has four sightings': self._three_more_sightings,
            '"Henrik" proposed the individual "Oso andino 6" months earlier from another sequence,'
            " its only sighting": self._proposed_elsewhere,
            "puma is on the list of species identified individually": lambda: None,
            'the station "ST07" is protected, shown at about 11 km in everything PACHA makes for'
            " the public": lambda: None,
        }
        return steps.get(text)

    def when_step(self, text: str) -> Callable[[], None] | None:
        """Give the act of a When step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            'the expert "Greta" corrects the species of "ST07_R1-0133" from Andean bear to puma': (
                lambda: self.scene.correct("Greta", row=self._rows["species"], value="puma")
            ),
            "the other experts' answers meet that strict rule for puma": self._more_experts,
            '"Greta" also corrects to puma the sequence from which "Oso andino 6" was proposed': (
                lambda: self.scene.correct("Greta", row=self._rows["species 6"], value="puma")
            ),
        }
        return steps.get(text)

    def then_step(self, text: str) -> Callable[[], bool] | None:
        """Give the check of a Then step, or None when none does."""
        steps: dict[str, Callable[[], bool]] = {
            "Andean bear leads by 2.77 points, under 4.18": self._bear_leads,
            "PACHA shows the species Open again, the answer saved and the field back in the review"
            " queue": self._reopened,
            "the count, the sex, the life stage and the individual no longer count as Final while"
            " the species is Open": self._suspended,
            '"ST07" stays protected, shown at about 11 km': self._still_sensitive,
            "while the three Andean bear answers stay current, the species becomes Final only by"
            " the strict rule of a sensitive species": self._strict,
            "the species is Final as puma": self._final_puma,
            "PACHA asks only the individual again, which waits in the review queue as an"
            " individual to confirm": self._individual_to_confirm,
            "the count, the sex and the life stage keep their answers and count as Final again,"
            " the count still 1": self._final_again,
            "the answers on the individual stop counting and stay in the history": self._stopped,
            '"Oso andino 2" has three sightings': lambda: self._sightings("Oso andino 2") == 3,
            '"Oso andino 6" is left with no sighting': lambda: self._sightings("Oso andino 6") == 0,
            'an expert may delete "Oso andino 6", with a note that the species was corrected': (
                self._deletable_with_note
            ),
            '"ST07" is still shown at about 11 km': self._still_sensitive,
        }
        return steps.get(text)

    # --- Arranging

    def _experts(self) -> None:
        self.scene.person("Henrik", Role.EXPERT)
        self.scene.person("Greta", Role.EXPERT)

    def _bear(self) -> None:
        scene = self.scene
        species = scene.field(
            FieldKind.SPECIES,
            "Andean bear",
            "puma",
            track=scene.animal(),
            sensitive=("Andean bear",),
        )
        with scene.queue.world.own.transaction() as connection:
            connection.execute("UPDATE species SET identified_individually = 1")
        for name in ("Ivo", "Oskar"):
            author = scene.person(name, Role.ANNOTATOR)
            scene.vote(species, 1, value="Andean bear", person=author)
        scene.vote(species, 1, value="Andean bear", role=Role.EXPERT, person=scene.people["Henrik"])
        scene.final(species)
        assert scene.points(species) == {"Andean bear": 6.25}
        self._rows["species"] = species
        self._describe(scene.queue.scene.sequence)

    def _dependent_fields(self) -> None:
        scene = self.scene
        species = self._rows["species"]
        track = self._track_of(species)
        count = scene.field(FieldKind.NUMBER, track=track)
        scene.vote(count, 4, number=1)
        sex = scene.field(FieldKind.LIST_OF_VALUES, "female", "male", track=track)
        scene.vote(sex, 4, value="female")
        stage = scene.field(FieldKind.LIST_OF_VALUES, "adult", "cub", track=track)
        scene.vote(stage, 4, value="adult")
        individual = scene.field(FieldKind.INDIVIDUAL, track=track)
        scene.depends(species, count, sex, stage, individual)
        self._name(individual, "Oso andino 2")
        self._rows.update(count=count, sex=sex, stage=stage, individual=individual)
        for row in (count, sex, stage, individual):
            scene.final(row)
        scene.row = species

    def _three_more_sightings(self) -> None:
        sequence = SequenceId(uuid.uuid4())
        self._describe(sequence)
        with self.scene.queue.world.own.transaction() as connection:
            for number in (1, 2, 3):
                connection.execute(
                    "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                    " VALUES (?, ?, 'animal', 'drawn', ?, ?)",
                    (
                        str(uuid.uuid4()),
                        number,
                        str(sequence),
                        str(self._individuals["Oso andino 2"]),
                    ),
                )
        assert self._sightings("Oso andino 2") == 4

    def _proposed_elsewhere(self) -> None:
        scene, world = self.scene, self.scene.queue.world
        sequence = SequenceId(uuid.uuid4())
        self._describe(sequence)
        track = scene.animal()
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE track SET sequence = ? WHERE id = ?", (str(sequence), str(track))
            )
        rows: dict[str, FieldOfASequenceId] = {}
        for kind in ("species", "individual"):
            ((field,),) = world.rows(
                "SELECT field FROM field_of_a_sequence WHERE id = ?", str(self._rows[kind])
            )
            rows[kind] = insert_row(
                world, sequence, ObservationFieldId(uuid.UUID(str(field))), track
            )
            scene.row_values[rows[kind]] = scene.row_values[self._rows[kind]]
        scene.vote(rows["species"], 2, value="Andean bear")
        scene.vote(
            rows["species"],
            1,
            value="Andean bear",
            role=Role.EXPERT,
            person=scene.people["Henrik"],
        )
        self._name(rows["individual"], "Oso andino 6", first=scene.people["Henrik"])
        self._rows["species 6"] = rows["species"]
        assert self._sightings("Oso andino 6") == 1

    def _name(self, row: FieldOfASequenceId, code: str, *, first: PersonId | None = None) -> None:
        # Two experts name the individual, which meets the target of a sensitive animal (D-727).
        world = self.scene.queue.world
        ((species,),) = world.rows("SELECT id FROM species WHERE scientific_name = 'Andean bear'")
        draft = IndividualDraft(
            species=SpeciesId(uuid.UUID(str(species))),
            code=code,
            characteristics=frozenset(),
            description="",
            photos=(),
        )
        world.service.create_individual(self.scene.people["Greta"], draft)
        self.scene.queue.land()
        ((found,),) = world.rows("SELECT id FROM individual WHERE code = ?", code)
        individual = IndividualId(uuid.UUID(str(found)))
        self._individuals[code] = individual
        if first is not None:
            self.scene.vote(row, 1, role=Role.EXPERT, person=first)
        self.scene.vote(row, 1 if first is not None else 2, role=Role.EXPERT)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET named_individual = ? WHERE field_of_a_sequence = ?",
                (str(individual), str(row)),
            )
        self.scene.settle(row)

    def _describe(self, sequence: SequenceId) -> None:
        deployment = DeploymentId(uuid.uuid4())
        self.scene.queue.world.reads.stations[deployment] = "ST07"
        self.scene.queue.world.consult.descriptions[sequence] = described(
            sequence, "ST07_R1-0133", _SEEN, deployment=deployment
        )

    def _track_of(self, row: FieldOfASequenceId) -> TrackId:
        ((track,),) = self.scene.queue.world.rows(
            "SELECT track FROM field_of_a_sequence WHERE id = ?", str(row)
        )
        return TrackId(uuid.UUID(str(track)))

    def _more_experts(self) -> None:
        # Two experts leave puma 4.17 points ahead of the bear before rounding, so three join.
        for name in ("Wilma", "Ingrid", "Selma"):
            self.scene.person(name, Role.EXPERT)
            self.scene.correct(name, row=self._rows["species"], value="puma")

    # --- Reading

    def _bear_leads(self) -> bool:
        standing = self.scene.standing("Greta", self._rows["species"])
        return round(standing["Andean bear"] - standing["puma"], 2) == 2.77

    def _reopened(self) -> bool:
        outcome = self.scene.outcome("Greta", self._rows["species"])
        return (
            outcome.state is FieldState.OPEN
            and outcome.answer.counted_as_vote
            and outcome.in_review_queue
        )

    def _states(self, *names: str) -> set[FieldState]:
        return {self.scene.read_as_author(self._rows[name]) for name in names}

    def _suspended(self) -> bool:
        # The individual field reads Unannotated, because its answers give no vote while the
        # species is not Final (UC-48 E9).
        return FieldState.FINAL not in self._states("count", "sex", "stage", "individual")

    def _still_sensitive(self) -> bool:
        # The station's protection starts at the first answer that names a sensitive species and
        # nothing ends it (D-949), so the check reads that the bear answers still name one.
        ((named,),) = self.scene.queue.world.rows(
            "SELECT names_sensitive_species FROM field_of_a_sequence WHERE id = ?",
            str(self._rows["species"]),
        )
        return bool(named)

    def _strict(self) -> bool:
        # Puma holds 3.48 points to 6.25, far under the lead of 4.18 that a sensitive species asks.
        state = self.scene.outcome("Greta", self._rows["species"]).state
        return state is FieldState.OPEN and self._still_sensitive()

    def _final_puma(self) -> bool:
        row = self._rows["species"]
        rows = self.scene.queue.world.rows(
            "SELECT field_value FROM field_of_a_sequence_final_values"
            " WHERE field_of_a_sequence = ?",
            str(row),
        )
        puma = str(self.scene.row_values[row]["puma"])
        return self.scene.outcome("Greta", row).state is FieldState.FINAL and rows == [(puma,)]

    def _individual_to_confirm(self) -> bool:
        reason = ReviewReason.INDIVIDUAL_TO_CONFIRM.value
        return (
            FieldState.FINAL not in self._states("individual")
            and self.scene.waiting(self._rows["individual"]) == [reason]
            and not any(self.scene.waiting(self._rows[name]) for name in ("count", "sex", "stage"))
        )

    def _final_again(self) -> bool:
        ((number,),) = self.scene.queue.world.rows(
            "SELECT final_number FROM field_of_a_sequence WHERE id = ?", str(self._rows["count"])
        )
        return self._states("count", "sex", "stage") == {FieldState.FINAL} and number == 1

    def _stopped(self) -> bool:
        views = self.scene.queue.world.service.list_answers_on_field(
            self.scene.people["Greta"], self._rows["individual"]
        )
        return len(views) == 2 and not any(view.counted_as_vote for view in views)

    def _detail(self, code: str) -> IndividualDetail:
        return self.scene.queue.world.service.get_individual_detail(
            self.scene.people["Greta"], self._individuals[code]
        )

    def _sightings(self, code: str) -> int:
        return len(self._detail(code).sightings)

    def _deletable_with_note(self) -> bool:
        # A Then step only reads, so it checks what lets an expert delete the individual and what
        # the note would say. tests/integration/annotation/test_catalogue_reads.py deletes one.
        world, greta = self.scene.queue.world, self.scene.people["Greta"]
        individual = self._individuals["Oso andino 6"]
        use = world.service.get_individual_use(greta, individual)
        with world.own.transaction() as connection:
            noted = CatalogueReads(connection).species_corrected(individual)
        return not use.sightings and not use.answers_that_count and noted


__all__ = ["SpeciesCorrectionSteps"]
