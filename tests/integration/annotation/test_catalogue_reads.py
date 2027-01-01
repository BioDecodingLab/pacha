"""The catalogue's queries over Annotation's real SQLite file, with rows that each test arranges.

The service acts write through the real outbox and subscriber, and the rows that no act gives
are arranged by tests/support/catalogue_scene.py. The contract tests and the scenarios of UC-49
check the rest. Every code and station here is invented (D-1082, C32 of D-1070).
"""

import dataclasses
import datetime as dt
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final

import pytest

from pacha.annotation import individual_reads
from pacha.annotation.catalogue import CatalogueRows
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.errors import IndividualStillCounted
from pacha.annotation.review_reads import ReviewReads
from pacha.annotation.undone_merges import FieldAhead, fields_ahead
from pacha.shared_kernel.dtos import CodeProposal, IndividualDetail, IndividualMerge, PhotoUpload
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldState,
    FileState,
    Flank,
    IndividualState,
    Role,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    FieldOfASequenceId,
    IndividualId,
    MediaId,
    MergeId,
    PersonId,
    SequenceId,
    SpeciesId,
    TrackId,
)
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import EXPERT, Catalogue
from tests.support.catalogue_scene import (
    SEEN_AT,
    answered,
    correct_species,
    describe,
    final_field,
    final_species,
    on_track,
    sighting,
    species_stops,
)
from tests.support.consensus import FakeExperts
from tests.support.identification_queries import IdentifyingScene


@pytest.fixture
def catalogue(tmp_path: Path) -> Iterator[Catalogue]:
    with PartitionWorld.open(tmp_path) as world:
        world.people.give(EXPERT, Role.EXPERT)
        yield Catalogue(world)


def _codes(catalogue: Catalogue, *narrowing: str) -> list[str]:
    service = catalogue.world.service
    chosen = {
        found.characteristic
        for found in service.list_characteristics(EXPERT, catalogue.species)
        if found.wording in narrowing
    }
    return [each.code for each in service.list_individuals(EXPERT, catalogue.species, chosen)]


def _merge(
    catalogue: Catalogue,
    kept: IndividualId,
    absorbed: IndividualId,
    *,
    characteristics: frozenset[CharacteristicId] = frozenset(),
) -> None:
    merge = IndividualMerge(
        kept=kept, absorbed=absorbed, characteristics=characteristics, description=""
    )
    catalogue.world.service.merge_individuals(EXPERT, merge)


def _end(catalogue: Catalogue, track: TrackId, *, arrived_at: str | None) -> None:
    # The removal record of a join or a give, which ends the track (UC-02 V7.4).
    with catalogue.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at) VALUES (?, ?, ?)",
            (str(uuid.uuid4()), str(track), arrived_at),
        )


def test_the_list_holds_confirmed_individuals_by_code_and_narrows_by_every_characteristic(
    catalogue: Catalogue,
) -> None:
    ear = catalogue.characteristic("torn ear")
    muzzle = catalogue.characteristic("white muzzle")
    other = Catalogue(catalogue.world)
    other.individual(other.draft("Oso 9"))
    catalogue.individual(catalogue.draft("Oso 2", characteristics=frozenset({ear})))
    first = catalogue.individual(catalogue.draft("Oso 1", characteristics=frozenset({ear, muzzle})))
    third = catalogue.individual(catalogue.draft("Oso 3"))
    _merge(catalogue, first, third, characteristics=frozenset({ear, muzzle}))
    sighting(catalogue.world, first)
    sighting(catalogue.world, first)
    with catalogue.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO individual (id, code, confirmed, state, sighting_count, species,"
            " version, record) VALUES (?, NULL, 0, ?, 0, ?, 1, ?)",
            (
                str(uuid.uuid4()),
                IndividualState.PROPOSED.value,
                str(catalogue.species),
                str(uuid.uuid4()),
            ),
        )

    assert _codes(catalogue) == ["Oso 1", "Oso 2"]
    assert _codes(catalogue, "torn ear", "white muzzle") == ["Oso 1"]
    listed = catalogue.world.service.list_individuals(EXPERT, catalogue.species, set())
    assert [each.sightings for each in listed] == [2, 0]


