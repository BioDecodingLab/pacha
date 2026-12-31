"""Since when a species that the consensus rule marks sensitive protects a station.

One photo stands at ST22 in sequence 40, and each case lands records about the deer, which the
scene's version 2 leaves unmarked. The minutes count from the world's clock, and each expected
minute follows by hand from the records of its case (D-949, D-698, D-1095, D-370). A version, a
setting and a merge are signed ten minutes before the minute that a case gives, at which they
arrive, so each case tells the arrival, which counts, from the signature.
"""

import uuid
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.tables import SpeciesNamingRow, SpeciesVersionRow
from pacha.shared_kernel.dtos import StationPositionChange
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ObservationFieldId, RecordId, SequenceId, SpeciesId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.views import OwnerFile, StationView
from tests.support.field_register_reactions import (
    BEFORE_THE_ACTS,
    DEER,
    PACA,
    Placed,
    Scene,
    answer,
    arrive,
    arrive_waiting,
    at,
    guess,
    hand,
    ident,
    listed,
    medium,
    protected_since,
    replaced,
    rule_version,
    setting,
)

COATI: Final = SpeciesId(uuid.UUID("0190f2a4-0000-7000-8000-000000008003"))
"""A third species, which a merge or a split gives the list."""
_ANOTHER_FIELD: Final = ObservationFieldId(ident(9102))
_ON_THE_WAY: Final = 10
"""The minutes between the signature of a version, a setting or a merge and its arrival."""


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[Scene]:
    with Scene.open(tmp_path) as scene:
        hand(scene.world, medium(scene.world, 1, Placed(scene.first, sequence=40), 0))
        arrive(scene.world, listed(scene.world, COATI), minute=BEFORE_THE_ACTS + 1)
        arrive_waiting(scene.world, minute=1)
        yield scene


def _answered_in(scene: Scene, sequence: int, minute: int, species: SpeciesId) -> None:
    arrive(scene.world, answer(scene.world, sequence, minute, species), minute=minute)


def _answered(scene: Scene, minute: int, species: SpeciesId = DEER) -> None:
    _answered_in(scene, 40, minute, species)


def _version(scene: Scene, replaces: int, *marked: SpeciesId, minute: int) -> RecordId:
    made = rule_version(scene.world, replaces, *marked, minute=minute - _ON_THE_WAY)
    arrive(scene.world, made, minute=minute)
    return made.identifier


def _replaced(
    scene: Scene, *by: SpeciesId, minute: int, over: RecordId | None = None, old: SpeciesId = DEER
) -> RecordId:
    made = replaced(scene.world, old, *by, minute=minute - _ON_THE_WAY, supersedes=over)
    arrive(scene.world, made, minute=minute)
    return made.identifier


# Rule 3: a naming protects from its own time, or from the start of the mark when that is later.


def _an_answer_before_the_mark(scene: Scene) -> None:
    _answered(scene, 10)
    _version(scene, 2, DEER, minute=30)


def _a_guess_before_the_mark(scene: Scene) -> None:
    arrive(scene.world, guess(scene.world, 40, 10, DEER), minute=10)
    _version(scene, 2, DEER, minute=30)


def _an_answer_while_marked(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=30)
    _answered(scene, 45)


def _an_answer_after_the_mark_ended(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=30)
    _version(scene, 3, minute=60)
    _answered(scene, 75)


def _an_answer_when_the_mark_ends(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=30)
    _version(scene, 3, minute=60)
    _answered(scene, 60)


def _an_answer_of_the_mark_that_arrives_after_its_end(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=30)
    _version(scene, 3, minute=60)
    arrive(scene.world, answer(scene.world, 40, 45, DEER), minute=75)


def _an_answer_before_a_mark_that_ended_since(scene: Scene) -> None:
    _answered(scene, 10)
    _version(scene, 2, DEER, minute=30)
    _version(scene, 3, minute=60)


def _an_answer_between_two_marks(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=30)
    _version(scene, 3, minute=60)
    _answered(scene, 75)
    _version(scene, 4, DEER, minute=90)


def _a_waiting_answer_of_a_moment_after_the_mark_ended(scene: Scene) -> None:
    # The answer waits on this computer while the version that ended the mark is on its way.
    _version(scene, 2, DEER, minute=30)
    hand(scene.world, answer(scene.world, 40, 75, DEER))
    _version(scene, 3, minute=60)


