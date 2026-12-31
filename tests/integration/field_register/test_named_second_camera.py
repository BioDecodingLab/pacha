"""confirm_import records which visits the second camera of two places takes, over the real file.

She names a second camera for one camera at two places. That camera takes what follows the
placement or swap that split the visits, and keeps the visits where it still stands after the
first camera leaves the earlier place (UC-13 E14.1, D-652).
"""

import datetime as dt
from pathlib import Path

import pytest

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.dtos import BuiltDeployment, ImportDoubt
from pacha.shared_kernel.enumerations import DoubtKind, VisitAction
from tests.contract_bindings.field_register.epicollect import connected
from tests.support.field_register import RegisterWorld, typed_time
from tests.support.import_confirmation import at_offset, confirm, shown_of
from tests.support.named_scenes import Answer, Held, add, apr, held_by, mar, resolved


@pytest.mark.parametrize(
    ("entries", "seconds", "missing", "expected"),
    [
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, apr(10), "ST45", "CAM 301", None),
                (VisitAction.REVISION, apr(20), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "ST45": "CAM 303"},
            {"ST41": apr(1), "ST43": apr(9)},
            {
                "CAM 301": [("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION])],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION])],
                "CAM 303": [("ST45", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, typed_time(2026, 2, 1, 9, 0), "ST40", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 2, 9, 9, 0), "ST40", "CAM 301", None),
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(10), "ST45", "CAM 301", None),
                (VisitAction.REVISION, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 2, 1, 9, 0), "ST44", "CAM 303", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 2, 9, 9, 0), "ST44", "CAM 303", None),
                (VisitAction.PLACEMENT, typed_time(2026, 2, 11, 9, 0), "ST44", "CAM 303", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 2, 19, 9, 0), "ST44", "CAM 303", None),
                (VisitAction.PLACEMENT, mar(1), "ST45", "CAM 303", None),
            ],
            {"ST43": "CAM 302"},
            {"ST41": apr(1)},
            {
                "CAM 301": [
                    ("ST40", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
                "CAM 303": [
                    ("ST44", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST44", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, mar(1), "ST41", "CAM 305", None),
                (VisitAction.SWAP, apr(25), "ST41", "CAM 305", "CAM 301"),
            ],
            {"ST43": "CAM 302"},
            {"ST41": apr(22), "ST43": apr(24)},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                    ("ST41", []),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(25), "ST43", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 5, 9, 0), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 8, 9, 0), "ST41", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.SWAP, apr(20), "ST41", "CAM 301", "CAM 306"),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.SWAP]),
                    ("ST45", [VisitAction.PLACEMENT]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, apr(22), "ST45", "CAM 305", None),
                (VisitAction.SWAP, apr(25), "ST45", "CAM 305", "CAM 301"),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", []),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, mar(1), "ST43", "CAM 305", None),
                (VisitAction.SWAP, apr(2), "ST43", "CAM 305", "CAM 301"),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, mar(1), "ST45", "CAM 306", None),
                (VisitAction.SWAP, apr(10), "ST45", "CAM 306", "CAM 301"),
                (VisitAction.REVISION, apr(20), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "ST45": "CAM 303"},
            {},
            {
                "CAM 301": [("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION])],
                "CAM 302": [("ST43", [VisitAction.REVISION])],
                "CAM 303": [("ST45", [])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, mar(1), "ST41", "CAM 303", None),
                (VisitAction.PLACEMENT, apr(10), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(15), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST45", "CAM 301", None),
                (VisitAction.PLACEMENT, apr(25), "ST44", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {"ST43": apr(9)},
            {
                "CAM 301": [("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION])],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST44", [VisitAction.PLACEMENT]),
                ],
                "CAM 303": [("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.REVISION, apr(25), "ST43", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "ST45": "CAM 303"},
            {},
            {
                "CAM 301": [("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.REVISION])
                ],
                "CAM 303": [("ST45", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.REVISION, apr(25), "ST43", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "ST45": "CAM 303"},
            {},
            {
                "CAM 301": [("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL])
                ],
                "CAM 303": [("ST45", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(10), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST43", [VisitAction.REVISION]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, mar(1), "ST43", "CAM 305", None),
                (VisitAction.SWAP, typed_time(2026, 5, 1, 9, 0), "ST43", "CAM 305", "CAM 301"),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST43", [VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RELOCATION, typed_time(2026, 5, 5, 9, 0), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT]),
                    ("ST43", [VisitAction.RELOCATION, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
                (VisitAction.RELOCATION, typed_time(2026, 5, 12, 9, 0), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 14, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                    ("ST43", [VisitAction.RELOCATION, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, mar(1), "ST43", "CAM 305", None),
                (VisitAction.SWAP, apr(2), "ST43", "CAM 305", "CAM 301"),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [("ST43", [VisitAction.REVISION])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 3, 9, 0), "ST44", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 5, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 7, 9, 0), "ST44", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "ST44": "CAM 303"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION])],
                "CAM 303": [("ST44", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.SWAP, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 15, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST43", [VisitAction.REVISION]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT, VisitAction.SWAP])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(10), "ST44", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "away": None},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST43", [VisitAction.REVISION]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST44", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 5, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "away": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST43", [VisitAction.REVISION]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RELOCATION, apr(10), "ST44", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 5, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 10, 9, 0), "ST44", "CAM 301", None),
            ],
            {"ST44": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT]),
                    ("ST44", [VisitAction.RELOCATION, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 3, 9, 0), "ST44", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 5, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 7, 9, 0), "ST40", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 9, 9, 0), "ST40", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 12, 9, 0), "ST44", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "ST44": "CAM 303"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST40", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT]),
                ],
                "CAM 303": [
                    ("ST44", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, mar(1), "ST43", "CAM 303", None),
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 5, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT]),
                ],
                "CAM 303": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, mar(1), "ST44", "CAM 303", None),
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST44", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.PLACEMENT]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
                "CAM 303": [
                    ("ST44", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.SWAP, typed_time(2026, 5, 10, 9, 0), "ST43", "CAM 301", "CAM 301"),
            ],
            {"ST43": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.SWAP]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.PLACEMENT, mar(1), "ST44", "CAM 303", None),
                (VisitAction.RETRIEVAL, apr(10), "ST44", "CAM 301", None),
                (VisitAction.RELOCATION, apr(15), "ST43", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "moved": None},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT]),
                    ("ST43", [VisitAction.RELOCATION]),
                ],
                "CAM 303": [
                    ("ST44", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(10), "ST43", "CAM 301", None),
                (VisitAction.RELOCATION, apr(15), "ST45", "CAM 301", None),
                (VisitAction.RELOCATION, apr(20), "ST40", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "moved": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.RELOCATION]),
                    ("ST40", [VisitAction.RELOCATION]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(10), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(20), "ST45", "CAM 301", None),
                (VisitAction.REVISION, apr(25), "ST41", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "ST45": "CAM 302"},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.REVISION]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.REVISION]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(10), "ST43", "CAM 301", None),
                (VisitAction.PLACEMENT, apr(15), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(20), "ST41", "CAM 301", None),
                (VisitAction.REVISION, typed_time(2026, 5, 1, 9, 0), "ST45", "CAM 301", None),
            ],
            {"ST43": "CAM 302"},
            {"ST41": apr(12)},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST45", [VisitAction.REVISION]),
                ],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, apr(2), "ST43", "CAM 301", None),
                (VisitAction.REVISION, apr(5), "ST41", "CAM 301", None),
                (VisitAction.RETRIEVAL, apr(10), "ST43", "CAM 301", None),
                (VisitAction.RELOCATION, apr(15), "ST45", "CAM 301", None),
                (VisitAction.REVISION, apr(20), "ST44", "CAM 301", None),
            ],
            {"ST43": "CAM 302", "moved": "CAM 303", "away": None},
            {},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.REVISION]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
                "CAM 303": [("ST45", [VisitAction.RELOCATION])],
            },
        ),
    ],
    ids=[
        "two splits",
        "a visit with its own answer",
        "a swap back at the earlier place",
        "retrieved at both places, then placed",
        "retrieved at the earlier place, then used again",
        "swapped out at the earlier place, then placed",
        "retrieved at the earlier place, then swapped in",
        "two swaps",
        "another camera retrieved at the earlier place",
        "retrieved where it stands, after the share",
        "revised where it stands, after the share",
        "retrieved after a second camera of the first",
        "retrieved where it stands, before a later visit there",
        "placed where it stands",
        "swapped in where it stands",
        "moved from elsewhere to where it stands",
        "moved within reach where it stands",
        "swapped in as the second camera",
        "a later case where it stands",
        "swapped out where it stands, naming no camera",
        "retrieved by her answer typed elsewhere",
        "retrieved by her answer, typed at another camera's station",
        "retrieved at both places after its own move",
        "two second cameras, each keeping its visits",
        "a visit away for a third camera",
        "a retrieval for a third camera",
        "a swap that brings its own typed camera",
        "a move after a retrieval for a third camera",
        "brought back by a move she names it for",
        "brought back by two places",
        "placed at the earlier place after it was taken out",
        "moved by a third camera after it was taken out",
    ],
)
# pylint: disable-next=too-many-locals  # One name for each part of the scene.
def test_the_second_camera_of_two_places_takes_only_what_is_its_own(
    tmp_path: Path,
    entries: list[tuple[VisitAction, dt.datetime, str, str, str | None]],
    seconds: dict[str, str | None],
    missing: dict[str, dt.datetime],
    expected: dict[str, Held],
) -> None:
    # CAM 301 is placed at ST41 on 2 March and then as the case says. ``seconds`` names the
    # second camera of the two places that the deployment at each station shows, and ``missing``
    # dates the missing retrieval of the deployment at each station. A visit away from any
    # place goes to CAM 303, or to the camera that ``seconds`` names under «moved» for a move
    # and under «away» for any other visit, where None names no camera.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        cameras = {label: world.camera(label) for label in ("CAM 302", "CAM 303")}
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        for number, (action, typed, station, camera, brought) in enumerate(entries, start=2):
            add(world, number, action, typed, station, camera=camera, brought=brought)
        shown = shown_of(world)
        stations = {view.built_deployment: view.station_label for view in shown}
        ends = {
            view: at_offset(missing[station])
            for view, station in stations.items()
            if station in missing
        }

        def answer(view: BuiltDeployment, doubt: ImportDoubt) -> Answer:
            if doubt.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES:
                return cameras[str(seconds[view.station_label])], None
            if doubt.kind is not DoubtKind.VISIT_WITHOUT_DEPLOYMENT:
                return None, None
            moved = any(
                v.visit == doubt.visit and v.action is VisitAction.RELOCATION for v in view.visits
            )
            away = seconds.get("moved" if moved else "away", "CAM 303")
            return (None if away is None else cameras[away]), None

        confirm(world, shown, resolved(shown, ends, answer))

        assert {label: held_by(world, label) for label in expected} == expected


