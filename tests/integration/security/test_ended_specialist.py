"""Threat LA-6 at an end date: a specialist's role stops at the enforcement point when it ends.

A specialist's grant ends on her end date, and her role counts through its last instant, itself
included (D-278). The test calls the specialists' act ``list_review_assignments`` over a real
core, whose trusted clock the test sets, on her last instant and one microsecond later. It
arranges her grant as the test of threat LA-6 does, in Synchronisation's file (D-190, QA-5).
"""

import dataclasses
import datetime as dt
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final
from uuid import UUID

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import ROLE_REFUSAL_STATUS, UNAVAILABLE_STATUS, create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread
from pacha.local_api.enforcement import REFUSALS
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.operations import catalog_operations
from pacha.shared_kernel.enumerations import Role, RoleGrantState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Interval
from pacha.synchronisation.domain import last_instant_of
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.synchronisation import InMemoryKeyring

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
SPECIALIST: Final = PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607201"))
GRANTED_AT: Final = dt.datetime(2026, 10, 16, 14, 0, tzinfo=dt.UTC)
LAST: Final = last_instant_of(dt.date(2027, 4, 19))
"""The last instant of her grant: 19 April 2027 at 23:59:59.999999 UTC."""

(ACT,) = (op for op in catalog_operations() if op.name == "list_review_assignments")
"""An act that only a specialist may make: listing the review batches she is named on."""


@contextmanager
def _api(folder: Path, clock: TrustedClock) -> Iterator[TestClient]:
    ModuleFiles(folder).arrange(
        Module.SYNCHRONISATION,
        "role_grant",
        {
            "person": SPECIALIST,
            "role": Role.SPECIALIST,
            "validity": Interval(GRANTED_AT, LAST),
            "escalation_days": 7,
            "review_batch_days": 10,
            # The handler writes Granted when a grant arrives, and no handler writes Expired.
            "state": RoleGrantState.GRANTED,
        },
    )
    ports = dataclasses.replace(BEFORE_SYNCHRONISATION, clock=clock)
    # The core reads this computer's secure store, which no test may touch, so the stand-in
    # replaces keyring's while the core opens (C12 of D-1066).
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(keyring, "get_keyring", InMemoryKeyring)
        core = CoreThread(lambda: Core.open(folder, ports, ChangeFeed()))
    with core, TestClient(create_app(LaunchKey(THE_KEY), core, ChangeFeed())) as client:
        yield client


def _refusals(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [entry for entry in caplog.records if entry.name == REFUSALS.name]


def _call(client: TestClient) -> tuple[int, object]:
    response = client.post(ACT.path, json={"specialist": str(SPECIALIST)}, headers=HEADERS)
    return response.status_code, response.json()


def test_the_enforcement_point_admits_a_specialist_on_her_last_instant_only(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    trusted = FakeClock(LAST)
    with _api(tmp_path, trusted) as client, caplog.at_level(logging.WARNING, REFUSALS.name):
        on_the_last, admitted_refusals = _call(client), len(_refusals(caplog))
        trusted.advance(dt.timedelta(microseconds=1))
        before = time.time()
        after_the_last = _call(client)
        moment = time.time()

    # The act itself has no body yet, so the module may answer anything but a role refusal.
    assert on_the_last[0] != ROLE_REFUSAL_STATUS
    assert admitted_refusals == 0
    assert after_the_last == (ROLE_REFUSAL_STATUS, {"exception": "ActOutsideRole"})
    (entry,) = _refusals(caplog)
    # The logging module sets the fields of «extra» as the entry's own attributes (QA-5).
    assert (entry.__dict__["actor"], entry.__dict__["action"]) == (SPECIALIST, ACT.name)
    assert before <= entry.created <= moment


def test_a_dated_grant_without_a_trusted_time_answers_that_the_time_is_unknown(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with (
        _api(tmp_path, BEFORE_SYNCHRONISATION.clock) as client,
        caplog.at_level(logging.WARNING, REFUSALS.name),
    ):
        answer = _call(client)

    assert answer == (UNAVAILABLE_STATUS, {"exception": "TrustedTimeUnknown"})
    assert _refusals(caplog) == []
