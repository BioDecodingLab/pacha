"""The adapter that serves the Desktop shell's disk-lock port with Synchronisation's disk lock.

Both modules read the one lock of the disk that holds PACHA's data (D-959). A module never
imports another module's adapter (C14 of D-1066), so the shell's composition in
``desktop_shell_parts.py`` joins the two through ``ShellDiskLock``. The class took a file of its
own when ``core.py`` neared Pylint's limit of 1,000 lines.
"""

from pacha.shared_kernel.enumerations import DiskLockState
from pacha.synchronisation.adapters.disk_lock import OsDiskLock


class ShellDiskLock:
    """Serves the Desktop shell's disk-lock port with the disk lock of Synchronisation."""

    def __init__(self, lock: OsDiskLock) -> None:
        """Wrap Synchronisation's disk lock.

        Args:
            lock: The lock of the data folder's disk.
        """
        self._lock = lock

    def check_lock(self) -> DiskLockState:
        """Read the lock's state, as the shell does when PACHA opens (UC-50 V3.1).

        Returns:
            The state of the disk's lock.
        """
        return self._lock.state()
