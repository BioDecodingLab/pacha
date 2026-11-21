"""Unit tests of the people view's read of a person's organisation (D-1038, D-1057).

A coordinator's change of the days of the notice holds for her whole organisation, so Annotation
reads that organisation through the people view (UC-07 V7.1).
"""

import uuid

import pytest

from pacha.shared_kernel.enumerations import PersonStatus
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import PeopleView
from tests.support.module_files import ModuleFiles


def test_the_view_gives_the_organisation_of_the_person_s_row(module_files: ModuleFiles) -> None:
    person, organisation = PersonId(uuid.uuid4()), uuid.uuid4()
    row = {"id": person, "status": PersonStatus.ACTIVE, "organisation": organisation}
    module_files.arrange(Module.SYNCHRONISATION, "person", row)

    found = PeopleView(module_files.owner_file(Module.SYNCHRONISATION)).organisation_of(person)

    assert found == organisation


def test_a_person_that_the_file_does_not_hold_has_no_organisation(
    module_files: ModuleFiles,
) -> None:
    row = {
        "id": PersonId(uuid.uuid4()),
        "status": PersonStatus.ACTIVE,
        "organisation": uuid.uuid4(),
    }
    module_files.arrange(Module.SYNCHRONISATION, "person", row)
    stranger = PersonId(uuid.uuid4())
    view = PeopleView(module_files.owner_file(Module.SYNCHRONISATION))

    with pytest.raises(UnknownIdentifierError, match=str(stranger)):
        view.organisation_of(stranger)
