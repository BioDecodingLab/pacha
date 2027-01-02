"""The accounts of Google Drive and OneDrive on this computer: sign-in, places and connection.

``RcloneStorageProvider`` hands ``WebAccounts`` each method of the port that asks a web storage: the
check of the client, the sign-in, its removal, the places, the shared folders, their sharing
setting, the access and the connection. A sign-in runs on a trial remote, and an account that the
storage confirms then receives a remote of its own in rclone's configuration file, in the data
folder. The token lives in that file alone: no answer, log line or error here holds it (QA-0).
"""

import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from http import HTTPStatus
from json import dumps
from typing import Final

import requests
from pydantic import ValidationError

from pacha.shared_kernel.dtos import (
    AccessReach,
    ClientCheck,
    ConnectionState,
    StorageClient,
    StoragePlace,
)
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.browser import Browser, SystemBrowser
from pacha.synchronisation.adapters.client_check import SendForm, check_of_client
from pacha.synchronisation.adapters.clock import MonotonicStopwatch
from pacha.synchronisation.adapters.folder_lookup import ListedFolder
from pacha.synchronisation.adapters.provider_replies import ProviderError
from pacha.synchronisation.adapters.rclone_replies import RemoteNames
from pacha.synchronisation.adapters.rclone_sign_in import (
    RcloneSignIn,
    SignInUnansweredError,
    StorageRefusalError,
    code_among,
)
from pacha.synchronisation.adapters.store_changes import (
    ApiReply,
    ProviderApi,
    RcloneCalls,
    RcloneToken,
    RequestsApi,
    api_reply_of,
    folder_identifier,
    stored_item,
)
from pacha.synchronisation.adapters.web_roots import WebRoot, web_root_of
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES, SignedInRemote, WebStorage
from pacha.synchronisation.guide import is_external_google_client
from pacha.synchronisation.ports import (
    ClientNotRecognisedError,
    CloudStoreError,
    CloudStoreUnreachableError,
    FileCopy,
    ListingOccasion,
    ProgramInterfaceNotSwitchedOnError,
    SharingLock,
    SignInRefusedError,
    Stopwatch,
    StoredFileMissingError,
)

ANSWER_SECONDS: Final = 10.0
"""How long an address may stay silent before it counts as one that does not answer.

The core runs one call at a time, so each second of this wait holds the window's other calls."""

SECONDS_BETWEEN_LOOKS: Final = 5.0
"""How long a sign-in waits before it asks a storage again for a folder that it lists late."""

_LOG: Final = logging.getLogger(__name__)

# The code of OAuth 2.0 for a person who declines (RFC 6749, 4.1.2.1).
_DECLINED: Final = "access_denied"
# The codes of OAuth 2.0 (RFC 6749, 5.2) for a client that the storage does not accept. Google
# answers a client without its secret with «invalid_request» (D-1114, the arbiter's ruling of 27
# December 2026).
_CLIENT_REFUSED: Final = frozenset({"invalid_client", "invalid_request", "unauthorized_client"})

type ApiOf = Callable[[RcloneCalls, str], ProviderApi]
"""Gives the storage's API with the token that rclone keeps for a remote of that name."""

type StatusOf = Callable[[str], int | None]
"""Asks an address and gives the HTTP status of the answer, or None when nothing answered."""


def api_of(control: RcloneCalls, remote: str) -> ProviderApi:
    """Give a storage's API with the token that rclone keeps for a remote.

    Args:
        control: The running rclone's remote control.
        remote: rclone's name of the remote, without the colon.

    Returns:
        The API.
    """
    return RequestsApi(RcloneToken(control, f"{remote}:"), seconds=ANSWER_SECONDS)


def status_of(address: str, seconds: float = ANSWER_SECONDS) -> int | None:
    """Ask an address without a token and give the status of its answer.

    Args:
        address: The address.
        seconds: How long to wait for the connection, and then for the answer.

    Returns:
        The HTTP status, that of a refusal or a redirect included; None when nothing answered in
        time.
    """
    try:
        # An office's web filter may redirect the address to a page of its own, which would then
        # answer in the storage's place.
        answer = requests.get(address, timeout=seconds, allow_redirects=False)
    except requests.RequestException:
        return None
    return answer.status_code


