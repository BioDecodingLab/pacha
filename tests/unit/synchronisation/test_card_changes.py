"""Unit tests of the cards that Media's records of card files note for the upload (D-1056).

Each test lands invented records on one computer's file of Synchronisation and membership, as
the bus hands them to its subscriber, then reads the noted cards.
"""

import uuid
from pathlib import Path
from typing import Final

from pacha.shared_kernel.identifiers import CardId, PersonId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.synchronisation.card_changes import CARD_MEDIUM, ChangedCards
from tests.support.clock import START
from tests.support.weights import LAPTOP, computer

IMPORTER: Final = PersonId(uuid.UUID(int=31))
CARD: Final = CardId(uuid.UUID(int=41))


def _file_record(card: object) -> Record:
    return Record.model_validate(
        {
            "identifier": new_record_id(START),
            "type": CARD_MEDIUM,
            "version": 1,
            "author": IMPORTER,
            "key": LAPTOP,
            "time": START,
            "superseded_record": None,
            "body": {"card": card, "store_path": "CAM03_R1/DCIM/05150001.JPG"},
        }
    )


def test_a_record_of_a_card_file_notes_its_card_with_the_record(tmp_path: Path) -> None:
    record = _file_record(str(CARD))
    with computer(tmp_path) as here:
        here.arrive(record)

        assert ChangedCards(here.own).noted() == {CARD: record.identifier}


def test_a_record_that_failed_its_check_still_notes_its_card(tmp_path: Path) -> None:
    record = _file_record(str(CARD))
    with computer(tmp_path) as here:
        here.arrive(record, verdict=Verdict.NOT_COUNTED)

        assert ChangedCards(here.own).noted() == {CARD: record.identifier}


def test_a_later_record_of_the_card_keeps_the_card_that_the_upload_read(tmp_path: Path) -> None:
    first, later = _file_record(str(CARD)), _file_record(str(CARD))
    with computer(tmp_path) as here:
        here.arrive(first)
        here.arrive(later)

        ChangedCards(here.own).clear(CARD, first.identifier)

        assert ChangedCards(here.own).noted() == {CARD: later.identifier}


def test_the_upload_clears_a_card_that_no_record_named_since_it_read_it(tmp_path: Path) -> None:
    record = _file_record(str(CARD))
    with computer(tmp_path) as here:
        here.arrive(record)

        ChangedCards(here.own).clear(CARD, record.identifier)

        assert ChangedCards(here.own).noted() == {}


def test_a_body_without_a_readable_card_notes_nothing(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        here.arrive(_file_record(None), _file_record("not a card"))

        assert ChangedCards(here.own).noted() == {}
