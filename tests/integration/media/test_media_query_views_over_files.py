"""Media's adapter reads what the owners keep in their own files, through their views (QR1).

Each test writes rows into the real SQLite files of its own data folder, as the owners' commands
would, and reads them back through Media's adapter and the kernel's read-only views (D-1038,
D-1057). The name of a card's run and the state of a card's latest run read Media's own file. The
adapter's other reads wait for views whose bodies a later task writes, and
``tests/unit/media/test_query_views.py`` checks them with views that give answers.
"""

import datetime as dt
import uuid
from collections.abc import Iterator

import pytest

from pacha.media.query_views import MediaQueryViews
from pacha.media.tables import open_own_file
from pacha.shared_kernel.enumerations import InferenceRunState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module, OwnRows
from pacha.shared_kernel.identifiers import (
    CardId,
    ComputerKeyId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    SequenceId,
)
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.shared_kernel.views import (
    BatchView,
    BlankingView,
    DatasetVersionView,
    DeploymentView,
    FieldOfASequenceView,
    InferenceRun,
    InferenceRunView,
    MessageView,
    OwnerFile,
    SurveyView,
)
from tests.support.module_files import ModuleFiles
from tests.support.partition_views import PartitionFiles


class _Reading(InferenceRunView):  # pylint: disable=abstract-method  # It answers the one read that Media makes.
    """The view of the runs, which gives the run that the test chose as reading any file."""

    def __init__(self, files: ModuleFiles, run: InferenceRun) -> None:
        super().__init__(files.owner_file(Module.MODELS))
        self._run = run

    def reading_on_this_computer(
        self, media: set[MediaId], this_computer: ComputerKeyId
    ) -> list[InferenceRun]:
        del media, this_computer
        return [self._run]


@pytest.fixture(name="own")
def fixture_own(module_files: ModuleFiles) -> Iterator[OwnRows]:
    """Open Media's own file in the test's folder."""
    with open_own_file(module_files.folder) as own:
        yield own


def _views(
    files: ModuleFiles, own: OwnRows, runs: InferenceRunView | None = None
) -> MediaQueryViews:
    annotation = files.owner_file(Module.ANNOTATION)
    models = files.owner_file(Module.MODELS)
    register = files.owner_file(Module.FIELD_REGISTER)
    return MediaQueryViews(
        own,
        FieldOfASequenceView(annotation),
        SurveyView(register),
        DeploymentView(register),
        BatchView(annotation),
        DatasetVersionView(models),
        runs or InferenceRunView(models),
        MessageView(annotation),
        BlankingView(
            files.owner_file(Module.SYNCHRONISATION), OwnerFile(files.folder / OUTBOX_FILE)
        ),
    )


def test_a_field_gives_the_sequence_that_holds_it_and_an_unknown_field_is_refused(
    module_files: ModuleFiles, own: OwnRows
) -> None:
    field, other_field = FieldOfASequenceId(uuid.uuid4()), FieldOfASequenceId(uuid.uuid4())
    sequence, other_sequence = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    module_files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {"id": field, "sequence": sequence},
        {"id": other_field, "sequence": other_sequence},
    )
    views = _views(module_files, own)

    assert views.sequence_of_field(field) == sequence
    assert views.sequence_of_field(other_field) == other_sequence
    with pytest.raises(UnknownIdentifierError):
        views.sequence_of_field(FieldOfASequenceId(uuid.uuid4()))


def test_a_survey_gives_the_deployments_that_the_register_groups_in_it(
    module_files: ModuleFiles, own: OwnRows
) -> None:
    arrange = PartitionFiles(module_files)
    survey, other = arrange.survey(), arrange.survey("S27")
    station = arrange.station()
    first = arrange.deployment(station, survey)
    arrange.deployment(station, other)

    deployments = _views(module_files, own).deployments_of_survey(survey)

    assert deployments == {first.deployment}


def test_the_run_that_pacha_made_after_an_import_is_named_by_its_cards_labels(
    module_files: ModuleFiles, own: OwnRows
) -> None:
    # The identifiers order the two cards of the run against their labels.
    first, second, other = (CardId(uuid.UUID(int=number)) for number in (1, 2, 3))
    module_files.arrange(
        Module.MEDIA,
        "card",
        {"id": first, "label": "RIO04_R1"},
        {"id": second, "label": "RIO03_R1"},
        {"id": other, "label": "RIO05_R1"},
    )
    run = InferenceRun(
        state=InferenceRunState.RUNNING,
        period=None,
        stop_reason=None,
        uses_usual_settings=True,
        uses_brighter_copy=False,
        media_not_read=0,
        batch=None,
        deployments=frozenset(),
        survey=None,
        cards=frozenset({first, second}),
        covered_sequences=frozenset(),
        started_by=None,
    )

    # The real views of the Field register and Annotation have no bodies yet, so this name also
    # shows that a card's run asks none of them (D-856).
    names = _views(module_files, own, _Reading(module_files, run)).runs_reading_here(
        frozenset(), ComputerKeyId("computer-key")
    )

    assert names == ("RIO03_R1, RIO04_R1",)


def test_a_card_takes_the_state_of_a_survey_run_that_was_sent_one_of_its_sequences(
    module_files: ModuleFiles, own: OwnRows
) -> None:
    card, without = CardId(uuid.uuid4()), CardId(uuid.uuid4())
    sent, unsent = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        {"card": card, "sequence": sent},
        {"card": without, "sequence": unsent},
    )
    # A run that a person started over a survey names no card.
    run = module_files.arrange(
        Module.MODELS,
        "inference_run",
        {"state": InferenceRunState.FINISHED, "cards": frozenset()},
    )[0]
    module_files.arrange(Module.MODELS, "run_sequence", {"inference_run": run, "sequence": sent})
    views = _views(module_files, own)

    assert views.run_state_after(card) == InferenceRunState.FINISHED
    assert views.run_state_after(without) is None


def test_the_earliest_erasure_of_a_message_bounds_the_backups_that_still_hold_its_text(
    module_files: ModuleFiles, own: OwnRows
) -> None:
    # Two coordinators may erase one message, and a backup that ran between them holds no text.
    message, other = MessageId(uuid.uuid4()), MessageId(uuid.uuid4())
    first, later = "2030-01-07T09:00:00.000000+00:00", "2030-01-09T09:00:00.000000+00:00"
    module_files.arrange(
        Module.ANNOTATION,
        "message_erasure",
        {"message": message, "erased_at": later},
        {"message": message, "erased_at": first},
        {"message": other, "erased_at": "2030-01-01T09:00:00.000000+00:00"},
    )
    views = _views(module_files, own)

    assert views.message_erased_at(message) == dt.datetime.fromisoformat(first)
    with pytest.raises(UnknownIdentifierError):
        views.message_erased_at(MessageId(uuid.uuid4()))
