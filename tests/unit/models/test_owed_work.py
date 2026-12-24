"""Unit tests of what the three lines of the models worker share while their work waits."""

import logging

import pytest

from pacha.models.owed_work import WaitCause, WaitLog


def test_the_log_hears_once_of_each_cause_that_keeps_work_waiting(
    caplog: pytest.LogCaptureFixture,
) -> None:
    waits = WaitLog[WaitCause](logging.getLogger("pacha.models.following"))

    for _ in range(2):
        waits.waits(WaitCause.MODEL_FILES, logging.WARNING, "no file of %s", "the detector")
        waits.waits(WaitCause.WORKER, logging.WARNING, "no worker")

    assert caplog.messages == ["no file of the detector", "no worker"]
