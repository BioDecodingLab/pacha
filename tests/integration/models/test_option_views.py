"""The lists that a run's scope is picked from, read from the real files of their owners.

Models and datasets reads the cards from Media's file, the deployments from the Field register's
and the batches and fields from Annotation's, each through its read-only view (D-1038, D-1057).
Every code, name and day here is invented.
"""

import dataclasses
import datetime as dt
import sqlite3
import typing
import uuid
from collections.abc import Callable, Collection
from typing import Final

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.models.option_views import RunOptionViews
from pacha.models.service import Models
from pacha.shared_kernel.dtos import CardOption, DeploymentOption, Period
from pacha.shared_kernel.enumerations import BatchState, FieldReaders, InterfaceLanguage
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    CardId,
    DeploymentId,
    ObservationFieldId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.values import FieldNameReading, Interval, MultilingualText
from pacha.shared_kernel.views import SequenceView
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.module_files import ModuleFiles

_NOW: Final = dt.datetime(2030, 7, 1, tzinfo=dt.UTC)
_DEPLOYMENT: Final = DeploymentId(uuid.UUID(int=500))


@pytest.fixture(name="files")
def _files(module_files: ModuleFiles) -> ModuleFiles:
    # A computer that has just joined holds every module's file, still empty.
    for owner in (Module.MEDIA, Module.FIELD_REGISTER, Module.ANNOTATION):
        module_files.create(owner)
    return module_files


def _views(files: ModuleFiles) -> RunOptionViews:
    return RunOptionViews.in_folder(files.folder)


def _at(month: int, day: int) -> dt.datetime:
    return dt.datetime(2030, month, day, 12, tzinfo=dt.UTC)


def _put_card(
    files: ModuleFiles,
    label: str,
    period: Interval[dt.datetime],
    media: Collection[tuple[SequenceId, dt.datetime]],
) -> CardId:
    """Arrange a card with one medium for each sequence and time given."""
    (card,) = files.arrange(
        Module.MEDIA,
        "card",
        {"label": label, "period": period, "deployment": str(_DEPLOYMENT)},
    )
    files.arrange(
        Module.MEDIA,
        "card_medium",
        *(
            {"card": card, "sequence": str(sequence), "timestamp": taken}
            for sequence, taken in media
        ),
    )
    return CardId(uuid.UUID(card))


def _put_batch(
    files: ModuleFiles, code: str, sequences: Collection[SequenceId] = (), **columns: object
) -> None:
    """Arrange an annotation batch that held the sequences until 20 June."""
    (batch,) = files.arrange(
        Module.ANNOTATION, "batch", {"code": code, "state": BatchState.COMPLETE, **columns}
    )
    files.arrange(Module.ANNOTATION, "annotation_batch", {"id": batch, "arrived": True})
    held = Interval(_at(6, 1), _at(6, 20))
    files.arrange(
        Module.ANNOTATION,
        "batch_membership",
        *({"batch": batch, "sequence": str(sequence), "period": held} for sequence in sequences),
    )


def _new_sequences(count: int) -> list[SequenceId]:
    return [SequenceId(uuid.uuid4()) for _ in range(count)]


def test_a_card_covers_the_days_of_its_period_or_up_to_its_last_file(files: ModuleFiles) -> None:
    closed_period = Interval(_at(5, 5), _at(6, 20))
    closed = _put_card(files, "ZZZ01_R1", closed_period, [(_new_sequences(1)[0], _at(6, 9))])
    first, last = _new_sequences(2)
    taken = [(last, _at(7, 3)), (first, _at(6, 21))]
    still_open = _put_card(files, "ZZZ01_R2", Interval(_at(6, 20), None), taken)

    cards = _views(files).imported_cards()

    may_to_june = Period(start=dt.date(2030, 5, 5), end=dt.date(2030, 6, 20))
    june_to_july = Period(start=dt.date(2030, 6, 20), end=dt.date(2030, 7, 3))
    assert sorted(cards, key=lambda card: card.label) == [
        CardOption(card=closed, label="ZZZ01_R1", deployment=_DEPLOYMENT, period=may_to_june),
        CardOption(card=still_open, label="ZZZ01_R2", deployment=_DEPLOYMENT, period=june_to_july),
    ]


def test_a_card_that_nobody_imported_is_absent(files: ModuleFiles) -> None:
    _put_card(files, "ZZZ01_R3", Interval(_at(6, 20), None), [])

    assert _views(files).imported_cards() == []


def test_a_deployment_gives_its_station_and_only_the_surveys_that_stand(
    files: ModuleFiles,
) -> None:
    (station,) = files.arrange(
        Module.FIELD_REGISTER, "station", {"code": "ZZZ01", "location_name": "An invented creek"}
    )
    grouped, left_over, alone, deleted = files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        {"code": "ZZZ01-A", "station": station, "setup_by": "An invented team"},
        {"code": "ZZZ01-B", "station": station},
        {"code": "ZZZ01-C", "station": station},
        {"code": "ZZZ01-D", "station": station, "deleted_at": _NOW},
    )
    dry, wet, closed = files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {"name": "Dry season"},
        {"name": "Wet season"},
        {"name": "A mistake", "deleted_at": _NOW},
    )
    files.arrange(
        Module.FIELD_REGISTER,
        "survey_deployments",
        *({"survey": survey, "deployment": grouped} for survey in (dry, wet, closed)),
        {"survey": closed, "deployment": left_over},
        {"survey": dry, "deployment": deleted},
    )

    deployments = _views(files).live_deployments()

    standing = {SurveyId(uuid.UUID(survey)) for survey in (dry, wet)}
    assert sorted(deployments, key=lambda each: each.code) == [
        DeploymentOption(
            deployment=DeploymentId(uuid.UUID(deployment)),
            code=code,
            station="ZZZ01",
            surveys=frozenset(surveys),
        )
        for deployment, code, surveys in (
            (grouped, "ZZZ01-A", standing),
            (left_over, "ZZZ01-B", ()),
            (alone, "ZZZ01-C", ()),
        )
    ]


