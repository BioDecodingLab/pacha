"""The rules of the lists that a person picks a run's scope and models from (UC-33, UC-40).

The contract test of get_inference_options gives one entry of each list to an ML practitioner.
These tests add who sees a restricted row, which jobs have one, and the order of each list. The
views that fill the lists have tests over real files in tests/integration/models.
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.models.run_options import RunOptions
from pacha.models.runs import JobChoice
from pacha.shared_kernel.dtos import InferenceOptions
from pacha.shared_kernel.enumerations import FieldReaders, ModelState, Role
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.support.models import (
    COORDINATOR,
    OBSERVATION_TYPE,
    PRACTITIONER,
    SPECIES,
    ModelsWorld,
)
from tests.support.run_options import (
    FakeOptionViews,
    card_option,
    deployment_option,
    held_batch,
    job_field,
)

SEX: Final = ObservationFieldId(uuid.UUID(int=77))


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[ModelsWorld]:
    with ModelsWorld.open(tmp_path) as world:
        yield world


def test_a_batch_for_coordinators_only_reaches_a_coordinator_and_no_ml_practitioner(
    world: ModelsWorld,
) -> None:
    world.option_views.batches = [
        held_batch("B1", 1, coordinators_only=True),
        held_batch("B2", 2),
    ]

    seen = {
        person: [batch.code for batch in world.service.get_inference_options(person).batches]
        for person in (COORDINATOR, PRACTITIONER)
    }

    assert seen == {COORDINATOR: ["B1", "B2"], PRACTITIONER: ["B2"]}


@pytest.mark.parametrize(
    "readers", [readers for readers in FieldReaders if readers is not FieldReaders.EVERY_MEMBER]
)
def test_a_job_on_a_restricted_field_reaches_a_coordinator_and_no_ml_practitioner(
    world: ModelsWorld, readers: FieldReaders
) -> None:
    detector = world.detector()
    world.classifier(detector)
    world.option_views.fields = [
        job_field(OBSERVATION_TYPE, "Tipo"),
        job_field(SPECIES, "Especie", readers),
    ]

    seen = {
        person: [option.job for option in world.service.get_inference_options(person).jobs]
        for person in (COORDINATOR, PRACTITIONER)
    }

    assert seen == {COORDINATOR: [SPECIES, OBSERVATION_TYPE], PRACTITIONER: [OBSERVATION_TYPE]}


def test_a_job_names_its_current_and_its_comparison_model(world: ModelsWorld) -> None:
    current = world.detector("In use")
    compared = world.detector("Beside it")
    world.choose_current(current, comparison=compared)
    world.option_views.fields = [job_field(OBSERVATION_TYPE, "Tipo")]

    (job,) = world.service.get_inference_options(PRACTITIONER).jobs

    assert (job.current_model, job.comparison_model) == (current, compared)


def test_the_jobs_are_the_fields_that_models_serve_or_that_have_a_model_in_use(
    world: ModelsWorld,
) -> None:
    # The mapping of the model in use for the sex moved away from that field (D-852), and no
    # model serves the last field.
    in_use = world.detector()
    world.choose_current(in_use, job=SEX)
    unserved = ObservationFieldId(uuid.UUID(int=78))
    world.option_views.fields = [
        job_field(OBSERVATION_TYPE, "Tipo"),
        job_field(SEX, "Sexo"),
        job_field(unserved, "Edad"),
    ]

    jobs = world.service.get_inference_options(PRACTITIONER).jobs

    assert [(job.name, job.current_model) for job in jobs] == [("Sexo", in_use), ("Tipo", None)]


def test_a_model_whose_weights_were_retired_is_listed_and_marked(world: ModelsWorld) -> None:
    kept = world.detector("Kept")
    retired = world.detector("Retired")
    world.set_state(retired, ModelState.SUPERSEDED)
    world.retire_weights(retired)

    models = world.service.get_inference_options(COORDINATOR).models

    assert [(row.model, row.weights_retired) for row in models] == [(kept, False), (retired, True)]


def _arrange_cards(views: FakeOptionViews, texts: list[str]) -> None:
    views.cards = [card_option(text, number) for number, text in enumerate(texts, 1)]


def _arrange_deployments(views: FakeOptionViews, texts: list[str]) -> None:
    views.deployments = [deployment_option(text, number) for number, text in enumerate(texts, 1)]


def _arrange_batches(views: FakeOptionViews, texts: list[str]) -> None:
    views.batches = [held_batch(text, number) for number, text in enumerate(texts, 1)]


def _arrange_jobs(views: FakeOptionViews, texts: list[str]) -> None:
    views.fields = [
        job_field(ObservationFieldId(uuid.UUID(int=number)), text)
        for number, text in enumerate(texts, 1)
    ]


@pytest.mark.parametrize(
    ("arrange", "listed"),
    [
        (_arrange_cards, lambda found: [(row.label, row.card.int) for row in found.cards]),
        (
            _arrange_deployments,
            lambda found: [(row.code, row.deployment.int) for row in found.deployments],
        ),
        (_arrange_batches, lambda found: [(row.code, row.batch.int) for row in found.batches]),
        (_arrange_jobs, lambda found: [(row.name, row.job.int) for row in found.jobs]),
    ],
    ids=["cards", "deployments", "batches", "jobs"],
)
def test_each_list_sorts_by_its_text_without_case_and_accents_then_by_identifier(
    arrange: Callable[[FakeOptionViews, list[str]], None],
    listed: Callable[[InferenceOptions], list[tuple[str, int]]],
) -> None:
    views = FakeOptionViews()
    arrange(views, ["Zorro", "bear", "Águila", "Bear", "Águila"])
    # The view gives the rows in no set order, so two equal texts arrive the later one first.
    for rows in (views.cards, views.deployments, views.batches, views.fields):
        rows.reverse()
    choices = [JobChoice(field.field, None, None) for field in views.fields]

    found = RunOptions(views).offered_to({Role.ML_PRACTITIONER}, [], choices)

    assert listed(found) == [("Águila", 3), ("Águila", 5), ("Bear", 4), ("bear", 2), ("Zorro", 1)]
