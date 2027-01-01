"""An exchange's report gives one state for a field, whatever becomes of the tracks (UC-10, UC-37).

Each person boxes the animals of a sequence on a computer of her own, and a fake says which
exchange brought each record to the first computer. Tracks then join, end or wait there, and the
report must still tell what changed for the person who reads it (D-269, D-1114).
"""

import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import FieldState, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, TrackId
from pacha.shared_kernel.records import make_record
from pacha.shared_kernel.views import ExchangeLog, FieldView, OwnerFile
from tests.support.animals_apart import APART, AnimalsApart
from tests.support.annotation import KEY
from tests.support.exchanges_of_records import FakeExchanges

type _Change = tuple[FieldState, str | None]
"""The state now of the observation type in a report, with its Final value."""

_FINAL_ANIMAL: _Change = (FieldState.FINAL, "Animal")


class _Report:
    """The scene of people who box apart, with the reports of the first computer's exchanges."""

    def __init__(self, scene: AnimalsApart, exchanges: FakeExchanges) -> None:
        self.scene = scene
        self._exchanges = exchanges

    def boxes_and_answers(self, *people: int, share: float = 1.0) -> list[TrackId]:
        """Let each person start a track of her own and say that it shows an animal that walks."""
        tracks = [self.scene.box(who, share) for who in people]
        for who, track in zip(people, tracks, strict=True):
            self.scene.answer(who, track, "Camina")
        return tracks

    def of_the_next_exchange(self) -> list[_Change]:
        """Exchange every act that has not left yet, and give what the report says of the type."""
        unsent = zip(self.scene.computers, self.scene.sent, strict=True)
        records = [
            record
            for computer, sent in unsent
            for act in computer.outbox.appended[sent:]
            for record in act
        ]
        exchange = self._exchanges.bring(*records)
        self.scene.exchange(in_order=True)
        return self.of(exchange)

    def of_an_exchange_that_ends(self, track: TrackId, who: int) -> list[_Change]:
        """Exchange the removal by which a person ends her track, and give what the report says."""
        world = self.scene.computers[0]
        removal = make_record(
            world.clock,
            record_type="RemovalRecord",
            version=1,
            author=self.scene.voters[who].person,
            key=KEY,
            body={
                "removed": str(track),
                "removes": "Track",
                "assignment": str(self.scene.voters[who].assignment),
            },
        )
        exchange = self._exchanges.bring(removal)
        self.scene.land_everywhere(removal)
        return self.of(exchange)

    def of(self, exchange: ExchangeLog) -> list[_Change]:
        """Give what the report of an exchange says of the observation type now."""
        file = OwnerFile.of(self.scene.computers[0].folder, Module.ANNOTATION)
        changes = FieldView(file).changed_by(
            [exchange], PersonId(uuid.uuid4()), frozenset({Role.ANNOTATOR})
        )
        kind = self.scene.batch.kinds[0]
        return [
            (change.state, change.final_value)
            for change in changes
            if change.observation_field == kind
        ]


type _Opener = Callable[[int], _Report]


@pytest.fixture(name="report_of")
def _report_of(tmp_path: Path) -> Iterator[_Opener]:
    with ExitStack() as opened:

        def open_for(people: int) -> _Report:
            exchanges = FakeExchanges()
            scene: AbstractContextManager[AnimalsApart] = AnimalsApart.open(
                tmp_path, people=people, exchanges=exchanges
            )
            return _Report(opened.enter_context(scene), exchanges)

        yield open_for


def test_a_field_is_listed_as_final_when_the_tracks_of_one_animal_join(report_of: _Opener) -> None:
    report = report_of(3)
    report.boxes_and_answers(0, 1)
    opened = report.of_the_next_exchange()
    report.boxes_and_answers(2)

    closed = report.of_the_next_exchange()

    # Two people leave the field Open. The rows of the tracks that joined stay Unannotated for
    # good, and the report still gives the Final state of the animal.
    assert len(report.scene.animals()) == 1
    assert opened == [(FieldState.OPEN, None)]
    assert closed == [_FINAL_ANIMAL]


def test_an_answer_boxed_apart_leaves_a_final_field_out_of_the_report(report_of: _Opener) -> None:
    report = report_of(4)
    report.boxes_and_answers(0, 1, 2)
    first = report.of_the_next_exchange()
    report.boxes_and_answers(3)

    later = report.of_the_next_exchange()

    # Her track has a row of its own until the match, and the field was Final all along.
    assert len(report.scene.animals()) == 1
    assert (first, later) == ([_FINAL_ANIMAL], [])


def test_a_field_opens_again_when_an_exchange_brings_another_animal(report_of: _Opener) -> None:
    report = report_of(4)
    report.boxes_and_answers(0, 1, 2)
    report.of_the_next_exchange()
    report.boxes_and_answers(3, share=APART)

    later = report.of_the_next_exchange()

    assert len(report.scene.animals()) == 2
    assert later == [(FieldState.OPEN, None)]


def test_a_field_becomes_final_when_an_exchange_ends_its_other_animal(report_of: _Opener) -> None:
    report = report_of(4)
    report.boxes_and_answers(0, 1, 2)
    (other,) = report.boxes_and_answers(3, share=APART)
    opened = report.of_the_next_exchange()

    later = report.of_an_exchange_that_ends(other, 3)

    assert (opened, later) == ([(FieldState.OPEN, None)], [_FINAL_ANIMAL])


def test_a_field_whose_every_animal_was_removed_has_no_line(report_of: _Opener) -> None:
    report = report_of(2)
    (only,) = report.boxes_and_answers(1)
    opened = report.of_the_next_exchange()

    later = report.of_an_exchange_that_ends(only, 1)

    assert opened == [(FieldState.OPEN, None)]
    assert report.scene.animals() == []
    assert later == []


def test_an_animal_that_waits_on_her_computer_hides_no_final_field(report_of: _Opener) -> None:
    report = report_of(4)
    report.boxes_and_answers(0, share=APART)
    # Her own two acts stay on her computer, and the others' acts reach it (D-370).
    report.scene.withhold(0, count=2)
    report.boxes_and_answers(1, 2, 3)

    later = report.of_the_next_exchange()

    assert len(report.scene.animals()) == 2
    assert later == [_FINAL_ANIMAL]