def test_the_list_shows_the_photo_marked_best_or_else_the_newest(catalogue: Catalogue) -> None:
    service = catalogue.world.service
    photos = (PhotoUpload(file="left.jpg", flank=Flank.LEFT),)
    oso = catalogue.individual(catalogue.draft("Oso 1", photos=photos))
    catalogue.world.clock.advance(dt.timedelta(days=1))
    later = (PhotoUpload(file="right.jpg", flank=Flank.RIGHT),)
    service.update_individual(EXPERT, catalogue.change(oso, photos=later))
    left, right = (catalogue.medium_of(oso, flank) for flank in (Flank.LEFT, Flank.RIGHT))

    def shown() -> tuple[MediaId, bool]:
        (summary,) = service.list_individuals(EXPERT, catalogue.species, set())
        assert summary.best_photo is not None
        return summary.best_photo.medium, summary.best_photo.best

    unmarked = shown()
    service.update_individual(EXPERT, catalogue.change(oso, best=left))

    assert (unmarked, shown()) == ((right, False), (left, True))


def test_the_proposed_code_follows_every_code_ever_held(catalogue: Catalogue) -> None:
    service = catalogue.world.service
    other = Catalogue(catalogue.world)

    def proposal(taken: str) -> CodeProposal:
        return service.get_code_proposal(EXPERT, catalogue.species, taken)

    first = catalogue.individual(catalogue.draft("Oso 1"))
    service.delete_individual(EXPERT, catalogue.individual(catalogue.draft("Oso 5")))
    past_the_deleted = proposal("Oso 1").proposed
    _merge(catalogue, first, catalogue.individual(catalogue.draft("Oso 8")))
    past_the_merged = proposal("Oso 8")
    other.individual(other.draft("Oso 12"))

    assert past_the_deleted == "Oso 6"
    assert (past_the_merged.held_by, past_the_merged.proposed) == (IndividualState.MERGED, "Oso 9")
    assert proposal("Oso 1").proposed == "Oso 13"


def test_a_code_holds_what_the_merges_into_it_hold_and_each_merge_shows_from_both_sides(
    catalogue: Catalogue,
) -> None:
    service = catalogue.world.service
    first, second, third = (
        catalogue.individual(catalogue.draft(code)) for code in ("Oso 1", "Oso 2", "Oso 3")
    )
    sighting(catalogue.world, third)
    answered(catalogue.world, third)
    made = catalogue.world.clock.now()
    _merge(catalogue, second, third)
    catalogue.world.clock.advance(dt.timedelta(hours=1))
    _merge(catalogue, first, second)

    older, newer = service.list_merges(EXPERT, second)
    detail = service.get_individual_detail(EXPERT, first)

    assert [(each.kept, each.absorbed, each.made_at) for each in (older, newer)] == [
        ("Oso 2", "Oso 3", made),
        ("Oso 1", "Oso 2", made + dt.timedelta(hours=1)),
    ]
    assert (len(detail.sightings), detail.sequences_with_pending_answers) == (1, 1)
    with pytest.raises(UnknownIdentifierError):
        service.list_merged_individuals(EXPERT, newer.merge)


def test_a_deletion_notes_the_species_correction_of_an_absorbed_individual(
    catalogue: Catalogue,
) -> None:
    kept, absorbed = (catalogue.individual(catalogue.draft(code)) for code in ("Oso 1", "Oso 2"))
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    answered(catalogue.world, absorbed, track=track, sequence=sequence, counted=False)
    final_species(catalogue.world, track, sequence, str(uuid.uuid4()))
    _merge(catalogue, kept, absorbed)
    catalogue.world.service.delete_individual(EXPERT, kept)

    removal = catalogue.world.service.get_individual_removal(EXPERT, kept)

    assert removal.species_corrected


