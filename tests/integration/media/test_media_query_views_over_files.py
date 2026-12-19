"""Media's adapter reads what the owners keep in their own files, through their views (QR1).

Each test writes rows into the real SQLite files of its own data folder, as the owners' commands
would, and reads them back through Media's adapter and the kernel's read-only views (D-1038,
D-1057). The adapter's other reads wait for views whose bodies a later task writes, and
``tests/unit/media/test_query_views.py`` checks them with views that give answers.
"""

import uuid

import pytest

from pacha.media.query_views import MediaQueryViews
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import FieldOfASequenceId, SequenceId
from pacha.shared_kernel.views import (
    BatchView,
    DatasetVersionView,
    FieldOfASequenceView,
    InferenceRunView,
    SurveyView,
)
from tests.support.module_files import ModuleFiles
from tests.support.partition_views import PartitionFiles


def _views(files: ModuleFiles) -> MediaQueryViews:
    annotation = files.owner_file(Module.ANNOTATION)
    models = files.owner_file(Module.MODELS)
    return MediaQueryViews(
        FieldOfASequenceView(annotation),
        SurveyView(files.owner_file(Module.FIELD_REGISTER)),
        BatchView(annotation),
        DatasetVersionView(models),
        InferenceRunView(models),
    )


def test_a_field_gives_the_sequence_that_holds_it_and_an_unknown_field_is_refused(
    module_files: ModuleFiles,
) -> None:
    field, other_field = FieldOfASequenceId(uuid.uuid4()), FieldOfASequenceId(uuid.uuid4())
    sequence, other_sequence = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    module_files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {"id": field, "sequence": sequence},
        {"id": other_field, "sequence": other_sequence},
    )
    views = _views(module_files)

    assert views.sequence_of_field(field) == sequence
    assert views.sequence_of_field(other_field) == other_sequence
    with pytest.raises(UnknownIdentifierError):
        views.sequence_of_field(FieldOfASequenceId(uuid.uuid4()))


def test_a_survey_gives_the_deployments_that_the_register_groups_in_it(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    survey, other = arrange.survey(), arrange.survey("S27")
    station = arrange.station()
    first = arrange.deployment(station, survey)
    arrange.deployment(station, other)

    deployments = _views(module_files).deployments_of_survey(survey)

    assert deployments == {first.deployment}
