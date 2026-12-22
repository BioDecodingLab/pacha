"""The contract binding of list_begun_versions: two begun versions, which take the next numbers."""

import datetime as dt

from pacha.shared_kernel import dtos
from pacha.shared_kernel.identifiers import DatasetVersionId
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener, person_exists
from tests.support.datasets import asks_for_no_request, generate, scope, version_exists
from tests.support.models import COLLEAGUE, PRACTITIONER, ModelsWorld


def _began_at(world: ModelsWorld, author: object) -> dt.datetime:
    """Read when an author began her version, from the row that the begin wrote."""
    ((began_at,),) = world.rows("SELECT began_at FROM begun_version WHERE author = ?", str(author))
    return dt.datetime.fromisoformat(str(began_at))


def _plain(world: ModelsWorld) -> Arrangement:
    parent = generate(world, content=scope(), line_name="highland-2026")
    world.service.begin_dataset_version(PRACTITIONER, parent, None)
    world.service.begin_dataset_version(COLLEAGUE, parent, None)
    expected = [
        dtos.BegunVersion(
            author=author,
            began_at=_began_at(world, author),
            parent_version=DatasetVersionId(parent),
            retraining_request=None,
            version_name=name,
        )
        for author, name in ((PRACTITIONER, "highland-2026-v2"), (COLLEAGUE, "highland-2026-v3"))
    ]
    return Arrangement(
        {"member": PRACTITIONER, "parent": parent, "retraining_request": None}, expected
    )


_MEETS = {
    "P1": person_exists,
    "P2": lambda world, arguments: version_exists(world, arguments, "parent"),
    "P3": asks_for_no_request,
}
open_world = opener(QueryBinding(plain=_plain, meets=_MEETS))
