"""The stand-in that serves Annotation's local store until a task builds the erasure of a text.

A take reads the free room of the local store's disk through Annotation's adapter, while no task
has built the drop of a message's text from this computer (UC-45 V7.3). The class keeps a file of
its own, because ``core.py`` would otherwise go over Pylint's limit of 1,000 lines for one module.
"""

from pacha.annotation.adapters import LocalStoreDisk
from pacha.local_api.stand_ins import not_built
from pacha.shared_kernel.identifiers import MessageId


class LocalStoreWithoutErasure:
    """Serves Annotation's local store: the free room of its disk, and no erasure of a text yet.

    ``LocalStore`` also drops a message's text from this computer when a coordinator erases it
    (UC-45 V7.3), which no task has built. That call raises NotImplementedError, so the local API
    answers 501, while a take reads the room through the disk's adapter. The task of
    ``erase_message_text`` gives the adapter its method and replaces this class in the core's
    ``_annotation``.
    """

    def __init__(self, disk: LocalStoreDisk) -> None:
        """Read the room through Annotation's adapter of the disk.

        Args:
            disk: The adapter of the disk that holds the local store.
        """
        self._disk = disk

    def free_bytes(self) -> int:
        """Give the free bytes of the local store's disk.

        Returns:
            The bytes that this computer's user may still write there.
        """
        return self._disk.free_bytes()

    def drop_text(self, message: MessageId) -> None:
        """Refuse to drop a message's text, since no task has built the erasure.

        Args:
            message: The message.

        Raises:
            NotImplementedError: Always.
        """
        del message  # No store drops the text yet.
        not_built("the erasure of a message's text from the local store")
