"""The code of a deployment, read through the view from the Field register's real file.

Annotation names the deployments of each batch on offer by their codes, which tell the station,
the camera and the day without the station's place (UC-01 main.2, QA-0). Each test arranges rows
in the register's SQLite file in its own folder, then reads them through the view that the
other modules use (D-1038, D-1057).
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

import pytest

from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import DeploymentId
from pacha.shared_kernel.views import DeploymentView
from tests.support.module_files import ModuleFiles

FIRST: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600201"))
SECOND: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600202"))
DELETED: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600203"))


@dataclasses.dataclass(frozen=True)
class _Row:
    deployment: DeploymentId
    code: str
    deleted_at: dt.datetime | None = None


def _view(module_files: ModuleFiles, *rows: _Row) -> DeploymentView:
    """Arrange the register's deployments, each with its code, and open the view over them."""
    module_files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        *(
            {"id": str(row.deployment), "code": row.code, "deleted_at": row.deleted_at}
            for row in rows
        ),
    )
    return DeploymentView(module_files.owner_file(Module.FIELD_REGISTER))


def test_the_code_is_the_one_of_the_deployment_asked_for(module_files: ModuleFiles) -> None:
    view = _view(
        module_files,
        _Row(FIRST, "ST22 CAM 207 2029-10-19"),
        _Row(SECOND, "ST07 CAM 031 2029-10-19"),
    )

    assert view.get_code(SECOND) == "ST07 CAM 031 2029-10-19"
    assert view.get_code(FIRST) == "ST22 CAM 207 2029-10-19"


def test_a_deployment_that_a_coordinator_deleted_keeps_its_code(module_files: ModuleFiles) -> None:
    # A coordinator may delete a deployment after a batch was cut (D-390), and the facts of the
    # batch's sequences still name it, so the offer must still give its code.
    view = _view(
        module_files,
        _Row(DELETED, "ST11 CAM 044 2029-03-02", dt.datetime(2029, 5, 3, 18, 0, tzinfo=dt.UTC)),
    )

    assert view.get_code(DELETED) == "ST11 CAM 044 2029-03-02"


def test_a_deployment_that_the_file_lacks_breaks_the_precondition(
    module_files: ModuleFiles,
) -> None:
    view = _view(module_files, _Row(FIRST, "ST22 CAM 207 2029-10-19"))

    with pytest.raises(UnknownIdentifierError, match=str(SECOND)):
        view.get_code(SECOND)