def _two_answers_while_marked(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=30)
    _answered(scene, 45)
    _answered(scene, 50)
    _version(scene, 3, DEER, minute=60)


def _an_earlier_answer_that_arrives_after_a_later_one(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=30)
    _answered(scene, 50)
    arrive(scene.world, answer(scene.world, 40, 45, DEER), minute=55)


# Rule 2: which versions count, and a setting marks no species.


def _a_version_that_lost_to_an_earlier_one(scene: Scene) -> None:
    _answered(scene, 10)
    _version(scene, 2, PACA, minute=30)
    _version(scene, 2, DEER, minute=40)


def _a_version_over_one_that_nobody_signed(scene: Scene) -> None:
    _answered(scene, 10)
    _version(scene, 3, DEER, minute=30)


def _a_version_that_waits(scene: Scene) -> None:
    _answered(scene, 10)
    hand(scene.world, rule_version(scene.world, 2, DEER, minute=30))


def _a_refused_version(scene: Scene) -> None:
    _answered(scene, 10)
    made = rule_version(scene.world, 2, DEER, minute=30)
    arrive(scene.world, made, minute=30, verdict=Verdict.NOT_COUNTED)


def _a_setting_that_marks_a_species_which_replaces_none(scene: Scene) -> None:
    # An expert signs this record, and only a coordinator marks a species (UC-37, D-949).
    _answered(scene, 10)
    rule = _version(scene, 2, minute=15)
    made = setting(scene.world, rule, DEER, 30 - _ON_THE_WAY)
    arrive(scene.world, made, minute=30)


# Rule 4: what a merge and a split make an answer name.


def _a_merge_into_a_marked_species(scene: Scene) -> None:
    _answered(scene, 10)
    _replaced(scene, PACA, minute=30)


def _a_merge_that_waits(scene: Scene) -> None:
    _answered(scene, 10)
    hand(scene.world, replaced(scene.world, DEER, PACA, minute=30))


def _a_merge_into_a_species_whose_mark_ended(scene: Scene) -> None:
    # The paca's mark lasted at the answer's time, when nothing had named the paca yet.
    _answered(scene, 10)
    _version(scene, 2, minute=20)
    _replaced(scene, PACA, minute=30)


def _an_answer_with_the_merged_value(scene: Scene) -> None:
    _replaced(scene, PACA, minute=30)
    _answered(scene, 45)


def _an_answer_with_a_marked_value_that_was_merged(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=20)
    _replaced(scene, COATI, minute=30)
    _answered(scene, 45)


def _an_answer_with_a_species_split_from_a_marked_one(scene: Scene) -> None:
    # No setting of the new species arrives, so its mark comes from the deer that it replaces.
    _version(scene, 2, DEER, minute=20)
    _replaced(scene, COATI, PACA, minute=30)
    _answered(scene, 45, COATI)


def _an_answer_with_the_new_species_before_its_split(scene: Scene) -> None:
    # The mark starts at the split, so the earlier answer protects from that moment (FR9-10).
    _version(scene, 2, DEER, minute=20)
    _answered(scene, 25, COATI)
    _replaced(scene, COATI, PACA, minute=30)


def _an_answer_with_a_species_that_no_record_listed_yet(scene: Scene) -> None:
    # Neither the split nor the record of the new species has arrived when the answer does.
    unlisted = SpeciesId(ident(8004))
    _version(scene, 2, DEER, minute=20)
    _answered(scene, 25, unlisted)
    _replaced(scene, unlisted, PACA, minute=30)


def _a_guess_with_a_species_that_no_record_listed_yet(scene: Scene) -> None:
    unlisted = SpeciesId(ident(8004))
    _version(scene, 2, DEER, minute=20)
    arrive(scene.world, guess(scene.world, 40, 25, unlisted), minute=25)
    _replaced(scene, unlisted, PACA, minute=30)


def _an_answer_with_a_new_species_whose_own_record_arrives_last(scene: Scene) -> None:
    # The version arrives after the split, so only the new species' own record gives the mark.
    new = SpeciesId(ident(8004))
    _answered(scene, 10, new)
    _replaced(scene, new, minute=20)
    _version(scene, 2, DEER, minute=30)
    arrive(scene.world, listed(scene.world, new, 15), minute=40)