def test_a_track_that_ended_neither_waits_nor_keeps_two_individuals_apart(
    catalogue: Catalogue,
) -> None:
    service = catalogue.world.service
    first, second = (catalogue.individual(catalogue.draft(code)) for code in ("Oso 1", "Oso 2"))
    _, sequence = sighting(catalogue.world, first)
    sighted, named = TrackId(uuid.uuid4()), TrackId(uuid.uuid4())
    on_track(catalogue.world, second, sighted, sequence)
    answered(catalogue.world, second, track=named, sequence=sequence)
    pair = IndividualMerge(kept=first, absorbed=second, characteristics=frozenset(), description="")

    refused = [service.get_merge_refusal(EXPERT, pair) is not None]
    for track in (sighted, named):
        _end(catalogue, track, arrived_at=SEEN_AT.isoformat())
        refused.append(service.get_merge_refusal(EXPERT, pair) is not None)

    assert refused == [True, True, False]
    assert service.get_individual_detail(EXPERT, second).sequences_with_pending_answers == 0


def test_an_answer_on_an_animal_that_left_the_species_keeps_no_two_individuals_apart(
    catalogue: Catalogue,
) -> None:
    service = catalogue.world.service
    first, second = (catalogue.individual(catalogue.draft(code)) for code in ("Oso 1", "Oso 2"))
    _, sequence = sighting(catalogue.world, first)
    named = TrackId(uuid.uuid4())
    answered(catalogue.world, second, track=named, sequence=sequence)
    pair = IndividualMerge(kept=first, absorbed=second, characteristics=frozenset(), description="")
    before = service.get_merge_refusal(EXPERT, pair)
    final_species(catalogue.world, named, sequence, str(uuid.uuid4()))
    species_stops(catalogue.world, second)

    after = service.get_merge_refusal(EXPERT, pair)

    assert before is not None
    assert after is None


@dataclass(frozen=True, slots=True)
class _Vote:
    # One person's answer on the animal, by the code that it names.
    code: str
    role: Role = Role.EXPERT
    flagged: bool = False


_BOTH_SECOND: Final = (_Vote("Oso 2"), _Vote("Oso 2"))
# Annotators alone, one with a flag: no expert was on hand, so the field is Final under the
# waiver (D-273).
_WAIVED: Final = (
    *(_Vote("Oso 2", Role.ANNOTATOR) for _ in range(4)),
    _Vote("Oso 2", Role.ANNOTATOR, flagged=True),
)


@dataclass
class _Undone:
    # An expert's merge of «Oso 2» into «Oso 1», arrived, whose undoing waits in the outbox.
    scene: IdentifyingScene
    expert: PersonId
    bears: dict[str, IndividualId]
    merge: MergeId

    def merged(self) -> list[IndividualDetail]:
        service = self.scene.scene.world.service
        return service.list_merged_individuals(self.expert, self.merge)

    def absorb(self, kept: str, absorbed: str) -> None:
        merge = IndividualMerge(
            kept=self.bears[kept],
            absorbed=self.bears[absorbed],
            characteristics=frozenset(),
            description="",
        )
        self.scene.scene.world.service.merge_individuals(self.expert, merge)

    def used(self, code: str) -> int:
        service = self.scene.scene.world.service
        return service.get_individual_use(self.expert, self.bears[code]).sightings