def send_form(address: str, fields: Mapping[str, str], seconds: float = ANSWER_SECONDS) -> ApiReply:
    """Send a form to an address without a token.

    Args:
        address: The address.
        fields: The form's fields.
        seconds: How long to wait for the connection, and then for the answer.

    Returns:
        The answer, whatever its status.

    Raises:
        CloudStoreUnreachableError: When nothing answered in time.
    """
    try:
        # A form about a client holds its secret, which a redirect would carry to another address
        # (QA-0).
        answer = requests.post(address, data=dict(fields), timeout=seconds, allow_redirects=False)
    except requests.RequestException as error:
        raise CloudStoreUnreachableError(str(error)) from error
    return api_reply_of(answer)


@dataclass(frozen=True, slots=True)
class WebServices:
    """What a sign-in meets outside PACHA, each replaced by a fake in a test (C12 of D-1066).

    Attributes:
        browser: The person's browser.
        stopwatch: The counter that ends a sign-in which nobody finishes.
        pause: Waits for the seconds given between two looks at a sign-in.
        api: Gives the API of a remote's storage.
        status: Asks an address without a token.
        send_form: Sends a form to an address without a token.
        storages: What PACHA knows of each web storage.
    """

    browser: Browser = field(default_factory=SystemBrowser)
    stopwatch: Stopwatch = field(default_factory=MonotonicStopwatch)
    pause: Callable[[float], None] = time.sleep
    api: ApiOf = api_of
    status: StatusOf = status_of
    send_form: SendForm = send_form
    storages: Mapping[StorageKind, WebStorage] = field(default_factory=lambda: WEB_STORAGES)


