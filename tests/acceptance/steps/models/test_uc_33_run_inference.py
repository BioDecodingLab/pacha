"""The acceptance tests of UC-33, UC-33 Run inference, one per scenario."""

from pytest_bdd import scenarios

scenarios("models/uc_33_run_inference.feature")