@contextmanager
def _undone_merge(
    folder: Path, votes: tuple[_Vote, ...], *, first: tuple[str, str] | None = None
) -> Iterator[_Undone]:
    # The fake holds no grant, so no expert was on hand when any answer arrived, which changes
    # the judgement of a flagged answer alone.
    with PartitionWorld.open(folder, experts=FakeExperts()) as world:
        scene = IdentifyingScene.take(world)
        bears = {code: scene.scene.individual(code) for code in ("Oso 1", "Oso 2", "Oso 3")}
        for number, vote in enumerate(votes):
            voter = scene.person(f"Persona {number}", vote.role)
            scene.vote(voter, bears[vote.code], role=vote.role, flagged=vote.flagged)
        describe(world, scene.scene.sequence, station="EST13")
        expert = scene.person("Carla", Role.EXPERT)
        undone = _Undone(scene, expert, bears, MergeId(uuid.UUID(int=0)))
        if first is not None:
            undone.absorb(*first)
        undone.absorb("Oso 1", "Oso 2")
        scene.land()
        # The merge gave the code kept the animal's sighting, or left it to the code that had it.
        (entry,) = [
            each
            for each in world.service.list_merges(expert, bears["Oso 1"])
            if each.kept == "Oso 1"
        ]
        world.service.undo_merge(expert, entry.merge)
        yield replace(undone, merge=entry.merge)


@pytest.mark.parametrize(
    ("votes", "sighted", "pending"),
    [
        # Both experts named «Oso 2», so the field was Final before the merge.
        (_BOTH_SECOND, [0, 1], [0, 0]),
        # One expert named each, so only the merge made the field Final.
        ((_Vote("Oso 1"), _Vote("Oso 2")), [0, 0], [1, 1]),
        (_WAIVED, [0, 1], [0, 0]),
    ],
    ids=["final before the merge", "final by the merge", "final under the waiver"],
)
def test_an_undone_merge_shows_both_as_before_it_before_and_after_the_undoing_arrives(
    tmp_path: Path, votes: tuple[_Vote, ...], sighted: list[int], pending: list[int]
) -> None:
    with _undone_merge(tmp_path, votes) as undone:

        def shown() -> tuple[list[int], list[int]]:
            found = undone.merged()
            return (
                [len(each.sightings) for each in found],
                [each.sequences_with_pending_answers for each in found],
            )

        waiting = shown()
        used = [undone.used(code) for code in ("Oso 1", "Oso 2")]
        undone.scene.land()

        assert waiting == (sighted, pending)
        assert shown() == (sighted, pending)
        assert used == sighted


@pytest.mark.parametrize(
    ("votes", "first", "merged_again", "arrived", "sighted"),
    [
        # «Oso 3» absorbs «Oso 2» after the undoing, and both acts wait.
        (_BOTH_SECOND, None, True, False, {"Oso 1": 0, "Oso 3": 1}),
        # «Oso 2» had absorbed «Oso 3», and that merge still stands.
        (
            (_Vote("Oso 3"), _Vote("Oso 2")),
            ("Oso 2", "Oso 3"),
            False,
            False,
            {"Oso 1": 0, "Oso 2": 1, "Oso 3": 0},
        ),
        # «Oso 3» absorbed «Oso 2» after the undoing, and both acts arrived.
        ((_Vote("Oso 2"), _Vote("Oso 3")), None, True, True, {"Oso 1": 0, "Oso 3": 1}),
    ],
    ids=["a new merge waits too", "an earlier merge stands", "a new merge arrived"],
)
# pylint: disable-next=too-many-arguments  # One history of merges has these parts.
def test_sightings_follow_every_merge_of_both_individuals(  # noqa: PLR0913  # One history's parts.
    tmp_path: Path,
    votes: tuple[_Vote, ...],
    first: tuple[str, str] | None,
    sighted: dict[str, int],
    *,
    merged_again: bool,
    arrived: bool,
) -> None:
    with _undone_merge(tmp_path, votes, first=first) as undone:
        if merged_again:
            undone.absorb("Oso 3", "Oso 2")
        if arrived:
            undone.scene.land()

        assert {code: undone.used(code) for code in sighted} == sighted


