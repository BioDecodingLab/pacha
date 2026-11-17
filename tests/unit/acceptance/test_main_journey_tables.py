"""Tests that every feature file of the main journey's six use cases keeps its step table.

The coding builds the main journey first (D-1071), and its tasks wait for these scenarios. The
generator of tools/scenario_steps removes the table of a feature file whose input is gone, and
the shared table tests then still pass, so this file names the six feature files outright.
"""

from typing import Final

import pytest

from tests.acceptance.steps.scenario import STEPS, FeatureTable

MAIN_JOURNEY: Final = (
    "media/uc_14_import_media.feature",
    "annotation/uc_01_take_a_batch.feature",
    "annotation/uc_37_configure_the_consensus_rule.feature",
    "annotation/uc_16_review_sequence.feature",
    "publication/uc_11_export_the_dataset.feature",
    "synchronisation/uc_10_synchronise.feature",
)
"""The feature files of the main journey's use cases, in the journey's order (D-1071)."""


@pytest.mark.parametrize("feature", MAIN_JOURNEY)
def test_each_feature_file_of_the_main_journey_has_its_table_and_test_module(feature: str) -> None:
    path = STEPS / feature
    table = FeatureTable.read(path.with_suffix(".json"))
    assert table.feature == feature
    assert path.with_name(f"test_{path.stem}.py").is_file()
