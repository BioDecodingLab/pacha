"""The person's browser, in which a storage's own page asks her to sign in (D-264).

PACHA opens the page itself. rclone would start the browser with PACHA's data folder as its home
folder, since the daemon runs there (D-263), and the browser would show none of her accounts.
"""

import os
import platform
import subprocess  # nosec B404  # PACHA runs the system's own opener, with no shell.
import sys
import threading
import webbrowser
from collections.abc import Mapping
from typing import Final, Protocol

from pacha.synchronisation.ports import CloudStoreError

LINUX_OPENER: Final = "xdg-open"
"""The program that opens an address in the browser that a person chose on Linux."""

_LIBRARIES: Final = "LD_LIBRARY_PATH"
# PyInstaller keeps the person's own value of the variable under this name (D-1050).
_LIBRARIES_BEFORE: Final = "LD_LIBRARY_PATH_ORIG"


class Browser(Protocol):
    """Opens a page in the person's browser, so that a test plugs in a person (C12 of D-1066)."""

    def open(self, address: str) -> None:
        """Show the page at the address.

        Raises:
            CloudStoreError: When this computer has no browser that opens it.
        """


class SystemBrowser(Browser):
    """Opens a page in the browser that the operating system names."""

    def __init__(
        self,
        system: str | None = None,
        environment: Mapping[str, str] | None = None,
    ) -> None:
        """Open pages on this computer, or as a test's system would.

        Args:
            system: The operating system, as ``platform.system()`` names it; this computer's by
                default.
            environment: The variables that Linux's opener starts from; this process's own by
                default.
        """
        self._system = system or platform.system()
        self._environment = os.environ if environment is None else environment
        # PyInstaller marks the packed program of an installation as frozen.
        self._packed = bool(getattr(sys, "frozen", False))

    def open(self, address: str) -> None:
        """Show the page at the address, without waiting for the browser.

        Args:
            address: The page's address.

        Raises:
            CloudStoreError: When this computer has no browser that opens it.
        """
        opened = (
            self._open_on_linux(address) if self._system == "Linux" else webbrowser.open(address)
        )
        if not opened:
            message = "this computer has no browser that opens the storage's sign-in page"
            raise CloudStoreError(message)

    def _open_on_linux(self, address: str) -> bool:
        # webbrowser would hand the browser the core's own output, which the window stops reading
        # after the port, so a browser that writes much would stop. It would also hand on the
        # packed core's libraries, with which a browser may fail to start.
        try:
            # pylint: disable-next=consider-using-with  # The browser outlives this call.
            opener = subprocess.Popen(  # noqa: S603  # nosec B603  # No shell runs.
                [LINUX_OPENER, address],
                env=self._browser_environment(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                # Ctrl+C in the terminal that started PACHA ends every process of the core's group,
                # and her browser with all its pages must stay open.
                start_new_session=True,
            )
        except OSError:
            return False
        # The opener may live as long as the browser. Linux keeps the entry of an ended process
        # until its parent collects it, so a thread waits for that end and the sign-in goes on.
        threading.Thread(target=opener.wait, daemon=True).start()
        return True

    def _browser_environment(self) -> dict[str, str]:
        """Give the browser the library path that the person had before the packed core started.

        PyInstaller points the variable at the packed core's own libraries and keeps the person's
        value beside it, when she had one. A core that runs from the source changes neither.
        """
        environment = dict(self._environment)
        if self._packed:
            environment.pop(_LIBRARIES, None)
            before = environment.pop(_LIBRARIES_BEFORE, None)
            if before is not None:
                environment[_LIBRARIES] = before
        return environment
