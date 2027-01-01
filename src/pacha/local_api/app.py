"""The local API's application, which the window calls over HTTP and WebSocket (ADR-0013, D-1049).

Each operation of the catalog has exactly one address, ``/<module>/<operation>``, named as the
catalog names it (S1 of D-1061, ADR-0025), and the socket ``/changes`` pushes the Desktop shell's
changed lists (D-1059). FastAPI's documentation pages and its schema address stay off, so scripts
read the schema from ``FastAPI.openapi()``. Two guards run before routing: one refuses a web page,
the other any caller without the launch key (S9 of D-1061).
"""

import functools
import inspect
import logging
from collections.abc import Callable, Coroutine, Mapping
from types import MappingProxyType
from typing import Any, Final, Literal, Protocol

from fastapi import FastAPI
from fastapi.routing import APIRoute
from pydantic import ValidationError
from pydantic_core import PydanticSerializationError
from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocket, WebSocketClose

from pacha.desktop_shell.errors import ReleaseFolderUnreachableError
from pacha.field_register.ports import EpicollectAccessError, SecureStoreError
from pacha.local_api.changes import CHANGES_PATH, ChangeFeed, push_changes
from pacha.local_api.enforcement import ActOutsideRole, CloudNeeded
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.operations import (
    Operation,
    OperationInput,
    catalog_operations,
    refusal_model,
)
from pacha.models.errors import ModelSpeedUnknownError
from pacha.models.ports import ModelSourceError
from pacha.publication.errors import CloudStoreNotSynchronised
from pacha.shared_kernel.enumerations import StoreWrites
from pacha.shared_kernel.errors import (
    ContractError,
    InvalidInputError,
    RefusedFileError,
    UnknownIdentifierError,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.synchronisation.ports import (
    ClientNotRecognisedError,
    CloudStoreError,
    ProgramInterfaceNotSwitchedOnError,
    SecretStoreError,
    TimeSourceError,
)
from pacha.synchronisation.store_room import is_query

_BEARER_SCHEME: Final = "bearer"
# A close sent before the accept refuses the WebSocket handshake. The ASGI specification makes
# a real server answer it with HTTP 403, so the window sees a failed opening, which a browser
# reports as code 1006. Only Starlette's test client shows the code below, which RFC 6455 gives
# to a peer that breaks the server's policy.
_POLICY_VIOLATION: Final = 1008
# A browser adds Origin to every POST and every WebSocket opening, and Sec-Fetch-Site to every
# request. The window's main process sends neither, since Node's fetch and the ws package add
# them only when asked, so either header marks a web page.
_WEB_PAGE_HEADERS: Final = ("origin", "sec-fetch-site")

CONTRACT_EXCEPTION_STATUS: Final = 409
"""The status of every exception that a contract names: the state forbids the act (RFC 9110)."""
ROLE_REFUSAL_STATUS: Final = 403
"""The status of an act outside the caller's roles, refused at the enforcement point (D-190)."""
CLOUD_NEEDED_STATUS: Final = 507
"""The status of a command that the table of acts ``STORE_ACTS`` does not let through while the
cloud store refuses writes or counts as full: it saves nothing, as RFC 4918's Insufficient Storage
says of a store that cannot keep it (D-594, D-891)."""
INPUT_REFUSAL_STATUS: Final = 422
"""The status of an input that breaks the operation's strict model or a rule between its values."""
PRECONDITION: Final = "precondition"
"""The kind of an input problem that breaks a rule between values, which the operation checks."""
UNKNOWN_IDENTIFIER_STATUS: Final = 404
"""The status of an input whose identifier names nothing, a precondition that the caller broke."""
NOT_BUILT_STATUS: Final = 501
"""The status of an operation whose body its task has not written yet (D-1114)."""
UNAVAILABLE_STATUS: Final = 503
"""The status of a call that the core cannot run for now; `UnavailableRefusal` names each reason."""
CORE_FAULT_STATUS: Final = 500
"""The status of a result outside the operation's declared type, a fault of the core (D-1047)."""

FAULTS: Final = logging.getLogger("pacha.local_api.faults")
"""The log of results that broke their operation's declared type, which a developer reads."""


class InputProblem(FrozenModel):
    """One problem of an input, without the value that caused it.

    Attributes:
        location: The path of the faulty value inside the input, such as ``["member"]``.
        message: The description of the problem, by Pydantic or by the operation's rule.
        kind: Pydantic's code of the problem, such as ``missing`` or ``uuid_parsing``, or
            ``precondition`` for a rule between values that the operation checks.
    """

    location: tuple[str | int, ...]
    message: str
    kind: str


class InputRefusal(FrozenModel):
    """The body of a refused input."""

    exception: Literal["InvalidInput"] = "InvalidInput"
    problems: tuple[InputProblem, ...]


class RoleRefusal(FrozenModel):
    """The body of an act outside the caller's roles."""

    exception: Literal["ActOutsideRole"] = "ActOutsideRole"


class CloudNeededRefusal(FrozenModel):
    """The body of a command that needs the cloud store while the store takes no such write.

    Attributes:
        store: Whether the store refuses this computer's writes, is full or keeps only its
            reserve, which the window names to the person (UC-10 E3.1).
    """

    exception: Literal["CloudNeeded"] = "CloudNeeded"
    store: StoreWrites


class UnknownIdentifierRefusal(FrozenModel):
    """The body of a call whose input names something that the store does not hold."""

    exception: Literal["UnknownIdentifier"] = "UnknownIdentifier"


class NotBuiltRefusal(FrozenModel):
    """The body of a call to an operation that has no body yet."""

    exception: Literal["OperationNotBuilt"] = "OperationNotBuilt"


type UnavailableReason = Literal[
    "CoreNotStarted",
    "TrustedTimeUnknown",
    "ClientNotRecognised",
    "ProgramInterfaceNotSwitchedOn",
    "CloudStoreUnavailable",
    "SecureStoreUnavailable",
    "EpicollectUnavailable",
    "ModelSourceUnavailable",
    "ModelSpeedUnknown",
]
"""The name of each reason why the core cannot run an act for now, as a 503 body gives it."""


class UnavailableRefusal(FrozenModel):
    """The body of a call that the core cannot run for now, with the reason's name.

    Attributes:
        exception: One of the following names:

            - ``CoreNotStarted``: the application runs without a core.
            - ``TrustedTimeUnknown``: the act must date something and no source states the
              trusted time, as before this computer joins an organisation (D-371).
            - ``ClientNotRecognised``: the storage does not accept the organisation's client at a
              sign-in (UC-46 E11). The name is a value of ``ClientProblem``.
            - ``ProgramInterfaceNotSwitchedOn``: nobody switched the storage's interface for
              programs on for the client (UC-46 E11), another value of ``ClientProblem``.
            - ``CloudStoreUnavailable``: the cloud store does not answer, so an act that needs
              it saves nothing (CE-4, the table of acts ``STORE_ACTS``).
            - ``SecureStoreUnavailable``: the operating system's secure store refuses to keep,
              give or forget a key (D-885) or the Epicollect5 client app (D-677).
            - ``EpicollectUnavailable``: Epicollect5 refuses the client app or does not
              answer, so the act or the read cannot run (B1 of connect_epicollect_project,
              replace_epicollect_client_app and get_import_preview; UC-13 E9).
            - ``ModelSourceUnavailable``: the download of a public model failed after its tries,
              or the file arrived damaged, so nothing is registered (B1 of import_external_model;
              UC-28 E7).
            - ``ModelSpeedUnknown``: this computer never timed the detector of a plan, whose
              timing then waits or runs, so the person asks again once it ends (UC-33 main.2;
              the arbiter's ruling of 23 December 2026 under D-1114).
    """

    exception: UnavailableReason


class CoreFault(FrozenModel):
    """The body of a call whose result broke its operation's declared type."""

    exception: Literal["CoreFault"] = "CoreFault"


class Calls(Protocol):
    """Runs a checked call of an operation on the core; the start-up's CoreThread serves it."""

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Run one call.

        Args:
            operation: The operation.
            checked: Its input, checked at the boundary.

        Returns:
            What the operation returns.
        """


class CoreNotStartedError(RuntimeError):
    """The application runs without a core, so no operation can run."""


UNAVAILABLE_REASONS: Final[Mapping[type[Exception], UnavailableReason]] = MappingProxyType(
    {
        CoreNotStartedError: "CoreNotStarted",
        TimeSourceError: "TrustedTimeUnknown",
        ClientNotRecognisedError: "ClientNotRecognised",
        ProgramInterfaceNotSwitchedOnError: "ProgramInterfaceNotSwitchedOn",
        CloudStoreError: "CloudStoreUnavailable",
        # The folder of releases is a part of the cloud store, so its silence has the same reason.
        ReleaseFolderUnreachableError: "CloudStoreUnavailable",
        # A package for publication waits for an exchange that completed (UC-11 E7).
        CloudStoreNotSynchronised: "CloudStoreUnavailable",
        SecretStoreError: "SecureStoreUnavailable",
        SecureStoreError: "SecureStoreUnavailable",
        EpicollectAccessError: "EpicollectUnavailable",
        ModelSourceError: "ModelSourceUnavailable",
        ModelSpeedUnknownError: "ModelSpeedUnknown",
    }
)
"""The errors that answer 503, each with the name of its reason.

An answer takes the first row that fits the error. The two refusals of a client are kinds of
``CloudStoreError``, so their rows come before its row."""

REFUSED: Final[tuple[type[Exception], ...]] = (
    ActOutsideRole,
    CloudNeeded,
    ContractError,
    InvalidInputError,
    NotImplementedError,
    UnknownIdentifierError,
    *UNAVAILABLE_REASONS,
)
"""The errors that a call answers with a refusal; any other error stays a fault of the core."""


class _NoCore:
    """Stands for the core in an application made only to read its schema."""

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Refuse every call, since no core runs behind this application.

        Raises:
            CoreNotStartedError: Always.
        """
        del checked  # No core exists to receive the input.
        raise CoreNotStartedError(operation.name)


@functools.cache
def _operation_routes() -> tuple["OperationRoute", ...]:
    # FastAPI needs about two seconds to describe the 684 addresses, and the routes hold no part
    # of a launch, so every application of the process shares them.
    return tuple(OperationRoute(operation) for operation in catalog_operations())


def create_app(
    launch_key: LaunchKey,
    calls: Calls | None = None,
    feed: ChangeFeed | None = None,
) -> FastAPI:
    """Create the local API for one launch of the core.

    Args:
        launch_key: The key that the window handed the core at this start (S9 of D-1061).
        calls: The core that runs each call; None makes an application that only shows its
            schema and answers every call with 503.
        feed: The changes that the socket pushes; None makes a feed that nobody announces to.

    Returns:
        An application that refuses every web page and every request without the key.
    """
    application = FastAPI(
        title="PACHA local API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    application.state.calls = calls if calls is not None else _NoCore()
    application.router.routes.extend(_operation_routes())
    changes = feed if feed is not None else ChangeFeed()

    async def changes_socket(websocket: WebSocket) -> None:
        await push_changes(websocket, changes)

    application.add_api_websocket_route(CHANGES_PATH, changes_socket)
    application.add_middleware(LaunchKeyGuard, launch_key=launch_key)
    # Starlette runs the middleware added last first, so a web page is refused before its key
    # is even read.
    application.add_middleware(WebPageGuard)
    return application


class OperationRoute(APIRoute):
    """The one address of one operation, which checks the input and maps each outcome.

    FastAPI's own handler checks a body in Python mode, where strict Pydantic refuses the texts
    that JSON uses for identifiers and instants. The route therefore keeps FastAPI's description
    for the OpenAPI document and answers with its own handler, which reads the body as JSON in
    strict mode (D-1047). FastAPI documents this subclass as the way to change a route's handler.

    Attributes:
        operation: The operation of the address.
    """

    def __init__(self, operation: Operation) -> None:
        """Describe the address from the operation's signature and docstring.

        Args:
            operation: The operation of the address.
        """
        self.operation = operation
        returns_nothing = operation.returns is type(None)
        # The summary line names the act; the rest of the docstring is the design contract,
        # which the window does not need, so the document stays small.
        summary = (operation.method.__doc__ or "").partition("\n")[0]
        super().__init__(
            operation.path,
            _described_endpoint(operation),
            methods=["POST"],
            operation_id=operation.name,
            summary=summary.strip(),
            response_model=None if returns_nothing else operation.returns,
            status_code=204 if returns_nothing else 200,
            response_class=Response if returns_nothing else JSONResponse,
            responses=_refusals_of(operation),
            tags=[operation.module.value],
        )

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        """Give the handler that answers every call of the address.

        Returns:
            The handler.
        """
        return functools.partial(answer, self.operation)


def _described_endpoint(operation: Operation) -> Callable[..., Coroutine[Any, Any, None]]:
    async def endpoint(_arguments: OperationInput) -> None:
        """Describe the input for the OpenAPI document; the route's own handler answers."""

    # FastAPI reads the input's model from the signature, which names the operation's model.
    parameter = inspect.Parameter(
        "arguments", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=operation.inputs
    )
    endpoint.__signature__ = inspect.Signature([parameter])  # type: ignore[attr-defined]  # inspect reads it.
    return endpoint


def _refusals_of(operation: Operation) -> dict[int | str, dict[str, Any]]:
    refusals: dict[int | str, dict[str, Any]] = {
        ROLE_REFUSAL_STATUS: {"model": RoleRefusal, "description": "The act is outside a role."},
        INPUT_REFUSAL_STATUS: {"model": InputRefusal, "description": "The input is not valid."},
        UNKNOWN_IDENTIFIER_STATUS: {
            "model": UnknownIdentifierRefusal,
            "description": "The input names nothing.",
        },
        NOT_BUILT_STATUS: {"model": NotBuiltRefusal, "description": "No task built it yet."},
        UNAVAILABLE_STATUS: {
            "model": UnavailableRefusal,
            "description": "The core cannot run the act for now: no core runs, no source "
            "states the trusted time, the cloud store does not answer, or the secure store "
            "refuses a key.",
        },
        CORE_FAULT_STATUS: {"model": CoreFault, "description": "The result broke its type."},
    }
    if not is_query(operation.name):
        refusals[CLOUD_NEEDED_STATUS] = {
            "model": CloudNeededRefusal,
            "description": "The command needs the cloud store, which refuses writes or is full.",
        }
    contract = refusal_model(operation)
    if contract is not None:
        refusals[CONTRACT_EXCEPTION_STATUS] = {
            "model": contract,
            "description": "A condition of the contract forbids the act.",
        }
    return refusals


async def answer(operation: Operation, request: Request) -> Response:
    """Check a call's input, run it on the application's core and give each outcome its status.

    Args:
        operation: The operation of the address.
        request: The window's request, whose body is the input as JSON.

    Returns:
        The result, or a refusal that names the exception, so that the window shows its
        Spanish text.
    """
    try:
        checked = operation.inputs.model_validate_json(await request.body())
    except ValidationError as invalid:
        problems = tuple(
            InputProblem(location=tuple(error["loc"]), message=error["msg"], kind=error["type"])
            for error in invalid.errors(include_input=False, include_url=False)
        )
        return _refusal(INPUT_REFUSAL_STATUS, InputRefusal(problems=problems))
    # create_app keeps the core of each application in its state, since the routes are shared.
    calls: Calls = request.app.state.calls
    try:
        result = await calls.run(operation, checked)
    except REFUSED as refused:
        return _refusal_of(operation.name, refused)
    try:
        written = _written_result(operation, result)
    except (ValidationError, PydanticSerializationError):
        # Pydantic's message quotes the faulty value, which may hold a coordinate or a contact,
        # and a log holds neither (QA-0), so the line names only the operation.
        FAULTS.error("%s returned a result outside its declared type", operation.name)
        return _refusal(CORE_FAULT_STATUS, CoreFault())
    if operation.returns is type(None):
        return Response(status_code=204)
    return Response(written, media_type="application/json")


def _written_result(operation: Operation, result: object) -> bytes:
    """Check a result against the operation's declared type in strict mode, then write it.

    The window trusts the types of the OpenAPI document, so a result of another type would fail
    inside the window, far from its cause (D-1047). Strict validation refuses a Boolean where the
    type asks for a count, which the writer alone would let through as ``true``. A DTO already
    made passes validation as it is, so the writer's warnings become errors and catch a wrong
    value inside it.
    """
    operation.result.validate_python(result, strict=True)
    return operation.result.dump_json(result, warnings="error")


def _refusal_of(operation: str, refused: Exception) -> Response:
    """Give a refused call its status and the body that names its exception."""
    if isinstance(refused, ContractError):
        body = {"exception": type(refused).__name__}
        if isinstance(refused, RefusedFileError):
            body["file"] = refused.file
        return JSONResponse(body, status_code=CONTRACT_EXCEPTION_STATUS)
    if isinstance(refused, ActOutsideRole | CloudNeeded):
        return _point_refusal(refused)
    if isinstance(refused, UnknownIdentifierError):
        return _refusal(UNKNOWN_IDENTIFIER_STATUS, UnknownIdentifierRefusal())
    if isinstance(refused, InvalidInputError):
        broken = InputProblem(location=(refused.location,), message=str(refused), kind=PRECONDITION)
        return _refusal(INPUT_REFUSAL_STATUS, InputRefusal(problems=(broken,)))
    for error, reason in UNAVAILABLE_REASONS.items():
        if isinstance(refused, error):
            return _refusal(UNAVAILABLE_STATUS, UnavailableRefusal(exception=reason))
    # The log of an installed PACHA then names the part that a person reached. The line leaves
    # out the call's values and the error's message, which may hold a coordinate or a contact
    # (QA-0).
    FAULTS.warning("%s is not built yet", operation)
    return _refusal(NOT_BUILT_STATUS, NotBuiltRefusal())


def _point_refusal(refused: ActOutsideRole | CloudNeeded) -> Response:
    """Answer an act that the enforcement point refused, for a role or for the store."""
    if isinstance(refused, CloudNeeded):
        return _refusal(CLOUD_NEEDED_STATUS, CloudNeededRefusal(store=refused.writes))
    return _refusal(ROLE_REFUSAL_STATUS, RoleRefusal())


def _refusal(status: int, body: FrozenModel) -> Response:
    return Response(body.model_dump_json(), status_code=status, media_type="application/json")


class WebPageGuard:
    """An ASGI middleware that refuses every request and socket that a web page sends.

    A page open in a browser on this computer can reach 127.0.0.1, so the guard refuses its
    calls even with a key, which a page never holds (threat LA-1 of the threat model). The
    window's pages reach the core only through Electron's main process, as the planner decided
    under D-1114.

    Attributes:
        app: The application behind the guard.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Wrap an application.

        Args:
            app: The application behind the guard.
        """
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass a call on unless a web page sent it.

        Args:
            scope: The ASGI scope of the connection.
            receive: The ASGI channel that brings the client's messages.
            send: The ASGI channel that takes the server's messages.
        """
        headers = Headers(scope=scope) if scope["type"] in {"http", "websocket"} else Headers()
        if not any(name in headers for name in _WEB_PAGE_HEADERS):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await WebSocketClose(code=_POLICY_VIOLATION)(scope, receive, send)
            return
        refusal = JSONResponse({"detail": "A web page may not call the local API."}, 403)
        await refusal(scope, receive, send)


class LaunchKeyGuard:
    """An ASGI middleware that refuses any request or socket that lacks the launch key.

    The guard runs before routing, so an unknown address and a known one get the same
    refusal, and a caller without the key learns nothing about the addresses. The key
    travels in the header ``Authorization: Bearer <key>``, which the window adds to its
    HTTP requests and to the opening of its WebSocket.

    Attributes:
        app: The application behind the guard.
        launch_key: The key of this launch.
    """

    def __init__(self, app: ASGIApp, launch_key: LaunchKey) -> None:
        """Wrap an application.

        Args:
            app: The application behind the guard.
            launch_key: The key of this launch.
        """
        self.app = app
        self.launch_key = launch_key

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass a request on when it carries the key, and refuse it otherwise.

        Args:
            scope: The ASGI scope of the connection.
            receive: The ASGI channel that brings the client's messages.
            send: The ASGI channel that takes the server's messages.
        """
        if scope["type"] not in {"http", "websocket"} or self._carries_key(scope):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await WebSocketClose(code=_POLICY_VIOLATION)(scope, receive, send)
            return
        refusal = JSONResponse(
            {"detail": "The request lacks the key of this launch."},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
        await refusal(scope, receive, send)

    def _carries_key(self, scope: Scope) -> bool:
        scheme, _, presented = Headers(scope=scope).get("authorization", "").partition(" ")
        # RFC 7235 makes the name of the scheme case-insensitive, and the key itself is not.
        if scheme.lower() != _BEARER_SCHEME:
            return False
        return self.launch_key.matches(presented)
