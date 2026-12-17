"""Unit tests of the confidentiality commitment: its text, its order of arrival and its mark.

A coordinator writes the text that each member accepts at sign-up (UC-46 main.4, D-959). The
tests write it through the service on a founded computer and land its record as the exchange
would, then read the text of sign-up and the founding checklist (D-694, D-813).
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.records import (
    Record,
    Verdict,
    decode_record,
    encode_record,
    make_record,
)
from pacha.synchronisation import records
from pacha.synchronisation.commitments import CommitmentHandler, ConfidentialityCommitment
from pacha.synchronisation.records import CONFIDENTIALITY_COMMITMENT, RecordMaker
from tests.support.bus import arrival
from tests.support.clock import FakeClock
from tests.support.founding import DETAILS, PLACE, SHARED, FoundingWorld, access
from tests.support.people import founded_world, key_of, organisation_of, waiting_of
from tests.support.records import signer_for_test

_FIRST: Final = "I keep private every person whom a photo shows."
_SECOND: Final = "I keep private the faces and the names that the photos and videos show."
_ORGANISATION: Final = OrganisationId(uuid.UUID("3f6c1e2a-9b4d-4c7e-8a1f-2d5b6c7e8f90"))
_WHITE_SPACE: Final = st.text(
    alphabet=st.characters(categories=("Zs", "Zl", "Zp")) | st.sampled_from("\t\n\r\x0b\x0c")
)


def _text_of_sign_up(world: FoundingWorld) -> str:
    return world.service.get_sign_up_prefill(None, organisation_of(world)).commitment_text


def _commitment_is_marked(world: FoundingWorld) -> bool:
    summary = world.service.get_founding_summary(access(), PLACE, DETAILS.organisation_name)
    (first, *_) = summary.checklist
    assert first.step == "WriteConfidentialityCommitment"
    return first.marked


def _written(world: FoundingWorld, founder: PersonId, text: str) -> Record:
    # Each act takes a minute, so a later act has a later time and a greater identifier.
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.write_confidentiality_commitment(founder, text)
    return waiting_of(world, CONFIDENTIALITY_COMMITMENT)[-1]


def _forged(
    world: FoundingWorld, founder: PersonId, organisation: OrganisationId, text: str
) -> Record:
    # The service never writes such a body, so the test signs the record itself.
    return make_record(
        world.clock,
        record_type=CONFIDENTIALITY_COMMITMENT,
        version=records.VERSION,
        author=founder,
        key=key_of(world, founder).computer_key,
        body={"organisation": str(organisation), "text": text},
    )


def _land(
    world: FoundingWorld, record: Record, minute: int, verdict: Verdict = Verdict.COUNTS
) -> None:
    world.arrivals.land(arrival(record, minute, verdict))
    world.bus.catch_up()


@given(
    before=st.text(),
    character=st.characters(categories=("L", "N", "P", "S")),
    after=st.text(),
)
def test_a_text_with_a_character_other_than_white_space_comes_back_as_written(
    before: str, character: str, after: str
) -> None:
    text = before + character + after
    maker = RecordMaker(FakeClock(), signer_for_test().key)
    author = PersonId(uuid.UUID(int=7))

    line = encode_record(ConfidentialityCommitment(_ORGANISATION, text).record_of(maker, author))
    body = records.read_body(records.ConfidentialityCommitmentBody, decode_record(line))

    assert body.text == text


@given(text=_WHITE_SPACE)
def test_a_text_of_white_space_alone_is_no_commitment(text: str) -> None:
    with pytest.raises(InvalidInputError):
        ConfidentialityCommitment(_ORGANISATION, text)


def test_a_blank_text_writes_no_record_and_leaves_the_step_unmarked(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        with pytest.raises(InvalidInputError) as refused:
            world.service.write_confidentiality_commitment(founder, " \n\t ")

        assert refused.value.location == "text"
        assert waiting_of(world, CONFIDENTIALITY_COMMITMENT) == []
        assert not _commitment_is_marked(world)


def test_the_step_is_marked_at_once_while_the_text_waits_for_its_arrival(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        _written(world, founder, _FIRST)

        assert _commitment_is_marked(world)


def test_the_text_of_sign_up_stays_empty_while_the_text_waits_for_its_arrival(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        _written(world, founder, _FIRST)

        assert _text_of_sign_up(world) == ""


def test_the_text_that_arrives_last_counts_even_when_it_was_written_first(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        first = _written(world, founder, _FIRST)
        second = _written(world, founder, _SECOND)

        _land(world, second, 1)
        _land(world, first, 2)

        assert _text_of_sign_up(world) == _FIRST


def test_two_texts_with_one_stamp_follow_the_order_of_their_identifiers(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        first = _written(world, founder, _FIRST)
        second = _written(world, founder, _SECOND)

        world.arrivals.land(arrival(second, 1), arrival(first, 1))
        world.bus.catch_up()

        later = max((first, second), key=lambda record: record.identifier)
        assert _text_of_sign_up(world) == later.body["text"]


def test_a_record_handed_as_waiting_after_its_arrival_keeps_its_place(tmp_path: Path) -> None:
    # A handler leaves the same rows whatever the order of the two handings (C52 of D-1079).
    with founded_world(tmp_path) as (world, founder):
        written = _written(world, founder, _FIRST)
        _land(world, written, 1)

        with world.own.connection:
            CommitmentHandler(world.own).handle(written, None)

        assert _text_of_sign_up(world) == _FIRST


def test_a_refused_record_handed_as_waiting_after_its_arrival_marks_no_step(
    tmp_path: Path,
) -> None:
    # A handler leaves the same rows whatever the order of the two handings (C52 of D-1079).
    with founded_world(tmp_path) as (world, founder):
        written = _written(world, founder, _FIRST)
        _land(world, written, 1, Verdict.NOT_COUNTED)

        with world.own.connection:
            CommitmentHandler(world.own).handle(written, None)

        assert not _commitment_is_marked(world)


def test_a_refused_text_reaches_nobody_and_takes_back_its_mark(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        refused = _written(world, founder, _FIRST)

        _land(world, refused, 1, Verdict.NOT_COUNTED)

        assert _text_of_sign_up(world) == ""
        assert not _commitment_is_marked(world)


def test_a_refused_text_leaves_the_text_that_arrived_before_it(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        counted = _written(world, founder, _FIRST)
        refused = _written(world, founder, _SECOND)

        _land(world, counted, 1)
        _land(world, refused, 2, Verdict.NOT_COUNTED)

        assert _text_of_sign_up(world) == _FIRST
        assert _commitment_is_marked(world)


def test_a_body_with_a_blank_text_gives_no_row_on_arrival(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        forged = _forged(world, founder, organisation_of(world), "   ")

        _land(world, forged, 1)

        assert _text_of_sign_up(world) == ""
        assert not _commitment_is_marked(world)


def test_a_commitment_of_another_organisation_leaves_the_step_unmarked(tmp_path: Path) -> None:
    # A store holds one organisation (D-776), so only a forged body names another one.
    with founded_world(tmp_path) as (world, founder):
        forged = _forged(world, founder, _ORGANISATION, _FIRST)

        _land(world, forged, 1)

        assert not _commitment_is_marked(world)


def test_a_replay_drops_the_text_of_a_record_whose_file_left_the_history(tmp_path: Path) -> None:
    # A withdrawn file takes its records out of the history (UC-10 E14), and the late records
    # that land before the checkpoint make the subscriber clear its rows and replay (D-694).
    with founded_world(tmp_path) as (world, founder):
        world.arrivals.land(*(arrival(record, 0) for record in world.outbox.records_for(SHARED)))
        gone = _written(world, founder, _FIRST)
        earlier = _written(world, founder, _SECOND)
        late = _written(world, founder, _SECOND + " Always.")
        _land(world, gone, 5)
        del world.arrivals.arrivals[arrival(gone, 5).key]

        world.arrivals.land(arrival(earlier, 2), arrival(late, 3))
        world.bus.catch_up()

        assert _text_of_sign_up(world) == _SECOND + " Always."
