"""The acceptance tests of UC-08, Generate dataset, one per scenario."""

from pytest_bdd import scenarios

scenarios("models/uc_08_generate_dataset.feature")
