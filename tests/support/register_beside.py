"""The Field register beside an Annotation world, for the flows that cross the two modules.

UC-37 V2 and UC-43 V3 start in Annotation, whose service signs answers, versions of the consensus
rule and splits of species, and end at the Field register's stations, which those records protect
(D-1056). Each module keeps a file of its own. ``carry`` hands the register each record that
Annotation wrote, first waiting, as on the author's computer, and then arrived with the same stamp
(D-1057, D-370). The preview of Annotation's rule page reads the register's real file.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from pacha.annotation.defaults import FieldRole
from pacha.field_register.tables import StationRow
from pacha.models.run_bodies import ProposalBody
from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.dtos import NewStation
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationId,
    SequenceId,
    SpeciesId,
    SurveyId,
)
from pacha.shared_kernel.records import Record, decode_record, encode_record, make_record
from pacha.shared_kernel.views import OwnerFile, StationView
from tests.support.annotation import PartitionWorld
from tests.support.answers import given_value
from tests.support.bus import arrival, stamp_at
from tests.support.consensus import land_waiting, open_track, record_track, take_batch
from tests.support.field_register import NEAR, RegisterWorld, new_deployment
from tests.support.field_register_reactions import Placed, hand, ident, medium
from tests.support.rule_contract import RuleScene
from tests.support.take import Scene


@dataclass
class RegisterBeside:
    """One computer's Annotation and Field register, whose stations hold one sequence each.

    Attributes:
        rule: The founded organisation in Annotation.
        register: The Field register, which holds the stations.
        survey: The survey of every station.
        sequences: The sequence that each station holds, by the station's code.
    """

    rule: RuleScene
    register: RegisterWorld
    survey: SurveyId
    sequences: dict[str, SequenceId] = field(default_factory=dict)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Found the organisation and let its rule page read the register's file.

        Args:
            folder: A folder of the test's own.

        Yields:
            The two modules.
        """
        with (
            RegisterWorld.open(folder / "register") as register,
            PartitionWorld.open(folder / "annotation") as world,
        ):
            rule = RuleScene.found(world)
            world.stations = StationView(OwnerFile.of(register.folder, Module.FIELD_REGISTER))
            world.service = world.wired(world.media)
            yield cls(rule, register, register.survey())

    def station(self, code: str) -> SequenceId:
        """Place a deployment at a new station and give it one photo in a sequence of its own.

        Args:
            code: The station's code, such as «CAM06».

        Returns:
            The sequence.
        """
        number = len(self.sequences) + 1
        place = NewStation(code=code, location_name=f"Trail {number}", coordinates=NEAR)
        camera = self.register.camera(f"CAM {number:03d}")
        deployment = self.register.place(
            new_deployment(camera, frozenset({self.survey}), place=place)
        )
        photo = medium(self.register, 100 + number, Placed(deployment, sequence=number), number)
        hand(self.register, photo)
        self.sequences[code] = SequenceId(ident(number))
        return self.sequences[code]

    def answer(self, code: str, species: SpeciesId) -> dt.datetime:
        """Let a new annotator take a station's sequence and name a species in it.

        Args:
            code: The station's code.
            species: The species that she names.

        Returns:
            When she answered.
        """
        world = self.rule.world
        species_field = self.rule.field(FieldRole.SPECIES)
        sequence = self.sequences[code]
        offer = Scene(world).annotation_batch(
            sequences=1, founded=(species_field,), held=(sequence,)
        )
        world.media.sizes[offer.batch] = 1_000
        voter = take_batch(world, offer)
        track = open_track(world, sequence)
        record_track(world, voter, sequence, track, given_value(species_field, str(species)))
        return next(each for each in self._written() if each.type == "Answer").time

    def guess(self, code: str, species: SpeciesId) -> None:
        """Land the record of a species program that proposes a species for a station's sequence.

        Args:
            code: The station's code.
            species: The species that the program proposes.
        """
        world = self.rule.world
        body = ProposalBody(
            id=ObservationId(uuid.uuid4()),
            sequence=self.sequences[code],
            field=self.rule.field(FieldRole.SPECIES),
            value=FieldValueId(species),
            model_category="tigrillo",
            classification_probability=0.9,
            classification_timestamp=world.clock.now(),
            proposed_by=ModelId(uuid.uuid4()),
            inference_run=InferenceRunId(uuid.uuid4()),
            boxes=(),
            names_sensitive_species=0,
        )
        made = make_record(
            world.clock,
            record_type="Proposal",
            version=1,
            author=self.rule.coordinator,
            key=world.key,
            body=body.model_dump(mode="json"),
        )
        hand(self.register, made)

    def show_waiting(self) -> None:
        """Hand the register each record that Annotation wrote and that has not arrived yet."""
        seen = {each.identifier for each in self.register.outbox.waiting.made}
        landed = {each.record.identifier for each in self._arrivals()}
        for record in self._written():
            if record.identifier not in seen | landed:
                # A record crosses to another module as its line, never as the writer's object.
                hand(self.register, decode_record(encode_record(record)))

    def carry(self) -> None:
        """Land every record that waits, in both modules, with the same stamps.

        The register's own records and the guesses take the stamp before those of Annotation, since
        the stations stood there before anybody answered. A Station record left waiting would derive
        its protection again at every catch-up and hide an act that derives none. The next act then
        happens after the last stamp, as it does where a clock runs.
        """
        world = self.rule.world
        written = {each.identifier for each in self._written()}
        waiting = self.register.outbox.waiting.records()
        own = [each for each in waiting if each.identifier not in written]
        world.minutes += 1
        self.register.outbox.waiting.history.land(*[arrival(each, world.minutes) for each in own])
        self.show_waiting()
        land_waiting(world)
        world.clock.advance(stamp_at(world.minutes + 1) - world.clock.now())
        self.register.outbox.waiting.history.land(*self._arrivals())
        self.register.outbox.bus.catch_up()

    def protected(self) -> dict[str, dt.datetime]:
        """Give the moment from which each protected station counts as protected, by its code."""
        moments = {row.code: row.protected_since for row in self.register.rows(StationRow)}
        return {
            code: dt.datetime.fromisoformat(since)
            for code, since in moments.items()
            if since is not None
        }

    def species_named(self, scientific_name: str) -> SpeciesId:
        """Give the species of a scientific name, as Annotation's species table lists it."""
        ((species,),) = self.rule.world.rows(
            "SELECT id FROM species WHERE scientific_name = ?", scientific_name
        )
        return SpeciesId(uuid.UUID(str(species)))

    def _written(self) -> list[Record]:
        return [each for act in reversed(self.rule.world.outbox.appended) for each in act]

    def _arrivals(self) -> list[Arrival]:
        return list(self.rule.world.history.arrivals.values())
