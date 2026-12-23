"""The identifier of a field of a sequence, which every computer derives alike (I-24)."""

import uuid
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.identifiers import ObservationFieldId, SequenceId, TrackId

_SEQUENCES: Final = st.uuids().map(SequenceId)
_FIELDS: Final = st.uuids().map(ObservationFieldId)
_TRACKS: Final = st.none() | st.uuids().map(TrackId)
_PARTS: Final = st.tuples(_SEQUENCES, _FIELDS, _TRACKS)
"""What a field of a sequence covers: the sequence, the observation field and the track."""


@given(one=_PARTS, other=_PARTS)
def test_two_fields_share_an_identifier_only_when_they_cover_the_same(
    one: tuple[SequenceId, ObservationFieldId, TrackId | None],
    other: tuple[SequenceId, ObservationFieldId, TrackId | None],
) -> None:
    # Each mix takes some parts from one field and the rest from the other, so the fields differ
    # in a single part as often as in all of them.
    for sequence in (one[0], other[0]):
        for field in (one[1], other[1]):
            for track in (one[2], other[2]):
                parts = (sequence, field, track)

                assert (field_identifier(*parts) == field_identifier(*one)) == (parts == one)


def test_a_later_release_derives_the_identifiers_that_the_records_name() -> None:
    # The answers of an organisation name these identifiers, so a new release that derived others
    # would part each field from its answers.
    sequence = SequenceId(uuid.UUID(int=1))
    field = ObservationFieldId(uuid.UUID(int=2))

    of_a_track = field_identifier(sequence, field, TrackId(uuid.UUID(int=3)))
    of_the_sequence = field_identifier(sequence, field, None)

    assert str(of_a_track) == "b27d6f4d-d8f6-5645-bc60-378d82bd1251"
    assert str(of_the_sequence) == "2553efe5-e6f2-58e7-afab-6d18c9fda9bd"