def _an_answer_after_a_species_that_says_it_replaced_itself(scene: Scene) -> None:
    # Only a changed copy of PACHA writes the last record. The register must still handle the
    # records behind it (D-370).
    new = SpeciesId(ident(8004))
    _version(scene, 2, DEER, minute=20)
    _replaced(scene, new, minute=25)
    own = listed(scene.world, new, 15)
    forged = own.model_copy(
        update={
            "superseded_record": own.identifier,
            "body": {**own.body, "replaced_by": [str(new)]},
        }
    )
    arrive(scene.world, forged, minute=30)
    _answered(scene, 45)


def _an_answer_with_a_species_of_a_split_that_lost_to_a_rival(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=20)
    _replaced(scene, PACA, minute=25)
    _replaced(scene, COATI, minute=30)
    _answered(scene, 45, COATI)


def _an_answer_with_a_species_split_from_one_whose_mark_ended(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=20)
    _version(scene, 3, minute=25)
    _replaced(scene, COATI, PACA, minute=30)
    _answered(scene, 45, COATI)


def _an_answer_after_a_version_left_the_new_species_out(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=20)
    split = _replaced(scene, COATI, PACA, minute=30)
    _version(scene, 3, DEER, minute=60)
    # A later version of the deer names what replaced it again, and adds nothing.
    _replaced(scene, COATI, PACA, minute=65, over=split)
    _answered(scene, 75, COATI)


def _a_chain_of_two_merges(scene: Scene) -> None:
    _answered(scene, 10, COATI)
    _replaced(scene, DEER, minute=20, old=COATI)
    _replaced(scene, PACA, minute=30)


def _a_chain_whose_second_merge_arrived_first(scene: Scene) -> None:
    _answered(scene, 10, COATI)
    _replaced(scene, PACA, minute=20)
    _replaced(scene, DEER, minute=30, old=COATI)


def _a_chain_whose_last_species_a_version_marks(scene: Scene) -> None:
    _answered(scene, 10, COATI)
    _replaced(scene, DEER, minute=20, old=COATI)
    _version(scene, 2, DEER, minute=30)


def _a_split_into_two_marked_species(scene: Scene) -> None:
    _answered(scene, 10)
    _version(scene, 2, PACA, COATI, minute=20)
    _replaced(scene, PACA, COATI, minute=30)


def _a_merge_that_arrived_after_a_rival(scene: Scene) -> None:
    _answered(scene, 10)
    _replaced(scene, COATI, minute=20)
    _replaced(scene, PACA, minute=30)


def _a_merge_over_a_version_that_does_not_count(scene: Scene) -> None:
    _answered(scene, 10)
    _replaced(scene, COATI, minute=20)
    lost = _replaced(scene, minute=25)
    _replaced(scene, PACA, minute=30, over=lost)


def _a_later_version_that_repeats_the_merge(scene: Scene) -> None:
    _answered(scene, 10)
    merge = _replaced(scene, PACA, minute=30)
    _replaced(scene, PACA, minute=40, over=merge)


def _a_merge_after_a_change_of_name(scene: Scene) -> None:
    _answered(scene, 10)
    renamed = _replaced(scene, minute=20)
    _replaced(scene, PACA, minute=30, over=renamed)


def _a_merge_that_arrives_before_the_change_of_name_that_it_follows(scene: Scene) -> None:
    _answered(scene, 10)
    renamed = replaced(scene.world, DEER, minute=5)
    _replaced(scene, PACA, minute=20, over=renamed.identifier)
    arrive(scene.world, renamed, minute=30)


def _a_split_that_a_later_version_adds_one_value_to(scene: Scene) -> None:
    _answered(scene, 10)
    split = _replaced(scene, COATI, SpeciesId(ident(8004)), minute=20)
    _replaced(scene, COATI, SpeciesId(ident(8004)), PACA, minute=30, over=split)


