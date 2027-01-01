"""The route table: one entry per operation of the catalog, read from the services' signatures.

Each public method of a module's service is one operation of the catalog, with the catalog's name
and parameters (S1 of D-1061, ADR-0025). The local API reads those signatures once at start and
gives each operation one address and one strict Pydantic model of its input, so every input is
checked at the boundary (D-1047). A new service enters as one line of ``SERVICES`` (C13 of D-1066).
"""

import builtins
import functools
import inspect
import re
import typing
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType, ModuleType
from typing import Any, Final, Literal, cast

from pydantic import BaseModel, ConfigDict, TypeAdapter, create_model

from pacha.annotation import errors as annotation_errors
from pacha.annotation.service import Annotation
from pacha.desktop_shell import errors as desktop_shell_errors
from pacha.desktop_shell.service import DesktopShell
from pacha.field_register import errors as field_register_errors
from pacha.field_register.service import FieldRegister
from pacha.media import errors as media_errors
from pacha.media.service import MediaService
from pacha.models import errors as models_errors
from pacha.models.service import Models
from pacha.publication import errors as publication_errors
from pacha.publication.service import Publication
from pacha.shared_kernel.errors import ContractError, RefusedFileError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation import errors as synchronisation_errors
from pacha.synchronisation.service import Synchronisation

SERVICES: Final[Mapping[Module, type]] = MappingProxyType(
    {
        Module.ANNOTATION: Annotation,
        Module.SYNCHRONISATION: Synchronisation,
        Module.MODELS: Models,
        Module.FIELD_REGISTER: FieldRegister,
        Module.MEDIA: MediaService,
        Module.PUBLICATION: Publication,
        Module.DESKTOP_SHELL: DesktopShell,
    },
)
"""The service class of each module, whose public methods are the module's operations."""

ERRORS: Final[Mapping[Module, ModuleType]] = MappingProxyType(
    {
        Module.ANNOTATION: annotation_errors,
        Module.SYNCHRONISATION: synchronisation_errors,
        Module.MODELS: models_errors,
        Module.FIELD_REGISTER: field_register_errors,
        Module.MEDIA: media_errors,
        Module.PUBLICATION: publication_errors,
        Module.DESKTOP_SHELL: desktop_shell_errors,
    },
)
"""The module of each module's contract exceptions, where an operation's «Raises:» names live."""

# Strict mode refuses a value of the wrong type instead of converting it (D-1047); JSON still
# brings identifiers, instants and enumeration values as texts, which strict JSON mode reads.
# Six parameters of the catalog start with «model_», such as model_name, the name of a detector;
# Pydantic reserves that prefix only to warn, so the setting lifts the reservation.
_INPUT_RULES: Final = ConfigDict(strict=True, extra="forbid", frozen=True, protected_namespaces=())
# A Google docstring lists each exception at the first indent of its «Raises:» section.
_RAISES_ENTRY: Final = re.compile(r"^ {4}([A-Z]\w*):")
# The catalog names each operation in lower-case ASCII words joined by «_», and the address
# ends with that name (S1 of D-1061). A member of a service with any other name is no operation.
# A private helper starts with «_». In the nightly run, mutmut adds a renamed copy of each method
# to the class, such as «xǁAnnotationǁ_own_record__mutmut_1», and its tests need the catalog's
# routes there too (D-1119).
_OPERATION_NAME: Final = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


# Building an adapter takes about a hundred times as long as one check of a result, so each
# declared type keeps its adapter for the life of the process.
_adapter_of: Final = functools.cache(TypeAdapter)


class OperationInput(BaseModel):
    """The base of each operation's input model, which holds the operation's parameters."""

    model_config = _INPUT_RULES


@dataclass(frozen=True, slots=True, eq=False)
class Operation:  # pylint: disable=too-many-instance-attributes  # One field per part of a route.
    """One operation of the catalog, with what its address needs to check and route a call.

    Attributes:
        name: The catalog's name, which is also the last segment of the address.
        module: The module whose service owns the operation.
        method: The service's method, called with the service and the checked input.
        parameters: The parameters' names, in the catalog's order.
        inputs: The strict model of the parameters, which checks the body of a request.
        returns: The annotation of the result, None for a command that returns nothing.
        raises: The contract's exceptions that the operation's docstring names, in its order.
        actor: The name of the first parameter when it is a person, whose roles the enforcement
            point reads; None for the acts that come before sign-up or from the Clock.
    """

    name: str
    module: Module
    method: Callable[..., object]
    parameters: tuple[str, ...]
    inputs: type[OperationInput]
    returns: Any
    raises: tuple[type[ContractError], ...]
    actor: str | None

    @property
    def path(self) -> str:
        """The operation's address, the module's name then the catalog's name of the operation."""
        return f"/{self.module.value}/{self.name}"

    @property
    def result(self) -> TypeAdapter[Any]:
        """The adapter that checks the operation's result and writes it as JSON."""
        return _adapter_of(self.returns)

    def arguments_of(self, checked: OperationInput) -> dict[str, object]:
        """Give the checked input as the keyword arguments of the service's method.

        The values stay the objects that the model built, such as frozen sets and DTOs, because
        the service's signature asks for those types.

        Args:
            checked: The input, checked by ``inputs``.

        Returns:
            One argument per parameter of the operation.
        """
        return {parameter: getattr(checked, parameter) for parameter in self.parameters}


