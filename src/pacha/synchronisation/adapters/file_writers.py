"""The storage account that wrote a file, as Google Drive and OneDrive name it.

A coordinator's computer countersigns a new computer key only when the person's own account wrote
its registration (UC-10 V6.1, UC-44 main.4, D-954). rclone names no writer, so PACHA asks each
storage's API, with the token that rclone keeps. The two requests follow the public references of
the providers, read again on 31 December 2026; no test ran them against a real account:

- Drive's «files.get» gives «lastModifyingUser» with the file's MD5. Drive may leave the address
  out, and then names the person by the identifier of her permission, which «permissions.get»
  turns into her address.
- Graph's driveItem gives «lastModifiedBy» with the file's QuickXorHash. Graph documents an
  identifier and no address for that person, so PACHA looks for the permission of the item that
  names the same identifier.

The hash of the same answer must be that of the bytes that this computer holds. Anyone who writes
in the folder may put another file at the path, and her account would otherwise count for bytes
that she never wrote (D-1114). An answer that does not describe the file is no silence, so the
check of the new keys goes on to the next one (``StorageTellsNothingError``).
"""

import base64
from http import HTTPStatus
from typing import Final
from urllib.parse import quote

import pacha_loops
from pydantic import BaseModel

from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.provider_replies import (
    DrivePerson,
    DriveWrittenFile,
    GraphIdentity,
    GraphPermission,
    GraphPermissionsPage,
    GraphWrittenItem,
)
from pacha.synchronisation.adapters.store_changes import (
    DRIVE_API,
    GRAPH_API,
    ApiReply,
    ProviderApi,
    drive_and_item,
    graph_link,
    read_reply,
)
from pacha.synchronisation.ports import CloudStoreError, StorageTellsNothingError, StoreItemId

_DRIVE_FILE: Final = {
    "fields": "md5Checksum,lastModifyingUser(emailAddress,permissionId)",
    # Drive answers 404 for a file of a shared drive unless the request allows for one.
    "supportsAllDrives": "true",
}
_DRIVE_PERMISSION: Final = {"fields": "emailAddress", "supportsAllDrives": "true"}
_GRAPH_ITEM: Final = {"$select": "lastModifiedBy,file"}
# Without this list Graph sends every sharing link and the people of each, which PACHA does not
# need here. Graph sends only the fields that the list names, and ``GraphPermission`` reads no
# entry without its «id».
_GRAPH_PERMISSIONS: Final = {"$select": "id,grantedToV2,grantedTo,invitation"}


def writer_on_google_drive(
    api: ProviderApi, item: StoreItemId, content: bytes
) -> StorageAccountId | None:
    """Ask Drive which account wrote the bytes of a file.

    Args:
        api: The Drive API, with the account's token.
        item: The file as rclone names it, which is Drive's own identifier.
        content: The bytes that this computer holds.

    Returns:
        The address of the account; None when Drive names nobody, holds other bytes now or holds
        no such file any more.

    Raises:
        StorageTellsNothingError: When Drive answers in another way than documented.
        CloudStoreError: When Drive does not answer.
    """
    address = f"{DRIVE_API}files/{quote(item, safe='')}"
    reply = api.get(address, _DRIVE_FILE)
    if reply.status == HTTPStatus.NOT_FOUND:
        return None
    file = _described(DriveWrittenFile, reply)
    _, _, md5, _ = pacha_loops.digest_media(content)
    if file.writer is None or file.md5 != md5.hex():
        return None
    if file.writer.email:
        return StorageAccountId(file.writer.email)
    if not file.writer.permission:
        return None
    reply = api.get(
        f"{address}/permissions/{quote(file.writer.permission, safe='')}", _DRIVE_PERMISSION
    )
    # The writer may have lost her access since, and Drive then knows no permission of hers.
    if reply.status == HTTPStatus.NOT_FOUND:
        return None
    return _account(_described(DrivePerson, reply).email)


def writer_on_one_drive(
    api: ProviderApi, item: StoreItemId, content: bytes
) -> StorageAccountId | None:
    """Ask Microsoft Graph which account wrote the bytes of a file.

    Graph gives every permission of an item to its owner alone, and to anybody else only the ones
    that apply to her. The computer of another coordinator may therefore find no address, and
    leaves the key to the owner's computer.

    Args:
        api: Microsoft Graph, with the account's token.
        item: The file as rclone names it, «drive#item».
        content: The bytes that this computer holds.

    Returns:
        The address of the account; None when Graph names nobody, holds other bytes now or holds
        no such file any more.

    Raises:
        StorageTellsNothingError: When Graph answers in another way than documented.
        CloudStoreError: When Graph does not answer.
    """
    drive, name = drive_and_item(item)
    # rclone leaves the drive out where Graph named none, and the item is then the account's own.
    holder = f"drives/{quote(drive, safe='!')}" if drive else "me/drive"
    address = f"{GRAPH_API}{holder}/items/{quote(name, safe='!')}"
    reply = api.get(address, _GRAPH_ITEM)
    if reply.status == HTTPStatus.NOT_FOUND:
        return None
    file = _described(GraphWrittenItem, reply)
    _, _, _, quick_xor = pacha_loops.digest_media(content)
    writer = file.writer
    if writer is None or file.quick_xor != base64.b64encode(quick_xor).decode():
        return None
    return _account(writer.email or "") or _address_on_one_drive(api, address, writer)


def _address_on_one_drive(
    api: ProviderApi, item_address: str, writer: GraphIdentity
) -> StorageAccountId | None:
    """Find the address of the permission that Graph gave to the writer's own identifier."""
    if writer.identifier is None:
        return None
    page = _described(
        GraphPermissionsPage, api.get(f"{item_address}/permissions", _GRAPH_PERMISSIONS)
    )
    while True:
        for permission in page.permissions:
            address = _address_of(writer.identifier, permission)
            if address is not None:
                return address
        if page.next_link is None:
            return None
        # The link of a next page already holds the parameters of the first request.
        page = _described(GraphPermissionsPage, api.get(_next_page(page.next_link), {}))


def _address_of(writer: str, permission: GraphPermission) -> StorageAccountId | None:
    """Give the address of a permission that the writer holds; None for anybody else's."""
    grantee = permission.grantee
    if grantee is None or grantee.user is None or grantee.user.identifier != writer:
        return None
    # Graph gives the holder of an accepted invitation by name alone, and her address in the
    # invitation.
    invited = None if permission.invitation is None else permission.invitation.email
    return _account(grantee.address or invited or "")


def _described[Reply: BaseModel](form: type[Reply], reply: ApiReply) -> Reply:
    """Read an answer of the storage; one in another form tells nothing about the file."""
    try:
        return read_reply(form, reply)
    except CloudStoreError as error:
        raise StorageTellsNothingError(str(error)) from error


def _next_page(link: str) -> str:
    """Follow a link of Graph's own address alone, so the token reaches no other host."""
    try:
        return graph_link(link)
    except CloudStoreError as error:
        raise StorageTellsNothingError(str(error)) from error


def _account(address: str) -> StorageAccountId | None:
    return StorageAccountId(address) if address else None
