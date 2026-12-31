"""What a web storage answers about the organisation's client before anybody signs in.

The founder pastes a client of the storage's console, and PACHA asks the storage about it without an
account (UC-46 main.1, E11, V3.2). Each storage has a question whose answer shows whether it
recognises the client. ``CLIENT_REFUSALS`` turns each documented refusal into the problem that the
founder reads and the guide's step on whose page she mends it, so a new refusal adds one row (C13 of
D-1066).

Two problems have no row, because no answer before a sign-in shows them. The founder's own
confirmation says whether she published a Google client. The first call of Drive's interface, which
needs a person's token, shows that the client's project has not switched that interface on.

The questions and the codes come from the storages' public documents, read on 31 December 2026:

- developers.google.com/identity/protocols/oauth2/native-app describes the request for a new token
  and names «invalid_client», «deleted_client», «invalid_request» and «invalid_grant».
- learn.microsoft.com/entra/identity-platform/v2-oauth2-device-code describes the request for a
  device code, which carries the client's identifier and no secret.
- learn.microsoft.com/entra/identity-platform/reference-error-codes names each «AADSTS» code.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http import HTTPStatus
from types import MappingProxyType
from typing import Final

from pydantic import BaseModel, ValidationError

from pacha.shared_kernel.dtos import ClientCheck, StorageClient
from pacha.shared_kernel.enumerations import ClientProblem, StorageKind
from pacha.synchronisation.adapters.provider_replies import (
    GoogleRefusal,
    MicrosoftDeviceCode,
    MicrosoftRefusal,
)
from pacha.synchronisation.adapters.store_changes import ApiReply
from pacha.synchronisation.guide import GuideInstruction, is_external_google_client, page_of
from pacha.synchronisation.ports import CloudStoreError

MICROSOFT_SCOPES: Final = "Files.ReadWrite.All User.Read offline_access"
"""The access that a person grants at the sign-in to OneDrive.

«User.Read» opens the account's address, and «offline_access» lets rclone renew the token."""

type SendForm = Callable[[str, Mapping[str, str]], ApiReply]
"""Sends a form to an address without a token, and gives the answer whatever its status."""


@dataclass(frozen=True, slots=True)
class ClientQuestion:
    """How PACHA asks a web storage about a client without an account.

    Attributes:
        address: The storage's address that takes the question.
        form: Writes the fields of the question for a client.
        refusal_in: Reads the code with which the storage refuses the client; None when the answer
            shows that the storage recognises it.
    """

    address: str
    form: Callable[[StorageClient], Mapping[str, str]]
    refusal_in: Callable[[ApiReply], str | None]


@dataclass(frozen=True, slots=True)
class ClientFix:
    """A problem of the client, with the guide's step on whose page the founder mends it."""

    problem: ClientProblem
    step: GuideInstruction


_GOOGLE_CLIENT_AGAIN: Final = ClientFix(
    ClientProblem.CLIENT_NOT_RECOGNISED, GuideInstruction.GOOGLE_CREATE_DESKTOP_CLIENT
)
_MICROSOFT_CLIENT_AGAIN: Final = ClientFix(
    ClientProblem.CLIENT_NOT_RECOGNISED, GuideInstruction.MICROSOFT_REGISTER_APPLICATION
)
_PUBLISH: Final = ClientFix(
    ClientProblem.CLIENT_NOT_PUBLISHED, GuideInstruction.GOOGLE_PUBLISH_CLIENT
)

CLIENT_REFUSALS: Final[Mapping[tuple[StorageKind, str], ClientFix]] = MappingProxyType(
    {
        # An unknown identifier, or a secret of another client.
        (StorageKind.GOOGLE_DRIVE, "invalid_client"): _GOOGLE_CLIENT_AGAIN,
        # Google asks for the secret of every desktop client (D-1114).
        (StorageKind.GOOGLE_DRIVE, "invalid_request"): _GOOGLE_CLIENT_AGAIN,
        (StorageKind.GOOGLE_DRIVE, "deleted_client"): _GOOGLE_CLIENT_AGAIN,
        # Microsoft finds no organisation for the identifier when nobody registered it.
        (StorageKind.ONE_DRIVE, "AADSTS50059"): _MICROSOFT_CLIENT_AGAIN,
        (StorageKind.ONE_DRIVE, "AADSTS700016"): _MICROSOFT_CLIENT_AGAIN,
    }
)
"""What each refusal of a storage means for the founder, by the storage and its code."""