_ACTS: Final[Sequence[tuple[Callable[[Scene], None], int | None]]] = [
    (_an_answer_before_the_mark, 30),
    (_a_guess_before_the_mark, 30),
    (_an_answer_while_marked, 45),
    (_an_answer_after_the_mark_ended, None),
    (_an_answer_when_the_mark_ends, None),
    (_an_answer_of_the_mark_that_arrives_after_its_end, 45),
    (_an_answer_before_a_mark_that_ended_since, 30),
    (_an_answer_between_two_marks, 90),
    (_a_waiting_answer_of_a_moment_after_the_mark_ended, None),
    (_two_answers_while_marked, 45),
    (_an_earlier_answer_that_arrives_after_a_later_one, 45),
    (_a_version_that_lost_to_an_earlier_one, None),
    (_a_version_over_one_that_nobody_signed, None),
    (_a_version_that_waits, None),
    (_a_refused_version, None),
    (_a_setting_that_marks_a_species_which_replaces_none, None),
    (_a_merge_into_a_marked_species, 30),
    (_a_merge_that_waits, None),
    (_a_merge_into_a_species_whose_mark_ended, None),
    (_an_answer_with_the_merged_value, 45),
    (_an_answer_with_a_marked_value_that_was_merged, 45),
    (_an_answer_with_a_species_split_from_a_marked_one, 45),
    (_an_answer_with_the_new_species_before_its_split, 30),
    (_an_answer_with_a_species_that_no_record_listed_yet, 30),
    (_a_guess_with_a_species_that_no_record_listed_yet, 30),
    (_an_answer_with_a_new_species_whose_own_record_arrives_last, 40),
    (_an_answer_after_a_species_that_says_it_replaced_itself, 45),
    (_an_answer_with_a_species_of_a_split_that_lost_to_a_rival, 45),
    (_an_answer_with_a_species_split_from_one_whose_mark_ended, None),
    (_an_answer_after_a_version_left_the_new_species_out, None),
    (_a_chain_of_two_merges, 30),
    (_a_chain_whose_second_merge_arrived_first, 30),
    (_a_chain_whose_last_species_a_version_marks, 30),
    (_a_split_into_two_marked_species, None),
    (_a_merge_that_arrived_after_a_rival, None),
    (_a_merge_over_a_version_that_does_not_count, None),
    (_a_later_version_that_repeats_the_merge, 30),
    (_a_merge_after_a_change_of_name, 30),
    (_a_merge_that_arrives_before_the_change_of_name_that_it_follows, 20),
    (_a_split_that_a_later_version_adds_one_value_to, 30),
]
"""What reached the register, with the minute from which it protects the station."""


@pytest.mark.parametrize(("acts", "protected_from"), _ACTS)
def test_a_naming_protects_from_its_time_or_the_later_start_of_the_mark(
    scene: Scene, acts: Callable[[Scene], None], protected_from: int | None
) -> None:
    acts(scene)

    since = protected_since(scene.world, scene.world.station_of(scene.first))
    assert since == (None if protected_from is None else at(protected_from))


def test_a_photo_that_moved_before_the_mark_protects_the_station_where_it_stands_then(
    scene: Scene,
) -> None:
    world = scene.world
    _answered(scene, 10)
    hand(world, medium(world, 1, Placed(scene.second, sequence=43), 20))

    _version(scene, 2, DEER, minute=30)

    assert protected_since(world, world.station_of(scene.first)) is None
    assert protected_since(world, world.station_of(scene.second)) == at(30)


def test_a_photo_that_left_the_sequence_before_the_answer_protects_no_station(
    scene: Scene,
) -> None:
    world = scene.world
    hand(world, medium(world, 1, Placed(scene.second, sequence=43), 5))

    _answered(scene, 10, PACA)

    assert protected_since(world, world.station_of(scene.first)) is None
    assert protected_since(world, world.station_of(scene.second)) is None


def test_a_photo_that_joins_the_sequence_after_the_answer_protects_only_the_station_it_joins(
    scene: Scene,
) -> None:
    # The photo stood at ST23 when the answer came, in a sequence where nobody named the paca.
    world = scene.world
    arrive(world, medium(world, 2, Placed(scene.second, sequence=43), 0), minute=2)
    _answered_in(scene, 41, 10, PACA)

    hand(world, medium(world, 2, Placed(scene.first, sequence=41), 20))

    assert protected_since(world, world.station_of(scene.first)) == at(20)
    assert protected_since(world, world.station_of(scene.second)) is None


def test_the_first_answer_at_a_station_decides_after_a_later_version_too(scene: Scene) -> None:
    world = scene.world
    arrive(world, medium(world, 2, Placed(scene.first, sequence=41), 0), minute=2)
    _answered_in(scene, 41, 20, PACA)
    _answered_in(scene, 40, 35, PACA)

    _version(scene, 2, PACA, minute=60)

    assert protected_since(world, world.station_of(scene.first)) == at(20)