class WebAccounts:
    """Signs people in to the web storages and reads what each account reaches."""

    def __init__(self, control: RcloneCalls | None, outside: WebServices | None = None) -> None:
        """Serve the web storages through a running rclone.

        Args:
            control: The control of the rclone that runs with the core; None when PACHA has none,
                and then nobody signs in, while the connection still answers.
            outside: The services outside PACHA; this computer's by default.
        """
        self._control = control
        self._outside = WebServices() if outside is None else outside
        self._blocked: set[StorageKind] = set()
        self._maybe_full: set[StorageKind] = set()

    def client_check(self, storage: StorageKind, client: StorageClient) -> ClientCheck:
        """Ask the storage about the client before anybody signs in (UC-46 main.1, E11).

        Args:
            storage: The web storage.
            client: The client that the founder pasted.

        Returns:
            The problems found, and the console page that mends the first (``check_of_client``).

        Raises:
            CloudStoreUnreachableError: When the storage did not answer (UC-46 E3).
            CloudStoreError: When the storage answers with something that PACHA does not know, or
                is a network drive, which has no client.
        """
        question = self._web(storage).client_question
        return check_of_client(storage, question, client, self._outside.send_form)

    def signed_in_account(self, storage: StorageKind, client: StorageClient) -> StorageAccountId:
        """Sign the person in through her browser and keep the sign-in under her account.

        Args:
            storage: The web storage.
            client: The organisation's own client (D-772).

        Returns:
            The account, as the storage reports it (D-361).

        Raises:
            SignInRefusedError: When the person declines the access or leaves the page open, or an
                administrator blocks the access (UC-46 E9).
            ClientNotRecognisedError: When the storage does not accept the client (UC-46 E11).
            ProgramInterfaceNotSwitchedOnError: When nobody switched the storage's interface for
                programs on for the client (UC-46 E11).
            CloudStoreUnreachableError: When the storage does not answer (UC-46 E3). A storage
                that is silent from the start opens no page.
            CloudStoreError: When rclone did not answer, or the storage refuses the sign-in for
                another reason.
        """
        control, web = self._running(), self._web(storage)
        outside = self._outside
        sign_in = RcloneSignIn(control, outside.browser, outside.stopwatch, outside.pause)
        # An administrator may have lifted the block since the last sign-in.
        self._blocked.discard(storage)
        self._maybe_full.discard(storage)
        # Her browser could load no page of a silent storage, and the wait for her would end after
        # four minutes as a declined access, which hides the connection from her (UC-46 E3).
        if not _storage_answered(outside.status(web.account_address)):
            message = "the storage does not answer, so PACHA opened no sign-in page"
            raise CloudStoreUnreachableError(message)
        try:
            with sign_in.trial(web.remote_type, web.sign_in_settings(client), web.blocks) as trial:
                ask = partial(_answer_at_sign_in, web, outside.api(control, trial))
                account = web.account_in(ask(web.account_address, web.account_fields))
                _keep(control, web, trial, web.remote_of(account), web.drive_settings(ask))
        except StorageRefusalError as refusal:
            # The window shows what the refusal means and no code, so the log alone tells a
            # developer which code the storage gave (D-1114).
            _LOG.warning("%s refused a sign-in with %s", storage.value, refusal.code)
            if refusal.code in web.blocks:
                self._blocked.add(storage)
            raise _meaning_of(refusal.code, web) from refusal
        except SignInUnansweredError:
            # Google refuses the 101st person on its own page and tells PACHA nothing (UC-44 E14).
            if is_external_google_client(storage, client.audience):
                self._maybe_full.add(storage)
            raise
        return account

    def forget_account(self, storage: StorageKind, account: StorageAccountId) -> None:
        """Remove an account's sign-in from rclone's configuration.

        Args:
            storage: The web storage.
            account: The account, as the storage reported it.

        Raises:
            CloudStoreError: When rclone did not answer.
        """
        remote = self._web(storage).remote_of(account)
        self._running().call("config/delete", {"name": remote})

    def places_for(
        self, storage: StorageKind, account: StorageAccountId | None
    ) -> list[StoragePlace]:
        """List the drives of a signed-in account where the organisation's folder may lie.

        Args:
            storage: The web storage.
            account: The account; None before a sign-in.

        Returns:
            Each drive, its place written as the remote's name and the storage's identifier of
            the drive.

        Raises:
            CloudStoreError: When nobody signed in with the account on this computer, or rclone or
                the storage did not answer (UC-46 E3).
        """
        control, web = self._running(), self._web(storage)
        if account is None:
            message = "nobody signed in to the storage, so PACHA lists none of its places"
            raise CloudStoreError(message)
        remote = web.remote_of(account)
        return web.places(SignedInRemote(remote, control, self._outside.api(control, remote)))

    def storages_of(self, account: StorageAccountId) -> list[StorageKind]:
        """Name the web storages to which a person signed in with an account on this computer.

        One address may name an account of Google and one of Microsoft, so there may be two.

        Args:
            account: The account, as the storage reported it.

        Returns:
            The storages, in the order of ``WEB_STORAGES``; at least one.

        Raises:
            CloudStoreError: When nobody signed in with the account, or rclone did not answer.
        """
        reply = self._running().call("config/listremotes", {})
        try:
            kept = RemoteNames.model_validate(reply).remotes or ()
        except ValidationError as error:
            message = f"rclone listed its remotes in a form PACHA does not read: {error}"
            raise CloudStoreError(message) from error
        found = [
            kind for kind, web in self._outside.storages.items() if web.remote_of(account) in kept
        ]
        if not found:
            message = "nobody signed in with this account on this computer"
            raise CloudStoreError(message)
        return found

    def shared_folders(
        self, storage: StorageKind, account: StorageAccountId, occasion: ListingOccasion
    ) -> list[ListedFolder]:
        """List the folders that others share with an account and that may hold an organisation.

        Args:
            storage: The web storage.
            account: The account, which signed in on this computer.
            occasion: At a sign-in, a storage that lists none is asked again as often as its row
                says, and the person waits through each pause. A start asks once.

        Returns:
            The folders; none when the storage shares none.

        Raises:
            CloudStoreError: When rclone or the storage did not answer.
        """
        control, web = self._running(), self._web(storage)
        remote = web.remote_of(account)
        api = self._outside.api(control, remote)
        listed = web.shared_folders(api, remote)
        looks_left = web.looks_at_sign_in - 1 if occasion is ListingOccasion.SIGN_IN else 0
        while not listed and looks_left > 0:
            self._outside.pause(SECONDS_BETWEEN_LOOKS)
            listed = web.shared_folders(api, remote)
            looks_left -= 1
        return listed

    def account_that_wrote(self, file: FileCopy) -> StorageAccountId | None:
        """Ask the storage that holds a file which account last wrote these bytes of it.

        Args:
            file: The file as this computer received it.

        Returns:
            The account; None when the storage names none, holds other bytes now or holds no such
            file any more.

        Raises:
            CloudStoreError: When no rclone runs, no web storage holds the path, or the storage
                does not answer.
        """
        control = self._running()
        held = web_root_of(file.path, self._outside.storages)
        if held is None:
            message = f"no signed-in web storage holds {file.path!r}"
            raise CloudStoreError(message)
        item = stored_item(control, held.root.remote, held.root.inside(file.path))
        if item is None:
            return None
        api = self._outside.api(control, held.account_remote)
        return held.web.writer_of(api, item, file.content)

    def access_reach(self, storage: StorageKind) -> AccessReach:
        """Give the storage's words for the access, and what the last sign-in to it met.

        Args:
            storage: The web storage.

        Returns:
            The words, whether an administrator blocked the last sign-in (UC-46 E9.1), and whether
            it ended as one through a full Google client does (UC-44 E14).

        Raises:
            CloudStoreError: When the storage is a network drive, which asks for no access.
        """
        return AccessReach(
            wording=self._web(storage).access_wording,
            blocked_by_administrator=storage in self._blocked,
            client_may_be_full=storage in self._maybe_full,
        )

    def connection_state(self, storage: StorageKind) -> ConnectionState:
        """Test the network and the storage's service apart, without a sign-in (UC-46 E3).

        When the storage stays silent, an answer of another web storage shows that the network
        itself works.

        Args:
            storage: The web storage.

        Returns:
            Whether each of the two answers.

        Raises:
            CloudStoreError: When the storage is a network drive, which has no service.
        """
        web = self._web(storage)
        status = self._outside.status(web.account_address)
        if status is not None:
            return ConnectionState(network_answers=True, storage_answers=_storage_answered(status))
        others = (other for kind, other in self._outside.storages.items() if kind is not storage)
        network = any(self._outside.status(other.account_address) is not None for other in others)
        return ConnectionState(network_answers=network, storage_answers=False)

    def holds(self, folder: str) -> bool:
        """Tell whether a folder's path starts from an account of a web storage.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            True for a folder of Google Drive or OneDrive.

        Raises:
            CloudStoreError: When the path names an account and then no drive or folder of it.
        """
        return self._root_of(folder) is not None

    def sharing_lock_of(self, folders: Sequence[str]) -> SharingLock:
        """Tell whether «editors can share» is off on every one of an organisation's folders.

        Args:
            folders: The path of each folder from the store's root; at least one.

        Returns:
            On when the editors of any folder can share it, since one open folder is enough for a
            stranger. Otherwise NotAllowed when any folder lacks the setting, and else Off.

        Raises:
            CloudStoreError: When no web storage holds a folder, nothing lies at its path, or rclone
                or the storage did not answer.
        """
        found = {self._sharing_lock_of(folder) for folder in folders}
        return next(
            lock
            for lock in (SharingLock.ON, SharingLock.NOT_ALLOWED, SharingLock.OFF)
            if lock in found
        )

    def _sharing_lock_of(self, folder: str) -> SharingLock:
        root = self._root_of(folder)
        if root is None:
            message = f"no web storage holds {folder!r}, so PACHA reads no sharing setting of it"
            raise CloudStoreError(message)
        if root.web.sharing_lock is None:
            return SharingLock.NOT_ALLOWED
        control = self._running()
        item = folder_identifier(control, root.root.remote, root.root.inside(folder), root.folder)
        if item is None:
            message = f"nothing lies at {folder!r}, so PACHA reads no sharing setting of it"
            raise StoredFileMissingError(message)
        return root.web.sharing_lock(self._outside.api(control, root.account_remote), item)

    def _root_of(self, folder: str) -> WebRoot | None:
        return web_root_of(folder, self._outside.storages)

    def _running(self) -> RcloneCalls:
        if self._control is None:
            message = "PACHA runs no rclone on this computer, so nobody can sign in to a storage"
            raise CloudStoreError(message)
        return self._control

    def _web(self, storage: StorageKind) -> WebStorage:
        web = self._outside.storages.get(storage)
        if web is None:
            message = f"{storage.value} has no accounts, so nobody signs in to it"
            raise CloudStoreError(message)
        return web