# Google judges the client before it judges the token, so a token that Google never gave asks about
# the client alone. A right client gets «invalid_grant», the refusal of the token (D-1114, the
# arbiter's ruling of 27 December 2026).
_INVENTED_TOKEN: Final = "pacha-asks-about-the-client"  # noqa: S105  # No one's token.
_ONLY_TOKEN_REFUSED: Final = "invalid_grant"  # noqa: S105  # A code of OAuth 2.0.


def _google_form(client: StorageClient) -> Mapping[str, str]:
    question = {
        "grant_type": "refresh_token",
        "refresh_token": _INVENTED_TOKEN,
        "client_id": client.client_id,
    }
    return {**question, "client_secret": client.secret} if client.secret else question


def _google_refusal(reply: ApiReply) -> str | None:
    code = _read(GoogleRefusal, reply).error
    return None if code == _ONLY_TOKEN_REFUSED else code


GOOGLE_QUESTION: Final = ClientQuestion(
    address="https://oauth2.googleapis.com/token", form=_google_form, refusal_in=_google_refusal
)
"""Asks Google for a new token with one that Google never gave."""


def _microsoft_form(client: StorageClient) -> Mapping[str, str]:
    return {"client_id": client.client_id, "scope": MICROSOFT_SCOPES}


def _microsoft_refusal(reply: ApiReply) -> str | None:
    if reply.status == HTTPStatus.OK:
        # An office's web filter may answer 200 with a page of its own, which names no code
        # (UC-46 E3).
        _read(MicrosoftDeviceCode, reply)
        return None
    return f"AADSTS{_read(MicrosoftRefusal, reply).error_codes[0]}"


# Microsoft judges an invented token before the client, so Google's question would say nothing about
# a client of Microsoft. A request for a device code names the client alone (D-1114).
MICROSOFT_QUESTION: Final = ClientQuestion(
    address="https://login.microsoftonline.com/common/oauth2/v2.0/devicecode",
    form=_microsoft_form,
    refusal_in=_microsoft_refusal,
)
"""Asks Microsoft for a device code, which nobody uses and which lapses after 15 minutes.

The question carries no secret, so a wrong one shows only at the sign-in."""


def check_of_client(
    storage: StorageKind, question: ClientQuestion, client: StorageClient, send: SendForm
) -> ClientCheck:
    """Ask a storage about a client, and add the step that only the founder can confirm.

    Args:
        storage: The client's storage.
        question: The storage's question.
        client: The client that the founder pasted.
        send: Sends the question.

    Returns:
        The problems found, with the console page that mends the first of them in the order of the
        guide, which creates a client before it publishes one (UC-46 E11.1).

    Raises:
        CloudStoreUnreachableError: When the storage did not answer.
        CloudStoreError: When the storage refuses the client with a code that ``CLIENT_REFUSALS``
            lacks, or answers in a form that PACHA does not read. The client may then be right, so
            the check names no problem of it.
    """
    code = question.refusal_in(send(question.address, question.form(client)))
    fixes = [] if code is None else [_fix_for(storage, code)]
    if is_external_google_client(storage, client.audience) and not client.published_confirmed:
        fixes.append(_PUBLISH)
    return ClientCheck(
        problems=frozenset(fix.problem for fix in fixes),
        page_to_open=page_of(fixes[0].step) if fixes else None,
    )


def _fix_for(storage: StorageKind, code: str) -> ClientFix:
    fix = CLIENT_REFUSALS.get((storage, code))
    if fix is None:
        message = f"{storage.value} refused the question about the client with {code}"
        raise CloudStoreError(message)
    return fix


def _read[Reply: BaseModel](form: type[Reply], reply: ApiReply) -> Reply:
    """Read an answer about the client, whose words no error repeats (QA-0)."""
    try:
        return form.model_validate(dict(reply.body))
    except ValidationError as error:
        message = f"the storage answered {reply.status} about the client in an unknown form"
        raise CloudStoreError(message) from error