@pytest.mark.parametrize(
    ("entries", "away"),
    [
        (
            [
                (VisitAction.RETRIEVAL, apr(10), "ST43"),
                (VisitAction.RELOCATION, apr(15), "ST45"),
                (VisitAction.REVISION, apr(20), "ST45"),
            ],
            None,
        ),
        (
            [(VisitAction.SWAP, apr(10), "ST43"), (VisitAction.REVISION, apr(20), "ST45")],
            None,
        ),
        (
            [(VisitAction.RETRIEVAL, apr(10), "ST44"), (VisitAction.REVISION, apr(20), "ST45")],
            "CAM 302",
        ),
        (
            [(VisitAction.RETRIEVAL, apr(10), "ST41"), (VisitAction.REVISION, apr(20), "ST45")],
            None,
        ),
        (
            [
                (VisitAction.RETRIEVAL, apr(10), "ST43"),
                (VisitAction.RELOCATION, apr(15), "ST45"),
                (VisitAction.REVISION, apr(20), "ST44"),
            ],
            "CAM 302",
        ),
    ],
    ids=[
        "after its retrieval",
        "after its swap",
        "after her answer retrieves it",
        "after the first camera's retrieval",
        "named for a later visit only",
    ],
)
def test_a_later_visit_that_would_raise_an_unseen_doubt_is_refused(
    tmp_path: Path, entries: list[tuple[VisitAction, dt.datetime, str]], away: str | None
) -> None:
    # CAM 301 is placed at ST41 and at ST43 and revised at ST41, and she names CAM 302 for ST43
    # and ``away`` for a visit without a deployment other than a move. Each scene ends with a
    # visit that its camera cannot take as the preview shows it.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        second = world.camera("CAM 302")
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.PLACEMENT, apr(2), "ST43")
        add(world, 3, VisitAction.REVISION, apr(5))
        for number, (action, typed, station) in enumerate(entries, start=4):
            add(world, number, action, typed, station)
        shown = shown_of(world)

        def answer(view: BuiltDeployment, doubt: ImportDoubt) -> Answer:
            if doubt.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES:
                return second, None
            moved = any(
                v.visit == doubt.visit and v.action is VisitAction.RELOCATION for v in view.visits
            )
            unplaced = doubt.kind is DoubtKind.VISIT_WITHOUT_DEPLOYMENT and not moved
            return (second if unplaced and away is not None else None), None

        with pytest.raises(ValueError, match="raise a doubt that the preview did not show"):
            confirm(world, shown, resolved(shown, {}, answer))

        assert not world.rows(DeploymentRow)
