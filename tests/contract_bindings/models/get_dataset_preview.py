"""The contract binding of get_dataset_preview: twelve stations of two categories, and the refusal.

X1 asks for the evidence level models only, which no version takes (I-60, D-529).
"""

import contextlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from pacha.shared_kernel.dtos import DatasetRequest
from pacha.shared_kernel.enumerations import EvidenceLevel
from tests.contract_bindings.models.reads import (
    Arguments,
    Arrangement,
    QueryBinding,
    QueryWorld,
    person_exists,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.datasets import request
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.preview_scene import expected_preview, preview_content, the_draft


def _plain(world: ModelsWorld) -> Arrangement:
    content = preview_content()
    world.sources.content = content
    return Arrangement(
        {"member": PRACTITIONER, "request": request()}, expected_preview(the_draft(content))
    )


def _names_exist(_world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2: the request names no parent version and no retraining request that could miss."""
    asked = arguments["request"]
    assert isinstance(asked, DatasetRequest)
    return asked.parent_version is None and asked.retraining_request is None


def _states_a_level(_world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P3: the request states an evidence level.

    The contract states the rule twice: as P3 and as the exception X1, which must fire where P3
    fails (s12.4, p. 226). The call that arranges X1 therefore breaks P3 on purpose, so P3 reads
    only that a level is stated, and the exception test checks the refusal.
    """
    asked = arguments["request"]
    assert isinstance(asked, DatasetRequest)
    return asked.evidence_level is not None


@dataclass(frozen=True)
class PreviewWorld(QueryWorld):
    """A query world that also arranges the refusal of X1."""

    def arrange(self, clause: Clause) -> Call:
        """Build the plain state, or the request that asks for models only for X1."""
        if clause.identifier != "X1":
            return super().arrange(clause)
        self.world.sources.content = preview_content()
        asked = request(evidence_level=EvidenceLevel.MODELS_ONLY)
        return Call(self.world.service, {"member": PRACTITIONER, "request": asked})


_BINDING = QueryBinding(
    plain=_plain,
    meets={
        "P1": person_exists,
        "P2": _names_exist,
        "P3": _states_a_level,
    },
)


@contextlib.contextmanager
def open_world(folder: Path) -> Iterator[PreviewWorld]:
    """Open a fresh world in a folder, and close it at the end."""
    with ModelsWorld.open(folder) as world:
        yield PreviewWorld(world, _BINDING)
