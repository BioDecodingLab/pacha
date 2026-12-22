"""Which version of a field moves its answers, read from the versions that this computer holds.

Each test hands field versions to the handler over a real SQLite file. The rules come from UC-43
V7.4 and E10, D-370 and D-577.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.bus import reaction_name
from pacha.shared_kernel.enumerations import FieldReaders
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ObservationFieldId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.answer_moves import FieldVersionHandler, ReadersAct, readers_acts
from pacha.synchronisation.restricted_fields import OBSERVATION_FIELD, ThirdFolderHandler
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import stamp_at
from tests.support.moved_answers import FieldRows
from tests.support.records import sample_record

_FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-0000-7000-8000-00000000000f"))
_EVERYONE: Final = FieldReaders.EVERY_MEMBER
_COORDINATORS_ONLY: Final = FieldReaders.COORDINATORS_ONLY
_EXPERTS_TOO: Final = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS


@pytest.fixture(name="own")
def _own(tmp_path: Path) -> Iterator[OwnFile]:
    with open_own_file(tmp_path) as opened:
        yield opened


def _version(number: int, readers: FieldReaders | None, record: int) -> Record:
    body = {"field": str(_FIELD), "version": number}
    if readers is not None:
        body["readers"] = readers.value
    return sample_record(record_type=OBSERVATION_FIELD).model_copy(
        update={
            "identifier": RecordId(uuid.UUID(f"0190f2a4-0000-7000-8000-{record:012x}")),
            "body": body,
        }
    )


def _hand(own: OwnFile, record: Record, minute: int | None) -> Record:
    """Hand a version to the handler: arrived at a minute and counted, or waiting."""
    verdict = None if minute is None else Verdict.COUNTS
    arrival = None if minute is None else ArrivalKey(stamp_at(minute), record.identifier)
    with own.transaction():
        FieldVersionHandler(own).handle(record.model_copy(update={"verdict": verdict}), arrival)
    return record


def _acts(own: OwnFile, fields: FieldRows | None = None) -> list[ReadersAct]:
    return readers_acts(own.connection, fields or FieldRows(), _FIELD)


def _act(own: OwnFile, fields: FieldRows | None = None) -> tuple[RecordId, FieldReaders] | None:
    """Name the last act, which gave the field its readers, or None without any act."""
    acts = _acts(own, fields)
    return (acts[-1].record, acts[-1].readers) if acts else None


def test_a_field_that_every_member_always_read_has_no_act(own: OwnFile) -> None:
    _hand(own, _version(1, _EVERYONE, 1), 1)

    assert _act(own) is None


def test_a_rename_or_a_deletion_after_a_restriction_leaves_the_restriction_as_the_act(
    own: OwnFile,
) -> None:
    restriction = _hand(own, _version(2, _COORDINATORS_ONLY, 5), 2)
    _hand(own, _version(3, _COORDINATORS_ONLY, 6), 3)
    _hand(own, _version(4, None, 7), 4)

    assert _act(own) == (restriction.identifier, _COORDINATORS_ONLY)


def test_the_last_change_of_readers_is_the_act_whatever_order_the_versions_land_in(
    own: OwnFile,
) -> None:
    lift = _hand(own, _version(3, _EVERYONE, 6), 3)
    _hand(own, _version(2, _COORDINATORS_ONLY, 5), 2)

    assert _act(own) == (lift.identifier, _EVERYONE)


def test_a_version_that_annotation_refuses_changes_no_readers(own: OwnFile) -> None:
    restriction = _hand(own, _version(2, _COORDINATORS_ONLY, 5), 2)
    refused = _hand(own, _version(3, _EVERYONE, 6), 3)

    assert _act(own, FieldRows(refused={refused.identifier})) == (
        restriction.identifier,
        _COORDINATORS_ONLY,
    )


def test_a_waiting_version_is_the_act_until_a_rival_of_the_same_version_arrives(
    own: OwnFile,
) -> None:
    waiting = _hand(own, _version(2, _EXPERTS_TOO, 6), None)
    before = _act(own)

    rival = _hand(own, _version(2, _COORDINATORS_ONLY, 5), 2)

    # The rival replaced the same version first, so the waiting one will lose (UC-43 E10, D-370).
    assert before == (waiting.identifier, _EXPERTS_TOO)
    assert _act(own) == (rival.identifier, _COORDINATORS_ONLY)


@pytest.mark.parametrize(
    ("known", "chosen", "fewer"),
    [
        (_EVERYONE, _COORDINATORS_ONLY, True),
        (_EVERYONE, _EXPERTS_TOO, True),
        (_EXPERTS_TOO, _COORDINATORS_ONLY, True),
        (_COORDINATORS_ONLY, _EXPERTS_TOO, False),
        (_COORDINATORS_ONLY, _EVERYONE, False),
        (_EXPERTS_TOO, _EVERYONE, False),
    ],
)
def test_a_waiting_act_tells_whether_it_takes_readers_away(
    own: OwnFile, known: FieldReaders, chosen: FieldReaders, *, fewer: bool
) -> None:
    _hand(own, _version(2, known, 5), 2)
    _hand(own, _version(3, chosen, 6), None)

    act = _acts(own)[-1]

    assert (act.readers, act.waits, act.takes_readers_away) == (chosen, True, fewer)


def test_each_waiting_act_is_compared_with_the_version_before_it(own: OwnFile) -> None:
    _hand(own, _version(2, _COORDINATORS_ONLY, 5), None)
    _hand(own, _version(3, _EXPERTS_TOO, 6), None)

    acts = _acts(own)

    # Every member still reads the field in the store. The first act alone takes readers away, so
    # it alone sends copies before it leaves; the second adds experts to it, and a rival may win
    # over the second one (UC-10 V7, UC-43 E10).
    assert [(act.readers, act.takes_readers_away) for act in acts] == [
        (_COORDINATORS_ONLY, True),
        (_EXPERTS_TOO, False),
    ]


def test_the_handler_of_versions_names_the_handler_that_it_composes(own: OwnFile) -> None:
    # A version that replaces the inner handler changes this name, so every record replays (C13).
    assert reaction_name(ThirdFolderHandler(own)) in reaction_name(FieldVersionHandler(own))


def test_a_version_handed_again_as_waiting_keeps_its_arrival(own: OwnFile) -> None:
    lift = _hand(own, _version(3, _EVERYONE, 6), 3)
    _hand(own, _version(2, _COORDINATORS_ONLY, 5), 2)

    _hand(own, lift, None)

    act = _acts(own)[-1]
    assert (act.record, act.waits) == (lift.identifier, False)


def test_a_version_refused_at_arrival_keeps_no_row(own: OwnFile) -> None:
    waiting = _hand(own, _version(2, _COORDINATORS_ONLY, 5), None)

    with own.transaction():
        FieldVersionHandler(own).handle(
            waiting.model_copy(update={"verdict": Verdict.NOT_COUNTED}),
            ArrivalKey(stamp_at(2), waiting.identifier),
        )

    assert _act(own) is None


def test_a_version_whose_body_does_not_read_notes_no_field(own: OwnFile) -> None:
    unreadable = _version(2, _COORDINATORS_ONLY, 5).model_copy(update={"body": {"field": 7}})

    _hand(own, unreadable, 2)

    assert own.connection.execute("SELECT field FROM field_to_move").fetchall() == []