def test_a_late_answer_with_two_species_protects_from_the_first_that_protects(scene: Scene) -> None:
    # The station counts as protected from 25. The late answer of 20 names the paca, marked since
    # before the acts, and the deer, marked only from 30.
    world = scene.world
    arrive(world, medium(world, 2, Placed(scene.first, sequence=41), 0), minute=2)
    _answered_in(scene, 41, 25, PACA)
    _version(scene, 2, PACA, DEER, minute=30)

    arrive(world, answer(world, 40, 20, PACA, DEER), minute=45)

    assert protected_since(world, world.station_of(scene.first)) == at(20)


def test_the_first_flagged_guess_of_a_sequence_decides_after_a_later_version_too(
    scene: Scene,
) -> None:
    world = scene.world
    for minute in (20, 30):
        arrive(world, guess(world, 40, minute, None, flagged=1), minute=minute)

    _version(scene, 2, PACA, minute=60)

    assert protected_since(world, world.station_of(scene.first)) == at(20)


def test_the_register_keeps_no_value_of_an_answer_that_is_not_a_species(scene: Scene) -> None:
    # The other value could belong to a restricted field, whose answers stay with its readers.
    made = answer(scene.world, 40, 10, ident(6001), DEER, field=_ANOTHER_FIELD)

    arrive(scene.world, made, minute=10)

    assert [row.species for row in scene.world.rows(SpeciesNamingRow)] == [str(DEER)]


def test_the_register_keeps_no_version_of_a_value_that_is_not_a_species(scene: Scene) -> None:
    other = SpeciesId(ident(6001))

    arrive(
        scene.world, replaced(scene.world, other, PACA, minute=10, field=_ANOTHER_FIELD), minute=10
    )

    assert scene.world.rows(SpeciesVersionRow) == []


# What the rule page's preview reads: the stations that a species would protect from now on.


def _stations_under(scene: Scene, species: SpeciesId) -> list[StationPositionChange]:
    view = StationView(OwnerFile.of(scene.world.folder, Module.FIELD_REGISTER))
    return view.positions_under(species)


def _change(station: str, from_km: int) -> StationPositionChange:
    return StationPositionChange(station=station, from_km=from_km, to_km=11)


def test_the_view_lists_each_station_of_a_species_once_with_its_precision_now(
    scene: Scene,
) -> None:
    # The deer was named twice at ST22 and once at ST23, which the paca protects already.
    world = scene.world
    hand(world, medium(world, 2, Placed(scene.second, sequence=41), 0))
    hand(world, medium(world, 3, Placed(scene.first, sequence=42), 0))
    for sequence, species in ((41, PACA), (41, DEER), (40, DEER), (42, DEER)):
        arrive(world, answer(world, sequence, 10, species), minute=10 + sequence)

    assert _stations_under(scene, DEER) == [_change("ST22", 1), _change("ST23", 11)]
    assert _stations_under(scene, COATI) == []


def test_the_view_lists_the_station_where_a_named_photo_stands_now(scene: Scene) -> None:
    _answered(scene, 10)
    hand(scene.world, medium(scene.world, 1, Placed(scene.second, sequence=43), 20))

    assert _stations_under(scene, DEER) == [_change("ST23", 1)]


def test_the_view_leaves_out_a_photo_that_left_its_sequence_before_the_answer(
    scene: Scene,
) -> None:
    hand(scene.world, medium(scene.world, 1, Placed(scene.second, sequence=43), 5))
    _answered(scene, 10)

    assert _stations_under(scene, DEER) == []


def test_the_view_counts_the_answers_of_the_species_that_a_merge_joined(scene: Scene) -> None:
    _answered(scene, 10, COATI)
    _replaced(scene, DEER, minute=20, old=COATI)

    assert _stations_under(scene, DEER) == [_change("ST22", 1)]


def test_the_view_follows_a_chain_of_merges(scene: Scene) -> None:
    _answered(scene, 10, COATI)
    _replaced(scene, DEER, minute=20, old=COATI)
    _replaced(scene, PACA, minute=30)

    assert _stations_under(scene, PACA) == [_change("ST22", 11)]


