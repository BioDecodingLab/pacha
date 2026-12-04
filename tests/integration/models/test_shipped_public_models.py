"""Tests that each public model of the table downloads, checks and describes itself (S12 of D-1061).

Each line downloads from its public source, so these tests run only in the nightly run
(D-1119). The adapter refuses the bytes unless they give the table's SHA-256, so a pass proves
that the address still serves the file that the release vetted. ONNX Runtime then opens the
stored weights, and the file's own description must agree with the table's input size and
categories, which the mapping of UC-28 reads before any download.
"""

import uuid
from pathlib import Path

import pytest

from pacha.models.local_models import LocalModelFiles
from pacha.models.model_reader import ModelDescription, OnnxReader
from pacha.models.model_source import ModelSource
from pacha.models.public_models import PUBLIC_MODELS, PublicModel
from pacha.shared_kernel.identifiers import ModelId
from tests.support.model_files import public_choice

pytestmark = pytest.mark.network


def _label(line: PublicModel) -> str:
    return f"{line.name} {line.version} {line.size}"


@pytest.mark.parametrize("line", PUBLIC_MODELS, ids=_label)
def test_a_shipped_model_downloads_from_its_source_and_agrees_with_its_line(
    line: PublicModel, tmp_path: Path
) -> None:
    source = ModelSource(tmp_path / "models")
    chosen = public_choice(line)
    model = ModelId(uuid.uuid4())

    source.store_weights(chosen, model)

    stored = LocalModelFiles(tmp_path / "models").runnable(model).weights[0]
    assert stored.stat().st_size == line.weights_bytes
    assert OnnxReader().describe(stored) == ModelDescription(line.input_size, line.categories)
