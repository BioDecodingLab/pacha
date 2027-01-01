"""The folder of a web storage that a store path starts from, as rclone names it (D-263).

A store path on Google Drive or OneDrive starts with the name of the account's remote, which
``WebStorage.remote_of`` gives, and then names a folder by the storage's identifiers. The
identifiers outlive a new name of the folder, and a lone folder has no other address. The following
examples show each form, with rclone's name of the same root:

- «pacha-drive-0123456789abcdef/1AbC» is a drive or a folder of Google Drive, and rclone names it
  «pacha-drive-0123456789abcdef,root_folder_id=1AbC:».
- «pacha-onedrive-0123456789abcdef/b!9x» is a whole drive of OneDrive, and rclone names it
  «pacha-onedrive-0123456789abcdef,drive_id=b!9x:».
- «pacha-onedrive-0123456789abcdef/b!9x,01J7» is a folder of that drive, and rclone names it
  «pacha-onedrive-0123456789abcdef,drive_id=b!9x,root_folder_id=01J7:».

rclone v1.76.0 documents this form, a remote's name with options after it, as a connection string.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final
from urllib.parse import quote

from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters.store_root import StoreRoot
from pacha.synchronisation.adapters.web_storages import FOLDER_OPTION, WebStorage
from pacha.synchronisation.ports import CloudStoreError, StoreItemId

IDENTIFIERS_SEPARATOR: Final = ","
"""What stands between a drive's identifier and a folder's in a path of OneDrive.

rclone separates the options of a connection string with a comma, so no identifier that it takes
there may hold one."""

# A storage chooses its identifiers, and rclone reads the text before the colon as options. rclone
# v1.76.0 quotes a value with a comma, a colon, an equals sign or a quotation mark, because the
# text after such a character could become an option, such as another token's file. A backslash
# parts a path on Windows, and a space tells that a folder's name stands in an identifier's place.
_SAFE_IDENTIFIER: Final = re.compile(r"[^\s,:='\"\\]+")


@dataclass(frozen=True, slots=True)
class WebRoot:
    """A drive or a folder of a web storage from which a store path starts.

    Attributes:
        web: What PACHA knows of the storage.
        account_remote: rclone's name of the account's remote, without the colon.
        root: The root as rclone and the store name it.
        folder: The storage's identifier of the folder; None for a whole drive of OneDrive, whose
            root folder the path does not name.
        identifiers: Each identifier that the path names, by rclone's option for it.
    """

    web: WebStorage
    account_remote: str
    root: StoreRoot
    folder: StoreItemId | None
    identifiers: Mapping[str, str]

    def address_of(self, item: StoreItemId) -> str:
        """Give the address of an item under this root in the storage's own API.

        Args:
            item: The storage's identifier of the item, as ``StoreChanges.identifier_of`` gives it.

        Returns:
            The address, such as «…/drives/b!9x/items/01J7» for a folder of OneDrive.
        """
        # An identifier may hold a sign that would end its part of the address, such as «#».
        named = {name: quote(value, safe="") for name, value in self.identifiers.items()}
        return self.web.item_address.format(**named, item=quote(item, safe=""))


def web_root_of(path: str, storages: Mapping[StorageKind, WebStorage]) -> WebRoot | None:
    """Find the drive or folder of a web storage from which a store path starts.

    Args:
        path: The path from the store's root.
        storages: What PACHA knows of each web storage.

    Returns:
        The root; None for a path that names no remote of a web storage, such as one inside a
        network drive.

    Raises:
        CloudStoreError: When the path names a remote and then no drive or folder of it, so no
            part of the path reaches rclone as an option.
    """
    remote, _, rest = path.partition("/")
    web = next((each for each in storages.values() if each.names_remote(remote)), None)
    if web is None:
        return None
    named = rest.partition("/")[0]
    identifiers = named.split(IDENTIFIERS_SEPARATOR)
    if len(identifiers) > len(web.root_options) or not all(
        map(_SAFE_IDENTIFIER.fullmatch, identifiers)
    ):
        message = f"{path!r} names no drive or folder of a web storage"
        raise CloudStoreError(message)
    options = dict(zip(web.root_options, identifiers, strict=False))
    folder = options.get(FOLDER_OPTION)
    written = "".join(f",{option}={value}" for option, value in options.items())
    return WebRoot(
        web=web,
        account_remote=remote,
        root=StoreRoot(remote=f"{remote}{written}:", prefix=f"{remote}/{named}"),
        folder=None if folder is None else StoreItemId(folder),
        identifiers=options,
    )
