"""Every record type that a module writes or reacts to has the operations that write it (D-370).

The arrival check refuses a type that no operation writes as one that PACHA cannot read (UC-10
E23). A module that writes a type under a name of its own, or a subscriber that reacts to a new
type, therefore needs a line in the table of written types, or every computer would stop counting
those acts once their file passes an exchange.
"""

import inspect
from collections.abc import Iterator

from pacha.annotation import domain as annotation_domain
from pacha.annotation import subscriber as annotation_subscriber
from pacha.desktop_shell import reactions as shell_reactions
from pacha.desktop_shell import runs as shell_runs
from pacha.field_register import records as register_records
from pacha.field_register import subscriber as register_subscriber
from pacha.media import records as media_records
from pacha.media import subscriber as media_subscriber
from pacha.models import records as models_records
from pacha.models import subscriber as models_subscriber
from pacha.publication import records as publication_records
from pacha.publication import subscriber as publication_subscriber
from pacha.synchronisation import records as membership_records
from pacha.synchronisation import subscriber as membership_subscriber
from pacha.synchronisation.act_writers import RECORD_WRITERS
from pacha.synchronisation.writers import WRITERS
from pacha.synchronisation.written_types import WRITTEN_AS


def _handled() -> Iterator[str]:
    """Yield each type that a module's subscriber reacts to."""
    for table in (
        annotation_subscriber.HANDLERS,
        shell_reactions.REACTIONS,
        shell_runs.RUN_REACTIONS,
        register_subscriber.HANDLERS,
        media_subscriber.HANDLERS,
        models_subscriber.HANDLERS,
        publication_subscriber.HANDLERS,
        membership_subscriber.HANDLERS,
    ):
        yield from table


def _written() -> Iterator[str]:
    """Yield each type that a module declares it writes."""
    for _, kind in inspect.getmembers(annotation_domain, inspect.isclass):
        record_type = getattr(kind, "record_type", None)
        if isinstance(record_type, str):
            yield record_type
    yield from media_records.TABLES_OF
    yield from media_records.REMOVED_FROM
    yield media_records.DISCARDED_CARD
    yield from register_records.ROW_OF
    yield from register_records.REMOVAL_RECORD_TYPES
    yield from register_records.COORDINATOR_RECORD_TYPES
    yield register_records.REFERENCE_DISTANCE
    yield register_records.NOTES_ANSWER
    yield from (kind.value for kind in models_records.RecordType)
    yield from (kind.value for kind in publication_records.RecordType)
    yield from (
        membership_records.ORGANISATION,
        membership_records.PERSON,
        membership_records.ROLE_GRANT,
        membership_records.FOUNDING_RECORD,
        membership_records.COMPUTER_KEY_REGISTRATION,
        membership_records.COMPUTER_KEY_REVOCATION,
        membership_records.PERSON_REMOVAL,
    )


def test_every_type_that_a_module_writes_or_handles_has_the_operations_that_write_it() -> None:
    # PACHA writes the record that carries a pending file's stamps itself, with no operation, so
    # only the key rules judge it (D-597).
    without_operation = {membership_records.FILE_STAMPS}

    missing = {*_handled(), *_written()} - WRITERS.keys() - without_operation

    assert missing == set()


def test_each_type_written_under_a_modules_own_name_stands_for_types_that_the_contracts_write() -> (
    None
):
    named = {name for names in WRITTEN_AS.values() for name in names}

    assert named - RECORD_WRITERS.keys() == set()
    assert all(WRITERS[kind] for kind in WRITTEN_AS)


def test_a_coordinators_row_of_a_station_has_the_writers_of_the_station() -> None:
    assert WRITERS["StationForCoordinators"] == RECORD_WRITERS["Station"]
    assert WRITERS["ModelRemoval"] == ("delete_model",)


def test_a_licence_record_has_the_writers_of_the_organisation() -> None:
    # The founder writes the organisation in the founding file, and a coordinator changes its
    # default licences later (UC-11 V4), so the arrival check admits no other author.
    assert WRITERS["LicenceRecord"] == ("found_organisation", "set_default_licences")


def test_a_held_field_counts_from_the_review_partition_and_from_the_experts_escalation() -> None:
    # The contracts of accept_partition and change_batch list the ReviewBatch alone, so without
    # the holdings' own writers every computer would refuse the doubtful fields of a review batch
    # that a coordinator cut (UC-06 main.3).
    assert set(WRITERS["HeldField"]) == {"accept_partition", "change_batch", "escalate_fields"}
