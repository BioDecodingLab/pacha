"""The record of a coordinator's discard of some answers, for the tests of what it reopens."""

from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, make_record
from tests.support.annotation import KEY, PartitionWorld


def discard_record(world: PartitionWorld, coordinator: PersonId, *answers: object) -> Record:
    """Make a Discard that a coordinator signs, without landing it.

    Args:
        world: The wired module, whose clock dates the record.
        coordinator: Who discards.
        *answers: The identifiers of the answers that stop counting.

    Returns:
        The record.
    """
    return make_record(
        world.clock,
        record_type="Discard",
        version=1,
        author=coordinator,
        key=KEY,
        body={
            "answers": [str(answer) for answer in answers],
            "discarded_at": str(to_column(world.clock.now())),
            "reason": "the card was mislabelled",
        },
    )
