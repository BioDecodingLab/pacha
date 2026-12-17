"""Unit tests of the sequence that MediaView names for a medium (UC-11 V5.1).

Annotation asks it when a coordinator lifts the mark not public of a medium, since a medium lies
in one sequence and the answers of that sequence decide whether the lift may go on (D-1038).
"""

import uuid

import pytest

from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import MediaId, SequenceId
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView
from tests.support.module_files import ModuleFiles


def _view(files: ModuleFiles) -> MediaView:
    batches = BatchView(files.owner_file(Module.ANNOTATION))
    deployments = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    return MediaView(
        files.owner_file(Module.MEDIA), batches, deployments, local_store=files.folder / "media"
    )


def test_a_medium_lies_in_the_sequence_that_its_row_names(module_files: ModuleFiles) -> None:
    first, second = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    in_first, in_second = str(uuid.uuid4()), str(uuid.uuid4())
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        {"id": in_first, "sequence": first},
        {"id": in_second, "sequence": second},
    )

    view = _view(module_files)

    assert view.sequence_of(MediaId(uuid.UUID(in_first))) == first
    assert view.sequence_of(MediaId(uuid.UUID(in_second))) == second


def test_a_medium_that_the_file_lacks_is_refused_by_its_identifier(
    module_files: ModuleFiles,
) -> None:
    stranger = MediaId(uuid.uuid4())
    module_files.arrange(
        Module.MEDIA, "card_medium", {"id": str(uuid.uuid4()), "sequence": SequenceId(uuid.uuid4())}
    )

    with pytest.raises(UnknownIdentifierError, match=str(stranger)):
        _view(module_files).sequence_of(stranger)
