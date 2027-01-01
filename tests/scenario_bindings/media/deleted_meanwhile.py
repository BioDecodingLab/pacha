"""The steps of UC-14 E17, where another computer deletes the deployment during an import.

Media's world imports the card, and a real Field register of the office computer deletes and
restores the deployment. The register's record reaches Media through its view of deployments, which
the world's fake plays (D-1056). The import stops when the laptop closes halfway, so the files
recorded before the deletion are the ones that stay.
"""

import datetime as dt
from contextlib import ExitStack
from typing import Final

import pytest

from pacha.media.errors import DeploymentChangedMeanwhile
from pacha.shared_kernel.identifiers import DeploymentId
from tests.support.card_queries import plain_request
from tests.support.field_register import COORDINATOR, RegisterWorld, new_deployment
from tests.support.media_world import MediaWorld, burst, deployment_view, local

_CARD: Final = "/cards/CAM12_R2"
_PHOTOS: Final = 6
_COPIED_BEFORE: Final = 3
_DELETED_AT: Final = dt.datetime(2026, 10, 20, 12, 0, tzinfo=dt.UTC)


class _LaptopClosesError(Exception):
    """The laptop closes while the import runs."""


class DeletedMeanwhile:
    """The import of a card on the laptop while the office computer deletes its deployment."""

    def __init__(self, world: MediaWorld, stack: ExitStack) -> None:
        """Keep the laptop's Media world and the scenario's stack.

        Args:
            world: The laptop's Media world.
            stack: Closes the office register at the scenario's end.
        """
        self._world = world
        self._stack = stack
        self._register: RegisterWorld | None = None
        self._deployment: DeploymentId | None = None
        self._recorded: set[str] = set()
        self._refused = False

    def given_importing(self) -> None:
        """Place the deployment in the office register and stop the import after three copies."""
        register = self._stack.enter_context(RegisterWorld.open(self._world.folder / "register"))
        surveys = frozenset({register.survey()})
        self._deployment = register.place(new_deployment(register.camera(), surveys))
        self._register = register
        self._world.source.add_card(_CARD, burst(local(2025, 10, 5, 10, 0), [5] * (_PHOTOS - 1)))

        def close(copied: int) -> None:
            if copied > _COPIED_BEFORE:
                raise _LaptopClosesError

        self._world.store.after_copy = close
        with pytest.raises(_LaptopClosesError):
            self._world.import_card(_CARD)
        self._world.store.after_copy = None
        self._recorded = {str(row.id) for row in self._world.card_media()}
        assert 0 < len(self._recorded) < _PHOTOS

    def delete(self) -> None:
        """Delete the deployment on the office computer, then let the laptop go on."""
        register, deployment = self._office()
        register.service.delete_deployment(
            COORDINATOR, deployment, reopen_replaced_deployment=False, warning_confirmed=True
        )
        self._world.reads.deployment = deployment_view(deleted_at=_DELETED_AT)
        with pytest.raises(DeploymentChangedMeanwhile):
            self._world.import_card(_CARD)
        self._refused = True

    def restore(self) -> None:
        """Restore the deployment on the office computer (UC-13 V10)."""
        register, deployment = self._office()
        register.service.restore_deployment(COORDINATOR, deployment, None)
        self._world.reads.deployment = deployment_view()

    def confirm_again(self) -> None:
        """Confirm the import again, which records the files that remain."""
        self._world.import_card(_CARD)

    def shows_deleted(self) -> bool:
        """Tell whether the laptop reads the deployment as it is now, deleted (E17.1)."""
        register, deployment = self._office()
        status = register.service.get_deployment_status(COORDINATOR, deployment)
        return self._refused and status.deleted

    def returns_to_the_card(self) -> bool:
        """Tell whether step 2 reads the card again with the files recorded before (E17.3)."""
        preview = self._world.service.get_card_import_preview(
            self._world.coordinator, plain_request(_CARD)
        )
        return preview.files_already_imported == len(self._recorded)

    def recorded_stay(self) -> bool:
        """Tell whether the files recorded before stay with the restored deployment (E17.2)."""
        register, deployment = self._office()
        status = register.service.get_deployment_status(COORDINATOR, deployment)
        kept = {str(row.id): row.deployment for row in self._world.card_media()}
        return not status.deleted and self._recorded <= set(kept) and len(set(kept.values())) == 1

    def goes_on(self) -> bool:
        """Tell whether every file of the card is recorded once, those before only once."""
        rows = self._world.card_media()
        return len(rows) == _PHOTOS and self._recorded <= {str(row.id) for row in rows}

    def _office(self) -> tuple[RegisterWorld, DeploymentId]:
        assert self._register is not None
        assert self._deployment is not None
        return self._register, self._deployment