def catalog_operations(
    services: Mapping[Module, type] = SERVICES,
) -> tuple[Operation, ...]:
    """Read every operation from the services' public methods.

    Args:
        services: The service class of each module.

    Returns:
        One operation per public method whose name has the catalog's form, sorted by name, as
        the catalog lists them.
    """
    found = [
        _operation_of(module, name, method)
        for module, service in services.items()
        for name, method in inspect.getmembers(service, inspect.isfunction)
        if _OPERATION_NAME.fullmatch(name)
    ]
    return tuple(sorted(found, key=lambda operation: operation.name))


def _operation_of(module: Module, name: str, method: Callable[..., object]) -> Operation:
    hints = typing.get_type_hints(method)
    returns = hints.pop("return")
    parameters = tuple(hints)
    signature = inspect.signature(method)
    fields: dict[str, Any] = {
        parameter: (hints[parameter], _default_of(signature.parameters[parameter]))
        for parameter in parameters
    }
    inputs = create_model(
        f"{_camel(name)}Input",
        __base__=OperationInput,
        __module__=__name__,
        **fields,
    )
    return Operation(
        name=name,
        module=module,
        method=method,
        parameters=parameters,
        inputs=inputs,
        returns=returns,
        raises=_raises_of(module, inspect.getdoc(method) or ""),
        actor=_actor_of(parameters, hints),
    )


def _default_of(parameter: inspect.Parameter) -> object:
    # A parameter without a default is required, which Pydantic writes as the Ellipsis.
    return ... if parameter.default is inspect.Parameter.empty else parameter.default


def _actor_of(parameters: Sequence[str], hints: Mapping[str, Any]) -> str | None:
    # The catalog puts the person who acts first: 655 of the 684 operations take her identifier
    # there. The other 29 act before sign-up, for a computer or for the Clock, or tell the window
    # who uses PACHA on this computer.
    if parameters and hints[parameters[0]] is PersonId:
        return parameters[0]
    return None


def _raises_of(module: Module, docstring: str) -> tuple[type[ContractError], ...]:
    section = docstring.partition("\nRaises:\n")[2]
    names: list[str] = []
    for line in section.splitlines():
        if line and not line.startswith(" "):
            break
        entry = _RAISES_ENTRY.match(line)
        # A built-in error, such as the ValueError of a precondition that the caller owns, is no
        # exception of the contract, so no answer names it and the window shows no text for it.
        if entry is not None and not hasattr(builtins, entry.group(1)):
            names.append(entry.group(1))
    return tuple(cast("type[ContractError]", getattr(ERRORS[module], name)) for name in names)


def refusal_model(operation: Operation) -> type[FrozenModel] | None:
    """Make the typed body of the operation's contract exceptions, for the OpenAPI document.

    The body names the exception, so the window shows the Spanish text of that name. The model
    lists the exact names the operation may raise, so the window's types know them too.

    Args:
        operation: The operation.

    Returns:
        A model whose field ``exception`` takes one of the operation's exception names, or None
        when the operation raises none.
    """
    if not operation.raises:
        return None
    names = tuple(error.__name__ for error in operation.raises)
    # Subscripting Literal with a tuple lists each name as one allowed value; the names exist
    # only at run time, so the type checker sees Any.
    allowed: Any = Literal[names]
    fields: dict[str, Any] = {"exception": (allowed, ...)}
    # Only a refusal about a file names it, so the other operations' bodies keep one field.
    if any(issubclass(error, RefusedFileError) for error in operation.raises):
        fields["file"] = (str | None, None)
    return create_model(
        f"{_camel(operation.name)}Refusal", __base__=FrozenModel, __module__=__name__, **fields
    )


def _camel(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_"))