def test_the_view_counts_a_species_whose_record_still_waits(scene: Scene) -> None:
    # An expert adds a species and answers with it before either record leaves this computer.
    added = SpeciesId(ident(8005))
    hand(scene.world, listed(scene.world, added, 5), answer(scene.world, 40, 10, added))

    assert _stations_under(scene, added) == [_change("ST22", 1)]


def test_the_view_leaves_out_a_station_that_shows_no_position(scene: Scene) -> None:
    _answered(scene, 10)
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE station SET generalised_position = NULL")

    assert _stations_under(scene, DEER) == []


def _a_mark(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=30)


def _a_mark_after_the_naming(scene: Scene) -> None:
    _version(scene, 2, DEER, minute=60)


def _a_merge_after_the_mark_of_the_other_species_ended(scene: Scene) -> None:
    _version(scene, 2, PACA, minute=30)
    _version(scene, 3, minute=60)
    _replaced(scene, PACA, minute=100)


def _nothing(scene: Scene) -> None:
    del scene


def _no_position(scene: Scene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE station SET generalised_position = NULL")


def _moved_at(minute: int) -> Callable[[Scene], None]:
    def move(scene: Scene) -> None:
        hand(scene.world, medium(scene.world, 1, Placed(scene.second, sequence=43), minute))

    return move


def _another_medium_joins_the_sequence(scene: Scene) -> None:
    # The medium stood at the second station when the author named the species.
    hand(scene.world, medium(scene.world, 2, Placed(scene.second, sequence=43), 5))
    hand(scene.world, medium(scene.world, 2, Placed(scene.first, sequence=40), 50))


def _a_merge_alone(scene: Scene) -> None:
    # Nobody named the deer before, so the late answer alone brings the mark of the paca here.
    _replaced(scene, PACA, minute=30)


_LATE: Final = [
    (_a_mark, _nothing, ["ST22"]),
    (_a_mark, _moved_at(40), []),
    (_a_mark, _moved_at(50), ["ST22", "ST23"]),
    (_a_mark, _another_medium_joins_the_sequence, ["ST22"]),
    (_a_mark_after_the_naming, _moved_at(50), ["ST23"]),
    (_a_merge_alone, _nothing, ["ST22"]),
    (_a_merge_after_the_mark_of_the_other_species_ended, _nothing, []),
    (_an_answer_while_marked, _nothing, []),
    (_an_answer_after_the_mark_ended, _nothing, ["ST22"]),
    (_a_merge_that_arrived_after_a_rival, _nothing, []),
]


@pytest.mark.parametrize(("acts", "move", "expected"), _LATE)
def test_the_view_names_the_stations_that_a_late_answer_would_protect(
    scene: Scene,
    acts: Callable[[Scene], None],
    move: Callable[[Scene], None],
    expected: Sequence[str],
) -> None:
    acts(scene)
    move(scene)

    assert _if_named(scene) == [_change(station, 1) for station in expected]


@pytest.mark.parametrize(
    "move", [_nothing, _moved_at(40), _moved_at(50), _another_medium_joins_the_sequence]
)
@pytest.mark.parametrize("acts", [_nothing, _a_mark, _a_merge_alone, *(acts for acts, _ in _ACTS)])
def test_the_view_names_the_stations_that_the_register_protects_once_the_answer_counts(
    scene: Scene, acts: Callable[[Scene], None], move: Callable[[Scene], None]
) -> None:
    # Two parts of the code decide which stations a naming protects, so one checks the other.
    acts(scene)
    move(scene)
    before = _protected(scene)
    found = _if_named(scene)

    arrive(scene.world, answer(scene.world, 40, 45, DEER), minute=120)

    assert [change.station for change in found] == sorted(_protected(scene) - before)


def test_the_view_names_no_late_station_that_shows_no_position(scene: Scene) -> None:
    _a_mark(scene)
    _no_position(scene)

    assert _if_named(scene) == []


def _if_named(scene: Scene) -> list[StationPositionChange]:
    """Ask the view what an answer of minute 45 that names the deer in sequence 40 would change."""
    view = StationView(OwnerFile.of(scene.world.folder, Module.FIELD_REGISTER))
    return view.positions_if_named(DEER, SequenceId(ident(40)), at(45))


def _protected(scene: Scene) -> set[str]:
    stations = {"ST22": scene.first, "ST23": scene.second}
    world = scene.world
    return {
        code
        for code, deployment in stations.items()
        if protected_since(world, world.station_of(deployment)) is not None
    }