def test_a_query_that_reads_several_individuals_judges_a_waiting_undoing_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A list judges each affected field once, however many individuals it holds (QA-6).
    judged: list[None] = []

    def counted(connection: sqlite3.Connection, experts: ExpertsInForce | None) -> list[FieldAhead]:
        judged.append(None)
        return fields_ahead(connection, experts)

    with _undone_merge(tmp_path, _BOTH_SECOND) as undone:
        monkeypatch.setattr(individual_reads, "fields_ahead", counted)
        service = undone.scene.scene.world.service
        species = undone.scene.scene.catalogue.species
        pair = IndividualMerge(
            kept=undone.bears["Oso 1"],
            absorbed=undone.bears["Oso 3"],
            characteristics=frozenset(),
            description="",
        )
        times = []
        for query in (
            lambda: service.list_individuals(undone.expert, species, set()),
            undone.merged,
            lambda: service.get_merge_refusal(undone.expert, pair),
        ):
            judged.clear()
            query()
            times.append(len(judged))

        assert times == [1, 1, 1]


def test_a_sighting_that_a_waiting_undoing_gives_back_no_longer_keeps_the_code_apart(
    tmp_path: Path,
) -> None:
    with _undone_merge(tmp_path, _BOTH_SECOND) as undone:
        world = undone.scene.scene.world
        third = undone.bears["Oso 3"]
        on_track(world, third, TrackId(uuid.uuid4()), undone.scene.scene.sequence)

        refused = [
            world.service.get_merge_refusal(
                undone.expert,
                IndividualMerge(
                    kept=undone.bears[code],
                    absorbed=third,
                    characteristics=frozenset(),
                    description="",
                ),
            )
            is not None
            for code in ("Oso 1", "Oso 2")
        ]

        assert refused == [False, True]


def test_a_track_that_ended_is_no_sighting_while_an_undoing_waits(tmp_path: Path) -> None:
    with _undone_merge(tmp_path, _BOTH_SECOND) as undone:
        world = undone.scene.scene.world
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO removal_record (id, removed, arrived_at) VALUES (?, ?, NULL)",
                (str(uuid.uuid4()), str(undone.scene.scene.track)),
            )

        assert [each.sightings for each in undone.merged()] == [(), ()]