def _storage_answered(status: int | None) -> bool:
    """Tell whether the status of a request without a token comes from a storage that works.

    A service that refuses the request still answers, and one that reports its own failure, with a
    status of 500 or more, does not. A redirect comes from the network, such as an office's web
    filter, since the storages' APIs send none to these addresses.
    """
    if status is None:
        return False
    redirected = HTTPStatus.MULTIPLE_CHOICES <= status < HTTPStatus.BAD_REQUEST
    return status < HTTPStatus.INTERNAL_SERVER_ERROR and not redirected


def _answer_at_sign_in(
    web: WebStorage, api: ProviderApi, address: str, fields: Mapping[str, str]
) -> ApiReply:
    """Ask the storage's API during a sign-in, and take a failed answer as a refusal of it.

    An organisation may let its people sign in and still close the storage's API to every client, a
    client may lack the storage's interface for programs, and an account may have no drive. The
    storage says so only here. Its words may quote the account, so the refusal carries a code
    alone (QA-0).
    """
    reply = api.get(address, fields)
    if reply.status != HTTPStatus.OK:
        raise StorageRefusalError(_code_of(reply, web))
    return reply


def _code_of(reply: ApiReply, web: WebStorage) -> str:
    """Name the reason of a failed answer with a code, or with its status when it holds none.

    Drive lists several reasons in one answer, so the codes that PACHA knows come first.
    """
    words = dumps(dict(reply.body))
    if known := code_among(web.blocks | web.interface_off, words):
        return known
    try:
        return ProviderError.model_validate(dict(reply.body)).reason
    except ValidationError:
        return str(reply.status)


