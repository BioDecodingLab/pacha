"""The commands of the catalogue of individuals, through the real outbox, bus and file (UC-49)."""

import uuid
from pathlib import Path

import pytest

from pacha.annotation.errors import (
    CharacteristicAlreadyListed,
    IndividualChangedMeanwhile,
    IndividualCodeTaken,
    IndividualMergedOrDeleted,
    IndividualStillCounted,
    PhotoUnreadable,
)
from pacha.shared_kernel.dtos import IndividualChange
from pacha.shared_kernel.enumerations import Flank
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import CharacteristicId, IndividualId, SpeciesId
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import EXPERT, Catalogue, both_flanks


def test_a_deleted_individual_keeps_its_code_from_a_new_one(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1"))
        world.service.delete_individual(EXPERT, bear)

        with pytest.raises(IndividualCodeTaken):
            world.service.create_individual(EXPERT, catalogue.draft("Bear 1"))


def test_a_code_held_in_another_species_is_taken(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        catalogue.individual(catalogue.draft("Spot 1"))
        other = Catalogue(world, SpeciesId(uuid.uuid4()))

        with pytest.raises(IndividualCodeTaken):
            world.service.create_individual(EXPERT, other.draft("Spot 1"))

        assert len(world.rows("SELECT id FROM individual WHERE code = 'Spot 1'")) == 1


def test_an_empty_description_leaves_the_individual_without_one(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)

        bear = catalogue.individual(catalogue.draft("Bear 1", description=""))

        assert world.rows("SELECT description FROM individual WHERE id = ?", str(bear)) == [(None,)]


def test_one_sighting_is_enough_to_keep_an_individual(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1"))
        catalogue.sighting(bear)

        with pytest.raises(IndividualStillCounted):
            world.service.delete_individual(EXPERT, bear)

        assert world.rows("SELECT state FROM individual") == [("Confirmed",)]


def test_an_individual_without_sightings_can_be_deleted(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1"))

        world.service.delete_individual(EXPERT, bear)

        assert world.rows("SELECT state, code FROM individual") == [("Deleted", "Bear 1")]


def test_an_answer_that_no_longer_counts_does_not_keep_an_individual(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1"))
        catalogue.answer(bear, counted=False, arrived_at=None)

        world.service.delete_individual(EXPERT, bear)

        assert world.rows("SELECT state FROM individual WHERE id = ?", str(bear)) == [("Deleted",)]


def test_an_answer_that_still_counts_keeps_an_individual(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1"))
        catalogue.answer(bear, counted=True, arrived_at=None)

        with pytest.raises(IndividualStillCounted):
            world.service.delete_individual(EXPERT, bear)

        assert world.rows("SELECT state FROM individual WHERE id = ?", str(bear)) == [
            ("Confirmed",)
        ]


def test_a_merged_individual_cannot_be_deleted(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        kept = catalogue.individual(catalogue.draft("Bear 1"))
        absorbed = catalogue.individual(catalogue.draft("Bear 2"))
        # The merge of UC-49 V1 is a later task, so the test writes the active merge row that
        # its handler will write: no undo, and the second individual absorbed into the first.
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO merge (id, merged_at, undone_at, kept, absorbed)"
                " VALUES (?, '2030-01-01T00:00:00.000000+00:00', NULL, ?, ?)",
                (str(uuid.uuid4()), str(kept), str(absorbed)),
            )
        acts = len(world.outbox.appended)

        with pytest.raises(IndividualMergedOrDeleted):
            world.service.delete_individual(EXPERT, absorbed)

        assert len(world.outbox.appended) == acts


def test_a_photo_change_alone_makes_a_new_version(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1", photos=both_flanks()))
        right = catalogue.medium_of(bear, Flank.RIGHT)

        world.service.update_individual(EXPERT, catalogue.change(bear, best=right))
        world.service.update_individual(EXPERT, catalogue.change(bear, best=right))

        assert catalogue.version_of(bear) == 3
        assert [p[3] for p in catalogue.photos_of(bear) if p[2]] == [str(right)]
        # The second mark changes no photo, so its act holds the individual's version only.
        assert [r.type for r in world.outbox.appended[-1]] == ["Individual"]


def test_a_photo_marked_best_unmarks_the_one_marked_before(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1", photos=both_flanks()))
        left, right = catalogue.medium_of(bear, Flank.LEFT), catalogue.medium_of(bear, Flank.RIGHT)
        world.service.update_individual(EXPERT, catalogue.change(bear, best=left))

        world.service.update_individual(EXPERT, catalogue.change(bear, best=right))

        assert [(p[3], p[2]) for p in catalogue.photos_of(bear)] == [
            (str(left), 0),
            (str(right), 1),
        ]


def test_every_photo_replaced_in_one_change_leaves_the_catalogue(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1", photos=both_flanks()))
        left, right = catalogue.medium_of(bear, Flank.LEFT), catalogue.medium_of(bear, Flank.RIGHT)

        world.service.update_individual(
            EXPERT,
            catalogue.change(bear, photos=both_flanks()[:1], replaced=frozenset({left, right})),
        )

        shown = [p[3] for p in catalogue.photos_of(bear)]
        assert len(shown) == 1
        assert str(left) not in shown
        assert str(right) not in shown


def test_an_empty_corrected_description_clears_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1", description="a pale band"))

        world.service.update_individual(EXPERT, catalogue.change(bear, description=""))

        assert world.rows("SELECT description FROM individual WHERE id = ?", str(bear)) == [(None,)]


def test_a_change_of_the_description_alone_keeps_the_characteristics(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        marks = catalogue.characteristic("spectacle marks")
        bear = catalogue.individual(catalogue.draft("Bear 1", characteristics=frozenset({marks})))

        world.service.update_individual(
            EXPERT, catalogue.change(bear, description="a scar on its snout")
        )

        assert world.rows("SELECT characteristic FROM individual_characteristics") == [
            (str(marks),)
        ]
        assert world.rows("SELECT description, version FROM individual") == [
            ("a scar on its snout", 2)
        ]


def test_a_corrected_wording_shows_on_every_individual_that_carries_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        marks = catalogue.characteristic("spectacle marks")
        for code in ("Bear 1", "Bear 4"):
            catalogue.individual(catalogue.draft(code, characteristics=frozenset({marks})))

        world.service.update_characteristic(EXPERT, marks, "pale spectacle marks")

        shown = world.rows(
            "SELECT json_extract(c.wording, '$.original') FROM individual_characteristics l"
            " JOIN characteristic c ON c.id = l.characteristic"
        )
        assert shown == [("pale spectacle marks",), ("pale spectacle marks",)]


def test_a_wording_keeps_one_space_between_its_words(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)

        catalogue.characteristic("  torn   left ear ")

        assert world.rows("SELECT json_extract(wording, '$.original') FROM characteristic") == [
            ("torn left ear",)
        ]


def test_a_correction_to_its_own_wording_is_no_second_copy(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        marks = catalogue.characteristic("spectacle marks")

        world.service.update_characteristic(EXPERT, marks, "Spectacle marks")

        with pytest.raises(CharacteristicAlreadyListed):
            catalogue.characteristic("spectacle  MARKS")


def test_a_wording_on_one_species_list_stays_free_for_another(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        catalogue.characteristic("torn left ear")
        other = Catalogue(world, SpeciesId(uuid.uuid4()))

        other.characteristic("torn left ear")

        assert world.rows("SELECT COUNT(*) FROM characteristic") == [(2,)]


@pytest.mark.parametrize("wording", ["", "   "])
def test_a_characteristic_needs_a_wording(tmp_path: Path, wording: str) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)

        with pytest.raises(ValueError, match="needs a wording"):
            world.service.create_characteristic(EXPERT, catalogue.species, wording)

        assert not world.outbox.appended


def test_an_individual_or_a_characteristic_that_the_catalogue_lacks_names_nothing(
    tmp_path: Path,
) -> None:
    unknown = IndividualId(uuid.UUID(int=0x404))
    change = IndividualChange(
        individual=unknown,
        based_on_version=1,
        photos=(),
        replaced=frozenset(),
        best=None,
        characteristics=None,
        description="A scar on the left flank",
    )
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        catalogue.individual(catalogue.draft("Bear 1"))

        with pytest.raises(UnknownIdentifierError, match="not in the catalogue"):
            world.service.delete_individual(EXPERT, unknown)
        with pytest.raises(UnknownIdentifierError, match="not in the catalogue"):
            world.service.update_individual(EXPERT, change)
        with pytest.raises(UnknownIdentifierError, match="not on any list"):
            world.service.update_characteristic(
                EXPERT, CharacteristicId(uuid.UUID(int=0x405)), "A white patch on the chest"
            )


class _SecondDoesNotOpen:
    """Opens every photo but the right flank, so the first one alone would be saved."""

    def opens_as_image(self, file: str) -> bool:
        return file != "right-flank.jpg"


def test_one_photo_that_does_not_open_saves_nothing_and_is_named(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        world.photo_files = _SecondDoesNotOpen()
        world.service = world.wired(world.media)
        written = len(world.outbox.appended)

        with pytest.raises(PhotoUnreadable) as refused:
            world.service.create_individual(EXPERT, catalogue.draft("Bear 1", photos=both_flanks()))

        assert refused.value.file == "right-flank.jpg"
        # A log keeps messages, and a path names the folders of a person's computer.
        assert "right-flank" not in str(refused.value)
        assert len(world.outbox.appended) == written


def test_a_change_made_meanwhile_is_named_before_a_photo_that_does_not_open(
    tmp_path: Path,
) -> None:
    # She reads the individual again before she corrects the photo (UC-49 E3, E7).
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world)
        bear = catalogue.individual(catalogue.draft("Bear 1"))
        stale = catalogue.change(bear, photos=both_flanks())
        world.service.update_individual(EXPERT, catalogue.change(bear, description="scarred"))
        world.photo_files = _SecondDoesNotOpen()
        world.service = world.wired(world.media)

        with pytest.raises(IndividualChangedMeanwhile):
            world.service.update_individual(EXPERT, stale)