@pytest.mark.parametrize(("arrived_at", "deleted"), [(SEEN_AT.isoformat(), True), (None, False)])
def test_a_removed_track_keeps_no_individual_from_deletion_once_its_removal_arrives(
    catalogue: Catalogue, arrived_at: str | None, *, deleted: bool
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    track, _ = sighting(catalogue.world, oso)
    _end(catalogue, track, arrived_at=arrived_at)

    service = catalogue.world.service
    assert service.get_individual_detail(EXPERT, oso).sightings == ()
    assert service.get_individual_use(EXPERT, oso).sightings == 0
    service.delete_individual(EXPERT, oso)
    for act in catalogue.world.outbox.appended:
        catalogue.world.arrive(*act)

    # The arrival judges by the removals that arrived, alike on every computer (D-1091).
    ((deleted_at,),) = catalogue.world.rows(
        "SELECT deleted_at FROM individual WHERE id = ?", str(oso)
    )
    assert (deleted_at is not None) is deleted


def test_only_counted_answers_of_fields_not_yet_final_wait_and_each_sequence_counts_once(
    catalogue: Catalogue,
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    waiting = answered(catalogue.world, oso)
    answered(catalogue.world, oso, sequence=waiting)
    answered(catalogue.world, oso, counted=False)
    answered(catalogue.world, oso, state=FieldState.FINAL)

    detail = catalogue.world.service.get_individual_detail(EXPERT, oso)

    assert detail.sequences_with_pending_answers == 1


def test_a_deletion_notes_a_species_correction_only_for_another_species(
    catalogue: Catalogue,
) -> None:
    service = catalogue.world.service
    removals = {}
    for code, species in (("Oso 1", str(catalogue.species)), ("Oso 2", str(uuid.uuid4()))):
        oso = catalogue.individual(catalogue.draft(code))
        track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
        answered(catalogue.world, oso, track=track, sequence=sequence, counted=False)
        final_species(catalogue.world, track, sequence, species)
        # A field of another kind, Final on a value that is no species, notes nothing.
        other_value = str(uuid.uuid4())
        final_field(catalogue.world, track, sequence, other_value, FieldKind.LIST_OF_VALUES)
        service.delete_individual(EXPERT, oso)
        removals[code] = service.get_individual_removal(EXPERT, oso).species_corrected

    assert removals == {"Oso 1": False, "Oso 2": True}


def test_a_deletion_notes_no_correction_while_the_species_field_is_not_final(
    catalogue: Catalogue,
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    answered(catalogue.world, oso, track=track, sequence=sequence, counted=False)
    final_species(catalogue.world, track, sequence, str(uuid.uuid4()))
    with catalogue.world.own.transaction() as connection:
        # The judge deletes the values of a field that leaves Final (D-184).
        connection.execute("UPDATE field_of_a_sequence SET state = ?", (FieldState.OPEN.value,))
        connection.execute("DELETE FROM field_of_a_sequence_final_values")
    catalogue.world.service.delete_individual(EXPERT, oso)

    removal = catalogue.world.service.get_individual_removal(EXPERT, oso)

    assert not removal.species_corrected


def test_a_deletion_notes_an_experts_correction_while_the_species_stays_open(
    catalogue: Catalogue,
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    answered(catalogue.world, oso, track=track, sequence=sequence, counted=False)
    final_species(catalogue.world, track, sequence, str(uuid.uuid4()))
    correct_species(catalogue.world, sequence)
    catalogue.world.service.delete_individual(EXPERT, oso)

    removal = catalogue.world.service.get_individual_removal(EXPERT, oso)

    assert removal.species_corrected


def test_an_answer_on_an_animal_that_left_the_species_waits_for_nothing(
    catalogue: Catalogue,
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    answered(catalogue.world, oso, track=track, sequence=sequence)
    before = catalogue.world.service.get_individual_detail(EXPERT, oso)
    final_species(catalogue.world, track, sequence, str(uuid.uuid4()))
    species_stops(catalogue.world, oso)

    after = catalogue.world.service.get_individual_detail(EXPERT, oso)

    assert (before.sequences_with_pending_answers, after.sequences_with_pending_answers) == (1, 0)


def test_the_queries_refuse_an_identifier_that_names_nothing_of_the_catalogue(
    catalogue: Catalogue,
) -> None:
    service = catalogue.world.service
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    other = Catalogue(catalogue.world)

    with pytest.raises(UnknownIdentifierError):
        service.get_individual_removal(EXPERT, oso)
    with pytest.raises(UnknownIdentifierError):
        service.get_code_proposal(EXPERT, catalogue.species, "Oso 9")
    with pytest.raises(UnknownIdentifierError):
        service.get_individual_by_code(EXPERT, other.species, "Oso 1")
    with pytest.raises(UnknownIdentifierError):
        service.list_individuals(EXPERT, catalogue.species, {CharacteristicId(uuid.uuid4())})
    with pytest.raises(UnknownIdentifierError):
        service.list_merges(EXPERT, IndividualId(uuid.uuid4()))
    with pytest.raises(UnknownIdentifierError):
        service.get_individual_use(EXPERT, IndividualId(uuid.uuid4()))


def test_the_searches_of_a_species_no_longer_told_apart_are_refused(catalogue: Catalogue) -> None:
    catalogue.individual(catalogue.draft("Oso 1"))
    with catalogue.world.own.transaction() as connection:
        connection.execute("UPDATE species SET identified_individually = 0")
    service = catalogue.world.service

    with pytest.raises(UnknownIdentifierError):
        service.list_individuals(EXPERT, catalogue.species, set())
    with pytest.raises(UnknownIdentifierError):
        service.get_individual_by_code(EXPERT, catalogue.species, "Oso 1")
    with pytest.raises(UnknownIdentifierError):
        service.get_code_proposal(EXPERT, catalogue.species, "Oso 1")


def test_the_queries_refuse_a_species_not_told_apart_and_an_individual_without_a_code(
    catalogue: Catalogue,
) -> None:
    proposal = IndividualId(uuid.uuid4())
    with catalogue.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO individual (id, code, confirmed, state, sighting_count, species,"
            " version, record) VALUES (?, NULL, 0, ?, 0, ?, 1, ?)",
            (
                str(proposal),
                IndividualState.PROPOSED.value,
                str(catalogue.species),
                str(uuid.uuid4()),
            ),
        )
    service = catalogue.world.service

    with pytest.raises(UnknownIdentifierError):
        service.list_characteristics(EXPERT, SpeciesId(uuid.uuid4()))
    with pytest.raises(UnknownIdentifierError):
        service.get_individual(EXPERT, proposal)


def test_the_sightings_come_in_the_order_in_which_the_cameras_saw_the_individual(
    catalogue: Catalogue,
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    # The later sighting takes the lower identifier, so only its time can put it last.
    for number, hours in enumerate((3, 2, 1), start=1):
        sequence = SequenceId(uuid.uuid4())
        on_track(catalogue.world, oso, TrackId(uuid.UUID(int=number)), sequence)
        seen_at = SEEN_AT + dt.timedelta(hours=hours)
        describe(catalogue.world, sequence, station="EST07", seen_at=seen_at)

    shown = catalogue.world.service.get_individual_detail(EXPERT, oso).sightings

    assert [sighting.seen_at.hour - SEEN_AT.hour for sighting in shown] == [1, 2, 3]


def test_a_photo_that_stands_marked_not_public_shows_so(catalogue: Catalogue) -> None:
    photos = (PhotoUpload(file="left.jpg", flank=Flank.LEFT),)
    oso = catalogue.individual(catalogue.draft("Oso 1", photos=photos))
    medium = catalogue.medium_of(oso, Flank.LEFT)
    with catalogue.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO not_public_mark (id, lifted, medium) VALUES (?, 0, ?)",
            (str(uuid.uuid4()), str(medium)),
        )

    (photo,) = catalogue.world.service.get_individual(EXPERT, oso).photos

    assert not photo.file_public


def test_a_coordinator_who_opens_an_individual_misses_no_flank_with_a_retained_photo(
    catalogue: Catalogue,
) -> None:
    coordinator = catalogue.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
    photos = (PhotoUpload(file="left.jpg", flank=Flank.LEFT),)
    oso = catalogue.individual(catalogue.draft("Oso 1", photos=photos))
    catalogue.world.media.states[catalogue.medium_of(oso, Flank.LEFT)] = FileState.RETAINED

    flanks = {
        role: catalogue.world.service.get_individual_detail(person, oso).flanks_without_photo
        for role, person in ((Role.EXPERT, EXPERT), (Role.COORDINATOR, coordinator))
    }

    assert flanks == {Role.EXPERT: {Flank.LEFT, Flank.RIGHT}, Role.COORDINATOR: {Flank.RIGHT}}


def test_a_sighting_shows_no_band_without_an_altitude_and_an_erasure_reason_only_once_erased(
    catalogue: Catalogue,
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    _, sequence = sighting(catalogue.world, oso, media=2)
    described = catalogue.world.consult.descriptions[sequence]
    catalogue.world.reads.bands.clear()
    erased, retained = described.media
    catalogue.world.consult.descriptions[sequence] = dataclasses.replace(
        described,
        media=(
            dataclasses.replace(erased, state=FileState.ERASED, erase_reason="a ranger asked"),
            dataclasses.replace(retained, state=FileState.RETAINED, erase_reason="a ranger asked"),
        ),
    )

    (seen,) = catalogue.world.service.get_individual_detail(EXPERT, oso).sightings

    assert seen.height_band is None
    assert [medium.erase_reason for medium in seen.media] == ["a ranger asked", None]


def test_deriving_another_field_of_a_track_keeps_the_individual_that_the_track_names(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = IdentifyingScene.take(world)
        oso = scene.scene.individual("Oso 1")
        for name in ("Ana", "Berta"):
            expert = scene.person(name, Role.EXPERT)
            scene.vote(expert, oso, role=Role.EXPERT)
        ((row,),) = world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND track = ?",
            str(scene.scene.species_field),
            str(scene.scene.track),
        )

        with world.own.transaction() as connection:
            FieldStates(connection).derive(FieldOfASequenceId(uuid.UUID(str(row))))

        named = world.rows("SELECT individual FROM track WHERE id = ?", str(scene.scene.track))
        assert named == [(str(oso),)]


def test_an_answer_naming_an_individual_of_a_species_its_animal_left_keeps_nothing(
    catalogue: Catalogue,
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    answered(catalogue.world, oso, track=track, sequence=sequence)
    final_species(catalogue.world, track, sequence, str(uuid.uuid4()))
    species_stops(catalogue.world, oso)
    with catalogue.world.own.transaction() as connection:
        connection.execute("UPDATE observation SET arrived_at = ?", (SEEN_AT.isoformat(),))

    counted = _counted_answers(catalogue, oso)
    catalogue.world.service.delete_individual(EXPERT, oso)

    # The review screen shows the answer as not counted, so it holds back no deletion, neither on
    # her computer nor at the arrival of the deletion (D-865).
    assert counted == [False]
    assert catalogue.world.service.get_individual_removal(EXPERT, oso).species_corrected
    assert not CatalogueRows(catalogue.world.own.connection).is_named(oso)


@pytest.mark.parametrize(
    "change",
    [{"assignment": "held"}, {"counted": False}, {"arrived": False}],
    ids=["work through an assignment", "an answer that does not count", "a waiting correction"],
)
def test_an_answer_names_its_individual_until_a_correction_of_the_species_counts(
    catalogue: Catalogue, change: dict[str, Any]
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    answered(catalogue.world, oso, track=track, sequence=sequence)
    final_species(catalogue.world, track, sequence, str(uuid.uuid4()))

    correct_species(catalogue.world, sequence, **change)

    assert _counted_answers(catalogue, oso) == [True]


@pytest.mark.parametrize("named", [True, False], ids=["she agreed", "she named no species"])
def test_only_an_expert_who_names_another_species_takes_a_sighting_from_an_individual(
    catalogue: Catalogue, *, named: bool
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    answered(catalogue.world, oso, track=track, sequence=sequence)
    final_species(catalogue.world, track, sequence, str(catalogue.species))

    # The species is Open again, although no expert named another species than the individual's.
    correct_species(catalogue.world, sequence, named=catalogue.species)
    if not named:
        with catalogue.world.own.transaction() as connection:
            connection.execute(
                "DELETE FROM observation_values WHERE field_value = ?", (str(catalogue.species),)
            )

    assert _counted_answers(catalogue, oso) == [True]
    with pytest.raises(IndividualStillCounted):
        catalogue.world.service.delete_individual(EXPERT, oso)


def test_the_species_of_another_animal_takes_no_vote_from_an_individual(
    catalogue: Catalogue,
) -> None:
    oso = catalogue.individual(catalogue.draft("Oso 1"))
    sequence = SequenceId(uuid.uuid4())
    answered(catalogue.world, oso, track=TrackId(uuid.uuid4()), sequence=sequence)

    final_species(catalogue.world, TrackId(uuid.uuid4()), sequence, str(uuid.uuid4()))

    assert _counted_answers(catalogue, oso) == [True]


def _counted_answers(catalogue: Catalogue, individual: IndividualId) -> list[bool]:
    """Tell of each answer that names the individual whether the review screen counts it."""
    ((row,),) = catalogue.world.rows(
        "SELECT field_of_a_sequence FROM observation WHERE named_individual = ?", str(individual)
    )
    with catalogue.world.own.transaction() as connection:
        shown = ReviewReads(connection).answers_on(FieldOfASequenceId(uuid.UUID(str(row))))
    return [each.counted for each in shown]