def _meaning_of(code: str, web: WebStorage) -> Exception:
    """Give the error that says what a storage's code means for the person who signs in."""
    if code in web.blocks:
        return SignInRefusedError("an administrator of the storage account blocks the access")
    if code == _DECLINED:
        return SignInRefusedError("the person declined the access that PACHA asks for")
    if code in _CLIENT_REFUSED:
        return ClientNotRecognisedError(f"the storage does not accept the client, with {code}")
    if code in web.interface_off:
        message = f"the storage's interface for programs is off for the client, with {code}"
        return ProgramInterfaceNotSwitchedOnError(message)
    return CloudStoreError(f"the storage refused the sign-in, with {code}")


def _keep(
    control: RcloneCalls,
    web: WebStorage,
    trial: str,
    remote: str,
    drive_settings: Mapping[str, str],
) -> None:
    """Copy the trial remote, with its token, to the account's own remote.

    rclone replaces a remote of the same name, so a new sign-in of the account renews its token.
    """
    settings = control.call("config/get", {"name": trial})
    control.call(
        "config/create",
        {
            "name": remote,
            "type": web.remote_type,
            "parameters": {**settings, **drive_settings},
            # rclone would ask in a terminal whether to renew the token that it just received.
            "opt": {"nonInteractive": True},
        },
    )
