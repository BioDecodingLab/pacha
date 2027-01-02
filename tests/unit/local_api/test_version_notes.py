"""Unit test of the notes that the services of the running core share (CE-5, UC-01 E6)."""

import uuid

from pacha.annotation.field_changes import SpeciesStanding
from pacha.local_api.version_notes import VersionNotes
from pacha.shared_kernel.bus import NeverReached, RecordBus
from pacha.shared_kernel.identifiers import (
    CameraId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.setting_chains import SettingKind
from pacha.synchronisation.domain import RecordVersion
from tests.support.bus import History, Waiting

_READER = PersonId(uuid.UUID(int=1))
_BEFORE = RecordId(uuid.UUID(int=11))
_HERS = RecordId(uuid.UUID(int=12))


def test_each_of_the_five_notes_hears_that_pacha_took_an_act_back() -> None:
    history = History()
    bus = RecordBus(history, Waiting(history))
    notes = VersionNotes.following(bus)
    person, camera = PersonId(uuid.UUID(int=2)), CameraId(uuid.UUID(int=3))
    field = ObservationFieldId(uuid.UUID(int=4))
    setting = (SettingKind.CURRENT_MODEL, field)
    old, new = ModelId(uuid.UUID(int=5)), ModelId(uuid.UUID(int=6))
    read, written = RecordVersion("a" * 64), RecordVersion("b" * 64)
    species = FieldValueId(uuid.UUID(int=7))
    off = SpeciesStanding(listed=False, retired=False)
    on = SpeciesStanding(listed=True, retired=False)
    notes.people.note_change(_READER, person, over=read, version=written, by=_HERS)
    notes.fields.note_change(_READER, field, over=_BEFORE, version=_HERS, by=_HERS)
    notes.register.note_change(_READER, camera, over=_BEFORE, version=_HERS, by=_HERS)
    notes.settings.note_change(_READER, setting, over=old, version=new, by=_HERS)
    notes.species.note_change(_READER, species, over=off, version=on, by=_HERS)

    bus.tell_taken_back({_HERS: NeverReached(writes=None)})

    assert notes.people.last_seen(_READER, person) == read
    assert notes.fields.last_seen(_READER, field) == _BEFORE
    assert notes.register.last_seen(_READER, camera) == _BEFORE
    assert notes.settings.last_seen(_READER, setting) == old
    assert notes.species.last_seen(_READER, species) == off
