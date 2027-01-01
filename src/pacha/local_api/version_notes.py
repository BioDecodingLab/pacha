"""The versions that each person last saw, which the services of the running core share.

The core composes its services again when this computer's key changes or when the secure store
answers after a silence. The notes outlive a composition, as the queue of the models worker does.
PACHA therefore still refuses a stale change after a new composition, and the bus holds one listener
for each kind of note, however often the core composes (CE-5, UC-01 E6).
"""

from dataclasses import dataclass
from typing import Self

from pacha.annotation.field_changes import SpeciesStanding
from pacha.field_register.reads import EditedObject
from pacha.models.job_settings import Setting, SettingShown
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, PersonId, RecordId
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.synchronisation.domain import RecordVersion


@dataclass(frozen=True, slots=True)
class VersionNotes:
    """The notes of the four services whose commands refuse a stale change.

    Attributes:
        people: The version of each person that each coordinator last saw (UC-36 E8).
        fields: The record of each observation field's version (UC-43 E4).
        species: Whether each species was listed as identified individually, and retired
            (D-284).
        register: The record of each camera, deployment and survey (UC-12 E5, UC-13 E7, UC-35 E5).
        settings: The value of each model setting (UC-26 E2, E6).
    """

    people: SeenVersions[PersonId, RecordVersion]
    fields: SeenVersions[ObservationFieldId, RecordId]
    species: SeenVersions[FieldValueId, SpeciesStanding]
    register: SeenVersions[EditedObject, RecordId | None]
    settings: SeenVersions[Setting, SettingShown]

    @classmethod
    def following(cls, bus: RecordBus) -> Self:
        """Make the notes of a core that starts, each of which hears of the acts taken back.

        Args:
            bus: The core's bus.

        Returns:
            The notes, with nothing seen.
        """
        return cls(
            people=SeenVersions.following(bus),
            fields=SeenVersions.following(bus),
            species=SeenVersions.following(bus),
            register=SeenVersions.following(bus),
            settings=SeenVersions.following(bus),
        )
