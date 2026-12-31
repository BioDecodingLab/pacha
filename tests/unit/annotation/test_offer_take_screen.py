"""Unit tests of what the offer gives the take screen: its order, the asked fields and the terms.

Each test cuts its batches through the coordinator's commands in a module of its own, calls
``list_offered_batches`` and reads the result (UC-01 main.2, main.3).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import BatchOffer, DurationTerm
from pacha.shared_kernel.enumerations import BatchFilter, FieldReaders, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.offer_scene import OfferScene
from tests.support.take import Scene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[OfferScene]:
    """Give a fresh module with no batch yet."""
    with PartitionWorld.open(tmp_path) as world:
        yield OfferScene(Scene(world))


def _offers(scene: OfferScene, person: PersonId, choice: BatchFilter) -> list[BatchOffer]:
    return scene.scene.world.service.list_offered_batches(person, choice)


def test_the_list_comes_in_the_order_of_the_recommendation_and_starts_with_it(
    scene: OfferScene,
) -> None:
    ada = scene.scene.person("Ada", Role.ANNOTATOR)
    scene.timed(ada, count=30, seconds=44, proposals=False)
    longer = scene.batch(sequences=5)
    ranked_day = scene.batch(sequences=9)
    ranked_night = scene.batch(sequences=8, night=True)
    shorter = scene.batch(sequences=2)
    with scene.scene.world.own.transaction() as connection:
        # A batch's code ends in random characters and breaks a tie. These codes run against the
        # times, so a list that ignored the times could never come out in the order below.
        for number, offer in enumerate((longer, ranked_day, ranked_night, shorter)):
            connection.execute(
                "UPDATE batch SET code = ? WHERE id = ?",
                (f"S26-0101-000{number}", str(offer.batch)),
            )
        for offer in (ranked_day, ranked_night):
            connection.execute(
                "UPDATE annotation_batch SET priority = 2 WHERE id = ?", (str(offer.batch),)
            )

    everything = _offers(scene, ada, BatchFilter.ALL)
    days = _offers(scene, ada, BatchFilter.DAY)

    assert [offer.batch for offer in everything] == [
        ranked_night.batch,
        ranked_day.batch,
        shorter.batch,
        longer.batch,
    ]
    assert [offer.batch for offer in days] == [ranked_day.batch, shorter.batch, longer.batch]
    for shown in (everything, days):
        assert shown[0].recommended_by is not None
        assert [offer.recommended_by for offer in shown[1:]] == [None] * (len(shown) - 1)


def _field(scene: OfferScene, name: str, readers: FieldReaders) -> ObservationFieldId:
    observation_field = ObservationFieldId(uuid.uuid4())
    scene.scene.world.give_field(observation_field, readers)
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET name = ? WHERE id = ?",
            (to_column(wording_of(name)), str(observation_field)),
        )
    return observation_field


def test_the_offer_names_the_fields_that_the_batch_asks_her_in_the_screens_order(
    scene: OfferScene,
) -> None:
    every = FieldReaders.EVERY_MEMBER
    species = _field(scene, "Especie", every)
    behaviour = _field(scene, "Conducta", every)
    count = _field(scene, "Cantidad", every)
    age = _field(scene, "Edad", FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation_field_dependents (depends_on, dependents) VALUES (?, ?)",
            (str(species), str(behaviour)),
        )
    offer = scene.scene.annotation_batch(founded=(species, behaviour, count, age))
    scene.describe(offer.sequences)
    scene.scene.world.media.sizes[offer.batch] = 1
    ada = scene.scene.person("Ada", Role.ANNOTATOR)
    eva = scene.scene.person("Eva", Role.ANNOTATOR, Role.EXPERT)

    (for_ada,) = _offers(scene, ada, BatchFilter.ALL)
    (for_eva,) = _offers(scene, eva, BatchFilter.ALL)

    assert for_ada.asked_fields == ("Cantidad", "Especie", "Conducta")
    assert for_eva.asked_fields == ("Cantidad", "Edad", "Especie", "Conducta")


def test_a_field_whose_record_has_not_arrived_is_left_unnamed_and_the_list_still_comes(
    scene: OfferScene,
) -> None:
    species = _field(scene, "Especie", FieldReaders.EVERY_MEMBER)
    count = _field(scene, "Cantidad", FieldReaders.EVERY_MEMBER)
    offer = scene.scene.annotation_batch(founded=(species, count))
    scene.describe(offer.sequences)
    scene.scene.world.media.sizes[offer.batch] = 1
    with scene.scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM observation_field WHERE id = ?", (str(count),))
    ada = scene.scene.person("Ada", Role.ANNOTATOR)

    (shown,) = _offers(scene, ada, BatchFilter.ALL)

    assert shown.asked_fields == ("Especie",)


def test_the_two_terms_of_the_offer_add_up_to_its_expected_duration(scene: OfferScene) -> None:
    ada = scene.scene.person("Ada", Role.ANNOTATOR)
    scene.timed(ada, count=30, seconds=44, proposals=True)
    scene.timed(ada, count=29, seconds=60, proposals=False)
    bea = scene.scene.person("Bea", Role.ANNOTATOR)
    scene.timed(bea, count=1, seconds=60, proposals=False)
    offer = scene.batch(sequences=24, proposals=True)
    scene.describe(offer.sequences[:4])
    # She has answered one sequence of each kind, which her two terms no longer count.
    for answered in (offer.sequences[0], offer.sequences[10]):
        scene.scene.seed_answer(ada, answered, offer.fields[0])

    (shown,) = _offers(scene, ada, BatchFilter.ALL)

    assert shown.duration_terms.with_proposals == DurationTerm(
        sequences=19, median_time=dt.timedelta(seconds=44), own_median=True
    )
    assert shown.duration_terms.without_proposals == DurationTerm(
        sequences=3, median_time=dt.timedelta(seconds=60), own_median=False
    )
    assert shown.expected_duration == dt.timedelta(seconds=19 * 44 + 3 * 60)
