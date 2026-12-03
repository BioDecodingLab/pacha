"""The Epicollect adapter against Epicollect5's own interface, which only the nightly run reaches.

The test carries the «network» marker, so the pull-request checks leave it out (D-1119). It
sends one sign-in with an invented client app, which Epicollect5 must refuse with status 400, as
it did on 27 November 2026: the address of the sign-in and the refusal then hold on the real
service, without any secret of the organisation (QA-0).
"""

import pytest

from pacha.field_register.client_apps import ClientApp
from pacha.field_register.epicollect import (
    EPICOLLECT_SERVER,
    EpicollectRefusedError,
    EpicollectServer,
)

pytestmark = pytest.mark.network


class _NoApp:
    """A computer that keeps no client app, since the test signs in with its own."""

    def current(self) -> ClientApp | None:
        """Give no app."""
        return None


def test_epicollect5_refuses_an_invented_client_app() -> None:
    server = EpicollectServer(EPICOLLECT_SERVER, _NoApp())

    with pytest.raises(EpicollectRefusedError, match="status 400"):
        server.check(ClientApp("0", "an-invented-secret-that-no-app-holds"))