def test_a_complete_batch_keeps_the_card_of_every_sequence_that_it_held(
    files: ModuleFiles,
) -> None:
    first, second, third, replaced = _new_sequences(4)
    period = Interval(_at(5, 5), _at(6, 1))
    card = _put_card(files, "ZZZ01_R1", period, [(first, _at(5, 6)), (second, _at(5, 7))])
    other = _put_card(files, "ZZZ02_R1", period, [(third, _at(5, 8))])
    _put_card(files, "ZZZ03_R1", period, [(_new_sequences(1)[0], _at(5, 9))])
    _put_batch(files, "S26-1002-7f3a", [first, second, third, replaced])

    (held,) = _views(files).annotation_batches()

    assert held.option.cards == {card, other}


def test_the_view_names_the_card_of_each_sequence_asked_for_alone(files: ModuleFiles) -> None:
    asked, other, without_media = _new_sequences(3)
    taken = [(asked, _at(5, 6)), (asked, _at(5, 7)), (other, _at(5, 8))]
    card = _put_card(files, "ZZZ01_R1", Interval(_at(5, 5), _at(6, 1)), taken)

    cards = SequenceView(files.owner_file(Module.MEDIA)).cards_of({asked, without_media})

    assert cards == {asked: card}


def test_the_batches_are_the_annotation_batches_that_nobody_deleted(files: ModuleFiles) -> None:
    _put_batch(files, "Complete")
    _put_batch(files, "Cancelled", state=BatchState.CANCELLED, cancel_reason="Cut twice")
    _put_batch(files, "For coordinators", state=BatchState.OPEN, coordinators_only=True)
    _put_batch(files, "Deleted", deleted_at=_NOW)
    (review,) = files.arrange(Module.ANNOTATION, "batch", {"code": "Review"})
    files.arrange(Module.ANNOTATION, "review_batch", {"id": review})

    batches = _views(files).annotation_batches()

    assert {(held.option.code, held.coordinators_only) for held in batches} == {
        ("Complete", False),
        ("Cancelled", False),
        ("For coordinators", True),
    }


def test_a_field_carries_its_original_name_and_its_readers(files: ModuleFiles) -> None:
    name = MultilingualText("Sexo", InterfaceLanguage.SPANISH, {InterfaceLanguage.ENGLISH: "Sex"})
    asked, _ = files.arrange(
        Module.ANNOTATION,
        "observation_field",
        # A model may still serve a field that a coordinator retired.
        {"name": name, "readers": FieldReaders.COORDINATORS_ONLY, "retired": True},
        {"name": name, "readers": FieldReaders.EVERY_MEMBER},
    )
    field = ObservationFieldId(uuid.UUID(asked))
    elsewhere = ObservationFieldId(uuid.uuid4())

    named = _views(files).fields_named({field, elsewhere})

    assert named == [
        FieldNameReading(field=field, name="Sexo", readers=FieldReaders.COORDINATORS_ONLY)
    ]


def test_the_query_runs_as_many_statements_for_fifty_cards_as_for_one(
    files: ModuleFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    statements: list[str] = []
    monkeypatch.setattr(sqlcipher, "connect", _listening_connect(statements))
    with ModelsWorld.open(files.folder) as world:
        world.choose_current(world.detector())
        service = Models(world.own, dataclasses.replace(world.ports, option_views=_views(files)))
        asked: dict[int, int] = {}
        for new, total in ((1, 1), (49, 50)):
            _put_cards_in_a_batch(files, new)
            statements.clear()
            listed = service.get_inference_options(PRACTITIONER)
            asked[total] = len(statements)
            assert (len(listed.cards), len(listed.batches)) == (total, len(asked))

    # The five lists come from at least five statements, so the count did hear them.
    assert asked[50] == asked[1] >= 5


def _listening_connect(statements: list[str]) -> Callable[..., sqlite3.Connection]:
    """Give a connect that also writes down each statement that its connections run."""
    connect = typing.cast("Callable[..., sqlite3.Connection]", sqlcipher.connect)

    def listening(*arguments: object, **options: object) -> sqlite3.Connection:
        connection = connect(*arguments, **options)
        connection.set_trace_callback(statements.append)
        return connection

    return listening


def _put_cards_in_a_batch(files: ModuleFiles, count: int) -> None:
    """Arrange as many cards of one sequence each, a deployment for each and a batch of them all."""
    sequences = _new_sequences(count)
    (station,) = files.arrange(Module.FIELD_REGISTER, "station", {"code": "ZZZ01"})
    for sequence in sequences:
        _put_card(files, "ZZZ01_R1", Interval(_at(5, 5), _at(6, 1)), [(sequence, _at(5, 6))])
        files.arrange(Module.FIELD_REGISTER, "deployment", {"code": "ZZZ01-A", "station": station})
    _put_batch(files, "S26-1002-7f3a", sequences)
