"""The adapter that reads the language of this computer's interface (Q9 of found_organisation).

A new person's language starts as the language of the computer, and each system keeps that
language in another place. The C library's locale, which ``locale.getlocale`` reads, is no
source: on Windows it names the regional format in the long form «Spanish_Ecuador.1252», and
a program that Finder starts on a Mac inherits no LANG, so it gives «C». The adapter reads each
system's own setting and gives the language of the interface.
"""

import os
import platform
from collections.abc import Mapping

from pacha.synchronisation.adapters.disk_lock import CommandRunner, run_command
from pacha.synchronisation.ports import InterfaceLocale

# The variables of the Unix convention, in the order that gettext reads them: the person's own
# list of languages first, then the overrides, then the default.
_UNIX_VARIABLES = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")


class OsInterfaceLocale(InterfaceLocale):
    """Reads the language of the interface from the setting that the operating system keeps.

    Windows and macOS keep it in the user's settings, which a program reads whatever started
    it. Linux keeps it in environment variables. A system whose setting cannot be read falls
    back on the variables, and without them the adapter gives no name, which makes the
    person's language English (Q9).
    """

    def __init__(
        self,
        system: str | None = None,
        environment: Mapping[str, str] | None = None,
        run: CommandRunner = run_command,
    ) -> None:
        """Make the reader.

        Args:
            system: The operating system, as ``platform.system()`` names it; this computer's by
                default.
            environment: The environment variables; this process's by default.
            run: The runner of system commands; a test passes one with set answers.
        """
        self._system = system or platform.system()
        self._environment = os.environ if environment is None else environment
        self._run = run

    def __call__(self) -> str | None:
        """Read the locale of the language that this computer's interface uses.

        Returns:
            The locale's name, such as «es-EC» on Windows and macOS and «es_EC.UTF-8» on Linux,
            or None when the system names none.
        """
        readers = {"Darwin": self._mac, "Windows": self._windows}
        reader = readers.get(self._system)
        name = None if reader is None else reader()
        return name or self._from_variables()

    def _mac(self) -> str | None:
        # The first of the languages that the person ordered in System Settings is the one the
        # interface shows; defaults prints them as a list, one in quotes where it has a hyphen.
        listing = self._run(["defaults", "read", "-g", "AppleLanguages"])
        for line in (listing or "").splitlines():
            item = line.strip().rstrip(",").strip('"')
            if item and item not in {"(", ")"}:
                return item
        return None

    def _windows(self) -> str | None:
        # The display language of the signed-in user, such as «es-EC», and not the regional
        # format that the C runtime reports.
        name = self._run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", "(Get-UICulture).Name"]
        )
        return name.strip() if name is not None and name.strip() else None

    def _from_variables(self) -> str | None:
        for variable in _UNIX_VARIABLES:
            # LANGUAGE holds a list separated by colons, whose first entry the person prefers.
            for name in self._environment.get(variable, "").split(":"):
                if name:
                    return name
        return None
